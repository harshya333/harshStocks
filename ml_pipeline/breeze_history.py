"""
ICICI Breeze (free) — 1-second NIFTY history for scalping research. Research data only; no orders are ever placed.
=================================================================================================================
Why: Angel deletes expired weekly options and has no second-level history. ICICI's free Breeze API is reported to serve
1-second OHLCV (+ OI) for NIFTY options including EXPIRED weeklies — unconfirmed, so `probe` checks it first.
What it does NOT have: order-book depth or bid/ask. So this data can test second-level price/volume ideas on many past
days; the depth-based order-flow model (docs/SCALP_RESEARCH.md Parts I–O) still needs our own recording.

Credentials (the user edits .env; this code never prints them):
  BREEZE_API_KEY, BREEZE_API_SECRET  — from https://api.icicidirect.com (Breeze API app)
  BREEZE_SESSION_TOKEN               — new every day: log in at https://api.icicidirect.com/apiuser/login?api_key=<key>,
                                       copy the `apisession=` value from the address bar after login.
SDK: official `breeze-connect` (PyPI) in ./ml_env_breeze (separate from the live app's packages; git-ignored).

Free-API limits handled here: ≤ 100 calls/min (we pace at ~90), ≤ 5 000 calls/day (we stop at 4 800), ≤ 1 000 rows per
call (1-second data is fetched in 1 000-second chunks; a session = 23 calls per instrument).
Per trading day we fetch: NIFTY near-month future (input only, never traded) and CE + PE of every
strike that was ATM at some minute that day, for the expiry the user trades (nearest weekly; next weekly on
expiry day). Newest days first. Files: data/breeze_1s/YYYY-MM-DD/<instrument>.csv.gz (git-ignored). Resumable.

CLI: python -m ml_pipeline.breeze_history probe | download [max_days] | extend [max_days] | status
  extend = Part BA extension days first, then the Jul 2024 - May 2025 history days (15 Dec).
"""
import gzip
import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
from dotenv import load_dotenv

from .config import PROJECT_ROOT, MODELS_DIR, ENV_PATH

logger = logging.getLogger("BreezeHistory")
OUT_DIR = PROJECT_ROOT / "data" / "breeze_1s"
BUDGET_FILE = OUT_DIR / "_budget.json"
PROBE_OUT = MODELS_DIR / "breeze_probe.json"
DAILY_CAP = 4800
PACE_SEC = 0.67                     # ≈ 90 calls/min
CHUNK_SEC = 1000
SESSION = ("09:15:00", "15:30:00")
# 10 Dec 2026 extension (zero cost): FUT files are never read (owner rule), so new downloads skip them; older days
# take their strike range from 5-minute candles when no 1-minute candles exist. Reserve-B (SCALP_RESEARCH Part BA) is
# NEVER downloaded by `extend`.
INCLUDE_FUT = False
EXTEND_RANGE = ("2025-06-02", "2026-05-12")
RESERVE_B = ("2026-01-01", "2026-03-31")
HISTORY_PAD_BEFORE = date(2025, 6, 2)       # 2024-25 history days get one extra strike each side (A4, 16 Dec 2026)
HISTORY_RANGE = ("2024-07-08", "2025-05-30")   # 15 Dec: owner "Yes, start it"; expiries from the NSE bhavcopy
INCLUDE_INDEX = False               # the near future tracks the index second by second; saves 23 calls a day
COLS = ["datetime", "open", "high", "low", "close", "volume", "open_interest"]


# ─── connection ──────────────────────────────────────────────────────────────
CALL_TIMEOUT_S = 60
CALL_RETRIES = 3


def _env(k: str) -> str:
    load_dotenv(ENV_PATH, override=True)            # re-read: the session token changes daily
    return (os.getenv(k) or "").strip().strip('"').strip("'")


