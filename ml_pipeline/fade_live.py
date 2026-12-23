"""MR1: the frozen MR-1 rule as visible PAPER signals on the scalping page (owner: "Yes, add it", 22 Dec 2026).

NOT PROVEN. The rule is research/move_reversal.py's frozen winner (V0 + loss limit); its exam on unseen days is still open.
Nothing is re-implemented or tuned here: size and speed come from the same functions the test used. Paper only, buyer only,
never a broker order. This module never touches ATC, the recorder or the other forward tests.

Once per minute 09:45..14:50, exchange time:
  1. day filter : last India VIX daily close before today >= 13, else no trade all day
  2. price      : official 1-min NIFTY candles (one small request a minute; a signal is confirmed by a second read)
  3. straddle   : last ATM CE / PE price before the minute ended, nearest weekly expiry (today's on expiry day)
  4. decision   : move_reversal's rule -> BUY the opposite side, or nothing
  5. paper trade: 1 lot at the live ask; out at the live bid after 20 min, or once it is Rs 1,500 below cost;
                  at most 4 a day, one at a time, never more than 60 s after the minute.
Anything missing (VIX, candle, option price, live quote) means NO TRADE. Every check is written to data/fade_live/<day>.csv.
"""
import csv
import json
import logging
import math
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config import BASE_URL, PROJECT_ROOT
from .research import move_reversal as mr
from .research import normal_day_fade as nd
from .research import zero_dte_scalp1 as r1

logger = logging.getLogger("FadeLive")
NAME = "MR1"
INDEX_TOKEN, VIX_TOKEN = "99926000", "99926017"
FIRST_READ_S, LAST_S, RETRY_S, CONFIRM_S = 4.0, 55.0, 4.0, 2.0       # seconds after the minute (exchange time)
CARRY_S = 5                                                          # an option price is carried at most 5 s, as in the test
OUT = PROJECT_ROOT / "data" / "fade_live"
COLS = ("day", "minute", "checked_at", "nifty", "strike", "expiry", "sessions_later", "ce", "pe", "move5", "size", "fast",
        "side", "action")
# Weekday exchange holidays still to come (the test counted real trading days to the expiry). Extend when NSE adds dates;
# a special weekend session before an expiry (such as Diwali) is not counted.
HOLIDAYS = frozenset({"2026-12-25", "2027-01-26"})
_FROZEN = json.loads(mr.FROZEN.read_text(encoding="utf-8"))
assert _FROZEN["winner"] == "V0+limit", "MR1 shows only the frozen winner"
_choose = mr.player(_FROZEN["winner"], _FROZEN["model"])
_st: Dict[str, Any] = {"day": None}


def _reset(day: str):
    _st.update(day=day, vix=None, vix_day=None, vix_try=0.0, done=-1, next_try=0.0, last_check=None, note=None)


# ─── the rule ───────────────────────────────────────────────────────────────────────────────────────────────────
def sessions_later(today: date, expiry: date) -> int:
    """Trading days after today up to and including the expiry."""
    n, d = 0, today + timedelta(days=1)
    while d <= expiry:
        n += d.weekday() < 5 and d.isoformat() not in HOLIDAYS
        d += timedelta(days=1)
    return n


def strike_of(price: float) -> int:
    return int(math.floor(price / 50 + 0.5)) * 50


