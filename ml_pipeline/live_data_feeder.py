"""
Live Data Feeder — V12 (candle-close aligned)
=============================================
* Keeps ONE Angel One session (re-login only when the token expires) instead
  of logging in every 2 minutes.
* Wakes up ~3 s after every 5-minute candle closes (09:20:03, 09:25:03, ...)
  and fetches today's index candles + NIFTY futures volume, so the model sees
  each closed candle within seconds — not up to 2+ minutes late.
* Resolves the CURRENT NIFTY futures contract once per day (local ScripMaster
  first, then Angel One's online file). The hard-coded token expired on
  23-Nov-2026; without a roll every volume feature would silently go to zero.
"""

import json
import threading
import logging
import time
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

from .config import PAPER_TRADING_MODE, PROJECT_ROOT, NIFTY_FUT_TOKEN, NIFTY_FUT_SYMBOL
from .db_manager import save_candles, save_futures_candles, load_candles, init_db
from .angel_client import is_token_error

logger = logging.getLogger("LiveDataFeeder")

MARKET_OPEN = (9, 15)
MARKET_CLOSE = (15, 30)
BAR_SEC = 300
FETCH_DELAY_SEC = 3          # after candle close, give the broker a moment to publish it

_feeder_thread: Optional[threading.Thread] = None
_feeder_running = False
_client = None
_last_refresh_ts: Optional[datetime] = None
_last_candle_ts: Optional[str] = None
_refresh_errors = 0
_volume_candles_fetched = 0
_fut_cache: Tuple[Optional[date], str, str] = (None, NIFTY_FUT_TOKEN, NIFTY_FUT_SYMBOL)
_no_session_date: Optional[date] = None      # exchange holiday detected (no candles by 09:30)
_last_session_check = 0.0


def _is_market_open(now: Optional[datetime] = None) -> bool:
    now = now or datetime.now()
    if now.weekday() >= 5:
        return False
    cur = now.hour * 60 + now.minute
    return MARKET_OPEN[0] * 60 + MARKET_OPEN[1] <= cur <= MARKET_CLOSE[0] * 60 + MARKET_CLOSE[1] + 1


_client_lock = threading.Lock()
_scrip_lock = threading.Lock()
SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"


def ensure_scripmaster() -> Path:
    """Angel's instrument list (download/ScripMaster.json), refreshed once a day by the backend itself so a
    backend-only server does not depend on the dashboard. Written to a temp file first, then swapped in."""
    path = Path(PROJECT_ROOT) / "download" / "ScripMaster.json"
    with _scrip_lock:
        fresh = path.exists() and date.fromtimestamp(path.stat().st_mtime) == date.today()
        if fresh:
            return path
        try:
            import requests
            r = requests.get(SCRIP_URL, timeout=60)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, list) or len(data) < 1000:
                raise ValueError("unexpected instrument list")
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            tmp.replace(path)
            logger.info("Instrument list refreshed (%d instruments)", len(data))
        except Exception as e:
            logger.warning("Instrument list refresh failed (%s) — using the existing file", e)
    return path


def _get_client():
    """Shared Angel One session for feeder, tick stream and context. Thread-safe: Angel rate-limits
    logins, so concurrent threads must not log in at the same moment."""
    global _client
    from .angel_client import AngelClient
    with _client_lock:
        if _client is None:
            _client = AngelClient()
        if _client.ensure_token():
            return _client
        time.sleep(1.5)                       # one retry after the per-second login limit
        return _client if _client.ensure_token() else None


def resolve_futures_contract(today: Optional[date] = None) -> Tuple[str, str]:
    """Nearest NIFTY FUTIDX contract expiring today or later -> (token, symbol). Cached per day."""
    global _fut_cache
    today = today or date.today()
    if _fut_cache[0] == today:
        return _fut_cache[1], _fut_cache[2]
    token, symbol = NIFTY_FUT_TOKEN, NIFTY_FUT_SYMBOL
    try:
        path = ensure_scripmaster()
        df = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
        fut = df[(df["exch_seg"] == "NFO") & (df["name"] == "NIFTY") & (df["instrumenttype"] == "FUTIDX")].copy()
        fut["exp"] = pd.to_datetime(fut["expiry"], format="%d%b%Y", errors="coerce").dt.date
        fut = fut[fut["exp"] >= today].sort_values("exp")
        if not fut.empty:
            token, symbol = str(fut.iloc[0]["token"]), str(fut.iloc[0]["symbol"])
        else:
            from .angel_client import AngelClient
            token, symbol = AngelClient.get_active_nifty_futures_token()
    except Exception as e:
        logger.warning("Futures contract resolution failed (%s) — using %s", e, symbol)
    _fut_cache = (today, token, symbol)
    logger.info("NIFTY futures contract for %s: %s (token %s)", today, symbol, token)
    return token, symbol