def _requests_default_timeout():
    """The Breeze SDK calls requests.get/post with no timeout, so one stalled call froze a download for 15+ minutes
    (29 Nov). Give every request made in this process a timeout unless the caller set one."""
    import requests
    if getattr(requests.Session.request, "_breeze_timeout", False):
        return
    orig = requests.Session.request

    def request(self, method, url, **kw):
        if kw.get("timeout") is None:
            kw["timeout"] = (10, CALL_TIMEOUT_S)
        return orig(self, method, url, **kw)

    request._breeze_timeout = True
    requests.Session.request = request


def connect():
    _requests_default_timeout()
    missing = [k for k in ("BREEZE_API_KEY", "BREEZE_API_SECRET", "BREEZE_SESSION_TOKEN") if not _env(k)]
    if missing:
        raise RuntimeError(f"Missing in .env: {', '.join(missing)} (see docs/BREEZE_SETUP.md)")
    sdk = str(PROJECT_ROOT / "ml_env_breeze")            # SDK kept apart from the live app's packages
    if sdk not in sys.path:
        sys.path.append(sdk)
    try:
        from breeze_connect import BreezeConnect
    except ImportError:
        raise RuntimeError("breeze-connect SDK not installed yet (installed after the account exists)")
    b = BreezeConnect(api_key=_env("BREEZE_API_KEY"))
    b.generate_session(api_secret=_env("BREEZE_API_SECRET"), session_token=_env("BREEZE_SESSION_TOKEN"))
    return b


# ─── budget / pacing ─────────────────────────────────────────────────────────
_last_call = [0.0]


def _budget() -> Dict[str, int]:
    try:
        return json.loads(BUDGET_FILE.read_text())
    except Exception:
        return {}


LOCK_FILE = OUT_DIR / "_budget.lock"
GLOBAL_PACE_SEC = 0.75              # 18 Dec 2026: ≈ 80 calls/min for ALL downloaders together (one Breeze account)


