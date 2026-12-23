"""
Real-time Tick Stream (V13-A) — Angel One SmartAPI WebSocket 2.0
================================================================
Subscribes to:
  * NIFTY 50 index + India VIX          (NSE cash segment, QUOTE mode)
  * NIFTY near-month future            (NFO, SNAP_QUOTE: LTP, cumulative volume, OI)
  * NIFTY ATM +/-5 strikes CE & PE      (NFO, SNAP_QUOTE) — re-centred when ATM moves
and builds 1-minute bars from ticks (index OHLC; futures OHLC + volume from the
change in cumulative day volume), saved to the candles / futures_candles tables
with timeframe ONE_MINUTE.

Reliability:
  * heartbeat "ping" every 10 s; reconnect with exponential back-off (2 s -> 60 s)
  * silence watchdog: no tick for 30 s during market hours -> reconnect
  * token refresh via the shared AngelClient session; re-login on auth failure
  * only runs during market hours (09:00–15:40, weekdays, not on a detected holiday)
Every value carries its exchange timestamp; consumers must check `age_sec` —
nothing older than a few seconds is presented as live.

Binary packet layout (little-endian) follows Angel One's published SmartWebSocketV2 spec.
"""

import json
import logging
import struct
import socket
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
import websocket   # websocket-client

from .config import API_KEY, CLIENT_CODE

logger = logging.getLogger("TickStream")

WS_URL = "wss://smartapisocket.angelone.in/smart-stream"
EXCH_NSE_CM, EXCH_NSE_FO = 1, 2
MODE_LTP, MODE_QUOTE, MODE_SNAP = 1, 2, 3
INDEX_TOKEN, VIX_TOKEN = "99926000", "99926017"
# Part S (docs/SCALP_RESEARCH.md): the 10 heaviest NIFTY stocks, NSE cash, SNAP_QUOTE - recorded as INPUTS only, never traded
HEAVY_TOKENS = {"1333": "HDFCBANK-EQ", "4963": "ICICIBANK-EQ", "2885": "RELIANCE-EQ", "1594": "INFY-EQ",
                "10604": "BHARTIARTL-EQ", "11483": "LT-EQ", "1660": "ITC-EQ", "11536": "TCS-EQ", "5900": "AXISBANK-EQ",
                "3045": "SBIN-EQ"}
SILENCE_RECONNECT_SEC = 30

_state: Dict[str, Any] = {
    "connected": False, "connected_since": None, "last_message_at": None, "ticks": 0,
    "reconnects": 0, "last_error": None, "subscribed": {}, "bars_saved": 0,
    "fut_token": None, "atm": None,
}
_ticks: Dict[str, Dict[str, Any]] = {}          # token -> latest parsed tick
_bars: Dict[str, Dict[str, Any]] = {}           # token -> forming 1-min bar
_lock = threading.Lock()
_ws: Optional[websocket.WebSocketApp] = None
_thread: Optional[threading.Thread] = None
_running = False
OPT_HALF_WIDTH = 250.0      # ATM +/-5 strikes (50-pt steps) streamed and recorded
_opt_tokens: Dict[str, Dict[str, Any]] = {}    # token -> {symbol, strike, type, token, expiry}
_watch: Dict[str, Dict[str, Any]] = {}         # extra option tokens kept subscribed (open scalping paper positions)


# ── packet parsing ────────────────────────────────────────────────────────────

def _u(b: bytes, s: int, e: int, f: str):
    return struct.unpack("<" + f, b[s:e])[0]


