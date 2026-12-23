"""
Option-premium history (Step 1 of the Phase-1 roadmap)
=====================================================
Real NIFTY option prices are the foundation for judging any CE/PE buying idea. Three free sources:

1. Angel One historical API — 1-minute candles (getCandleData) + 1-minute open interest (getOIData) for
   NIFTY option contracts. Angel only serves LIVE contracts and recently expired ones (a few days), so
   we harvest every day after the close, otherwise each expiry's intraday history is lost for good.
   Expired tokens vanish from ScripMaster, so every contract is registered in `option_contracts`.
2. NSE F&O bhavcopy (UDiFF) — end-of-day OHLC / settlement / OI / volume for EVERY NIFTY strike and
   expiry, years back. Stored in `option_eod` (NIFTY rows only, zip deleted after parsing).
3. NIFTY futures intraday OI (getOIData) — fills futures_candles.oi, which the candle API never returns.

CLI:  python -m ml_pipeline.option_history register | harvest | futoi | bhav 2025-06-01 2026-11-23 | status
"""
import io
import json
import logging
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional

import pandas as pd
import requests

from .config import PROJECT_ROOT, BASE_URL
from .db_manager import get_connection, init_db
from .angel_client import is_token_error

logger = logging.getLogger("OptionHistory")

STRIKE_STEP = 50
BAND_PTS = 400              # harvest strikes within the NIFTY range seen during the contract's life ± this
REQ_PAUSE = 0.4             # Angel historical API: stay < 3 requests/s
NSE_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "*/*"}