def _lock(timeout: float = 120.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            os.close(os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except (FileExistsError, PermissionError):     # Windows: PermissionError while the lock is being deleted
            try:
                if time.time() - LOCK_FILE.stat().st_mtime > 30:      # stale lock from a killed process
                    LOCK_FILE.unlink()
            except OSError:
                pass
            time.sleep(0.05)
    return False


def _spend() -> bool:
    """Reserve one API call; False when today's cap is reached.
    18 Dec 2026: two downloaders (history `extend` + the 0-DTE download) ran at once, together broke Breeze's
    100 calls/min limit (connection resets) and overwrote each other's counter (a read during a write saw an empty
    file). Now the counter and a shared next-call time live in the budget file, changed only under a lock file and
    written atomically, so every process together stays at about 80 calls/min and under one daily cap."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not _lock():
        raise RuntimeError("Breeze budget lock busy for 120 s")
    try:
        b = _budget()
        k = date.today().isoformat()
        if b.get(k, 0) >= DAILY_CAP:
            return False
        b[k] = b.get(k, 0) + 1
        nxt = max(time.time(), float(b.get("_next_call", 0)), _last_call[0] + PACE_SEC)
        b["_next_call"] = nxt + GLOBAL_PACE_SEC
        tmp = BUDGET_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(b))
        for _ in range(20):
            try:
                os.replace(tmp, BUDGET_FILE); break
            except PermissionError:
                time.sleep(0.05)
    finally:
        try:
            LOCK_FILE.unlink()
        except OSError:
            pass
    wait = nxt - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()
    return True


def _iso(d: date, hms: str) -> str:
    return f"{d.isoformat()}T{hms}.000Z"


def fetch(b, inst: Dict, d: date, t0: str, t1: str, interval: str = "1second") -> Tuple[Optional[pd.DataFrame], str]:
    """One API call. Returns (frame or None, status)."""
    kw = dict(interval=interval, from_date=_iso(d, t0), to_date=_iso(d, t1), stock_code="NIFTY",
              exchange_code=inst["exch"], product_type=inst["product"])
    if inst["product"] != "cash":
        kw.update(expiry_date=_iso(inst["expiry"], "07:00:00"), right=inst.get("right", "others"),
                  strike_price=str(int(inst.get("strike", 0))))
    r, err = None, None
    for attempt in range(CALL_RETRIES):          # each attempt is a real API call, so each one is budgeted
        if not _spend():
            return None, "BUDGET"
        try:
            r = b.get_historical_data_v2(**kw)
            err = None
            break
        except Exception as e:                   # includes the socket timeout set in connect()
            err = e
            logger.warning("Breeze call failed (attempt %d/%d): %s", attempt + 1, CALL_RETRIES, str(e)[:120])
            time.sleep(5 * (attempt + 1))
    if err is not None:
        return None, f"ERROR {str(err)[:120]}"
    if not isinstance(r, dict) or r.get("Status") not in (200, "200") or r.get("Error"):
        return None, f"API {str(r)[:160]}"
    rows = r.get("Success") or []
    df = pd.DataFrame(rows)
    if df.empty:
        return df, "EMPTY"
    keep = [c for c in COLS if c in df.columns]
    return df[keep], "OK"


def fetch_day(b, inst: Dict, d: date, interval: str = "1second") -> Tuple[Optional[pd.DataFrame], str]:
    parts, t = [], datetime.combine(d, datetime.strptime(SESSION[0], "%H:%M:%S").time())
    end = datetime.combine(d, datetime.strptime(SESSION[1], "%H:%M:%S").time())
    step = timedelta(seconds=CHUNK_SEC - 1) if interval == "1second" else timedelta(hours=7)
    while t < end:
        t1 = min(t + step, end)
        df, st = fetch(b, inst, d, t.strftime("%H:%M:%S"), t1.strftime("%H:%M:%S"), interval)
        if df is None:
            return None, st
        if len(df):
            parts.append(df)
        t = t1 + timedelta(seconds=1)
    if not parts:
        return pd.DataFrame(columns=COLS), "EMPTY"
    out = pd.concat(parts, ignore_index=True).drop_duplicates("datetime")
    return out, "OK"


# ─── which instruments per day ──────────────────────────────────────────────
def _day_plan(d: date, b=None) -> Optional[Dict]:
    """Expiry (as the live engine), near-month future and the strikes the day's 1-min NIFTY range touched ± 1 strike.
    Days with no candles (Jul 2024 - May 2025): the range comes from one Breeze 1-minute NIFTY index call, kept as
    IDX_1m.csv.gz so a resumed day does not spend it again. Returns {"stop": status} if that call cannot be made."""
    from .option_backtest import expiry_table, pick_expiry
    from .db_manager import get_connection
    table = expiry_table()
    e = pick_expiry(d, table, "skip0")
    if e is None:
        return None
    exps = sorted(x for x in table.get(d, table["_registered"]) if x >= d)
    monthly = [x for x in exps if not any(y.year == x.year and y.month == x.month and y > x for y in exps)]
    fut_exp = next((x for x in monthly if x > d), None)          # on futures-expiry day: next month
    conn = get_connection()
    r = None
    for tf in ("ONE_MINUTE", "FIVE_MINUTE"):                 # 5-minute fallback for days before 17 Nov 2025
        r = conn.execute("SELECT MIN(low), MAX(high) FROM candles WHERE symbol='NIFTY' AND timeframe=? "
                         "AND substr(timestamp,1,10)=?", (tf, d.isoformat())).fetchone()
        if r and r[0]:
            break
    conn.close()
    if (not r or not r[0]) and b is not None:
        r = _idx_range(b, d)
        if isinstance(r, str):
            return {"stop": r}
    if not r or not r[0]:
        return None
    k_lo, k_hi = int(round(r[0] / 50.0)) * 50, int(round(r[1] / 50.0)) * 50     # strikes that were ATM at some minute
    # 16 Dec 2026 (A4 cycle-2 review): the docstring's "± 1 strike" was never applied, so a signal at the day's
    # extreme could find its ATM strike missing (a bias that drops trades). Applied only to the 2024-25 history days
    # (the future clean validation set) that are not complete yet: complete days and the BC-2 extension days keep
    # their registered plan, so no completed day is re-fetched.
    if d < HISTORY_PAD_BEFORE and not (OUT_DIR / d.isoformat() / "_complete").exists():
        k_lo, k_hi = k_lo - 50, k_hi + 50
    inst = [{"name": "IDX", "exch": "NSE", "product": "cash"}] if INCLUDE_INDEX else []
    if fut_exp and INCLUDE_FUT:
        inst.append({"name": f"FUT_{fut_exp.isoformat()}", "exch": "NFO", "product": "futures", "expiry": fut_exp})
    for k in range(k_lo, k_hi + 1, 50):
        for right, t in (("call", "CE"), ("put", "PE")):
            inst.append({"name": f"{t}_{k}_{e.isoformat()}", "exch": "NFO", "product": "options", "expiry": e,
                         "right": right, "strike": k})
    return {"day": d.isoformat(), "expiry": e.isoformat(), "fut_expiry": fut_exp.isoformat() if fut_exp else None,
            "strikes": [k_lo, k_hi], "instruments": inst}


def _idx_range(b, d: date):
    """(low, high) of the NIFTY index for day d from Breeze 1-minute bars (one call), cached; a status string on failure."""
    path = OUT_DIR / d.isoformat() / "IDX_1m.csv.gz"
    if path.exists():
        df = pd.read_csv(path)
    else:
        df, st = fetch(b, {"name": "IDX", "exch": "NSE", "product": "cash"}, d, SESSION[0], SESSION[1], "1minute")
        if df is None:
            return st
        if df.empty:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
            df.to_csv(f, index=False)
    lo, hi = pd.to_numeric(df["low"], errors="coerce").min(), pd.to_numeric(df["high"], errors="coerce").max()
    return (float(lo), float(hi)) if pd.notna(lo) and pd.notna(hi) else None


def _history_days() -> List[date]:
    """15 Dec 2026 history phase (newest first): NSE bhavcopy trading days in HISTORY_RANGE (no candles exist for them)."""
    from .db_manager import get_connection
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT date FROM option_eod WHERE date BETWEEN ? AND ?", HISTORY_RANGE).fetchall()
    conn.close()
    return sorted((date.fromisoformat(r[0]) for r in rows), reverse=True)


def _extend_days() -> List[date]:
    """Development-extension days (newest first): EXTEND_RANGE, Reserve-B excluded, from 1- or 5-minute candles."""
    from .db_manager import get_connection
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT substr(timestamp,1,10) FROM candles WHERE symbol='NIFTY' "
                        "AND timeframe IN ('ONE_MINUTE','FIVE_MINUTE') AND substr(timestamp,1,10) BETWEEN ? AND ?",
                        EXTEND_RANGE).fetchall()
    conn.close()
    days = sorted((date.fromisoformat(r[0]) for r in rows), reverse=True)
    return [d for d in days if not (RESERVE_B[0] <= d.isoformat() <= RESERVE_B[1])]


def _trading_days() -> List[date]:
    from .db_manager import get_connection
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT substr(timestamp,1,10) FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE'").fetchall()
    conn.close()
    return sorted((date.fromisoformat(r[0]) for r in rows if r[0] < date.today().isoformat()), reverse=True)


# ─── probe: does 1-second data for EXPIRED weeklies exist? ───────────────────
def probe() -> Dict:
    b = connect()
    out = {"generated_at": datetime.now().isoformat(timespec="seconds"), "tests": []}
    days = _trading_days()
    picks = [days[1], days[min(60, len(days) - 1)], days[-1]]          # recent, ~3 months, oldest we have candles for
    for d in picks:
        plan = _day_plan(d)
        if not plan:
            continue
        atm = [i for i in plan["instruments"] if i["product"] == "options"]
        mid = atm[len(atm) // 2]
        tests = [(mid, "1second"), (mid, "1minute"), ({"name": "IDX", "exch": "NSE", "product": "cash"}, "1second")]
        tests += [(i, "1second") for i in plan["instruments"] if i["product"] == "futures"]
        for inst, interval in tests:
            df, st = fetch(b, inst, d, "10:00:00", "10:16:39", interval)
            rec = {"day": d.isoformat(), "instrument": inst["name"], "interval": interval, "status": st,
                   "rows": 0 if df is None else int(len(df))}
            if df is not None and len(df):
                rec.update(first=str(df["datetime"].iloc[0]), last=str(df["datetime"].iloc[-1]),
                           columns=list(df.columns), sample=df.head(2).astype(str).to_dict("records"),
                           volume_nonzero_pct=round(100 * float((pd.to_numeric(df.get("volume"), errors="coerce") > 0).mean()), 1)
                           if "volume" in df else None)
            out["tests"].append(rec)
    ok1s = [t for t in out["tests"] if t["interval"] == "1second" and t["instrument"].startswith(("CE", "PE")) and t["rows"] > 500]
    out["verdict"] = ("1-second data for expired NIFTY weeklies IS available" if ok1s else
                      "1-second data for expired NIFTY weeklies NOT available (see tests)")
    PROBE_OUT.write_text(json.dumps(out, indent=1, default=str))
    return out


# ─── download ────────────────────────────────────────────────────────────────
def download(max_days: int = 400, days: Optional[List[date]] = None) -> Dict:
    b = connect()
    stats = {"days_done": 0, "files": 0, "empty": 0, "stopped": None}
    for d in (days if days is not None else _trading_days())[:max_days]:
        assert not (RESERVE_B[0] <= d.isoformat() <= RESERVE_B[1]), f"Reserve-B day {d} must not be downloaded"
        plan = _day_plan(d, b)
        if plan and "stop" in plan:
            stats["stopped"] = f"{d} IDX_1m: {plan['stop']}"
            break
        if not plan:
            continue
        ddir = OUT_DIR / d.isoformat()
        ddir.mkdir(parents=True, exist_ok=True)
        (ddir / "_plan.json").write_text(json.dumps(plan, default=str))
        complete = True
        for inst in plan["instruments"]:
            path = ddir / f"{inst['name']}.csv.gz"
            if path.exists() or (ddir / f"{inst['name']}.empty").exists():
                continue
            df, st = fetch_day(b, inst, d)
            if df is None:
                stats["stopped"] = f"{d} {inst['name']}: {st}"
                complete = False
                break
            if df.empty:
                (ddir / f"{inst['name']}.empty").write_text(st)
                stats["empty"] += 1
            else:
                with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
                    df.to_csv(f, index=False)
                stats["files"] += 1
        if not complete:
            break
        (ddir / "_complete").write_text(datetime.now().isoformat(timespec="seconds"))
        stats["days_done"] += 1
        logger.info("%s complete (%d instruments)", d, len(plan["instruments"]))
    return stats


def status() -> Dict:
    days = sorted(p.name for p in OUT_DIR.glob("20*") if p.is_dir()) if OUT_DIR.exists() else []
    done = [d for d in days if (OUT_DIR / d / "_complete").exists()]
    mb = sum(f.stat().st_size for f in OUT_DIR.rglob("*.csv.gz")) / 1e6 if OUT_DIR.exists() else 0
    return {"days_complete": len(done), "first": done[0] if done else None, "last": done[-1] if done else None,
            "days_started": len(days), "size_mb": round(mb, 1), "calls_today": _budget().get(date.today().isoformat(), 0),
            "daily_cap": DAILY_CAP, "probe": json.loads(PROBE_OUT.read_text()).get("verdict") if PROBE_OUT.exists() else None}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "probe":
        r = probe()
        print(r["verdict"])
        for t in r["tests"]:
            print({k: t.get(k) for k in ("day", "instrument", "interval", "status", "rows", "first", "last")})
    elif cmd == "download":
        print(download(int(sys.argv[2]) if len(sys.argv) > 2 else 400))
    elif cmd == "extend":                                    # 10 Dec: development extension, Reserve-B skipped
        print(download(int(sys.argv[2]) if len(sys.argv) > 2 else 400, days=_extend_days() + _history_days()))
    elif cmd == "status":
        print(json.dumps(status(), indent=1))
    else:
        print(__doc__)