def parse_packet(b: bytes) -> Optional[Dict[str, Any]]:
    if len(b) < 51:
        return None
    mode = _u(b, 0, 1, "B")
    tok = b[2:27].split(b"\x00")[0].decode(errors="ignore")
    d = {"mode": mode, "exchange_type": _u(b, 1, 2, "B"), "token": tok,
         "seq": _u(b, 27, 35, "q"), "exch_ts_ms": _u(b, 35, 43, "q"), "ltp": _u(b, 43, 51, "q") / 100.0}
    if mode in (MODE_QUOTE, MODE_SNAP) and len(b) >= 123:
        d.update({"ltq": _u(b, 51, 59, "q"), "avg_price": _u(b, 59, 67, "q") / 100.0,
                  "volume": _u(b, 67, 75, "q"), "tot_buy_qty": _u(b, 75, 83, "d"), "tot_sell_qty": _u(b, 83, 91, "d"),
                  "open": _u(b, 91, 99, "q") / 100.0, "high": _u(b, 99, 107, "q") / 100.0,
                  "low": _u(b, 107, 115, "q") / 100.0, "close": _u(b, 115, 123, "q") / 100.0})
    if mode == MODE_SNAP and len(b) >= 147:
        d.update({"last_trade_ts": _u(b, 123, 131, "q"), "oi": _u(b, 131, 139, "q"),
                  "oi_chg_pct": _u(b, 139, 147, "d")})
        if len(b) >= 347:   # best-5 depth: 10 packets x 20 bytes from offset 147
            try:            # packet: flag int16 (0 = sell, else buy) | quantity int64 | price int64 (paise) | orders int16
                bids, asks = [], []
                for i in range(10):
                    p = 147 + i * 20
                    flag, qty = _u(b, p, p + 2, "H"), _u(b, p + 2, p + 10, "q")
                    price, orders = _u(b, p + 10, p + 18, "q") / 100.0, _u(b, p + 18, p + 20, "H")
                    if price > 0:
                        (asks if flag == 0 else bids).append((price, qty, orders))
                if bids:
                    bb = max(bids, key=lambda x: x[0])
                    d.update(best_bid=bb[0], bid_qty1=bb[1], bid_orders1=bb[2], bid_qty5=sum(x[1] for x in bids))
                if asks:
                    ba = min(asks, key=lambda x: x[0])
                    d.update(best_ask=ba[0], ask_qty1=ba[1], ask_orders1=ba[2], ask_qty5=sum(x[1] for x in asks))
                # Part S2: levels 2-5 (bids high->low, asks low->high); a missing level is None
                bids.sort(key=lambda x: -x[0])
                asks.sort(key=lambda x: x[0])
                for side, lv in (("bid", bids), ("ask", asks)):
                    for k in range(2, 6):
                        px, q, n = lv[k - 1] if len(lv) >= k else (None, None, None)
                        d[f"{side}_px{k}"], d[f"{side}_q{k}"], d[f"{side}_n{k}"] = px, q, n
            except Exception:
                pass
    return d


# ── 1-minute bar building ─────────────────────────────────────────────────────

def _minute_of(ts_ms: int) -> datetime:
    t = datetime.fromtimestamp(ts_ms / 1000.0)          # machine clock is IST
    return t.replace(second=0, microsecond=0)


def _on_tick(d: Dict[str, Any]):
    tok = d["token"]
    now = time.time()
    with _lock:
        _ticks[tok] = {**d, "recv_at": now}
        _state["ticks"] += 1
        _state["last_message_at"] = now
        _state["last_tick_at"] = now
        if tok not in (INDEX_TOKEN, _state.get("fut_token")) or not d.get("exch_ts_ms"):
            return
        # Bars only from FRESH ticks inside the session (subscribe sends a stale snapshot first)
        if abs(now - d["exch_ts_ms"] / 1000.0) > 60:
            return
        m = _minute_of(d["exch_ts_ms"])
        if not ((9, 15) <= (m.hour, m.minute) <= (15, 29)):
            return
        bar = _bars.get(tok)
        if bar and bar["minute"] != m:
            _flush(tok, bar)
            bar = None
        if bar is None:
            _bars[tok] = {"minute": m, "open": d["ltp"], "high": d["ltp"], "low": d["ltp"], "close": d["ltp"],
                          "vol_start": d.get("volume"), "vol_last": d.get("volume"), "oi": d.get("oi")}
        else:
            bar["high"] = max(bar["high"], d["ltp"]); bar["low"] = min(bar["low"], d["ltp"])
            bar["close"] = d["ltp"]; bar["vol_last"] = d.get("volume", bar["vol_last"]); bar["oi"] = d.get("oi", bar["oi"])