_last_fetch_note = ""          # why the last _fetch came back empty (logged by the callers)


def _reply_note(r) -> str:
    """Short description of an Angel reply for the log: HTTP status, Angel status / error code / message."""
    try:
        js = r.json()
        return (f"HTTP {r.status_code}, status={js.get('status')}, errorcode={js.get('errorcode')!r}, "
                f"message={str(js.get('message'))[:100]!r}, rows={len(js.get('data') or [])}")
    except Exception:
        return f"HTTP {r.status_code}, non-JSON reply: {' '.join(r.text.split())[:120]!r}"


def _fetch(client, token: str, exchange: str, interval: str = "FIVE_MINUTE") -> pd.DataFrame:
    """Recent candles (yesterday 09:15 -> now) in a single request. When it returns an empty frame, the reason is in
    _last_fetch_note."""
    global _last_fetch_note
    from .config import BASE_URL
    import requests
    now = datetime.now()
    frm = now if interval == "ONE_MINUTE" else now - timedelta(days=1)
    payload = {"exchange": exchange, "symboltoken": token, "interval": interval,
               "fromdate": frm.strftime("%Y-%m-%d 09:15"),
               "todate": now.strftime("%Y-%m-%d %H:%M")}
    _last_fetch_note = "no attempt made"
    for attempt in range(3):
        r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData",
                          headers=client.get_auth_headers(), json=payload, timeout=15)
        if is_token_error(r):
            _last_fetch_note = f"token rejected ({_reply_note(r)})"
            client.jwt_token = None
            if not client.ensure_token():
                _last_fetch_note += "; re-login failed"
                break
            continue
        if r.status_code == 403 or "exceeding access rate" in r.text:
            _last_fetch_note = f"rate limited, {attempt + 1} tries ({_reply_note(r)})"
            time.sleep(2 * (attempt + 1))
            continue
        try:
            js = r.json()
        except ValueError:
            _last_fetch_note = _reply_note(r)
            return pd.DataFrame()
        rows = [{"timestamp": c[0], "open": c[1], "high": c[2], "low": c[3], "close": c[4],
                 "volume": c[5] if len(c) > 5 else 0, "oi": c[6] if len(c) > 6 else 0}
                for c in (js.get("data") or []) if len(c) >= 5]
        if not rows:
            _last_fetch_note = _reply_note(r)
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        if df["timestamp"].dt.tz is not None:
            df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        return df
    return pd.DataFrame()


_opt_universe: Tuple[Optional[date], Optional[pd.DataFrame]] = (None, None)
_snapshots_saved = 0


def _option_universe(today: date) -> Optional[pd.DataFrame]:
    """NIFTY index options of the nearest live expiry (cached per day)."""
    global _opt_universe
    if _opt_universe[0] == today:
        return _opt_universe[1]
    path = ensure_scripmaster()
    df = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
    o = df[(df["exch_seg"] == "NFO") & (df["name"] == "NIFTY") & (df["instrumenttype"] == "OPTIDX")].copy()
    o["exp"] = pd.to_datetime(o["expiry"], format="%d%b%Y", errors="coerce")
    o = o[o["exp"].dt.date >= today]
    if o.empty:
        _opt_universe = (today, None)
        return None
    nearest_two = sorted(o["exp"].unique())[:2]           # current weekly + next weekly (expiry choice needs both)
    o = o[o["exp"].isin(nearest_two)].copy()
    o["strike_rs"] = o["strike"].astype(float) / 100.0
    o["type"] = o["symbol"].str[-2:]
    _opt_universe = (today, o[["token", "symbol", "strike_rs", "type", "exp"]])
    logger.info("Option universe for %s: expiries %s, %d contracts", today,
                [str(pd.Timestamp(e).date()) for e in nearest_two], len(o))
    return _opt_universe[1]