# ─── schema ──────────────────────────────────────────────────────────────────
def init_tables():
    init_db()
    conn = get_connection()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS option_contracts (
        token TEXT PRIMARY KEY, symbol TEXT, instrument TEXT, expiry DATE, strike REAL, optionType TEXT,
        lot INTEGER, first_seen DATE);
    CREATE TABLE IF NOT EXISTS option_candles (
        token TEXT NOT NULL, timestamp DATETIME NOT NULL, symbol TEXT, expiry DATE, strike REAL, optionType TEXT,
        open REAL, high REAL, low REAL, close REAL, volume REAL, oi REAL,
        UNIQUE(token, timestamp));
    CREATE INDEX IF NOT EXISTS ix_optc_exp ON option_candles(expiry, strike, optionType, timestamp);
    CREATE INDEX IF NOT EXISTS ix_optc_ts ON option_candles(timestamp);
    CREATE TABLE IF NOT EXISTS option_eod (
        date DATE NOT NULL, expiry DATE NOT NULL, strike REAL NOT NULL, optionType TEXT NOT NULL,
        open REAL, high REAL, low REAL, close REAL, settle REAL, prev_close REAL, underlying REAL,
        oi REAL, chg_oi REAL, volume REAL, lot INTEGER,
        UNIQUE(date, expiry, strike, optionType));
    CREATE INDEX IF NOT EXISTS ix_opteod ON option_eod(date, expiry);
    """)
    conn.commit()
    conn.close()


# ─── 1. contract registry ────────────────────────────────────────────────────
def register_contracts(paths: Optional[List[Path]] = None) -> int:
    """Remember every NIFTY option/future token we have ever seen (ScripMaster drops expired ones)."""
    init_tables()
    root = Path(PROJECT_ROOT)
    if paths is None:
        from .live_data_feeder import ensure_scripmaster
        paths = [ensure_scripmaster()]          # older lists were registered already (table option_contracts)
    paths = [p for p in paths if p.exists()]
    rows = []
    for p in paths:
        try:
            df = pd.DataFrame(json.loads(p.read_text(encoding="utf-8")))
        except Exception as e:
            logger.warning("ScripMaster %s unreadable: %s", p, e)
            continue
        df = df[(df["exch_seg"] == "NFO") & (df["name"] == "NIFTY") & df["instrumenttype"].isin(["OPTIDX", "FUTIDX"])]
        exp = pd.to_datetime(df["expiry"], format="%d%b%Y", errors="coerce").dt.strftime("%Y-%m-%d")
        for (_, r), e in zip(df.iterrows(), exp):
            ot = r["symbol"][-2:] if r["instrumenttype"] == "OPTIDX" else "FUT"
            rows.append((str(r["token"]), r["symbol"], r["instrumenttype"], e, float(r["strike"]) / 100.0, ot,
                         int(float(r.get("lotsize") or 0)), date.today().isoformat()))
    conn = get_connection()
    before = conn.execute("SELECT COUNT(*) FROM option_contracts").fetchone()[0]
    conn.executemany("INSERT OR IGNORE INTO option_contracts VALUES (?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    after = conn.execute("SELECT COUNT(*) FROM option_contracts").fetchone()[0]
    conn.close()
    logger.info("Registered %d new NIFTY contracts (total %d)", after - before, after)
    return after - before


# ─── Angel historical helpers ────────────────────────────────────────────────
def _post(client, path: str, payload: dict):
    for attempt in range(4):
        try:
            r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/historical/v1/{path}",
                              headers=client.get_auth_headers(), json=payload, timeout=25)
        except requests.RequestException as e:
            logger.warning("%s network error: %s", path, e)
            time.sleep(2 * (attempt + 1))
            continue
        time.sleep(REQ_PAUSE)
        if is_token_error(r):
            client.jwt_token = None
            client.ensure_token()
            continue
        if r.status_code == 403 or "exceeding access rate" in r.text.lower():
            time.sleep(3 * (attempt + 1))
            continue
        try:
            js = r.json()
        except ValueError:
            return []
        return js.get("data") or []
    return []


def fetch_contract_minutes(client, token: str, start: datetime, end: datetime, interval: str = "ONE_MINUTE") -> pd.DataFrame:
    """1-min OHLCV + OI for one NFO contract between start and end (chunks of 25 days)."""
    frames, oi_frames = [], []
    cur = start
    while cur <= end:
        nxt = min(cur + timedelta(days=25), end)
        p = {"exchange": "NFO", "symboltoken": token, "interval": interval,
             "fromdate": cur.strftime("%Y-%m-%d %H:%M"), "todate": nxt.strftime("%Y-%m-%d %H:%M")}
        c = _post(client, "getCandleData", p)
        if c:
            frames.append(pd.DataFrame([x[:6] for x in c], columns=["timestamp", "open", "high", "low", "close", "volume"]))
            o = _post(client, "getOIData", p)
            if o:
                oi_frames.append(pd.DataFrame(o).rename(columns={"time": "timestamp"}))
        cur = nxt + timedelta(minutes=1)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames)
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    if oi_frames:
        oi = pd.concat(oi_frames)
        oi["timestamp"] = pd.to_datetime(oi["timestamp"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        df = df.merge(oi[["timestamp", "oi"]].drop_duplicates("timestamp"), on="timestamp", how="left")
        df["oi"] = df["oi"].ffill()
    else:
        df["oi"] = None
    return df.drop_duplicates("timestamp").sort_values("timestamp")


def _nifty_range(conn, d0: date, d1: date):
    r = conn.execute("""SELECT MIN(low), MAX(high) FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE'
                        AND timestamp >= ? AND timestamp < ?""", (d0.isoformat(), (d1 + timedelta(days=1)).isoformat())).fetchone()
    return r if r and r[0] else (None, None)


# ─── 2. harvest intraday option history ─────────────────────────────────────
def harvest(client=None, max_expiry_days: int = 40, grace_days: int = 7) -> dict:
    """Pull 1-min premium + OI for every registered NIFTY option that Angel still serves:
    expiry between today-grace_days and today+max_expiry_days, strikes inside the NIFTY range seen
    over the last ~5 weeks ± BAND_PTS. Incremental: only minutes after what is already stored."""
    init_tables()
    if client is None:
        from .live_data_feeder import _get_client
        client = _get_client()
    if client is None:
        return {"error": "login failed"}
    today = date.today()
    conn = get_connection()
    expiries = [r[0] for r in conn.execute(
        "SELECT DISTINCT expiry FROM option_contracts WHERE instrument='OPTIDX' AND expiry BETWEEN ? AND ? ORDER BY 1",
        ((today - timedelta(days=grace_days)).isoformat(), (today + timedelta(days=max_expiry_days)).isoformat())).fetchall()]
    spot_now = conn.execute("SELECT close FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE' "
                            "ORDER BY timestamp DESC LIMIT 1").fetchone()
    contracts, bands = [], {}
    for exp in expiries:
        # Weekly options are traded mainly in their last ~3 weeks: band = NIFTY range in that window ± BAND_PTS
        e = date.fromisoformat(exp)
        lo, hi = _nifty_range(conn, min(e, today) - timedelta(days=21), min(e, today))
        if lo is None:
            continue
        k_lo = (int(lo - BAND_PTS) // STRIKE_STEP) * STRIKE_STEP
        k_hi = (int(hi + BAND_PTS) // STRIKE_STEP + 1) * STRIKE_STEP
        bands[exp] = [k_lo, k_hi]
        mid = spot_now[0] if (spot_now and e >= today) else (lo + hi) / 2
        contracts += conn.execute("""SELECT token, symbol, expiry, strike, optionType FROM option_contracts
                                     WHERE instrument='OPTIDX' AND expiry=? AND strike BETWEEN ? AND ?
                                     ORDER BY ABS(strike - ?)""", (exp, k_lo, k_hi, mid)).fetchall()
    last = dict(conn.execute("SELECT token, MAX(timestamp) FROM option_candles GROUP BY token").fetchall())
    conn.close()
    stats = {"contracts": len(contracts), "with_data": 0, "rows": 0, "bands": bands}
    end = datetime.combine(today, datetime.min.time()).replace(hour=15, minute=30)
    for i, (tok, sym, exp, k, ot) in enumerate(contracts):
        exp_d = date.fromisoformat(exp)
        stop = min(end, datetime.combine(exp_d, datetime.min.time()).replace(hour=15, minute=30))
        start = (pd.Timestamp(last[tok]).to_pydatetime() + timedelta(minutes=1)) if tok in last else \
                datetime.combine(min(exp_d, today) - timedelta(days=45), datetime.min.time()).replace(hour=9, minute=15)
        if start >= stop:
            continue
        df = fetch_contract_minutes(client, tok, start, stop)
        if df.empty:
            continue
        rows = [(tok, t.strftime("%Y-%m-%d %H:%M:%S"), sym, exp, k, ot, float(r.open), float(r.high), float(r.low),
                 float(r.close), float(r.volume or 0), None if pd.isna(r.oi) else float(r.oi))
                for t, r in zip(df["timestamp"], df.itertuples())]
        conn = get_connection()
        conn.executemany("INSERT OR REPLACE INTO option_candles VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
        conn.close()
        stats["with_data"] += 1
        stats["rows"] += len(rows)
        if stats["with_data"] % 20 == 0:
            logger.info("harvest %d/%d contracts (%s), %d rows", i + 1, len(contracts), sym, stats["rows"])
    logger.info("Option harvest done: %s", stats)
    return stats


# ─── 3. futures intraday OI ─────────────────────────────────────────────────
def backfill_futures_oi(client=None) -> int:
    """Fill futures_candles.oi (5-min) from getOIData, contract by contract, only for the dates on which
    that contract was the one the feeder used (day after previous expiry .. its expiry)."""
    init_tables()
    if client is None:
        from .live_data_feeder import _get_client
        client = _get_client()
    conn = get_connection()
    futs = conn.execute("SELECT token, symbol, expiry FROM option_contracts WHERE instrument='FUTIDX' ORDER BY expiry").fetchall()
    conn.close()
    updated, prev_exp = 0, None
    for tok, sym, exp in futs:
        exp_d = date.fromisoformat(exp)
        d0 = (prev_exp + timedelta(days=1)) if prev_exp else exp_d - timedelta(days=35)
        prev_exp = exp_d
        d1 = min(exp_d, date.today())
        if d0 > d1:
            continue
        data = _post(client, "getOIData", {"exchange": "NFO", "symboltoken": tok, "interval": "FIVE_MINUTE",
                                           "fromdate": f"{d0} 09:15", "todate": f"{d1} 15:30"})
        if not data:
            continue
        oi = pd.DataFrame(data)
        oi["ts"] = pd.to_datetime(oi["time"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.strftime("%Y-%m-%d %H:%M:%S")
        conn = get_connection()
        cur = conn.executemany("UPDATE futures_candles SET oi=? WHERE symbol='NIFTY_FUT' AND timeframe='FIVE_MINUTE' AND timestamp=?",
                               [(float(v), t) for v, t in zip(oi["oi"], oi["ts"])])
        updated += cur.rowcount
        conn.commit()
        conn.close()
        logger.info("Futures OI %s (%s..%s): %d bars", sym, d0, d1, len(oi))
    return updated


def fetch_futures_oi_today(client, token: str) -> pd.DataFrame:
    """Today's 5-min OI for the live futures contract (used by the feeder every bar)."""
    now = datetime.now()
    data = _post(client, "getOIData", {"exchange": "NFO", "symboltoken": token, "interval": "FIVE_MINUTE",
                                       "fromdate": now.strftime("%Y-%m-%d 09:15"), "todate": now.strftime("%Y-%m-%d %H:%M")})
    if not data:
        return pd.DataFrame()
    oi = pd.DataFrame(data)
    oi["timestamp"] = pd.to_datetime(oi["time"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    return oi[["timestamp", "oi"]]


# ─── 4. NSE bhavcopy (end-of-day, every strike) ─────────────────────────────
def _trading_days(d0: date, d1: date) -> List[date]:
    conn = get_connection()
    rows = conn.execute("""SELECT DISTINCT substr(timestamp,1,10) FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE'
                           AND timestamp >= ? AND timestamp < ?""", (d0.isoformat(), (d1 + timedelta(days=1)).isoformat())).fetchall()
    conn.close()
    return sorted(date.fromisoformat(r[0]) for r in rows)


def load_bhavcopy(d0: date, d1: date, pause: float = 0.6) -> dict:
    """Download NSE F&O UDiFF bhavcopy for each trading day, keep NIFTY index options + futures only."""
    init_tables()
    conn = get_connection()
    have = {r[0] for r in conn.execute("SELECT DISTINCT date FROM option_eod").fetchall()}
    conn.close()
    sess = requests.Session()
    sess.headers.update(NSE_UA)
    stats = {"days": 0, "rows": 0, "missing": []}
    for d in _trading_days(d0, d1):
        if d.isoformat() in have:
            continue
        url = f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
        try:
            r = sess.get(url, timeout=30)
        except requests.RequestException as e:
            stats["missing"].append(f"{d}:{e.__class__.__name__}")
            time.sleep(3)
            continue
        time.sleep(pause)
        if r.status_code != 200 or not r.content.startswith(b"PK"):
            stats["missing"].append(f"{d}:{r.status_code}")
            continue
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            raw = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
        n = raw[(raw["TckrSymb"] == "NIFTY") & raw["FinInstrmTp"].isin(["IDO", "IDF"])].copy()
        n["optionType"] = n["OptnTp"].fillna("FUT").replace("", "FUT")
        n["StrkPric"] = n["StrkPric"].fillna(0)
        rows = list(zip([d.isoformat()] * len(n), n["XpryDt"], n["StrkPric"].astype(float), n["optionType"],
                        n["OpnPric"], n["HghPric"], n["LwPric"], n["ClsPric"], n["SttlmPric"], n["PrvsClsgPric"],
                        n["UndrlygPric"], n["OpnIntrst"], n["ChngInOpnIntrst"], n["TtlTradgVol"], n["NewBrdLotQty"]))
        conn = get_connection()
        conn.executemany("INSERT OR REPLACE INTO option_eod VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         [tuple(None if (isinstance(v, float) and pd.isna(v)) else v for v in row) for row in rows])
        conn.commit()
        conn.close()
        stats["days"] += 1
        stats["rows"] += len(rows)
        if stats["days"] % 25 == 0:
            logger.info("bhavcopy: %d days loaded (at %s)", stats["days"], d)
    logger.info("Bhavcopy load done: %d days, %d rows, missing %s", stats["days"], stats["rows"], stats["missing"][:10])
    return stats


# ─── 5. NSE participant-wise OI (FII / Client / Pro / DII positioning, daily) ───
PART_COLS = ["fut_idx_long", "fut_idx_short", "fut_stk_long", "fut_stk_short", "opt_idx_call_long", "opt_idx_put_long",
             "opt_idx_call_short", "opt_idx_put_short"]


def load_participant_oi(d0: date, d1: date, pause: float = 0.4) -> dict:
    """End-of-day positioning of each participant class in index futures/options (NSE, free).
    Used only as a DAILY BIAS input for NIFTY option decisions (nothing here is traded)."""
    init_tables()
    conn = get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS participant_oi (date DATE, client_type TEXT,
        fut_idx_long REAL, fut_idx_short REAL, fut_stk_long REAL, fut_stk_short REAL,
        opt_idx_call_long REAL, opt_idx_put_long REAL, opt_idx_call_short REAL, opt_idx_put_short REAL,
        UNIQUE(date, client_type))""")
    have = {r[0] for r in conn.execute("SELECT DISTINCT date FROM participant_oi").fetchall()}
    conn.commit()
    conn.close()
    sess = requests.Session()
    sess.headers.update(NSE_UA)
    stats = {"days": 0, "missing": []}
    for d in _trading_days(d0, d1):
        if d.isoformat() in have:
            continue
        try:
            r = sess.get(f"https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv", timeout=20)
        except requests.RequestException as e:
            stats["missing"].append(f"{d}:{e.__class__.__name__}")
            continue
        time.sleep(pause)
        if r.status_code != 200 or "Client Type" not in r.text:
            stats["missing"].append(f"{d}:{r.status_code}")
            continue
        lines = [ln for ln in r.text.splitlines() if ln and ln.split(",")[0] in ("Client", "DII", "FII", "Pro")]
        rows = []
        for ln in lines:
            p = ln.split(",")
            rows.append((d.isoformat(), p[0], *[float(x) for x in p[1:9]]))
        conn = get_connection()
        conn.executemany("INSERT OR REPLACE INTO participant_oi VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
        conn.close()
        stats["days"] += 1
    logger.info("Participant OI: %d days loaded, missing %s", stats["days"], stats["missing"][:8])
    return stats


# ─── daily job + status ─────────────────────────────────────────────────────
_daily_done: Optional[date] = None


def daily_after_close(now: Optional[datetime] = None):
    """Run once per trading day after 15:45 (called from the feeder loop): register new contracts,
    harvest today's option minutes, futures OI and today's bhavcopy (published ~18:00, retried later)."""
    global _daily_done
    now = now or datetime.now()
    if now.weekday() >= 5 or (now.hour, now.minute) < (15, 45) or _daily_done == now.date():
        return
    _daily_done = now.date()
    try:
        register_contracts()
        harvest()
        backfill_futures_oi()
    except Exception as e:
        logger.error("Daily option harvest failed: %s", e)
        _daily_done = None
        return
    weekly_refresh(now)


def weekly_refresh(now: Optional[datetime] = None, force: bool = False):
    """Fridays (or when older than 7 days): re-fit option pricing on the newest REAL premiums, rebuild the
    option-P&L dataset and re-check the ATC setup on real prices. Keeps the evidence current automatically."""
    from .option_pricing import CAL_PATH, calibrate
    now = now or datetime.now()
    age_days = (time.time() - CAL_PATH.stat().st_mtime) / 86400 if CAL_PATH.exists() else 99
    if not (force or now.weekday() == 4 or age_days > 7):
        return
    try:
        cal = calibrate()
        logger.info("Weekly refresh: session theta share %.2f", cal.get("session_theta_share", -1))
        from .option_edge import build_dataset
        build_dataset()
        from .option_setups import build_evidence
        ev = build_evidence()
        logger.info("Weekly refresh: ATC model %.2f pts/trade (n=%s), real-premium n=%s",
                    (ev.get("all") or {}).get("expectancy_pts", float("nan")), (ev.get("all") or {}).get("n"),
                    (ev.get("real_premium") or {}).get("n"))
    except Exception as e:
        logger.error("Weekly refresh failed: %s", e)


def daily_bhavcopy(now: Optional[datetime] = None):
    """Yesterday's and earlier missing bhavcopies (NSE publishes the day's file in the evening)."""
    now = now or datetime.now()
    try:
        load_bhavcopy(now.date() - timedelta(days=10), now.date())
        load_participant_oi(now.date() - timedelta(days=10), now.date())
    except Exception as e:
        logger.warning("Bhavcopy / participant OI refresh failed: %s", e)


def status() -> dict:
    init_tables()
    conn = get_connection()
    q = lambda s: conn.execute(s).fetchone()
    out = {
        "contracts_registered": q("SELECT COUNT(*) FROM option_contracts")[0],
        "option_candles": dict(zip(["rows", "contracts", "first", "last"],
                                   q("SELECT COUNT(*), COUNT(DISTINCT token), MIN(timestamp), MAX(timestamp) FROM option_candles"))),
        "option_candle_expiries": [r[0] for r in conn.execute("SELECT DISTINCT expiry FROM option_candles ORDER BY 1").fetchall()],
        "option_eod": dict(zip(["rows", "days", "first", "last"],
                               q("SELECT COUNT(*), COUNT(DISTINCT date), MIN(date), MAX(date) FROM option_eod"))),
        "futures_oi_bars": q("SELECT COUNT(*) FROM futures_candles WHERE oi > 0")[0],
        "option_snapshots": q("SELECT COUNT(*) FROM option_snapshots")[0],
    }
    conn.close()
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "register":
        register_contracts()
    elif cmd == "harvest":
        register_contracts()
        print(harvest())
    elif cmd == "futoi":
        print(backfill_futures_oi())
    elif cmd == "bhav":
        print(load_bhavcopy(date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])))
    elif cmd == "refresh":
        weekly_refresh(force=True)
    elif cmd == "participant":
        print(load_participant_oi(date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])))
    print(json.dumps(status(), indent=1, default=str))