def _flush(tok: str, bar: Dict[str, Any]):
    """Persist a completed 1-min bar (called under _lock)."""
    try:
        import pandas as pd
        from .db_manager import save_candles, save_futures_candles
        vol = 0.0
        if bar.get("vol_start") is not None and bar.get("vol_last") is not None:
            vol = max(0.0, float(bar["vol_last"]) - float(bar["vol_start"]))
        row = pd.DataFrame([{"timestamp": bar["minute"], "open": bar["open"], "high": bar["high"], "low": bar["low"],
                             "close": bar["close"], "volume": vol, "oi": float(bar.get("oi") or 0)}])
        if tok == INDEX_TOKEN:
            save_candles(row, symbol="NIFTY", timeframe="ONE_MINUTE_TICK")
        else:
            save_futures_candles(row, symbol="NIFTY_FUT", timeframe="ONE_MINUTE_TICK")
        _state["bars_saved"] += 1
    except Exception as e:
        logger.warning("bar flush failed: %s", e)


# ── subscriptions ─────────────────────────────────────────────────────────────

def _send(msg: Dict[str, Any]):
    if _ws and _state["connected"]:
        _ws.send(json.dumps(msg))


def _subscribe(mode: int, exch: int, tokens: List[str], action: int = 1):
    if not tokens:
        return
    _send({"correlationID": "nifty_v13", "action": action,
           "params": {"mode": mode, "tokenList": [{"exchangeType": exch, "tokens": tokens}]}})
    key = f"{exch}:{mode}"
    cur = set(_state["subscribed"].get(key, []))
    cur = (cur | set(tokens)) if action == 1 else (cur - set(tokens))
    _state["subscribed"][key] = sorted(cur)


def _registry(instrument: str, today) -> Optional[pd.DataFrame]:
    """Contracts already saved in our own database (option_contracts), expiring today or later, nearest expiry first.
    Used only until today's 44 MB instrument list has been read: on 18 Dec 2026 that download held back every
    subscription, NIFTY included, for 64 s after the connection was open."""
    from .db_manager import get_connection
    try:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT token, symbol, strike, optionType, expiry FROM option_contracts "
                                "WHERE instrument=? AND expiry>=? ORDER BY expiry", (instrument, today.isoformat())).fetchall()
        finally:
            conn.close()
    except Exception as e:
        logger.warning("Saved contract list not readable: %s", e)
        return None
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["token", "symbol", "strike_rs", "type", "expiry"])
    df["exp"] = pd.to_datetime(df["expiry"])
    return df[df["expiry"].isin(sorted(df["expiry"].unique())[:2])]


def _set_future(tok: str, sym: str):
    old = _state.get("fut_token")
    _state["fut_token"], _state["fut_symbol"] = tok, sym
    if old and old != tok:
        _subscribe(MODE_SNAP, EXCH_NSE_FO, [old], action=0)
    if tok not in _state["subscribed"].get(f"{EXCH_NSE_FO}:{MODE_SNAP}", []):
        _subscribe(MODE_SNAP, EXCH_NSE_FO, [tok])


_official_lock = threading.Lock()


def _load_official(today):
    """Read today's instrument list in the background, then use its contracts in place of the saved ones."""
    from .live_data_feeder import _option_universe, resolve_futures_contract
    if not _official_lock.acquire(blocking=False):
        return
    try:
        tok, sym = resolve_futures_contract()
        _option_universe(today)
        if _state["connected"]:
            _set_future(tok, sym)
        _state["official_day"] = today
        _state["atm"] = None                            # re-centre once more, now from today's list
        logger.info("Contracts confirmed from today's instrument list (%s)", sym)
    except Exception as e:
        logger.warning("Instrument list not ready (%s) - staying on the saved contracts", e)
    finally:
        _official_lock.release()


