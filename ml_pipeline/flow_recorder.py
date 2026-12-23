"""
Per-minute order-flow recorder (research data) — NIFTY 50 options, free, from the existing Angel tick stream.
=============================================================================================================
Why: minute-scale NIFTY *price* patterns failed as scalping signals (docs/SCALP_RESEARCH.md). The remaining untested
information is option ORDER FLOW — depth imbalance at the best bid/ask, the 5-level book, total buy/sell quantity and
minute-by-minute OI / volume change. Angel provides no history of this, so it must be recorded live from now on.

What: once per minute (first ~3 s of each minute, 09:15–15:30) a snapshot of every streamed instrument — NIFTY index,
near future (input only, never traded), ATM ±5 CE/PE of the two nearest weeklies, plus contracts of open paper positions:
LTP, best bid/ask with quantity and order count, 5-level bid/ask quantity, total buy/sell quantity, cumulative volume,
OI, last traded qty, average price, exchange timestamp and tick age.
Table: option_flow_1m (≈ 20–25 rows per minute, ≈ 9 k rows per day). Research only — no signals, no orders.
Only ticks younger than MAX_AGE_SEC are stored; nothing stale is recorded as current.
"""
import logging
from datetime import datetime
from typing import Any, Dict, Optional

from .db_manager import get_connection

logger = logging.getLogger("FlowRecorder")
MAX_AGE_SEC = 10.0
_state: Dict[str, Any] = {"last_minute": None, "rows_saved": 0, "last_saved_at": None, "last_count": 0,
                          "skipped_stale": 0, "errors": 0, "last_error": None}

COLS = ("minute", "snap_time", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask",
        "bid_qty1", "ask_qty1", "bid_orders1", "ask_orders1", "bid_qty5", "ask_qty5", "tot_buy_qty", "tot_sell_qty",
        "volume", "oi", "ltq", "avg_price", "exch_time", "age_sec")


def init_table():
    conn = get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS option_flow_1m (
        minute TEXT NOT NULL, snap_time TEXT, token TEXT NOT NULL, kind TEXT, symbol TEXT, strike REAL, expiry TEXT,
        ltp REAL, best_bid REAL, best_ask REAL, bid_qty1 REAL, ask_qty1 REAL, bid_orders1 INTEGER, ask_orders1 INTEGER,
        bid_qty5 REAL, ask_qty5 REAL, tot_buy_qty REAL, tot_sell_qty REAL, volume REAL, oi REAL, ltq REAL, avg_price REAL,
        exch_time TEXT, age_sec REAL, PRIMARY KEY (minute, token))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_flow_symbol_minute ON option_flow_1m(symbol, minute)")
    conn.commit()
    conn.close()