def decide(px: np.ndarray, m: int, ce: float, pe: float, later: int) -> Dict[str, Any]:
    """The frozen rule at minute m. px[k] = official NIFTY close known k minutes after 09:15; nothing after m is used."""
    K = strike_of(px[m])
    p = np.full(r1.N_MIN + 1, np.nan)
    p[m - r1.RV_MIN:m + 1] = px[m - r1.RV_MIN:m + 1]
    book = {}
    for side, v in (("CE", ce), ("PE", pe)):
        a = np.full(r1.N_SEC, np.nan)
        a[m * 60 - 1] = v
        book[(K, side)] = {"close": a}
    s = nd.spread_over_trading_time(r1.states(p, book), later).get(m)
    if s is None or not (np.isfinite(s["mv5"]) and np.isfinite(s["ratio"])):
        return {"strike": K, "side": None, "why": "missing prices"}
    need = s["iv"] * math.sqrt(300)
    r = {"strike": K, "move5": float(s["mv5"]), "size": abs(s["mv5"]) / need, "fast": float(s["ratio"]),
         "expiry": later == 0, "side": None}
    if s["mv5"] == 0 or abs(s["mv5"]) < need:
        return {**r, "why": "no sharp move"}
    if _choose(r) != "fade":
        return {**r, "why": "sharp move, but not fast enough"}
    return {**r, "side": "PE" if s["mv5"] > 0 else "CE", "why": "signal"}


# ─── inputs ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _candles(token: str, interval: str, frm: str, to: str) -> List[list]:
    """One request to the free Angel history feed; one more only if the session had expired."""
    import requests
    from .angel_client import is_token_error
    from .live_data_feeder import _get_client
    for _ in range(2):
        client = _get_client()
        if client is None:
            return []
        r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/historical/v1/getCandleData", timeout=10,
                          headers=client.get_auth_headers(),
                          json={"exchange": "NSE", "symboltoken": token, "interval": interval, "fromdate": frm, "todate": to})
        if not is_token_error(r):
            return (r.json().get("data") or []) if r.status_code == 200 else []
        client.jwt_token = None
    return []


def minute_closes(day: str, bars: List[list]) -> np.ndarray:
    """px[m] from official 1-min bars [timestamp, o, h, l, c, v]: the bar labelled m-1 closes at m."""
    px = np.full(r1.N_MIN + 1, np.nan)
    for b in bars:
        ts = str(b[0])
        k = int(ts[11:13]) * 60 + int(ts[14:16]) - 555
        if ts[:10] == day and 0 <= k < r1.N_MIN:
            px[k + 1] = float(b[4])
    return px


def read_index(day: str, m: int) -> np.ndarray:
    end = datetime.fromisoformat(f"{day}T09:15:00") + timedelta(minutes=m)
    return minute_closes(day, _candles(INDEX_TOKEN, "ONE_MINUTE", f"{day} 09:15", end.strftime("%Y-%m-%d %H:%M")))


def pick_vix(bars: List[list], day: str, last_session: str) -> Optional[Tuple[str, float]]:
    """(date, close) of the last VIX close before `day`; None if it is older than the last NIFTY session we know."""
    b = [(str(x[0])[:10], float(x[4])) for x in bars if str(x[0])[:10] < day and x[4]]
    return max(b) if b and max(b)[0] >= last_session else None


def _last_session(day: str) -> str:
    from .scalp_engine import _rows
    r = _rows("SELECT MAX(substr(timestamp,1,10)) d FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE' "
              "AND timestamp<?", (day,))
    return (r[0]["d"] if r else None) or "9999"


def read_vix(day: str) -> Optional[Tuple[str, float]]:
    frm = (date.fromisoformat(day) - timedelta(days=15)).isoformat()
    return pick_vix(_candles(VIX_TOKEN, "ONE_DAY", f"{frm} 09:15", f"{day} 15:30"), day, _last_session(day))


def option_prices(rows, cols, expiry: str, K: int, end_ms: int) -> Tuple[float, float]:
    """Last CE and PE price before the minute ended, at most CARRY_S older than its last second."""
    i = {c: cols.index(c) for c in ("kind", "strike", "expiry", "ltp", "exch_ts_ms")}
    out = {"CE": (0, math.nan), "PE": (0, math.nan)}
    for r in rows:
        side, t = r[i["kind"]], r[i["exch_ts_ms"]]
        if side in out and t and r[i["ltp"]] and str(r[i["expiry"]]) == expiry and float(r[i["strike"]] or 0) == K:
            if end_ms - (CARRY_S + 1) * 1000 <= int(t) < end_ms and int(t) >= out[side][0]:
                out[side] = (int(t), float(r[i["ltp"]]))
    return out["CE"][1], out["PE"][1]