def _recentre_options():
    """(Re)subscribe ATM +/-5 CE/PE (two nearest weeklies) when the ATM strike changes.
    +/-5 (docs/SCALP_RESEARCH.md Part K2) keeps full look-back history for the ATM +/-2 training strikes after NIFTY moves."""
    from .live_data_feeder import _option_universe
    idx = _ticks.get(INDEX_TOKEN)
    if not idx or idx.get("ltp", 0) <= 0:
        return
    atm = round(idx["ltp"] / 50.0) * 50.0
    if _state.get("atm") == atm:
        return
    today = datetime.now().date()
    uni = _option_universe(today) if _state.get("official_day") == today else _registry("OPTIDX", today)
    if uni is None:
        return
    ch = uni[(uni["strike_rs"] >= atm - OPT_HALF_WIDTH) & (uni["strike_rs"] <= atm + OPT_HALF_WIDTH)]
    new = {str(r.token): {"symbol": r.symbol, "strike": float(r.strike_rs), "type": r.type, "token": str(r.token),
                          "expiry": str(pd.Timestamp(r.exp).date())} for r in ch.itertuples()}
    old = [t for t in _opt_tokens if t not in new and t not in _watch]
    add = [t for t in new if t not in _opt_tokens]
    if old:
        _subscribe(MODE_SNAP, EXCH_NSE_FO, old, action=0)
    if add:
        _subscribe(MODE_SNAP, EXCH_NSE_FO, add, action=1)
    _opt_tokens.clear(); _opt_tokens.update(new)
    _state["atm"] = atm
    logger.info("Options re-centred on ATM %.0f (%d contracts)", atm, len(new))


# ── websocket callbacks ───────────────────────────────────────────────────────

def _on_open(ws):
    _state.update(connected=True, connected_since=time.time(), last_error=None, subscribed={})
    _opt_tokens.clear(); _state["atm"] = None
    _subscribe(MODE_QUOTE, EXCH_NSE_CM, [INDEX_TOKEN, VIX_TOKEN])      # first: nothing may delay these
    _subscribe(MODE_SNAP, EXCH_NSE_CM, list(HEAVY_TOKENS))
    today = datetime.now().date()
    _state["fut_token"] = None
    if _state.get("official_day") == today:
        from .live_data_feeder import resolve_futures_contract
        _set_future(*resolve_futures_contract())                       # cached for today: no download
    else:
        fut = _registry("FUTIDX", today)
        if fut is not None:
            _set_future(str(fut.iloc[0]["token"]), str(fut.iloc[0]["symbol"]))
        threading.Thread(target=_load_official, args=(today,), daemon=True, name="InstrumentList").start()
    if _watch:
        _subscribe(MODE_SNAP, EXCH_NSE_FO, list(_watch))
    logger.info("Tick stream connected; subscribed NIFTY, VIX, %s, %d heavy stocks", _state.get("fut_symbol"), len(HEAVY_TOKENS))


def _on_message(ws, msg):
    if isinstance(msg, str):
        _state["last_message_at"] = time.time()       # "pong" / control text
        return
    d = parse_packet(msg)
    if d:
        _on_tick(d)
        try:                                            # 10 Dec: keep every message (own data, zero cost)
            from . import raw_recorder
            raw_recorder.push(d)
        except Exception:
            pass


def _on_error(ws, err):
    _state["last_error"] = str(err)[:200]
    logger.warning("Tick stream error: %s", err)


def _on_close(ws, code, reason):
    _state["connected"] = False
    logger.info("Tick stream closed (%s %s)", code, reason)


NO_SESSION_MIN_LIVE_S = 120        # stream connected and receiving this long (after 09:15) before "holiday" is declared
NO_SESSION_MAX_SILENCE_S = 10


def _stream_live_for(now_ts: float, session_open_ts: float) -> float:
    """Seconds the stream has been connected AND receiving messages since max(connect time, 09:15); 0 if not live."""
    if not _state.get("connected") or not _state.get("connected_since") or not _state.get("last_message_at"):
        return 0.0
    if now_ts - float(_state["last_message_at"]) > NO_SESSION_MAX_SILENCE_S:
        return 0.0
    return max(0.0, now_ts - max(float(_state["connected_since"]), session_open_ts))


