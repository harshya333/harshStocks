"""
Live health alerts (market hours). Watches the things that silently lose a trading day of data:
  * Angel login / WebSocket down, no market-data ticks, per-second recording stalled or failing,
  * low disk, failed or missing data backup, live order-flow engine errors.
Active alerts are served at /health/alerts (red banner on every dashboard page) and shown as a Windows
notification (once when raised, again every 15 min while active, and once when cleared).
Read-only: it never restarts anything and never changes trading or research logic.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from .config import PROJECT_ROOT

logger = logging.getLogger("HealthMonitor")

CHECK_EVERY_S = 15
GRACE_S = 180                 # after start-up or waking from sleep: let the stream reconnect before alerting
STREAM_DOWN_S = 90
NO_TICKS_S = 120
REC_STALL_S = 120
DISK_MIN_GB = 5.0
RENOTIFY_S = 900

_state: Dict[str, Any] = {"active": {}, "last_loop": None, "grace_until": 0.0, "rec_errors": None,
                          "engine_errors": None, "notified": {}, "history": [], "checked_at": None}
_thread: Optional[threading.Thread] = None


def _hms(now: datetime) -> str:
    return now.strftime("%H:%M:%S")


def evaluate(now: datetime, stream: Dict, rec: Dict, engine: Optional[Dict], backup: Optional[Dict],
             free_gb: Optional[float], in_grace: bool) -> Dict[str, Dict]:
    """Pure rule set (unit-tested). Returns {key: {level, message}} of alerts that are active now."""
    out: Dict[str, Dict] = {}
    t = _hms(now)
    session = now.weekday() < 5 and bool(stream.get("market_window"))
    if free_gb is not None and free_gb < DISK_MIN_GB:
        out["DISK_LOW"] = {"level": "critical", "message": f"Disk almost full: {free_gb:.1f} GB free on C:. "
                                                           "Recording stops when the disk is full."}
    if backup and backup.get("configured"):
        if backup.get("last_ok") is False:
            out["BACKUP_FAILED"] = {"level": "warning", "message": f"Data backup failed: {backup.get('last_error')}"}
        elif backup.get("days_behind", 0) >= 2:
            out["BACKUP_OLD"] = {"level": "warning", "message": f"Data backup is {backup['days_behind']} sessions behind."}
    if not session or in_grace:
        return out
    if "09:10:00" <= t <= "15:30:00":
        err = str(stream.get("last_error") or "")
        if "login" in err.lower():
            out["LOGIN_FAILED"] = {"level": "critical", "message": f"Angel One login failed: {err[:120]}"}
        if not stream.get("running"):
            out["STREAM_DOWN"] = {"level": "critical", "message": "The market-data stream is not running."}
        elif not stream.get("connected") and (stream.get("down_for_s") or 0) >= STREAM_DOWN_S:
            out["STREAM_DOWN"] = {"level": "critical",
                                  "message": f"Market-data stream disconnected for {stream['down_for_s']:.0f} s."}
    if "09:20:00" <= t <= "15:30:00":
        age = stream.get("tick_age_s")
        if age is None or age > NO_TICKS_S:
            out["NO_TICKS"] = {"level": "critical", "message": "No market-data ticks for "
                               + ("the whole session so far" if age is None else f"{age:.0f} s") + "."}
        rec_age = rec.get("row_age_s")
        if rec_age is None or rec_age > REC_STALL_S:
            out["RECORDING_STALLED"] = {"level": "critical", "message": "Per-second order-book recording has stored "
                                        "nothing for " + ("the whole session so far" if rec_age is None else
                                                          f"{rec_age:.0f} s") + "."}
    if "09:15:00" <= t <= "15:31:00" and rec.get("new_errors"):
        out["RECORDING_ERRORS"] = {"level": "critical",
                                   "message": f"Recording errors: {rec['new_errors']} new ({rec.get('last_error')})."}
    if engine and engine.get("new_errors"):
        out["ENGINE_ERRORS"] = {"level": "warning", "message": f"Live order-flow engine: {engine['new_errors']} new "
                                                               f"error(s) ({engine.get('last_error')})."}
    return out


def _inputs(now: datetime):
    from .tick_stream import status as stream_status, _state as ts_state
    from .flow_recorder import _sec
    s = stream_status()
    nt = time.time()
    last_tick = ts_state.get("last_tick_at")
    s["tick_age_s"] = (nt - last_tick) if last_tick and datetime.fromtimestamp(last_tick).date() == now.date() else None
    if s.get("connected"):
        _state["down_since"] = None
    else:
        _state["down_since"] = _state.get("down_since") or nt
    s["down_for_s"] = nt - _state["down_since"] if _state.get("down_since") else 0
    last_row = _sec.get("last_row_sec")
    rec = {"row_age_s": (nt - last_row) if last_row and _sec.get("day") == now.date().isoformat() else None,
           "last_error": _sec.get("last_error")}
    errs = int(_sec.get("errors") or 0)
    rec["new_errors"] = max(0, errs - _state["rec_errors"]) if _state["rec_errors"] is not None else 0
    _state["rec_errors"] = errs
    engine = None
    try:
        from .orderflow_live import _S
        e = int(_S.get("errors") or 0)
        engine = {"new_errors": max(0, e - _state["engine_errors"]) if _state["engine_errors"] is not None else 0,
                  "last_error": _S.get("last_error")}
        _state["engine_errors"] = e
    except Exception:
        pass
    backup = None
    try:
        from .data_backup import status as backup_status
        backup = backup_status()
    except Exception:
        pass
    try:
        free_gb = shutil.disk_usage(str(PROJECT_ROOT)).free / 1e9
    except Exception:
        free_gb = None
    return s, rec, engine, backup, free_gb


def notify(title: str, text: str) -> None:
    """Windows balloon notification from a hidden PowerShell (no extra packages). Never raises."""
    if sys.platform != "win32":
        return
    t = title.replace("'", "''")[:60]
    m = text.replace("'", "''")[:240]
    ps = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
          "$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Warning; "
          f"$n.BalloonTipTitle = '{t}'; $n.BalloonTipText = '{m}'; $n.Visible = $true; "
          "$n.ShowBalloonTip(15000); Start-Sleep -Seconds 16; $n.Dispose()")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        logger.warning("notification failed: %s", e)


def check_once(now: Optional[datetime] = None) -> Dict:
    now = now or datetime.now()
    nt = time.time()
    last = _state["last_loop"]
    if last is None or nt - last > 60:                 # first run or the PC was asleep: give the stream time
        _state["grace_until"] = nt + GRACE_S
    _state["last_loop"] = nt
    stream, rec, engine, backup, free_gb = _inputs(now)
    active = evaluate(now, stream, rec, engine, backup, free_gb, nt < _state["grace_until"])
    prev = _state["active"]
    for k, a in active.items():
        since = prev.get(k, {}).get("since") or now.isoformat(timespec="seconds")
        a["since"] = since
        last_n = _state["notified"].get(k, 0)
        if k not in prev or nt - last_n >= RENOTIFY_S:
            notify("NIFTY app: " + ("PROBLEM" if a["level"] == "critical" else "warning"), a["message"])
            _state["notified"][k] = nt
            if k not in prev:
                logger.warning("ALERT %s: %s", k, a["message"])
                _state["history"].append({"key": k, "raised": since, "message": a["message"]})
    for k in prev:
        if k not in active:
            notify("NIFTY app: OK again", f"Cleared: {prev[k]['message'][:150]}")
            logger.info("ALERT cleared %s", k)
            _state["notified"].pop(k, None)
            for h in reversed(_state["history"]):
                if h["key"] == k and "cleared" not in h:
                    h["cleared"] = now.isoformat(timespec="seconds")
                    break
    _state["history"] = _state["history"][-50:]
    _state["active"] = active
    _state["checked_at"] = now.isoformat(timespec="seconds")
    return alerts()


def alerts() -> Dict:
    return {"checked_at": _state["checked_at"], "active": [{"key": k, **v} for k, v in _state["active"].items()],
            "history_today": [h for h in _state["history"] if h["raised"][:10] == datetime.now().date().isoformat()],
            "monitor_running": bool(_thread and _thread.is_alive())}


def _loop():
    while True:
        try:
            check_once()
        except Exception as e:
            logger.warning("health check failed: %s", e)
        time.sleep(CHECK_EVERY_S)


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _thread = threading.Thread(target=_loop, name="HealthMonitor", daemon=True)
    _thread.start()