def record_minute(now: Optional[datetime] = None) -> int:
    """Store one snapshot per minute. Call often (e.g. every second); acts only in the first seconds of a new minute."""
    now = now or datetime.now()
    hm = now.strftime("%H:%M")
    if now.weekday() >= 5 or not ("09:15" <= hm <= "15:30"):
        return 0
    minute = now.replace(second=0, microsecond=0).isoformat(timespec="minutes")
    if _state["last_minute"] == minute or now.second > 5:
        return 0
    try:
        from .tick_stream import flow_snapshot
        rows = flow_snapshot()
        fresh = [r for r in rows if r.get("age_sec") is not None and r["age_sec"] <= MAX_AGE_SEC]
        if not fresh:
            return 0                     # stream not ready yet: retry within the first 5 s of the minute
        _state["last_minute"] = minute
        _state["skipped_stale"] += len(rows) - len(fresh)
        snap = now.isoformat(timespec="seconds")
        conn = get_connection()
        conn.executemany(f"INSERT OR REPLACE INTO option_flow_1m ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                         [tuple({**r, "minute": minute, "snap_time": snap}.get(c) for c in COLS) for r in fresh])
        conn.commit()
        conn.close()
        _state.update(rows_saved=_state["rows_saved"] + len(fresh), last_saved_at=snap, last_count=len(fresh))
        return len(fresh)
    except Exception as e:
        _state["errors"] += 1
        _state["last_error"] = str(e)[:200]
        logger.warning("flow record failed: %s", e)
        return 0


# ─── per-second recorder (scalping research: seconds-to-minutes horizon) ──────
# One row per instrument per second, written ONLY when the instrument's tick changed (new seq / exchange time), into
# compressed daily files data/flow_1s/YYYY-MM-DD.csv.gz (~10 MB/day) instead of the database (~60 MB/day).
# recv_ms - exch_ts_ms = tick age at receipt (network + feed delay + PC clock offset), tracked as latency.
import csv
import gzip
import time
from collections import deque
from .config import PROJECT_ROOT

SEC_DIR = PROJECT_ROOT / "data" / "flow_1s"
SEC_COLS = ("ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1",
            "bid_orders1", "ask_orders1", "bid_qty5", "ask_qty5", "tot_buy_qty", "tot_sell_qty", "volume", "oi", "ltq",
            "exch_ts_ms", "recv_ms", "seq",
            # Part S2 (from 30 Nov 2026): order-book levels 2-5, appended so older columns keep their place
            *(f"{side}_{f}{k}" for side in ("bid", "ask") for k in range(2, 6) for f in ("px", "q", "n")))
RECENT_KEEP_S = 1500        # rows kept in memory for the live engine, which needs the last 1,200 s (Part U)
_sec: Dict[str, Any] = {"last_sec": None, "last_stamp": {}, "buf": [], "day": None, "rows_today": 0, "last_flush": 0.0,
                        "lat_ms": deque(maxlen=20000), "errors": 0, "last_error": None, "flushes": 0,
                        "last_row_sec": None, "gaps": [],
                        # Part U: the most recent stored rows (same tuples as the file) for the live order-flow engine
                        "recent": deque()}
GAP_REPORT_S = 10           # a session gap this long (no row stored at all) is listed in status() for data-quality review


def _sec_path(day: str):
    return SEC_DIR / f"{day}.csv.gz"


def flush_seconds():
    buf = _sec["buf"]
    if not buf:
        return
    _sec["buf"] = []
    try:
        SEC_DIR.mkdir(parents=True, exist_ok=True)
        by_day: Dict[str, list] = {}
        for r in buf:
            by_day.setdefault(r[0][:10], []).append(r)
        for day, rows in by_day.items():
            path = _sec_path(day)
            new = not path.exists()
            cols = SEC_COLS if new else _file_header(path)
            if cols != SEC_COLS:            # a file started by older code: keep ITS columns so rows never shift
                pos = [SEC_COLS.index(c) if c in SEC_COLS else None for c in cols]
                rows = [tuple(r[i] if i is not None else None for i in pos) for r in rows]
            with gzip.open(path, "at", newline="", encoding="utf-8") as f:   # each flush = one gzip member
                w = csv.writer(f)
                if new:
                    w.writerow(SEC_COLS)
                w.writerows(rows)
        _sec["flushes"] += 1
        _sec["last_flush"] = time.time()
    except Exception as e:
        _sec["errors"] += 1
        _sec["last_error"] = str(e)[:200]
        logger.warning("per-second flush failed: %s", e)


_headers: Dict[str, tuple] = {}


def _file_header(path) -> tuple:
    key = str(path)
    if key not in _headers:
        with gzip.open(path, "rt", newline="", encoding="utf-8") as f:
            _headers[key] = tuple(next(csv.reader(f)))
    return _headers[key]


def record_second(now: Optional[datetime] = None) -> int:
    """Call several times a second; stores changed instruments once per wall-clock second (09:15–15:30)."""
    now = now or datetime.now()
    hm = now.strftime("%H:%M")
    if now.weekday() >= 5 or not ("09:15" <= hm <= "15:30"):
        return 0
    sec = int(now.timestamp())
    if _sec["last_sec"] == sec:
        return 0
    _sec["last_sec"] = sec
    day = now.date().isoformat()
    if _sec["day"] != day:
        _sec.update(day=day, rows_today=0, last_stamp={}, last_row_sec=None, gaps=[])
        _sec["recent"].clear()
    n = 0
    try:
        from .tick_stream import flow_snapshot
        ts = now.replace(microsecond=0).isoformat()
        for r in flow_snapshot():
            if r.get("age_sec") is None or r["age_sec"] > MAX_AGE_SEC:
                continue
            stamp = (r.get("seq"), r.get("exch_ts_ms"), r.get("ltp"), r.get("best_bid"), r.get("best_ask"))
            if _sec["last_stamp"].get(r["token"]) == stamp:
                continue                                    # unchanged since the last stored second
            _sec["last_stamp"][r["token"]] = stamp
            recv_ms = int((r.get("recv_at") or 0) * 1000)
            if recv_ms and r.get("exch_ts_ms"):
                _sec["lat_ms"].append(recv_ms - int(r["exch_ts_ms"]))
            row = tuple({**r, "ts": ts, "recv_ms": recv_ms}.get(c) for c in SEC_COLS)
            _sec["buf"].append(row)
            _sec["recent"].append(row)
            n += 1
        _sec["rows_today"] += n
        cutoff = datetime.fromtimestamp(sec - RECENT_KEEP_S).isoformat()
        rec = _sec["recent"]
        while rec and rec[0][0] < cutoff:
            rec.popleft()
        if n:
            prev = _sec["last_row_sec"]
            if prev is not None and sec - prev >= GAP_REPORT_S:
                _sec["gaps"].append({"from": datetime.fromtimestamp(prev).strftime("%H:%M:%S"),
                                     "to": datetime.fromtimestamp(sec).strftime("%H:%M:%S"), "sec": sec - prev})
                _sec["gaps"] = _sec["gaps"][-200:]
            _sec["last_row_sec"] = sec
        if time.time() - _sec["last_flush"] >= 30 or len(_sec["buf"]) >= 5000:
            flush_seconds()
    except Exception as e:
        _sec["errors"] += 1
        _sec["last_error"] = str(e)[:200]
        logger.warning("per-second record failed: %s", e)
    return n


def latency_stats() -> Dict[str, Any]:
    import numpy as np
    lat = np.array(_sec["lat_ms"], float)
    if not len(lat):
        return {"n": 0}
    return {"n": int(len(lat)), "p50_ms": round(float(np.percentile(lat, 50))), "p95_ms": round(float(np.percentile(lat, 95))),
            "max_ms": round(float(lat.max())),
            "note": "tick age at receipt = network + exchange feed delay + PC clock offset (can be negative if PC clock is behind)"}


def status() -> Dict[str, Any]:
    out = dict(_state)
    path = _sec_path(_sec["day"]) if _sec["day"] else None
    out["per_second"] = {"day": _sec["day"], "rows_today": _sec["rows_today"], "buffered": len(_sec["buf"]),
                         "flushes": _sec["flushes"], "errors": _sec["errors"], "last_error": _sec["last_error"],
                         "file": str(path) if path else None,
                         "file_mb": round(path.stat().st_size / 1e6, 2) if path and path.exists() else 0,
                         "tick_latency": latency_stats(),
                         "gaps_10s_plus": {"n": len(_sec["gaps"]), "total_sec": sum(g["sec"] for g in _sec["gaps"]),
                                           "list": _sec["gaps"][-20:]}}
    try:
        conn = get_connection()
        r = conn.execute("SELECT COUNT(*), COUNT(DISTINCT substr(minute,1,10)), MIN(minute), MAX(minute) FROM option_flow_1m").fetchone()
        conn.close()
        out.update(table_rows=r[0], days=r[1], first=r[2], last=r[3])
    except Exception as e:
        out["table_error"] = str(e)[:100]
    return out


def recent_rows(since_ts: str):
    """Rows stored at or after `since_ts` (ISO seconds) today, oldest first — the live engine's input (Part U)."""
    rows = list(_sec["recent"])
    lo, hi = 0, len(rows)
    while lo < hi:                       # rows are appended in time order: binary search on ts
        mid = (lo + hi) // 2
        if rows[mid][0] < since_ts:
            lo = mid + 1
        else:
            hi = mid
    return rows[lo:]


def last_recorded_second():
    return _sec["last_sec"]