def _detect_no_session(now: datetime) -> bool:
    """Holiday: after 09:20, with the stream connected and receiving for >= 120 s since 09:15, the index's last tick
    is still from an earlier date. Never decided from a stale cached tick while the stream is down or just
    reconnecting (11 and 14 Dec 2026 lost recording that way; SCALP_RESEARCH Part BE infrastructure note)."""
    idx = _ticks.get(INDEX_TOKEN)
    if not (idx and idx.get("exch_ts_ms") and (now.hour, now.minute) >= (9, 20)):
        return False
    if datetime.fromtimestamp(idx["exch_ts_ms"] / 1000.0).date() >= now.date():
        return False
    session_open = now.replace(hour=9, minute=15, second=0, microsecond=0).timestamp()
    if _stream_live_for(now.timestamp(), session_open) < NO_SESSION_MIN_LIVE_S:
        return False
    if _state.get("no_session_date") != now.date():
        logger.warning("No NIFTY ticks dated today after 09:20 with the stream live for %ds — exchange holiday / "
                       "no session; stream idle", NO_SESSION_MIN_LIVE_S)
    _state["no_session_date"] = now.date()
    return True


def _clear_stale_no_session(now: datetime) -> None:
    """Undo a 'no session' latch as soon as an index tick dated today is seen."""
    idx = _ticks.get(INDEX_TOKEN)
    if (_state.get("no_session_date") == now.date() and idx and idx.get("exch_ts_ms")
            and datetime.fromtimestamp(idx["exch_ts_ms"] / 1000.0).date() == now.date()):
        logger.warning("Index tick dated today seen — clearing the 'no session' latch")
        _state["no_session_date"] = None


def market_window(now: Optional[datetime] = None) -> bool:
    now = now or datetime.now()
    if now.weekday() >= 5:
        return False
    _clear_stale_no_session(now)
    if _state.get("no_session_date") == now.date() or _detect_no_session(now):
        return False
    try:
        from .live_data_feeder import _no_session_date
        if _no_session_date == now.date():
            return False
    except Exception:
        pass
    return (9, 0) <= (now.hour, now.minute) <= (15, 40)


def _tick_silence(now_ts: float) -> bool:
    """True when no price tick arrived for SILENCE_RECONNECT_SEC during the trading session (09:15-15:29).
    Only real ticks count: Angel answers every "ping" with a text "pong", so a connection whose subscription has
    stalled still looks alive by message time. Before 09:15 no ticks are expected, so the clock starts at 09:15."""
    now = datetime.fromtimestamp(now_ts)
    if not (now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) <= (15, 29)) or not market_window(now):
        return False
    session_open = now.replace(hour=9, minute=15, second=0, microsecond=0).timestamp()
    last = max(_state.get("last_tick_at") or 0.0, _state.get("connected_since") or 0.0, session_open)
    return now_ts - last > SILENCE_RECONNECT_SEC


def _run_once(client):
    global _ws
    headers = {"Authorization": client.jwt_token, "x-api-key": API_KEY,
               "x-client-code": CLIENT_CODE, "x-feed-token": client.feed_token}
    _ws = websocket.WebSocketApp(WS_URL, header=headers, on_open=_on_open, on_message=_on_message,
                                 on_error=_on_error, on_close=_on_close)
    stop = threading.Event()

    def heartbeat():
        while not stop.is_set():
            time.sleep(10)
            try:
                if _state["connected"]:
                    _ws.send("ping")
                    _recentre_options()
                    if _tick_silence(time.time()):
                        _state["silence_reconnects"] = _state.get("silence_reconnects", 0) + 1
                        logger.warning("No market-data ticks for %ds — reconnecting", SILENCE_RECONNECT_SEC)
                        _ws.close()
                    if not market_window():
                        logger.info("Market window closed — stopping stream")
                        _ws.close()
            except Exception as e:
                logger.debug("heartbeat: %s", e)

    hb = threading.Thread(target=heartbeat, daemon=True, name="TickHeartbeat")
    hb.start()
    _ws.run_forever(ping_interval=0)
    stop.set()
    with _lock:                                     # flush forming bars on disconnect
        for tok, bar in list(_bars.items()):
            _flush(tok, bar)
        _bars.clear()


def _network_up() -> bool:
    try:
        socket.create_connection(("smartapisocket.angelone.in", 443), timeout=4).close()
        return True
    except OSError:
        return False