# ─── one pass ───────────────────────────────────────────────────────────────────────────────────────────────────
def _log(row: Dict[str, Any]):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{row['day']}.csv"
    new = not p.exists()
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def _blocked(se, day: str, end: datetime) -> Optional[str]:
    """One at a time, at most MAX_DAY a day, and no new trade in a minute that ended before the last exit."""
    mine = se._rows("SELECT status, closed_at FROM scalp_paper_trades WHERE source='PRACTICE' AND strategy=? "
                    "AND substr(opened_at,1,10)=?", (NAME, day))
    if any(t["status"] == "OPEN" for t in mine):
        return "signal skipped: a trade is already open"
    if len(mine) >= mr.MAX_DAY:
        return f"signal skipped: {mr.MAX_DAY} trades already today"
    if any(t["closed_at"] and datetime.fromisoformat(t["closed_at"]) > end for t in mine):
        return "signal skipped: the last trade had only just closed"
    return None


def _open(se, snap: Dict, d: Dict, expiry: str, end: datetime) -> str:
    o = next((x for x in snap.get("options") or [] if x.get("expiry") == expiry and x.get("type") == d["side"]
              and float(x.get("strike") or 0) == d["strike"] and x.get("token")), None)
    if o is None:
        return "signal not taken: contract not in the live feed"
    stop = mr.LOSS_RS / se.CFG["lot"]
    ask = float(o.get("best_ask") or 0)
    r = se.open_paper(o["token"], 1, stop_pts=stop if ask > stop + 0.05 else None, source="PRACTICE", strategy=NAME,
                      hold_min=mr.HOLD_S // 60,
                      note=f"NIFTY {d['move5']:+.1f} points in 5 min at {end:%H:%M}, {d['size']:.2f}x the expected move, "
                           f"speed {d['fast']:.2f}x: buy the opposite side")
    logger.info("MR1 signal %s %s %s -> %s", end.strftime("%H:%M"), d["side"], d["strike"], r)
    return f"BUY {d['side']} paper trade opened" if r.get("ok") else f"signal not taken: {r.get('error')}"


