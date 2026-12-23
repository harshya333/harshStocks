"""
Raw message recorder (10 Dec 2026, zero-cost "own data"): keeps EVERY Angel SmartAPI WebSocket message, not one row
per instrument per second.

Why: flow_recorder writes one row per instrument per second, so when Angel sends 2+ updates in a second only the last
survives. Measured 10 Dec 12:20: 2,328 messages in 30 s over 57 instruments (~1.36 per instrument per second).
This file keeps all of them, with the receive time in milliseconds, so the order of updates inside a second, every
volume / LTP / depth change and every last-trade-quantity value can be studied later.

What it cannot add: Angel's free feed has whole-second exchange timestamps and no individual trades, aggressor flag
or order add/modify/cancel events; recording cannot create information the broker never sends.

Safety: push() only appends to a bounded in-memory queue (never blocks, never raises into the feed). A daemon thread
writes data/flow_raw/YYYY-MM-DD.csv.gz every few seconds, 09:15-15:30 only. Existing flow_1s files are untouched.
Token -> instrument mapping: same day's data/flow_1s file (token + exchange_type are recorded here).
"""
import csv
import gzip
import logging
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Dict

from .config import PROJECT_ROOT

logger = logging.getLogger(__name__)

RAW_DIR = PROJECT_ROOT / "data" / "flow_raw"
FLUSH_S = 5.0
MAX_QUEUE = 200_000                     # ~40 minutes at today's rate; oldest dropped (and counted) if the disk stalls
RAW_COLS = ("recv_ms", "exch", "token", "seq", "exch_ts_ms", "last_trade_ts", "ltp", "ltq", "volume", "avg_price",
            "oi", "tot_buy_qty", "tot_sell_qty", "best_bid", "best_ask", "bid_qty1", "ask_qty1", "bid_orders1",
            "ask_orders1", *(f"{side}_{f}{k}" for side in ("bid", "ask") for k in range(2, 6) for f in ("px", "q", "n")))
_FIELDS = RAW_COLS[1:]
_KEYMAP = {"exch": "exchange_type"}

_q: deque = deque(maxlen=MAX_QUEUE)
_st: Dict[str, Any] = {"pushed": 0, "written": 0, "dropped": 0, "flushes": 0, "errors": 0, "last_error": None,
                       "thread": None}
_start_lock = threading.Lock()


def in_session(ts: float) -> bool:
    t = datetime.fromtimestamp(ts)
    return t.weekday() < 5 and (9, 15) <= (t.hour, t.minute) <= (15, 30)


def push(d: Dict[str, Any], now: float = None) -> None:
    """Called from the WebSocket thread for every parsed packet. Must never raise or block."""
    try:
        now = time.time() if now is None else now
        if not in_session(now):
            return
        if len(_q) == _q.maxlen:
            _st["dropped"] += 1
        _q.append((int(now * 1000),) + tuple(d.get(_KEYMAP.get(k, k)) for k in _FIELDS))
        _st["pushed"] += 1
        if _st["thread"] is None:
            _ensure_thread()
    except Exception as e:              # pragma: no cover - defensive
        _st["errors"] += 1
        _st["last_error"] = str(e)[:200]


def flush() -> int:
    """Write everything queued so far; returns rows written."""
    rows = []
    while _q:
        try:
            rows.append(_q.popleft())
        except IndexError:
            break
    if not rows:
        return 0
    try:
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        by_day: Dict[str, list] = {}
        for r in rows:
            by_day.setdefault(datetime.fromtimestamp(r[0] / 1000).date().isoformat(), []).append(r)
        for day, rr in by_day.items():
            path = RAW_DIR / f"{day}.csv.gz"
            new = not path.exists()
            with gzip.open(path, "at", newline="", encoding="utf-8") as f:     # each flush = one gzip member
                w = csv.writer(f)
                if new:
                    w.writerow(RAW_COLS)
                w.writerows(rr)
        _st["written"] += len(rows)
        _st["flushes"] += 1
        return len(rows)
    except Exception as e:
        _st["errors"] += 1
        _st["last_error"] = str(e)[:200]
        logger.warning("raw recorder flush failed: %s", e)
        return 0


def _loop():
    while True:
        time.sleep(FLUSH_S)
        flush()


def _ensure_thread():
    with _start_lock:
        if _st["thread"] is None:
            t = threading.Thread(target=_loop, name="RawRecorder", daemon=True)
            t.start()
            _st["thread"] = t


def status() -> Dict[str, Any]:
    return {k: v for k, v in _st.items() if k != "thread"} | {"queued": len(_q),
                                                             "running": bool(_st["thread"] and _st["thread"].is_alive())}