NETWORK_RETRY_SEC = 3


def _loop():
    from .live_data_feeder import _get_client
    backoff = 2
    while _running:
        if not market_window():
            time.sleep(30)
            continue
        # No internet (Wi-Fi needs 10 s to 2 min after the lid opens): look again every 3 s. It used to count as a
        # failed login and stretch the waits to 60 s (18 Dec 2026: 5.5 min from lid open to the first row).
        if not _network_up():
            _state["last_error"] = "no internet connection"
            time.sleep(NETWORK_RETRY_SEC)
            continue
        client = _get_client()
        if client is None or not client.feed_token:
            _state["last_error"] = "Angel One login failed"
            time.sleep(min(backoff, 60)); backoff = min(backoff * 2, 60)
            continue
        started = time.time()
        try:
            _run_once(client)
        except Exception as e:
            _state["last_error"] = str(e)[:200]
        _state["connected"] = False
        if not _running:
            break
        if time.time() - started > 120 or (_state.get("last_tick_at") or 0) >= started:
            backoff = 2                             # it was a healthy session; reconnect fast
        _state["reconnects"] += 1
        if _state.get("last_error") and ("401" in _state["last_error"] or "auth" in _state["last_error"].lower()):
            client.jwt_token = None                 # force re-login next round
        time.sleep(backoff)
        backoff = min(backoff * 2, 60)


def start_stream():
    global _thread, _running
    if _thread and _thread.is_alive():
        return
    _running = True
    _thread = threading.Thread(target=_loop, daemon=True, name="TickStream")
    _thread.start()


def stop_stream():
    global _running
    _running = False
    if _ws:
        try:
            _ws.close()
        except Exception:
            pass


# ── read API ──────────────────────────────────────────────────────────────────

def _view(t: Optional[Dict[str, Any]], now: float) -> Optional[Dict[str, Any]]:
    if not t:
        return None
    ex_age = now - t["exch_ts_ms"] / 1000.0 if t.get("exch_ts_ms") else None
    out = {k: t.get(k) for k in ("ltp", "open", "high", "low", "close", "volume", "oi", "best_bid", "best_ask")}
    out["exchange_time"] = datetime.fromtimestamp(t["exch_ts_ms"] / 1000.0).isoformat(timespec="seconds") if t.get("exch_ts_ms") else None
    out["age_sec"] = round(ex_age, 1) if ex_age is not None else None
    out["live"] = ex_age is not None and ex_age <= 5
    if t.get("close"):
        out["chg_pct"] = round((t["ltp"] / t["close"] - 1) * 100, 2)
    return out


def live_snapshot() -> Dict[str, Any]:
    now = time.time()
    with _lock:
        idx = _view(_ticks.get(INDEX_TOKEN), now)
        vix = _view(_ticks.get(VIX_TOKEN), now)
        fut = _view(_ticks.get(_state.get("fut_token") or ""), now)
        opts = []
        for tok, meta in _opt_tokens.items():
            v = _view(_ticks.get(tok), now)
            if v:
                opts.append({**meta, **v})
        forming = {("NIFTY" if k == INDEX_TOKEN else "NIFTY_FUT"): {kk: (str(vv) if kk == "minute" else vv)
                   for kk, vv in b.items() if kk in ("minute", "open", "high", "low", "close")} for k, b in _bars.items()}
    return {"index": idx, "vix": vix, "future": fut, "options": sorted(opts, key=lambda o: (o["strike"], o["type"])),
            "forming_1m_bar": forming, "atm": _state.get("atm"),
            "freshness": "LIVE" if idx and idx["live"] else "STALE"}


FLOW_FIELDS = ("ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1", "bid_orders1", "ask_orders1", "bid_qty5", "ask_qty5",
               "tot_buy_qty", "tot_sell_qty", "volume", "oi", "ltq", "avg_price")
# Part S2: order-book levels 2-5 per side (price, quantity, orders)
DEPTH_FIELDS = tuple(f"{side}_{f}{k}" for side in ("bid", "ask") for k in range(2, 6) for f in ("px", "q", "n"))