def step(now: Optional[datetime] = None):
    """Called about twice a second. Works at most once per minute."""
    from . import scalp_engine as se
    now = now or se._now()
    day = now.date().isoformat()
    if _st["day"] != day:
        _reset(day)
    if NAME not in se.PRACTICE or not se._in_window(now, "09:30", "14:51") or time.monotonic() < _st["next_try"]:
        return
    if _st["vix"] is None:
        if time.monotonic() - _st["vix_try"] < 30 and _st["vix_try"]:
            return
        _st["vix_try"] = time.monotonic()
        v = read_vix(day)
        if v is None:
            _st["note"] = "Waiting for the last India VIX close; no trade until it is known."
            return
        _st["vix_day"], _st["vix"], _st["note"] = v[0], v[1], None
        logger.info("MR1 day filter: India VIX %.2f on %s -> %s", v[1], v[0], "ACTIVE" if v[1] >= mr.VIX_MIN else "calm")
    if _st["vix"] < mr.VIX_MIN:
        return
    snap = se._stream().live_snapshot() if se._stream() else {}
    ix = snap.get("index") or {}
    if not (ix.get("live") and ix.get("exchange_time")):
        _st["note"] = "Live prices are missing right now; no trade."
        return
    clock = datetime.fromisoformat(ix["exchange_time"])               # the exchange's clock, not the laptop's
    start = datetime.fromisoformat(f"{day}T09:15:00")
    if clock < start:
        return
    m = int((clock - start).total_seconds() // 60)
    end = start + timedelta(minutes=m)
    into = (clock - end).total_seconds()
    if not r1.FROM_M <= m <= r1.TO_M or m <= _st["done"] or into < FIRST_READ_S:
        return
    row = {"day": day, "minute": end.strftime("%H:%M"), "checked_at": now.isoformat(timespec="seconds")}

    def finish(action: str):
        _st.update(done=m, last_check=row["minute"], note=None)
        _log({**row, "action": action})
        if row.get("side"):
            _st["last_signal"] = {"day": day, "time": row["minute"], "side": row["side"], "action": action}
    if into > LAST_S:
        return finish("missed: no complete prices in time")
    exps = sorted({o["expiry"] for o in snap.get("options") or [] if o.get("expiry") and o["expiry"] >= day})
    if not exps or (date.fromisoformat(exps[0]) - now.date()).days > 7:
        return finish("no weekly option in the live feed")
    later = sessions_later(now.date(), date.fromisoformat(exps[0]))
    from .flow_recorder import SEC_COLS, recent_rows

    def look(px):
        ce, pe = option_prices(recent_rows((now - timedelta(seconds=120)).replace(microsecond=0).isoformat()), SEC_COLS,
                               exps[0], strike_of(px[m]), int(end.timestamp() * 1000))
        d = decide(px, m, ce, pe, later)
        row.update({k: d.get(k) for k in ("strike", "move5", "size", "fast", "side")}, nifty=float(px[m]),
                   expiry=exps[0], sessions_later=later, ce=ce, pe=pe)
        return d
    px = read_index(day, m)
    if not np.isfinite(px[m]):
        _st["next_try"] = time.monotonic() + RETRY_S                  # the candle is not published yet
        return
    d = look(px)
    if d["side"] is None:
        return finish(d["why"])
    while True:                                                       # a signal needs the same candle twice
        time.sleep(CONFIRM_S)
        again = read_index(day, m)
        if (se._now() - now).total_seconds() + into > LAST_S:
            return finish("signal not taken: candle not confirmed in time")
        if np.isfinite(again[m]) and np.array_equal(again[m - r1.RV_MIN:m + 1], px[m - r1.RV_MIN:m + 1]):
            break
        if np.isfinite(again[m]):
            px = again
            d = look(px)
            if d["side"] is None:
                return finish("signal cancelled: the final candle was different")
    why = _blocked(se, day, end)
    return finish(why or _open(se, se._stream().live_snapshot(), d, exps[0], end))


def loop():
    """Own thread: a slow request here can never delay the exits, which run in the scalping loop."""
    last_err = 0.0
    while True:
        try:
            now = datetime.now()
            if now.weekday() < 5 and "09:30" <= now.strftime("%H:%M") <= "14:51":
                step(now)
                time.sleep(0.5)
            else:
                time.sleep(15)
        except Exception as e:
            if time.time() - last_err > 60:
                logger.warning("MR1 step error: %s", e, exc_info=True)
                last_err = time.time()
            _st["next_try"] = time.monotonic() + RETRY_S
            time.sleep(1)


def status(now: datetime) -> Dict[str, Any]:
    """Plain-language state for the page."""
    same = _st["day"] == now.date().isoformat()
    vix, note = (_st.get("vix"), _st.get("note")) if same else (None, None)
    if vix is not None and vix < mr.VIX_MIN:
        text = f"No trades today: calm market (India VIX closed at {vix:.2f}, the rule needs 13 or more)."
    elif note:
        text = note
    elif vix is None:
        text = "Checks start at 09:45 on market days."
    else:
        text = f"Active day (India VIX closed at {vix:.2f}). " + (
            f"Last check {_st['last_check']}." if _st.get("last_check") else "Checks start at 09:45.")
    sig = _st.get("last_signal")
    return {"text": text, "vix": vix, "active": vix is not None and vix >= mr.VIX_MIN,
            "last_check": _st.get("last_check") if same else None,
            "last_signal": sig if sig and sig["day"] == now.date().isoformat() else None}