def _snapshot_option_chain(client, spot: float, now: datetime):
    """Store ATM ±10 strikes (CE+PE) quote + OI + IV into option_snapshots, once per 5-min bar.
    This builds the option-chain history a future model needs (Angel One has no OI history API)."""
    global _snapshots_saved
    from .config import BASE_URL, RISK_FREE_RATE
    from .features import solve_implied_volatility
    from .db_manager import get_connection
    import requests
    uni = _option_universe(now.date())
    if uni is None or spot <= 0:
        return
    atm = round(spot / 50.0) * 50.0
    exps = sorted(uni["exp"].unique())
    near = uni[(uni["exp"] == exps[0]) & (uni["strike_rs"] >= atm - 500) & (uni["strike_rs"] <= atm + 500)]
    nxt = uni[(uni["exp"] == exps[-1]) & (uni["strike_rs"] >= atm - 250) & (uni["strike_rs"] <= atm + 250)] \
        if len(exps) > 1 else uni.iloc[0:0]
    chain = pd.concat([near, nxt])
    if chain.empty:
        return
    q = {}
    for part in (near, nxt):                           # quote API: max 50 tokens per call
        tokens = part["token"].astype(str).tolist()[:50]
        if not tokens:
            continue
        r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/market/v1/quote/", headers=client.get_auth_headers(),
                          json={"mode": "FULL", "exchangeTokens": {"NFO": tokens}}, timeout=10)
        js = r.json()
        if not js.get("status"):
            logger.warning("Option quote failed: %s", js.get("message"))
            continue
        q.update({str(f["symbolToken"]): f for f in (js.get("data") or {}).get("fetched", [])})
        time.sleep(0.3)
    bar_ts = now.replace(second=0, microsecond=0)
    bar_ts = bar_ts - timedelta(minutes=bar_ts.minute % 5)
    rows = []
    for _, c in chain.iterrows():
        f = q.get(str(c["token"]))
        if not f or float(f.get("ltp") or 0) <= 0:
            continue
        exp_dt = c["exp"].to_pydatetime().replace(hour=15, minute=30)
        t = max((exp_dt - now).total_seconds() / (365 * 86400), 1e-4)
        ltp = float(f["ltp"])
        try:
            iv = float(solve_implied_volatility(ltp, spot, float(c["strike_rs"]), t, RISK_FREE_RATE, c["type"]))
        except Exception:
            iv = None
        depth = f.get("depth") or {}
        bid = (depth.get("buy") or [{}])[0].get("price")
        ask = (depth.get("sell") or [{}])[0].get("price")
        rows.append((bar_ts.strftime("%Y-%m-%d %H:%M:%S"), "NIFTY", exp_dt.strftime("%Y-%m-%d %H:%M:%S"),
                     float(c["strike_rs"]), c["type"], ltp, float(f.get("opnInterest") or 0),
                     float(f.get("tradeVolume") or 0), iv, bid, ask))
    if not rows:
        return
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM option_snapshots WHERE symbol='NIFTY' AND timestamp=?", (rows[0][0],))  # idempotent per bar
    cur.executemany("""INSERT INTO option_snapshots (timestamp, symbol, expiry, strike, optionType, ltp, oi, volume, iv, bid, ask)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
    conn.commit()
    conn.close()
    _snapshots_saved += len(rows)


def _fetch_and_save() -> bool:
    global _last_refresh_ts, _last_candle_ts, _refresh_errors, _volume_candles_fetched
    try:
        client = _get_client()
        if client is None:
            _refresh_errors += 1
            logger.warning("Angel One login failed — skipping refresh")
            return False
        df_idx = _fetch(client, "99926000", "NSE")
        if df_idx.empty:
            _refresh_errors += 1
            logger.warning("No index candles returned: %s", _last_fetch_note)
            return False
        # V13 data quality: NSE's closing session (15:15-15:24) and pre-open (<09:15) are not real
        # 5-min index bars — Angel later drops them, but a live fetch returns half-formed garbage
        # (e.g. a 15:20 "low" of 24798 with NIFTY at 25350). Never store them.
        hhmm = df_idx["timestamp"].dt.strftime("%H:%M")
        df_idx = df_idx[(hhmm >= "09:15") & ~hhmm.isin(["15:15", "15:20"])]
        save_candles(df_idx, symbol="NIFTY", timeframe="FIVE_MINUTE")
        _last_refresh_ts = datetime.now()
        global _no_session_date
        now = datetime.now()
        has_today = bool((df_idx["timestamp"].dt.date == now.date()).any())
        if not has_today and (now.hour, now.minute) >= (9, 30):
            if _no_session_date != now.date():
                logger.warning("No NIFTY candles today by %s — exchange holiday / no session. "
                               "Re-checking every 30 min.", now.strftime("%H:%M"))
            _no_session_date = now.date()
            _refresh_errors = 0
            return True
        if has_today and _no_session_date == now.date():
            _no_session_date = None
        _last_candle_ts = str(df_idx["timestamp"].iloc[-1])

        fut_token, fut_symbol = resolve_futures_contract()
        time.sleep(0.4)                                  # stay well under the rate limit
        df_fut = _fetch(client, fut_token, "NFO")
        if not df_fut.empty:
            # Angel's candle API never returns OI (field 6 is absent) -> futures OI was always 0.
            # getOIData gives the real 5-min OI for today's bars.
            try:
                from .option_history import fetch_futures_oi_today
                oi = fetch_futures_oi_today(client, fut_token)
                if not oi.empty:
                    df_fut = df_fut.drop(columns=["oi"], errors="ignore").merge(oi, on="timestamp", how="left")
                    df_fut["oi"] = df_fut["oi"].fillna(0)
            except Exception as e:
                logger.warning("Futures OI fetch failed (non-critical): %s", e)
        if not df_fut.empty and (df_fut["volume"] > 0).any():
            _volume_candles_fetched += save_futures_candles(df_fut, symbol="NIFTY_FUT", timeframe="FIVE_MINUTE")
        else:
            logger.warning("Futures %s returned no volume: %s", fut_symbol,
                           _last_fetch_note if df_fut.empty else f"{len(df_fut)} candles, all volume 0")

        # ── V12 data collection for future models (never blocks the main feed) ──
        try:
            time.sleep(0.4)
            df_1m = _fetch(client, "99926000", "NSE", interval="ONE_MINUTE")
            if not df_1m.empty:
                save_candles(df_1m, symbol="NIFTY", timeframe="ONE_MINUTE")
        except Exception as e:
            logger.warning("1-min candle collection failed (non-critical): %s", e)
        try:
            _snapshot_option_chain(client, float(df_idx["close"].iloc[-1]), now)
        except Exception as e:
            logger.warning("Option-chain snapshot failed (non-critical): %s", e)
        _refresh_errors = 0
        return True
    except Exception as e:
        _refresh_errors += 1
        logger.error("Live feed error: %s", e)
        return False


_reconciled_date: Optional[date] = None


def reconcile_after_close(now: Optional[datetime] = None) -> int:
    """After 15:31, replace today's stored index candles with Angel's FINAL candle set
    (drops any half-formed bar the live fetch stored). Runs once per trading day."""
    global _reconciled_date
    now = now or datetime.now()
    if now.weekday() >= 5 or (now.hour, now.minute) < (15, 31) or _reconciled_date == now.date():
        return 0
    if _no_session_date == now.date():
        _reconciled_date = now.date()
        return 0
    client = _get_client()
    if client is None:
        return 0
    df = _fetch(client, "99926000", "NSE")
    if df.empty:
        return 0
    # Angel's "final" set is not clean either (review 10 Dec): it holds a flat post-close 15:35 bar, and on the
    # index-freeze days a 15:20 bar with a fake low (25,370 with NIFTY at 26,000). Saving it unfiltered put those
    # bars back every evening; validate_candles hid them from model/ATC loads, but option_history and
    # breeze_history read MIN(low)/MAX(high) straight from the table. Keep session bars that pass the same check.
    from .db_manager import validate_candles
    today = df[df["timestamp"].dt.date == now.date()]
    hhmm = today["timestamp"].dt.strftime("%H:%M")
    today = validate_candles(today[(hhmm >= "09:15") & (hhmm <= "15:25")].reset_index(drop=True))
    final = set(today["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    if not final:
        return 0
    from .db_manager import get_connection
    conn = get_connection()
    stored = [r[0] for r in conn.execute(
        "SELECT timestamp FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE' AND timestamp LIKE ?",
        (now.strftime("%Y-%m-%d") + "%",)).fetchall()]
    extra = [t for t in stored if t not in final]
    conn.executemany("DELETE FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE' AND timestamp=?", [(t,) for t in extra])
    conn.commit()
    conn.close()
    save_candles(today, symbol="NIFTY", timeframe="FIVE_MINUTE")
    _reconciled_date = now.date()
    logger.info("End-of-day reconciliation: %d final candles, removed %d non-official bars", len(final), len(extra))
    return len(extra)


_option_job_thread: Optional[threading.Thread] = None
_bhav_checked: Optional[Tuple[date, int]] = None


def _start_daily_option_jobs(now: Optional[datetime] = None):
    """After the close: harvest the day's 1-min option premiums + OI and futures OI (Angel keeps expired
    contracts only a few days), and from 19:00 pick up NSE's end-of-day bhavcopy. Runs in a background
    thread so the feeder loop is never blocked."""
    global _option_job_thread, _bhav_checked
    now = now or datetime.now()
    if now.weekday() >= 5 or (now.hour, now.minute) < (15, 45):
        return
    if _option_job_thread and _option_job_thread.is_alive():
        return
    from . import option_history as oh
    jobs = []
    if oh._daily_done != now.date() and _no_session_date != now.date():
        jobs.append(oh.daily_after_close)
    if now.hour >= 19 and _bhav_checked != (now.date(), now.hour):      # retry hourly until it is published
        _bhav_checked = (now.date(), now.hour)
        jobs.append(oh.daily_bhavcopy)
    if jobs:
        _option_job_thread = threading.Thread(target=lambda: [j() for j in jobs], daemon=True, name="OptionHistoryJobs")
        _option_job_thread.start()


# After a failed fetch, retry the SAME bar at these offsets (s) from the first attempt. Angel's "exceeding access
# rate" refusals last 10-30 s around the candle close; the old single retry at +5 s gave up ~25 s after the close, so
# ~7 % of bars (19 of ~300 cycles, 7-10 Dec) arrived a whole bar late, while tries at +75 s...+210 s succeeded.
# The last retry (+150 s, ~15 s of work) still ends well before the next bar's fetch at +303 s. (Owner OK, 10 Dec.)
RETRY_AT_SEC = (5, 45, 90, 150)


def _fetch_with_retries(sleep=time.sleep, clock=time.time) -> bool:
    start = clock()
    if _fetch_and_save():
        return True
    for at in RETRY_AT_SEC:
        while _feeder_running and clock() < start + at:
            sleep(min(1.0, start + at - clock()))
        if not _feeder_running or not _is_market_open():
            return False
        if _fetch_and_save():
            logger.info("Index candles fetched on retry, %.0f s after the first try", clock() - start)
            return True
    logger.warning("Index candles still missing after %d retries; next try at the next bar", len(RETRY_AT_SEC))
    return False


def _seconds_to_next_fetch(now: datetime) -> float:
    secs = now.minute * 60 + now.second + now.microsecond / 1e6
    return (BAR_SEC - secs % BAR_SEC) + FETCH_DELAY_SEC


def _feeder_loop(interval_sec: int = BAR_SEC):
    global _feeder_running
    logger.info("LiveDataFeeder V12 started (candle-close aligned, paper_mode=%s)", PAPER_TRADING_MODE)
    init_db()
    if _is_market_open():
        _fetch_and_save()                                # catch up immediately on start
    while _feeder_running:
        wait = _seconds_to_next_fetch(datetime.now())
        end = time.time() + wait
        while _feeder_running and time.time() < end:
            time.sleep(min(1.0, end - time.time()))
        if not _feeder_running:
            break
        try:
            global _last_session_check
            reconcile_after_close()
            _start_daily_option_jobs()
            if _no_session_date == date.today() and time.time() - _last_session_check < 1800:
                continue                                 # holiday: only re-check every 30 min
            _last_session_check = time.time()
            if _is_market_open():
                _fetch_with_retries()                    # retries the same bar up to +150 s (RETRY_AT_SEC)
        except Exception as e:
            logger.error("Feeder loop error (continuing): %s", e)
    logger.info("LiveDataFeeder stopped.")


def start_feeder(interval_sec: int = BAR_SEC):
    global _feeder_thread, _feeder_running
    if _feeder_thread and _feeder_thread.is_alive():
        return
    _feeder_running = True
    _feeder_thread = threading.Thread(target=_feeder_loop, args=(interval_sec,), daemon=True, name="LiveDataFeeder")
    _feeder_thread.start()


def stop_feeder():
    global _feeder_running
    _feeder_running = False


def get_feeder_status() -> dict:
    is_running = _feeder_thread is not None and _feeder_thread.is_alive()
    try:
        df = load_candles("NIFTY", "FIVE_MINUTE")
        db_last = pd.to_datetime(df["timestamp"].iloc[-1]) if not df.empty else None
    except Exception:
        db_last = None
    stale = round((datetime.now() - db_last).total_seconds() / 60, 1) if db_last is not None else None
    return {
        "feeder_running": is_running,
        "market_open": _is_market_open() and _no_session_date != date.today(),
        "session_today": _no_session_date != date.today(),
        "note": ("No trading session today (exchange holiday?)" if _no_session_date == date.today() else None),
        "last_refresh": _last_refresh_ts.isoformat() if _last_refresh_ts else None,
        "last_candle_ts": str(db_last) if db_last is not None else None,
        "stale_minutes": stale,
        "data_fresh": stale is not None and stale < 7,
        "refresh_errors": _refresh_errors,
        "schedule": "every 5-min candle close + 3s",
        "futures_contract": _fut_cache[2],
        "futures_volume_fetched": _volume_candles_fetched,
        "option_snapshot_rows_saved": _snapshots_saved,
    }