def flow_snapshot() -> List[Dict[str, Any]]:
    """Raw latest state of every streamed instrument (index, future, options) for the order-flow recorder.
    Each row carries the exchange timestamp and its age so stale values are never mistaken for live ones."""
    now = time.time()
    rows = []
    with _lock:
        inst = {INDEX_TOKEN: {"kind": "IDX", "symbol": "NIFTY"}}
        inst[VIX_TOKEN] = {"kind": "VIX", "symbol": "INDIA VIX"}                       # Part S
        inst.update({tok: {"kind": "EQ", "symbol": sym} for tok, sym in HEAVY_TOKENS.items()})
        if _state.get("fut_token"):
            inst[_state["fut_token"]] = {"kind": "FUT", "symbol": _state.get("fut_symbol")}
        for tok, meta in {**_opt_tokens, **_watch}.items():
            inst[tok] = {"kind": meta.get("type"), "symbol": meta.get("symbol"), "strike": meta.get("strike"),
                         "expiry": meta.get("expiry")}
        for tok, meta in inst.items():
            t = _ticks.get(tok)
            if not t or not t.get("exch_ts_ms"):
                continue
            if meta["kind"] in ("VIX", "EQ") and t.get("exchange_type") != EXCH_NSE_CM:
                continue                                    # token numbers are per exchange: never mix NSE and NFO
            rows.append({"token": tok, **meta, **{k: t.get(k) for k in FLOW_FIELDS + DEPTH_FIELDS},
                         "exch_time": datetime.fromtimestamp(t["exch_ts_ms"] / 1000.0).isoformat(timespec="seconds"),
                         "age_sec": round(now - t["exch_ts_ms"] / 1000.0, 2),
                         "exch_ts_ms": t["exch_ts_ms"], "recv_at": t.get("recv_at"), "seq": t.get("seq")})
    return rows


def watch(token: str, meta: Dict[str, Any]):
    """Keep an option contract subscribed even when it leaves the ATM +/-5 window (open paper position)."""
    token = str(token)
    if token in _watch:
        return
    _watch[token] = dict(meta)
    if _state.get("connected") and token not in _opt_tokens:
        try:
            _subscribe(MODE_SNAP, EXCH_NSE_FO, [token])
        except Exception as e:
            logger.warning("watch subscribe failed: %s", e)


def unwatch(token: str):
    token = str(token)
    if _watch.pop(token, None) is not None and token not in _opt_tokens and _state.get("connected"):
        try:
            _subscribe(MODE_SNAP, EXCH_NSE_FO, [token], action=0)
        except Exception:
            pass


def option_tick(token: str) -> Optional[Dict[str, Any]]:
    """Latest view (with age_sec / live flag) of one option token, or None."""
    now = time.time()
    with _lock:
        meta = _opt_tokens.get(str(token)) or _watch.get(str(token)) or {}
        v = _view(_ticks.get(str(token)), now)
    return {**meta, **v} if v else None


def status() -> Dict[str, Any]:
    now = time.time()
    s = {k: v for k, v in _state.items() if k != "subscribed"}
    s["subscribed_tokens"] = sum(len(v) for v in _state["subscribed"].values())
    s["running"] = bool(_thread and _thread.is_alive())
    s["market_window"] = market_window()
    s["seconds_since_last_message"] = round(now - _state["last_message_at"], 1) if _state.get("last_message_at") else None
    s["connected_for_sec"] = round(now - _state["connected_since"]) if _state.get("connected") and _state.get("connected_since") else 0
    return s


def test_connect(seconds: int = 12) -> Dict[str, Any]:
    """Connect once regardless of market hours (diagnostics). Returns what was received."""
    from .live_data_feeder import _get_client
    client = _get_client()
    if client is None:
        return {"ok": False, "error": "login failed"}
    t = threading.Thread(target=_run_once, args=(client,), daemon=True)
    t.start()
    time.sleep(seconds)
    if _ws:
        _ws.close()
    t.join(timeout=5)
    return {"ok": _state.get("last_error") is None, "status": status(), "snapshot": live_snapshot()}
