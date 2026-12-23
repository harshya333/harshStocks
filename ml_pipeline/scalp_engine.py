"""
NIFTY 50 Options SCALPING engine — independent of ATC
======================================================
Scope: NIFTY 50 index options, BUYING CE / PE only. Paper trading only — never places broker orders.

Separation from ATC (option_setups.py):
  * own table `scalp_paper_trades` (ATC uses `option_paper_trades`), own analytics, own validation gates
  * never reads or writes ATC signals / positions; shares only market-data infrastructure
    (tick stream for live index / VIX / option bid-ask, 1-minute candles in the DB, contract list)

Strategy status: NO scalping strategy is defined yet. `STRATEGIES` is empty on purpose — the engine shows
NO opportunity until a strategy has passed research -> backtest on real premiums -> paper validation
(SCALP_VALIDATION). It never invents entry/exit levels.

What works now (all from live data, every value carries its age):
  * market overview, descriptive momentum (numbers, not signals), live CE/PE board for ATM +/-2 strikes of
    the two nearest weekly expiries with bid/ask, spread, OI, volume, IV and Greeks
  * MANUAL paper trades you place yourself: filled at the live ASK, closed at the live BID, your own
    optional target / stop (premium points), forced exit 15:20; full transaction costs; MFE/MAE tracked
"""
import logging
import math
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import LOT_SIZE_NIFTY
from .db_manager import get_connection
from .option_pricing import b76, implied_vol, load_calibration

logger = logging.getLogger("ScalpEngine")

CFG = {
    "lot": LOT_SIZE_NIFTY,
    "max_tick_age_sec": 5.0,        # a quote older than this is never treated as live
    "max_bar_lag_min": 3,           # momentum needs a closed 1-min bar no older than this
    "entry_window": ("09:16", "15:15"),
    "force_exit": "15:20",
    "max_open_positions": 3,
    "max_lots": 20,
}
LATE_EXIT_SEC = 30.0                # a time exit this late means there was no live quote when it fell due

# Registry of scalping strategies that may show PAPER signals. EMPTY until one passes gate 2 (backtest).
STRATEGIES: Dict[str, Dict[str, Any]] = {}

# PRACTICE signals (user-approved 25 Nov 2026): VISIBLE paper-only signals from the best tested rule.
# 9 Dec 2026 (owner's decision, docs/SCALP_RESEARCH.md Part AM): the movement detector (trigger r2) is kept unchanged,
# but its direction is UNCERTAIN — NOT VALIDATED (after the trigger NIFTY continues only 47-50 % of the time over 2-20
# min, 261 sessions). A spec with "direction": "UNCERTAIN" therefore shows a MOVEMENT alert only: no BUY CE / BUY PE and
# no automatic paper trade. A direction may be wired in only after it passes unseen-data tests and ATM CE/PE profitability.
DIRECTION_UNCERTAIN = "UNCERTAIN — NOT VALIDATED"
PRACTICE: Dict[str, Dict[str, Any]] = {
    "P1": {"title": "Momentum burst detector (movement alert)", "trigger": "r2", "rv_filter": False,
           "window": ("09:30", "15:00"), "hold_min": 5, "target_pts": 10.0, "stop_pts": 10.0,
           "max_day": 10, "cooldown_min": 2, "direction": "UNCERTAIN",
           "rule": "3-min NIFTY move >= 2 x 1-min ATR with EMA 9/21 agreeing -> MOVEMENT DETECTED. "
                   f"Direction: {DIRECTION_UNCERTAIN}. No BUY CE / BUY PE is generated.",
           "evidence": "Following the burst lost money in testing (about -Rs 100-150 per lot per trade); after the trigger "
                       "NIFTY continues only 47-50 % of the time over 2-20 min (Part AM, 261 sessions)."},
    # 22 Dec 2026, the owner: "Yes, add it". The frozen MR-1 rule as visible PAPER signals; code in fade_live.py.
    "MR1": {"title": "Opposite side after a very fast move", "trigger": "mr1", "window": ("09:45", "14:50"),
            "hold_min": 20, "max_day": 4,
            "rule": "Active days only (last India VIX close 13 or more). After a sharp 5-min NIFTY move in a very fast "
                    "15 minutes, buy the opposite ATM option (nearest weekly). Out after 20 min, or once Rs 1,500 a lot "
                    "below cost.",
            "evidence": "NOT PROVEN. 44 trades on days already used to find the rule: +Rs 803 a lot after costs, 70 % "
                        "winners. The exam on 177 unseen days is still open (MR-1). Paper only."},
}

# P2 was SWITCHED OFF on 15 Dec 2026, about 17:10, on the owner's instruction ("Yes, remove it"). It was NOT VALIDATED
# and, as recorded by this engine, lost Rs 1,862.80 over 15 paper trades (10-15 Dec, 6 winners). The spec is kept
# here for the record and for the mechanism tests; p2_step does nothing while "P2" is not in PRACTICE. Part AH's
# forward test (day_memory.py, data/day_memory) is separate and keeps running.
RETIRED_PRACTICE: Dict[str, Dict[str, Any]] = {
    # 10 Dec 2026, about 02:00, the owner: "dashboard var udyachya market sathi paper trading sathi signal anun de fakt
    # baas". P2 shows the Day memory rule (Part AH, under forward test since 9 Dec) as PAPER practice signals. The
    # rule is imported unchanged from day_memory.py; this display does not touch Part AH's scoring. NOT VALIDATED.
    "P2": {"title": "Day memory (Part AH rule) — practice signal", "trigger": "day_memory",
           "window": ("09:20", "15:00"), "hold_min": 5, "target_pts": 20.0, "stop_pts": 7.5, "max_day": 10,
           "direction": "DAY_MEMORY",
           "rule": "Push = NIFTY moves >= 15 points in 60 s (checked every 5 s, pushes >= 5 min apart). At a push, look at "
                   "today's last 8 pushes in the same direction whose result is known: mostly went on (>= 60 %) -> "
                   "FOLLOW; mostly came back (<= 40 %) -> FADE; else no signal. Paper trade: ATM CE/PE at ask, "
                   "target +Rs 20, stop -Rs 7.5, time exit 5 min (Part AO's exits). Chop guard (10 Dec): no FOLLOW "
                   "when the last 30 min were sideways (efficiency < 0.20); no call at a new day high/low.",
           "evidence": "NOT VALIDATED. On 132 past Breeze days this rule lost Rs 1.26 per unit vs Rs 1.31 for a random "
                       "side (Part AI). Forward test since 9 Dec; first verdict about 22 Dec. Paper only."},
}

# Research candidates forward-tested SILENTLY on live bid/ask (source 'SHADOW'): never shown as a signal, never counted
# as the user's P&L. They exist to collect real weekly-premium evidence (only 5 sessions exist historically).
# H6B (momentum burst, 30-min hold, +/-20 %) was forward-tested silently 25 Nov 2026 and retired the same day: it had
# already FAILED out-of-sample (-3.1 pts/trade, 860 trades), so the silent test added no information. Its closed rows
# stay in scalp_paper_trades (source SHADOW) for the record. Empty registry = no shadow trades.
SHADOW: Dict[str, Dict[str, Any]] = {}

SCALP_VALIDATION = [
    {"stage": 1, "name": "Research", "rule": "Hypothesis written down before testing; uses only data known at the entry moment."},
    {"stage": 2, "name": "Backtest on REAL 1-min option premiums",
     "rule": ">= 200 trades incl. real spreads + all costs; positive in both halves; PF >= 1.2; beats random entries at the same times."},
    {"stage": 3, "name": "Paper trading with live bid/ask",
     "rule": ">= 100 strategy paper trades; expectancy > 0 after all costs; PF >= 1.2."},
    {"stage": 4, "name": "Validated", "rule": "Still paper-only until you decide otherwise. The app never places broker orders."},
]

_research_cache: Dict[str, Any] = {"at": 0.0, "data": None}


# ─── helpers ───────────────────────────────────────────────────────────────────
def clean(o):
    """NaN/inf -> None, numpy -> python (JSON-safe)."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def _f(x, nd=2):
    try:
        x = float(x)
        return round(x, nd) if math.isfinite(x) else None
    except Exception:
        return None


def _now() -> datetime:
    return datetime.now()


def _in_window(now: datetime, a: str, b: str) -> bool:
    hm = now.strftime("%H:%M")
    return now.weekday() < 5 and a <= hm <= b


def charges(entry: float, exit_: float, qty: int, day=None) -> Dict[str, float]:
    """Indian F&O option-buying charges (Rs) for one round trip; spread is already in the bid/ask fills.
    Dated rates (STT 0.15 % from 1 Apr 2026) live in `costs.py` (SCALP_RESEARCH Part BE amendment C)."""
    from . import costs
    return costs.charges(entry, exit_, qty, day)


def _stream():
    try:
        from . import tick_stream
        return tick_stream
    except Exception:
        return None


# ─── 1. market overview ───────────────────────────────────────────────────────
def market_overview(snap: Dict[str, Any]) -> Dict[str, Any]:
    idx, vix, fut = snap.get("index") or {}, snap.get("vix") or {}, snap.get("future") or {}
    live = bool(idx.get("live"))
    out = {"live": live, "freshness": "LIVE" if live else "STALE",
           "spot": idx.get("ltp"), "prev_close": idx.get("close"), "chg_pct": idx.get("chg_pct"),
           "chg_pts": _f(idx["ltp"] - idx["close"]) if idx.get("ltp") and idx.get("close") else None,
           "day_open": idx.get("open"), "day_high": idx.get("high"), "day_low": idx.get("low"),
           "exchange_time": idx.get("exchange_time"), "age_sec": idx.get("age_sec"),
           "vix": vix.get("ltp"), "vix_chg_pct": vix.get("chg_pct"), "vix_live": bool(vix.get("live")),
           "future_ltp": fut.get("ltp"), "future_live": bool(fut.get("live")),
           "basis": _f(fut["ltp"] - idx["ltp"]) if fut.get("ltp") and idx.get("ltp") else None}
    if not live:
        out["note"] = ("No live index tick (stream disconnected or market closed) — values shown are the last "
                       f"received ({idx.get('age_sec')} s old), NOT real-time." if idx else "No index data from the tick stream.")
    return out


# ─── 2. direction & momentum (descriptive numbers only) ───────────────────────
def _bars_today(table: str, symbol: str, tfs: List[str], day: date) -> pd.DataFrame:
    conn = get_connection()
    try:
        for tf in tfs:
            q = pd.read_sql(f"SELECT timestamp, open, high, low, close, volume FROM {table} WHERE symbol=? AND timeframe=? "
                            "AND timestamp >= ? ORDER BY timestamp", conn, params=(symbol, tf, str(day)))
            if len(q) >= 3:
                q["ts"] = pd.to_datetime(q["timestamp"])
                q["tf"] = tf
                return q
    finally:
        conn.close()
    return pd.DataFrame()


def momentum(snap: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    b = _bars_today("candles", "NIFTY", ["ONE_MINUTE_TICK", "ONE_MINUTE"], now.date())
    if b.empty:
        return {"available": False, "reason": "No 1-minute NIFTY bars for today yet."}
    last_bar_end = b["ts"].iloc[-1] + timedelta(minutes=1)
    lag_min = (now - last_bar_end).total_seconds() / 60.0
    fresh = lag_min <= CFG["max_bar_lag_min"]
    idx = snap.get("index") or {}
    px = float(idx["ltp"]) if idx.get("live") else float(b["close"].iloc[-1])
    c = b["close"].to_numpy(float)
    hi, lo = b["high"].to_numpy(float), b["low"].to_numpy(float)
    o0 = float(b["open"].iloc[0])
    atr = float(pd.Series(hi - lo).tail(14).mean())

    def ret(n):
        return _f(px - c[-n - 1]) if len(c) > n else None

    lr = np.diff(np.log(c[-31:])) if len(c) >= 6 else np.array([])
    rv30 = _f(np.std(lr) * math.sqrt(375 * 252) * 100, 1) if len(lr) >= 5 else None
    ema = lambda n: float(pd.Series(c).ewm(span=n, adjust=False).mean().iloc[-1])
    run = 0
    for i in range(len(c) - 1, 0, -1):
        s = np.sign(c[i] - c[i - 1])
        if s == 0 or (run and np.sign(run) != s):
            break
        run += int(s)
    rng = float(b["high"].max() - b["low"].min())
    out = {"available": True, "fresh": fresh, "bars": len(b), "source": b["tf"].iloc[0],
           "last_bar": str(b["ts"].iloc[-1])[11:16], "bar_lag_min": _f(lag_min, 1), "price": _f(px),
           "from_open_pts": _f(px - o0), "ret_1m_pts": ret(1), "ret_5m_pts": ret(5), "ret_15m_pts": ret(15),
           "ret_30m_pts": ret(30), "atr_1m_pts": _f(atr), "ema9_1m": _f(ema(9)), "ema21_1m": _f(ema(21)),
           "consecutive_1m_closes": run, "realised_vol_30m_pct": rv30,
           "day_range_pts": _f(rng), "pos_in_day_range_pct": _f((px - b["low"].min()) / rng * 100, 0) if rng > 0 else None}
    for k in ("ret_5m_pts", "ret_15m_pts"):
        if out.get(k) is not None and atr > 0:
            out[k.replace("_pts", "_atr")] = _f(out[k] / atr, 1)
    # futures VWAP (futures data used ONLY as an input; nothing but NIFTY options is traded)
    fb = _bars_today("futures_candles", "NIFTY_FUT", ["ONE_MINUTE_TICK"], now.date())
    fut = snap.get("future") or {}
    if not fb.empty and fb["volume"].sum() > 0 and fut.get("ltp"):
        tp = (fb["high"] + fb["low"] + fb["close"]) / 3
        vwap = float((tp * fb["volume"]).sum() / fb["volume"].sum())
        out["fut_vwap"] = _f(vwap)
        out["fut_vs_vwap_pts"] = _f(float(fut["ltp"]) - vwap)
    out["summary"] = ("Descriptive only — not a trade signal. "
                      f"From open {out['from_open_pts']:+.0f} pts; last 15 min {out['ret_15m_pts'] or 0:+.0f} pts; "
                      f"1-min ATR {atr:.1f} pts.")
    if not fresh:
        out["note"] = f"Latest closed 1-min bar is {lag_min:.0f} min old — momentum is NOT current."
    return out


# ─── 3-5. option board: strikes, expiries, premium, IV, Greeks, liquidity ─────
def _greeks(F, K, T, sig, cp):
    v = sig * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * v * v) / v
    pdf = math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi)
    from scipy.stats import norm
    return {"delta": round(norm.cdf(d1) if cp > 0 else norm.cdf(d1) - 1, 3),
            "gamma": round(pdf / (F * v), 5),
            "theta_day": round(-F * pdf * sig / (2 * math.sqrt(T)) / 365.0, 2),   # premium pts per calendar day
            "vega": round(F * pdf * math.sqrt(T) / 100.0, 2)}                     # pts per 1 vol point


BOARD_HALF_WIDTH = 100.0    # board shows ATM +/-2 (the stream records ATM +/-5 for research)


def option_board(snap: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    idx = snap.get("index") or {}
    spot_ = float(idx.get("ltp") or 0)
    opts = [o for o in (snap.get("options") or []) if o.get("expiry")
            and abs(float(o.get("strike") or 0) - round(spot_ / 50.0) * 50.0) <= BOARD_HALF_WIDTH]
    if not opts or not idx.get("ltp"):
        return {"available": False, "reason": "No live option quotes from the tick stream (stream down, market closed, "
                "or the ATM window has not been subscribed yet).", "expiries": [], "rows": []}
    spot = float(idx["ltp"])
    atm = round(spot / 50.0) * 50.0
    carry = float(load_calibration().get("carry_annual", 0.067))
    expiries = sorted({o["expiry"] for o in opts})
    rows, exp_info = [], []
    for e in expiries:
        ed = date.fromisoformat(e)
        T = max((datetime.combine(ed, datetime.min.time()) + timedelta(hours=15, minutes=30) - now).total_seconds(), 60) / (365 * 86400)
        grp = [o for o in opts if o["expiry"] == e]
        mid = lambda o: (o["best_bid"] + o["best_ask"]) / 2 if o.get("best_bid") and o.get("best_ask") else o.get("ltp")
        ce = next((o for o in grp if o["strike"] == atm and o["type"] == "CE" and o.get("live")), None)
        pe = next((o for o in grp if o["strike"] == atm and o["type"] == "PE" and o.get("live")), None)
        if ce and pe and mid(ce) and mid(pe):
            F, fsrc = atm + mid(ce) - mid(pe), "put-call parity (ATM)"
        else:
            F, fsrc = spot * math.exp(carry * max((ed - now.date()).days, 0) / 365.0), "spot x carry"
        exp_info.append({"expiry": e, "dte_days": (ed - now.date()).days, "is_expiry_day": ed == now.date(),
                         "forward": _f(F), "forward_source": fsrc})
        for o in grp:
            cp = 1 if o["type"] == "CE" else -1
            bid, ask = o.get("best_bid"), o.get("best_ask")
            m = mid(o)
            spread = _f(ask - bid) if bid and ask else None
            r = {"token": o.get("token"), "symbol": o["symbol"], "expiry": e, "strike": o["strike"], "type": o["type"],
                 "moneyness": int(round((o["strike"] - atm) / 50.0)) * cp * -1,   # +ITM / -OTM steps
                 "ltp": o.get("ltp"), "bid": bid, "ask": ask, "spread": spread,
                 "spread_pct": _f(spread / m * 100, 2) if spread is not None and m else None,
                 "oi": o.get("oi"), "volume": o.get("volume"), "chg_pct": o.get("chg_pct"),
                 "age_sec": o.get("age_sec"), "live": bool(o.get("live")) and _age_ok(o)}
            if m and m > 0.5:
                iv = float(implied_vol(m, F, o["strike"], T, cp))
                if math.isfinite(iv):
                    r["iv_pct"] = round(iv * 100, 2)
                    r.update(_greeks(F, o["strike"], T, iv, cp))
            if spread is not None and r["spread_pct"] is not None:
                r["liquidity"] = "TIGHT" if r["spread_pct"] <= 0.3 else ("OK" if r["spread_pct"] <= 1.0 else "WIDE")
            if ask:
                q = CFG["lot"]
                r["breakeven_exit_bid"] = _f(ask + charges(ask, ask, q)["total"] / q)   # bid needed to net 0 (1 lot)
            rows.append(r)
    rows.sort(key=lambda r: (r["expiry"], r["strike"], r["type"]))
    return {"available": True, "spot": spot, "atm": atm, "expiries": exp_info, "rows": rows,
            "iv_convention": "calendar time to 15:30 on expiry (like broker option chains)",
            "liquidity_note": "TIGHT <= 0.3 % spread, OK <= 1 %, WIDE > 1 % of mid — descriptive, not a signal."}


# ─── strategy status & opportunities ──────────────────────────────────────────
def _research_data() -> Dict[str, Any]:
    if _research_cache["data"] is None or time.time() - _research_cache["at"] > 3600:
        d = {}
        try:
            conn = get_connection()
            # One query per value: MIN / MAX come straight from the timestamp index. All three in one statement read
            # the whole 3.3 M-row table (16 s on a cold cache: the details page gave up waiting, 21 Dec 2026).
            lo, hi, n = (conn.execute(f"SELECT {x} FROM option_candles").fetchone()[0]
                         for x in ("MIN(timestamp)", "MAX(timestamp)", "COUNT(*)"))
            r = (str(lo)[:10] if lo else None, str(hi)[:10] if hi else None, n)
            conn.close()
            d = {"real_1min_option_candles": r[2], "from": r[0], "to": r[1]}
        except Exception as e:
            d = {"error": str(e)[:100]}
        _research_cache.update(at=time.time(), data=d)
    return _research_cache["data"]


def _research_block(path, label: str) -> Optional[Dict[str, Any]]:
    import json
    if not path.exists():
        return None
    try:
        r = json.loads(path.read_text())
    except Exception:
        return None
    rows = []
    for k, v in (r.get("hypotheses") or {}).items():
        real = v.get("real") or {}
        model = v.get("model_250d") or {}
        passed = bool((v.get("verdict") or {}).get("pass"))
        neg = (real.get("exp_pts") is None or real.get("exp_pts", 0) <= 0
               or (model.get("n") and (model.get("exp_pts") or 0) <= 0))
        rows.append({"id": k, "title": v.get("title"), "n": real.get("n"), "exp_pts": real.get("exp_pts"),
                     "rs_per_lot": real.get("rs_per_lot"), "pf": real.get("pf"), "win_pct": real.get("win_pct"),
                     "pess_exp_pts": (v.get("real_pessimistic_hs1") or {}).get("exp_pts"),
                     "p": v.get("perm_p_side", v.get("perm_p_time")),
                     "model_n": model.get("n"), "model_exp_pts": model.get("exp_pts"),
                     "passed": passed, "status": "PASS" if passed else ("FAIL" if neg else "NOT PROVEN"),
                     "failed_checks": [c for c, ok in ((v.get("verdict") or {}).get("checks") or {}).items() if not ok]})
    return {"label": label, "generated_at": r.get("generated_at"), "days": r.get("real_days"), "n_days": r.get("n_real_days"),
            "random_baseline_exp_pts": (r.get("random_baseline") or {}).get("exp_pts_mean"),
            "passed": r.get("passed") or [], "rows": rows}


def _round2_block(path) -> Optional[Dict[str, Any]]:
    import json
    if not path.exists():
        return None
    try:
        r = json.loads(path.read_text())
    except Exception:
        return None
    rows = []
    for k, v in (r.get("variants") or {}).items():
        m = v.get("model_oos") or {}
        rows.append({"id": k, "title": ("Burst + vol filter" if v.get("rv_filter") else "Momentum burst") + " 30-min"
                     + (", +20 % target" if v.get("target") else ""),
                     "n": m.get("n"), "exp_pts": m.get("exp_pts"), "rs_per_lot": m.get("rs_per_lot"), "pf": m.get("pf"),
                     "win_pct": m.get("win_pct"), "pess_exp_pts": (v.get("model_oos_hs1") or {}).get("exp_pts"),
                     "p": v.get("perm_p_side"), "model_n": (v.get("real_D1") or {}).get("n"),
                     "model_exp_pts": (v.get("real_D1") or {}).get("exp_pts"), "passed": bool(v.get("pass")),
                     "status": "PASS" if v.get("pass") else ("FAIL" if (m.get("exp_pts") or 0) <= 0 else "NOT PROVEN"),
                     "failed_checks": [c for c, ok in (v.get("checks") or {}).items() if not ok]})
    return {"label": "Round 2 — out-of-sample 220 days (model-priced); right column = real D1", "generated_at": r.get("generated_at"),
            "days": r.get("oos_days"), "n_days": r.get("n_oos_days"), "random_baseline_exp_pts": None,
            "passed": r.get("passed") or [], "rows": rows, "round2": True}


_rr_cache: Dict[str, Any] = {"at": 0.0, "v": None}


def research_results() -> Optional[Dict[str, Any]]:
    """Latest pre-registered scalping backtests (cached 60 s; the page polls every second)."""
    if _rr_cache["v"] is not None and time.time() - _rr_cache["at"] < 60:
        return _rr_cache["v"]
    v = _research_results()
    _rr_cache.update(at=time.time(), v=v)
    return v


def _research_results() -> Optional[Dict[str, Any]]:
    from .config import MODELS_DIR
    blocks = [b for b in (
        _research_block(MODELS_DIR / "scalp_research.json", "Pre-registered: nearest weekly (real premiums)"),
        _research_block(MODELS_DIR / "scalp_research_D1.json", "D1 supporting: nearest expiry with real data")) if b]
    if not blocks:
        return None
    r2 = _round2_block(MODELS_DIR / "scalp_research_round2.json")
    n_tested = len(blocks[0]["rows"]) + (len(r2["rows"]) if r2 else 0)
    passed = list(blocks[0]["passed"]) + (r2["passed"] if r2 else [])
    if len(blocks) == 2:      # the 250-day model test belongs to the hypothesis, not to one data set
        prim = {r["id"]: r for r in blocks[0]["rows"]}
        for r in blocks[1]["rows"]:
            pr = prim.get(r["id"]) or {}
            if pr.get("model_n") and not r.get("model_n"):
                r["model_n"], r["model_exp_pts"] = pr["model_n"], pr["model_exp_pts"]
                if not r["passed"] and (r["model_exp_pts"] or 0) <= 0:
                    r["status"] = "FAIL"
    if r2:
        blocks.append(r2)
    return {"blocks": blocks, "passed": passed, "n_tested": n_tested, "doc": "docs/SCALP_RESEARCH.md"}


def strategy_status() -> Dict[str, Any]:
    rr = research_results()
    if not STRATEGIES:
        if rr is None:
            return {"active_strategy": None, "stage": 1, "stage_name": "Research — not started",
                    "message": "No scalping strategy exists yet. Nothing has been backtested, so the engine produces NO "
                               "CE/PE trades. Strategy research is the next step and must pass every gate below first.",
                    "gates": SCALP_VALIDATION, "research_data": _research_data(), "research": None}
        n_pass = len(rr["passed"])
        return {"active_strategy": None, "stage": 2,
                "stage_name": f"Backtest — {rr['n_tested']} pre-registered ideas tested, {n_pass} passed",
                "message": ("No idea passed the backtest gate, so the engine still produces NO CE/PE trades. "
                            "New ideas must be pre-registered and tested on fresh data." if n_pass == 0 else
                            "A passing idea still needs to be registered and paper-traded (gate 3) before any signal is shown."),
                "gates": SCALP_VALIDATION, "research_data": _research_data(), "research": rr}
    return {"active_strategy": list(STRATEGIES), "gates": SCALP_VALIDATION, "research_data": _research_data(),
            "research": rr}


def opportunities(market: Dict[str, Any]) -> Dict[str, Any]:
    if not market.get("live"):
        return {"status": "NO_DATA", "items": [], "reason": "Market data is not live — no opportunity can be assessed."}
    if not STRATEGIES:
        return {"status": "NO_OPPORTUNITY", "items": [],
                "reason": "No validated scalping strategy — the engine never shows a CE/PE trade without tested rules."}
    return {"status": "NO_OPPORTUNITY", "items": [], "reason": "No strategy conditions met right now."}


# ─── paper trading (separate table, MANUAL or STRATEGY source) ────────────────
def init_table():
    conn = get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS scalp_paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, strategy TEXT, symbol TEXT, token TEXT,
        expiry TEXT, strike REAL, side TEXT, lots INTEGER, qty INTEGER,
        opened_at TEXT, entry_price REAL, entry_bid REAL, entry_ask REAL, entry_spot REAL,
        target_price REAL, stop_price REAL, note TEXT, status TEXT,
        closed_at TEXT, exit_price REAL, exit_reason TEXT,
        last_bid REAL, last_seen TEXT, max_bid REAL, min_bid REAL,
        costs_rs REAL, gross_rs REAL, net_rs REAL, net_pts REAL)""")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(scalp_paper_trades)").fetchall()]
    if "exit_by" not in cols:
        conn.execute("ALTER TABLE scalp_paper_trades ADD COLUMN exit_by TEXT")
    conn.commit()
    conn.close()


def _rows(sql: str, params=()) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        cur = conn.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()


def _age_ok(q: Dict[str, Any]) -> bool:
    """Tick age inside the limit. An age of exactly 0.0 s is the freshest quote (`age or 99` treated it as stale)."""
    a = q.get("age_sec")
    return a is not None and a <= CFG["max_tick_age_sec"]


def _live_quote(token: str) -> Optional[Dict[str, Any]]:
    ts = _stream()
    q = ts.option_tick(token) if ts else None
    if not q:
        return None
    q["fresh"] = bool(q.get("live")) and _age_ok(q)
    return q


def open_paper(token: str, lots: int, target_pts: Optional[float] = None, stop_pts: Optional[float] = None,
               note: str = "", source: str = "MANUAL", strategy: Optional[str] = None,
               target_frac: Optional[float] = None, stop_frac: Optional[float] = None,
               hold_min: Optional[int] = None) -> Dict[str, Any]:
    now = _now()
    if source == "STRATEGY" and (strategy not in STRATEGIES):
        return {"ok": False, "error": "Unknown or unvalidated strategy — refused."}
    if source == "SHADOW" and (strategy not in SHADOW):
        return {"ok": False, "error": "Unknown research candidate — refused."}
    if source == "PRACTICE" and (strategy not in PRACTICE):
        return {"ok": False, "error": "Unknown practice rule — refused."}
    if source == "ORDERFLOW":                       # Part U3: only when the model passed AND the owner switched it on
        from .orderflow_live import signals_allowed
        if not signals_allowed():
            return {"ok": False, "error": "Order-flow signals are not enabled (model not passed or owner switch off)."}
    if source not in ("MANUAL", "STRATEGY", "SHADOW", "PRACTICE", "ORDERFLOW"):
        return {"ok": False, "error": "Unknown source — refused."}
    if not _in_window(now, *CFG["entry_window"]):
        return {"ok": False, "error": f"Paper entries only {CFG['entry_window'][0]}–{CFG['entry_window'][1]} on weekdays."}
    lots = int(lots or 0)
    if not 1 <= lots <= CFG["max_lots"]:
        return {"ok": False, "error": f"Lots must be 1–{CFG['max_lots']}."}
    if source != "SHADOW" and len(_rows("SELECT id FROM scalp_paper_trades WHERE status='OPEN' AND source!='SHADOW'")) \
            >= CFG["max_open_positions"]:
        return {"ok": False, "error": f"Max {CFG['max_open_positions']} open scalping paper positions."}
    q = _live_quote(token)
    if not q or not q["fresh"]:
        return {"ok": False, "error": "No LIVE quote for this contract (older than "
                f"{CFG['max_tick_age_sec']:.0f} s) — refused; the app never fills on stale prices."}
    if not q.get("best_ask") or not q.get("best_bid"):
        return {"ok": False, "error": "No bid/ask depth for this contract right now — refused."}
    if q.get("type") not in ("CE", "PE") or "NIFTY" not in str(q.get("symbol", "")):
        return {"ok": False, "error": "Only NIFTY 50 CE/PE contracts can be paper traded here."}
    ask, bid = float(q["best_ask"]), float(q["best_bid"])
    tgt = _f(ask + float(target_pts)) if target_pts else (_f(ask * (1 + target_frac)) if target_frac else None)
    stp = _f(ask - float(stop_pts)) if stop_pts else (_f(ask * (1 - stop_frac)) if stop_frac else None)
    exit_by = (now + timedelta(minutes=int(hold_min))).isoformat(timespec="seconds") if hold_min else None
    if stp is not None and stp <= 0:
        return {"ok": False, "error": "Stop is below zero premium."}
    spot = ((_stream().live_snapshot() or {}).get("index") or {}).get("ltp") if _stream() else None
    conn = get_connection()
    cur = conn.execute("""INSERT INTO scalp_paper_trades (source, strategy, symbol, token, expiry, strike, side, lots, qty,
        opened_at, entry_price, entry_bid, entry_ask, entry_spot, target_price, stop_price, note, status, last_bid, last_seen,
        max_bid, min_bid, exit_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'OPEN',?,?,?,?,?)""",
                       (source, strategy, q["symbol"], str(token), q.get("expiry"), q.get("strike"), q["type"], lots,
                        lots * CFG["lot"], now.isoformat(timespec="seconds"), ask, bid, ask, spot, tgt, stp, note[:200],
                        bid, now.isoformat(timespec="seconds"), bid, bid, exit_by))
    conn.commit()
    tid = cur.lastrowid
    conn.close()
    if _stream():
        _stream().watch(token, {"symbol": q["symbol"], "strike": q.get("strike"), "type": q["type"],
                                "token": str(token), "expiry": q.get("expiry")})
    logger.info("SCALP %s OPEN #%s %s x%d @ ask %.2f (%s)", source, tid, q["symbol"], lots, ask, strategy or "-")
    return {"ok": True, "id": tid, "fill": ask, "bid_at_entry": bid, "symbol": q["symbol"], "target": tgt, "stop": stp,
            "exit_by": exit_by}


def _close(t: Dict[str, Any], price: float, reason: str, now: datetime):
    qty = int(t["qty"])
    ch = charges(float(t["entry_price"]), price, qty)
    gross = (price - float(t["entry_price"])) * qty
    net = gross - ch["total"]
    conn = get_connection()
    conn.execute("""UPDATE scalp_paper_trades SET status='CLOSED', closed_at=?, exit_price=?, exit_reason=?, costs_rs=?,
                    gross_rs=?, net_rs=?, net_pts=? WHERE id=? AND status='OPEN'""",
                 (now.isoformat(timespec="seconds"), price, reason, ch["total"], round(gross, 2), round(net, 2),
                  round(net / qty, 2), t["id"]))
    conn.commit()
    conn.close()
    if _stream() and not _rows("SELECT id FROM scalp_paper_trades WHERE status='OPEN' AND token=?", (t["token"],)):
        _stream().unwatch(t["token"])
    logger.info("SCALP paper CLOSE #%s @ %.2f (%s) net Rs %.0f", t["id"], price, reason, net)


def close_paper(trade_id: int, reason: str = "MANUAL") -> Dict[str, Any]:
    t = _rows("SELECT * FROM scalp_paper_trades WHERE id=? AND status='OPEN'", (int(trade_id),))
    if not t:
        return {"ok": False, "error": "No open scalping paper trade with that id."}
    t = t[0]
    q = _live_quote(t["token"])
    if not q or not q["fresh"] or not q.get("best_bid"):
        return {"ok": False, "error": "No LIVE bid for this contract — cannot close at a real price right now. "
                                      "It will be force-closed at 15:20 if still open."}
    _close(t, float(q["best_bid"]), reason, _now())
    return {"ok": True, "id": t["id"], "exit": float(q["best_bid"])}


def monitor_step(now: Optional[datetime] = None):
    """Called every ~1 s: track bid, MFE/MAE, user target / stop, forced 15:20 exit. Live bids only."""
    now = now or _now()
    open_ = _rows("SELECT * FROM scalp_paper_trades WHERE status='OPEN'")
    for t in open_:
        q = _live_quote(t["token"])
        if _stream() and t["token"] and q is None:
            _stream().watch(t["token"], {"symbol": t["symbol"], "strike": t["strike"], "type": t["side"],
                                         "token": t["token"], "expiry": t["expiry"]})
        if q and q["fresh"] and q.get("best_bid"):
            bid = float(q["best_bid"])
            conn = get_connection()
            conn.execute("UPDATE scalp_paper_trades SET last_bid=?, last_seen=?, max_bid=MAX(COALESCE(max_bid,?),?), "
                         "min_bid=MIN(COALESCE(min_bid,?),?) WHERE id=?",
                         (bid, now.isoformat(timespec="seconds"), bid, bid, bid, bid, t["id"]))
            conn.commit()
            conn.close()
            # A5 audit B1 (16 Dec 2026): if the time exit fell due while there was no live quote (feed / laptop
            # outage), close at the first live bid as a LATE time exit, before stop / target can fire. Before this,
            # trade #38 (1 Dec, exit_by 14:18) was booked as a TARGET at 14:43 after a 27-minute standby.
            if t.get("exit_by") and (now - datetime.fromisoformat(t["exit_by"])).total_seconds() > LATE_EXIT_SEC:
                _close(t, bid, f"TIME LATE ({t['exit_by'][11:16]}, no live quote until {now:%H:%M:%S})", now)
                continue
            if t["stop_price"] and bid <= float(t["stop_price"]):
                _close(t, bid, "STOP (your level)" if t["source"] == "MANUAL" else "STOP", now); continue
            if t["target_price"] and bid >= float(t["target_price"]):
                _close(t, bid, "TARGET (your level)" if t["source"] == "MANUAL" else "TARGET", now); continue
            if t.get("exit_by") and now.isoformat(timespec="seconds") >= t["exit_by"]:
                _close(t, bid, f"TIME ({t['exit_by'][11:16]})", now); continue
        if now.strftime("%H:%M") >= CFG["force_exit"] or now.date() > date.fromisoformat(t["opened_at"][:10]):
            if q and q["fresh"] and q.get("best_bid"):
                _close(t, float(q["best_bid"]), f"TIME {CFG['force_exit']}", now)
            elif t.get("last_bid"):
                _close(t, float(t["last_bid"]), f"TIME {CFG['force_exit']} (last live bid at {str(t.get('last_seen'))[11:19]})", now)


def positions() -> List[Dict[str, Any]]:
    out = []
    for t in _rows("SELECT * FROM scalp_paper_trades WHERE status='OPEN' AND source!='SHADOW' ORDER BY id"):
        q = _live_quote(t["token"])
        fresh = bool(q and q["fresh"] and q.get("best_bid"))
        bid = float(q["best_bid"]) if fresh else (t.get("last_bid") or None)
        r = {**t, "bid_now": bid, "ask_now": q.get("best_ask") if q else None, "quote_live": fresh,
             "quote_age_sec": q.get("age_sec") if q else None}
        if bid is not None:
            ch = charges(float(t["entry_price"]), bid, int(t["qty"]))
            r["unrealized_gross_rs"] = round((bid - float(t["entry_price"])) * t["qty"], 2)
            r["unrealized_net_rs"] = round(r["unrealized_gross_rs"] - ch["total"], 2)
            r["unrealized_pts"] = round(bid - float(t["entry_price"]), 2)
        out.append(r)
    return out


def trades(limit: int = 100, source: Optional[str] = None) -> List[Dict[str, Any]]:
    if source:
        return _rows("SELECT * FROM scalp_paper_trades WHERE status='CLOSED' AND source=? ORDER BY id DESC LIMIT ?",
                     (source, int(limit)))
    return _rows("SELECT * FROM scalp_paper_trades WHERE status='CLOSED' AND source!='SHADOW' ORDER BY id DESC LIMIT ?",
                 (int(limit),))


def _net_at_current_charges(rows: List[Dict[str, Any]]) -> Optional[float]:
    """Net of closed rows with each row's charges recomputed at the dated rates of its close day. Rows closed before
    the 14 Dec 2026 fix were stored with STT 0.10 % (amendment C); stored rows are never rewritten."""
    tot = 0.0
    for r in rows:
        if r.get("exit_price") is None or r.get("entry_price") is None or r.get("gross_rs") is None:
            continue
        tot += float(r["gross_rs"]) - charges(float(r["entry_price"]), float(r["exit_price"]), int(r["qty"]),
                                              str(r.get("closed_at") or "")[:10] or None)["total"]
    return round(tot, 2)


def _metrics(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {"n": 0}
    rows = sorted(rows, key=lambda r: r["id"])
    net = np.array([r["net_rs"] or 0.0 for r in rows], float)
    pts = np.array([r["net_pts"] or 0.0 for r in rows], float)
    w, l = net[net > 0], net[net <= 0]
    eq = np.cumsum(net)
    dd = float(np.max(np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]))
    hold = [(datetime.fromisoformat(r["closed_at"]) - datetime.fromisoformat(r["opened_at"])).total_seconds() / 60
            for r in rows if r.get("closed_at") and r.get("opened_at")]
    mfe = [(r["max_bid"] or r["entry_price"]) - r["entry_price"] for r in rows]
    mae = [r["entry_price"] - (r["min_bid"] or r["entry_price"]) for r in rows]
    return {"n": len(rows), "wins": int(len(w)), "win_pct": round(100 * len(w) / len(rows), 1),
            "net_rs": round(float(net.sum()), 2), "gross_rs": round(float(sum(r["gross_rs"] or 0 for r in rows)), 2),
            "net_rs_current_charges": _net_at_current_charges(rows),
            "costs_rs": round(float(sum(r["costs_rs"] or 0 for r in rows)), 2),
            "avg_net_rs": round(float(net.mean()), 2), "avg_net_pts": round(float(pts.mean()), 2),
            "avg_win_rs": round(float(w.mean()), 2) if len(w) else None,
            "avg_loss_rs": round(float(l.mean()), 2) if len(l) else None,
            "profit_factor": round(float(w.sum() / -l.sum()), 2) if l.sum() < 0 else None,
            "max_drawdown_rs": round(dd, 2), "best_rs": round(float(net.max()), 2), "worst_rs": round(float(net.min()), 2),
            "avg_hold_min": round(float(np.mean(hold)), 1) if hold else None,
            "avg_mfe_pts": round(float(np.mean(mfe)), 2), "avg_mae_pts": round(float(np.mean(mae)), 2),
            "by_side": {s: {"n": sum(1 for r in rows if r["side"] == s),
                            "net_rs": round(sum(r["net_rs"] or 0 for r in rows if r["side"] == s), 2)} for s in ("CE", "PE")},
            "equity_rs": [round(float(x), 2) for x in eq[-200:]]}


def analytics() -> Dict[str, Any]:
    allc = trades(limit=100000)
    today = _now().date().isoformat()
    strat = [r for r in allc if r["source"] == "STRATEGY"]
    paper_gate = SCALP_VALIDATION[2]
    shadow_all = trades(limit=100000, source="SHADOW")
    shadow = {k: _metrics([r for r in shadow_all if r["strategy"] == k]) for k in SHADOW}
    return {"strategy": _metrics(strat), "manual": _metrics([r for r in allc if r["source"] == "MANUAL"]),
            "shadow_forward_tests": shadow,
            "practice": _metrics([r for r in allc if r["source"] == "PRACTICE"]),
            "today_realized_rs": round(sum(r["net_rs"] or 0 for r in allc if str(r["closed_at"])[:10] == today), 2),
            "validation": {"strategy_paper_trades": len(strat), "required": 100, "gate": paper_gate["rule"],
                           "note": "Only STRATEGY trades count toward validation. Your MANUAL paper trades are kept separate."}}


def overview() -> Dict[str, Any]:
    now = _now()
    ts = _stream()
    snap = ts.live_snapshot() if ts else {}
    st = ts.status() if ts else {}
    mk = market_overview(snap)
    pos = positions()
    unreal = round(sum(p.get("unrealized_net_rs") or 0 for p in pos), 2)
    today = now.date().isoformat()
    realized = round(sum(r["net_rs"] or 0 for r in trades(limit=1000) if str(r["closed_at"])[:10] == today), 2)
    return {"server_time": now.isoformat(timespec="seconds"), "scope": "NIFTY 50 options — CE/PE buying only — PAPER",
            "stream": {k: st.get(k) for k in ("connected", "seconds_since_last_message", "market_window", "reconnects")},
            "market": mk, "momentum": momentum(snap, now), "board": option_board(snap, now),
            "strategy": strategy_status(), "opportunities": opportunities(mk),
            "positions": pos, "pnl_today": {"realized_rs": realized, "unrealized_rs": unreal, "total_rs": round(realized + unreal, 2)},
            "config": {k: CFG[k] for k in ("lot", "entry_window", "force_exit", "max_open_positions", "max_lots", "max_tick_age_sec")}}


# ─── live strategy runner (STRATEGY = visible PAPER signals, SHADOW = silent forward test) ─────────────────────
_last_eval_minute: Dict[str, Any] = {"ts": None}
_last_signal: Dict[str, Dict[str, Any]] = {}
_movement: Dict[str, Any] = {"day": None, "count": 0, "last": None}       # movement alerts (direction UNCERTAIN)
MOVEMENT_SHOW_SEC = 300                                                   # an alert stays on the page for 5 minutes


def record_movement(name: str, bar: datetime, side: str, points: float, spot: float, now: datetime) -> Dict[str, Any]:
    """A detector trigger whose direction is not validated: remembered and shown, never traded."""
    if _movement["day"] != now.date().isoformat():
        _movement.update({"day": now.date().isoformat(), "count": 0, "last": None})
    _movement["count"] += 1
    _movement["last"] = {"rule": name, "bar": bar.strftime("%H:%M"), "bar_close": (bar + timedelta(minutes=1)).isoformat(),
                         "burst": "UP" if side == "CE" else "DOWN", "points": round(float(points), 2),
                         "spot": round(float(spot), 2), "atm": round(spot / 50.0) * 50.0,
                         "direction": DIRECTION_UNCERTAIN, "time": now.isoformat(timespec="seconds")}
    return _movement["last"]


def current_movement(now: datetime) -> Optional[Dict[str, Any]]:
    m = _movement.get("last")
    if not m or _movement["day"] != now.date().isoformat():
        return None
    age = (now - datetime.fromisoformat(m["bar_close"])).total_seconds()
    return {**m, "age_sec": round(age)} if 0 <= age <= MOVEMENT_SHOW_SEC else None


def _choose_contract(snap: Dict[str, Any], strike: float, side: str, today: date) -> Optional[Dict[str, Any]]:
    """ATM of the nearest weekly; on expiry day the next weekly (same rule as the research)."""
    opts = [o for o in (snap.get("options") or []) if o.get("expiry") and o.get("token")]
    exps = sorted({o["expiry"] for o in opts})
    if not exps:
        return None
    e = exps[1] if exps[0] == today.isoformat() and len(exps) > 1 else exps[0]
    return next((o for o in opts if o["expiry"] == e and o["strike"] == strike and o["type"] == side), None)


def strategy_step(now: Optional[datetime] = None):
    """Runs once per newly closed 1-min tick bar: evaluate STRATEGY and SHADOW triggers, open paper trades at live ask."""
    now = now or _now()
    if not _in_window(now, "09:30", "15:01") or (not STRATEGIES and not SHADOW and not PRACTICE):
        return
    b = _bars_today("candles", "NIFTY", ["ONE_MINUTE_TICK"], now.date())
    if b.empty or len(b) < 15:
        return
    last = b["ts"].iloc[-1]
    if _last_eval_minute["ts"] == last:
        return
    lag = (now - (last + timedelta(minutes=1))).total_seconds()
    if lag < 0:
        _last_eval_minute["pending_lag_sec"] = round(lag, 1)       # kept apart from the evaluated bar's own lag
        # A5 audit B2 (16 Dec 2026): the bar is flushed on exchange time; with the PC clock behind it, the bar
        # looks "not yet closed" for a few seconds. Do NOT mark it evaluated: re-check on the next pass. (Before,
        # it was marked first and then skipped, so P1 was blind all day on 7 sessions with a lagging PC clock.)
        return
    _last_eval_minute["ts"] = last
    _last_eval_minute["lag_sec"], _last_eval_minute["pending_lag_sec"] = round(lag, 1), None
    _last_eval_minute["at"] = now.isoformat(timespec="seconds")
    if lag > 50:                                      # only act on the bar that has just closed
        return
    if (b["ts"].iloc[-1] - b["ts"].iloc[-4]) != timedelta(minutes=3):
        # The trigger compares this close with the close 3 bars back. After an outage those bars are not 3 minutes
        # apart (16 Dec 2026: 14:24 -> 14:44), so the "burst" would be the move made during the gap.
        logger.info("bar %s skipped: a gap in the last 4 one-minute bars", last.strftime("%H:%M"))
        return
    from .scalp_research import r2_trigger
    g = b.reset_index(drop=True)
    c = g["close"].to_numpy(float)
    atr = (g["high"] - g["low"]).rolling(14, min_periods=5).mean().to_numpy(float)
    e9 = g["close"].ewm(span=9, adjust=False).mean().to_numpy(float)
    e21 = g["close"].ewm(span=21, adjust=False).mean().to_numpy(float)
    hm = last.strftime("%H:%M")
    snap = _stream().live_snapshot() if _stream() else {}
    if not (snap.get("index") or {}).get("live"):
        return
    for src, reg in (("STRATEGY", STRATEGIES), ("PRACTICE", PRACTICE), ("SHADOW", SHADOW)):
        for name, spec in reg.items():
            if not (spec["window"][0] <= hm <= spec["window"][1]) or spec.get("trigger") != "r2":
                continue
            side = r2_trigger(c, atr, e9, e21, None, None, len(c) - 1)
            if not side:
                continue
            if spec.get("direction") == "UNCERTAIN":           # movement alert only: no BUY, no paper trade
                m = record_movement(name, last, side, c[-1] - c[-4], c[-1], now)
                _last_signal[name] = {"source": src, "time": now.isoformat(timespec="seconds"), "bar": hm, "side": None,
                                      "strike": m["atm"], "result": {"ok": True, "movement": m["burst"]}}
                logger.info("%s %s movement %s burst %s (direction %s)", src, name, hm, m["burst"], DIRECTION_UNCERTAIN)
                continue
            mine = _rows("SELECT * FROM scalp_paper_trades WHERE source=? AND strategy=? AND substr(opened_at,1,10)=?",
                         (src, name, now.date().isoformat()))
            if any(t["status"] == "OPEN" for t in mine) or len(mine) >= spec["max_day"]:
                continue
            closed = [t for t in mine if t.get("closed_at")]
            if closed and (now - datetime.fromisoformat(max(t["closed_at"] for t in closed))).total_seconds() < spec["cooldown_min"] * 60:
                continue
            K = round(float(c[-1]) / 50.0) * 50.0
            o = _choose_contract(snap, K, side, now.date())
            if o is None:
                logger.info("%s %s trigger %s %s but contract %s not streamed", src, name, hm, side, K)
                continue
            r = open_paper(o["token"], 1, target_pts=spec.get("target_pts"), stop_pts=spec.get("stop_pts"),
                           source=src, strategy=name, target_frac=spec.get("target_frac"),
                           stop_frac=spec.get("stop_frac"), hold_min=spec.get("hold_min"),
                           note=f"signal {hm} {side} burst")
            _last_signal[name] = {"source": src, "time": now.isoformat(timespec="seconds"), "bar": hm, "side": side,
                                  "strike": K, "result": r}
            logger.info("%s %s signal %s %s -> %s", src, name, hm, side, r)


# ─── P2: Day memory practice signals (Part AH rule imported unchanged; paper only, NOT VALIDATED) ──────────────
DM_GRID_N = 22501                                   # seconds 09:15:00 .. 15:30:00, Part Z's grid
DM_FFILL_S = 10                                     # Part Z's reader forward-fills the index at most 10 s
DM_MAX_AGE_S = 10                                   # act only on a push found within 10 s of its second
_dm: Dict[str, Any] = {"day": None, "x": None, "acted": set(), "last_eval": -10, "last": None}


def _dm_backfill(day: str) -> np.ndarray:
    """Today's index LTP on the 1-s grid from the recorder (daily file + rows still in memory), so a restart keeps
    the day's pushes. Index rows only."""
    x = np.full(DM_GRID_N, np.nan)
    t0 = pd.Timestamp(f"{day} 09:15:00")

    def put(ts, ltp):
        s = ((pd.to_datetime(pd.Series(ts)) - t0).dt.total_seconds()).to_numpy()
        v = pd.to_numeric(pd.Series(ltp), errors="coerce").to_numpy(float)
        ok = np.isfinite(s) & np.isfinite(v) & (s >= 0) & (s < DM_GRID_N)
        x[s[ok].astype(int)] = v[ok]
    try:
        from .orderflow_features import FLOW_DIR
        p = FLOW_DIR / f"{day}.csv.gz"
        if p.exists():
            df = pd.read_csv(p, usecols=["ts", "kind", "ltp"], dtype={"kind": str})
            df = df[df["kind"] == "IDX"]
            put(df["ts"], df["ltp"])
    except Exception as e:
        logger.warning("P2 backfill (file) failed: %s", e)
    try:
        from .flow_recorder import SEC_COLS, recent_rows
        ki, ti, li = SEC_COLS.index("kind"), SEC_COLS.index("ts"), SEC_COLS.index("ltp")
        rows = [r for r in recent_rows(f"{day}T09:15:00") if r[ki] == "IDX"]
        if rows:
            put([r[ti] for r in rows], [r[li] for r in rows])
    except Exception as e:
        logger.warning("P2 backfill (memory) failed: %s", e)
    return x


def dm_new_calls(x: np.ndarray, now_sec: int, acted: set, max_age_s: int = DM_MAX_AGE_S) -> List[Dict[str, Any]]:
    """Part AH calls at pushes that happened in the last `max_age_s` seconds and were not acted on yet.
    `x` is the index on the 1-s grid; only x[0 .. now_sec] is used (the rule is causal)."""
    from . import day_memory as dm
    xs = pd.Series(np.asarray(x[:now_sec + 1], float)).ffill(limit=DM_FFILL_S).to_numpy()
    E = dm.day_events(xs)
    out = []
    for r in E.itertuples(index=False):
        if r.call == 0 or int(r.i) in acted or now_sec - int(r.i) > max_age_s:
            continue
        out.append({"i": int(r.i), "dir": int(r.dir), "d": float(r.d), "call": int(r.call), "state": str(r.state),
                    "n": int(r.n), "f": int(r.f), "q": float(r.q)})
    return out


P2_CHOP_ER = 0.20          # Part AV: FOLLOW in chop lost Rs 3.55 a unit (win 30 %) on 73 Breeze days
P2_ER_WINDOW_S = 1800


def p2_guard(x: np.ndarray, call: Dict[str, Any]) -> Optional[str]:
    """Part AV chop guard (pre-registered 10 Dec). Returns a reason to skip the call, or None. Uses x[0 .. push]."""
    s = int(call["i"])
    xs = pd.Series(np.asarray(x[:s + 1], float)).ffill(limit=DM_FFILL_S).to_numpy()
    if not np.isfinite(xs[s]):
        return None
    if call.get("state") == "follow" and s >= P2_ER_WINDOW_S:
        g = xs[s - P2_ER_WINDOW_S:s + 1:60]
        g = g[np.isfinite(g)]
        path = float(np.abs(np.diff(g)).sum()) if len(g) >= 10 else 0.0
        if path > 0:
            er = abs(g[-1] - g[0]) / path
            if er < P2_CHOP_ER:
                return f"sideways market (30-min efficiency {er:.2f} < {P2_CHOP_ER:.2f}): FOLLOW skipped"
    if s > 120:
        prior = xs[:s + 1 - 60]
        prior = prior[np.isfinite(prior)]
        if len(prior):
            if call["dir"] > 0 and xs[s] >= prior.max():
                return "push UP at a new day high: skipped"
            if call["dir"] < 0 and xs[s] <= prior.min():
                return "push DOWN at a new day low: skipped"
    return None


def p2_step(now: Optional[datetime] = None):
    """Called about every second in market hours: records the live index and, at a new push with a call, opens a
    PRACTICE paper trade (strategy P2). Never a real order."""
    spec = PRACTICE.get("P2")
    if not spec:
        return
    now = now or _now()
    day = now.date().isoformat()
    sec = int((now - now.replace(hour=9, minute=15, second=0, microsecond=0)).total_seconds())
    if not 0 <= sec < DM_GRID_N:
        return
    if _dm["day"] != day:
        _dm.update(day=day, x=_dm_backfill(day), acted=set(), last_eval=-10, last=None)
    snap = _stream().live_snapshot() if _stream() else {}
    idx = snap.get("index") or {}
    if not (idx.get("live") and idx.get("ltp")):
        return
    _dm["x"][sec] = float(idx["ltp"])
    if sec // 5 == _dm["last_eval"] // 5:
        return
    _dm["last_eval"] = sec
    hm = now.strftime("%H:%M")
    for c in dm_new_calls(_dm["x"], sec, _dm["acted"]):
        _dm["acted"].add(c["i"])
        if not (spec["window"][0] <= hm <= spec["window"][1]):
            continue
        side = "CE" if c["call"] > 0 else "PE"
        how = "FOLLOW" if c["state"] == "follow" else "FADE"
        push_hm = (now.replace(hour=9, minute=15, second=0, microsecond=0) + timedelta(seconds=c["i"])).strftime("%H:%M:%S")
        note = (f"P2 {how}: push {'UP' if c['dir'] > 0 else 'DOWN'} {c['d']:+.1f} pts in 60 s at {push_hm}; "
                f"today's earlier {'UP' if c['dir'] > 0 else 'DOWN'} pushes went on {c['f']} of {c['n']}")
        why = p2_guard(_dm["x"], c)
        if why:
            note = f"BLOCKED by guard ({why}). " + note
            _dm["last"] = {"time": now.isoformat(timespec="seconds"), "push": push_hm, "side": side,
                           "how": "BLOCKED", "note": note}
            logger.info("P2 call %s %s %s", push_hm, side, note)
            continue
        _dm["last"] = {"time": now.isoformat(timespec="seconds"), "push": push_hm, "side": side, "how": how, "note": note}
        mine = _rows("SELECT * FROM scalp_paper_trades WHERE source='PRACTICE' AND strategy='P2' "
                     "AND substr(opened_at,1,10)=?", (day,))
        if any(t["status"] == "OPEN" for t in mine) or len(mine) >= spec["max_day"]:
            logger.info("P2 call %s %s skipped (open P2 trade or daily cap)", push_hm, side)
            continue
        K = round(float(idx["ltp"]) / 50.0) * 50.0
        o = _choose_contract(snap, K, side, now.date())
        if o is None:
            logger.info("P2 call %s %s but contract %s not streamed", push_hm, side, K)
            continue
        r = open_paper(o["token"], 1, target_pts=spec["target_pts"], stop_pts=spec["stop_pts"], source="PRACTICE",
                       strategy="P2", hold_min=spec["hold_min"], note=note)
        _last_signal["P2"] = {"source": "PRACTICE", "time": now.isoformat(timespec="seconds"), "bar": push_hm,
                              "side": side, "strike": K, "result": r}
        logger.info("PRACTICE P2 %s -> %s", note, r)


# ---- Index-freeze guard (10 Dec 2026 data audit: on 5 recorder days the index LTP stayed identical for 13-15 minutes
# from about 15:15 while options kept trading; the page still showed it as live). Display / P2 / candle-size only:
# the tick stream, the recorder and the running tests are not touched. ----
INDEX_FROZEN_S = 60     # real NIFTY never prints the same value for 60 s in market hours (audit: longest 2-3 s)


def index_frozen_s(x: Optional[np.ndarray], sec: int) -> int:
    """Seconds the recorded index LTP has been identical up to `sec` (0 if it changed recently or no data)."""
    if x is None or sec <= 0:
        return 0
    seg = np.asarray(x[:min(int(sec) + 1, len(x))], float)
    ok = np.flatnonzero(np.isfinite(seg))
    if len(ok) == 0 or sec - ok[-1] > 5:
        return 0
    v = seg[ok]
    diff = np.flatnonzero(v != v[-1])
    first_same = ok[diff[-1] + 1] if len(diff) else ok[0]
    return int(ok[-1] - first_same)


def _index_frozen_now(now: datetime) -> int:
    if _dm.get("day") != now.date().isoformat():
        return 0
    sec = int((now - now.replace(hour=9, minute=15, second=0, microsecond=0)).total_seconds())
    return index_frozen_s(_dm.get("x"), sec)


# ---- Part AS: next 3-min / 5-min candle SIZE panel (direction NOT forecast; no signal, no trade) ----
_cs: Dict[str, Any] = {"day": None, "last_k": {}, "model": None, "rows": []}


def _cs_ensure(day: str) -> None:
    """Shares the day's 1-s index grid with P2 (same recorder backfill), so a restart keeps the day's candles."""
    if _dm["day"] != day:
        _dm.update(day=day, x=_dm_backfill(day), acted=set(), last_eval=-10, last=None)
    if _cs["day"] != day:
        _cs.update(day=day, last_k={}, model=None, rows=[])
    if _cs["model"] is None:
        from . import candle_range as cr
        _cs["model"] = cr.load_model()


def cs_rows(x: np.ndarray, upto_s: int, model: Dict) -> List[Dict]:
    """Every candle complete before `upto_s` (opening from 09:30): forecast made at its open, actual size, in band."""
    from . import candle_range as cr
    xf = cr.ffill(np.asarray(x, float)[:max(0, min(int(upto_s), cr.SESSION_S))])
    out = []
    for size, s in cr.SIZES.items():
        c = cr.candles(xf, s, upto_s=upto_s)
        for k in range(cr.FIRST_OPEN_S // s, len(c["range"])):
            f = cr.forecast_for(xf, size, k, model)
            if f is None or not np.isfinite(c["range"][k]):
                continue
            a = float(c["range"][k])
            out.append({"size": size, "k": k, "open_s": k * s, **f, "actual_pts": round(a, 1),
                        "in_band": bool(f["band_lo"] <= a <= f["band_hi"]),
                        "green": bool(c["close"][k] > c["open"][k])})
    return out


def candle_size_step(now: Optional[datetime] = None) -> None:
    """About every second in market hours: records the live index (same grid as P2) and, at each candle boundary,
    rewrites data/candle_range/<day>.csv with every completed candle's forecast and actual size (forward check)."""
    from . import candle_range as cr
    now = now or _now()
    day = now.date().isoformat()
    sec = int((now - now.replace(hour=9, minute=15, second=0, microsecond=0)).total_seconds())
    if not 0 <= sec <= cr.SESSION_S:
        return
    _cs_ensure(day)
    snap = _stream().live_snapshot() if _stream() else {}
    idx = snap.get("index") or {}
    if idx.get("live") and idx.get("ltp") and sec < DM_GRID_N:
        _dm["x"][sec] = float(idx["ltp"])
    fz = index_frozen_s(_dm["x"], sec)
    if fz >= INDEX_FROZEN_S and not _cs.get("frozen_logged"):
        logger.warning("INDEX FROZEN: index LTP unchanged for %d s at %s (feed fault; shown as not live)", fz,
                       now.strftime("%H:%M:%S"))
        _cs["frozen_logged"] = True
    elif fz < INDEX_FROZEN_S:
        _cs["frozen_logged"] = False
    if not _cs["model"]:
        return
    ks = {size: sec // s for size, s in cr.SIZES.items()}
    if ks == _cs["last_k"]:
        return
    _cs["last_k"] = ks
    rows = cs_rows(_dm["x"], sec, _cs["model"])
    _cs["rows"] = rows
    if rows:
        from .orderflow_features import FLOW_DIR
        d = FLOW_DIR.parent / "candle_range"
        d.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(d / f"{day}.csv", index=False)


def candle_size_view(now: Optional[datetime] = None) -> Dict:
    """Panel data: size band for the 3-min and 5-min candle in progress, plus today's band record so far."""
    from . import candle_range as cr
    now = now or _now()
    day = now.date().isoformat()
    t0 = now.replace(hour=9, minute=15, second=0, microsecond=0)
    sec = int((now - t0).total_seconds())
    base = {"time": now.isoformat(timespec="seconds"), "direction": "not forecast (about 50/50)",
            "evidence": ("Part AS: out-of-sample June-August 2026 (65 days) rank correlation 0.63, band held 57 % of "
                         "candles; recorder days 25 Nov - 9 Dec: 0.46, band held 58-60 %. Colour: 48-49 % green, "
                         "not forecast.")}
    if now.weekday() >= 5 or not 0 <= sec <= cr.SESSION_S:
        return {**base, "ok": False, "reason": "market closed"}
    _cs_ensure(day)
    if not _cs["model"]:
        return {**base, "ok": False, "reason": "model file missing"}
    fz = index_frozen_s(_dm["x"], sec)
    if fz >= INDEX_FROZEN_S:
        return {**base, "ok": False, "reason": f"index price frozen for {fz} s (feed fault), not live"}
    v = cr.live_view(_dm["x"], sec, _cs["model"])
    for size in cr.SIZES:
        d = v.get(size) or {}
        if "candle_open_s" in d:
            o = t0 + timedelta(seconds=d["candle_open_s"])
            d["candle"] = f"{o.strftime('%H:%M')}-{(o + timedelta(seconds=cr.SIZES[size])).strftime('%H:%M')}"
        done = [r for r in _cs["rows"] if r["size"] == size]
        d["today_done"] = len(done)
        d["today_in_band"] = sum(r["in_band"] for r in done)
    return {**base, **v}


def _orderflow_progress() -> str:
    """One line on the order-flow model's data collection (from models/orderflow_model_report.json)."""
    import json
    from .config import MODELS_DIR
    p = MODELS_DIR / "orderflow_model_report.json"
    try:
        r = json.loads(p.read_text()) if p.exists() else None
    except Exception:
        r = None
    if not r:
        return " Order-flow model: collecting second-by-second data (started 25 Nov)."
    if r.get("status") == "COLLECTING_DATA":
        looks = r.get("looks_at_full_sessions") or [14, 24, 34]
        return (f" Order-flow model: collecting data — {r.get('full_sessions', 0)} full sessions so far "
                f"(verdict checkpoints at about {', '.join(str(x) for x in looks)} full sessions).")
    return (f" Order-flow model: {r.get('status')} ({r.get('test_sessions', 0)} test sessions"
            + (f", {r['latest_look']}" if r.get("latest_look") else "") + ").")


def signal_view() -> Dict[str, Any]:
    """Everything the minimal NIFTY 50 SCALPING page needs: one decision + active positions."""
    now = _now()
    ts = _stream()
    snap = ts.live_snapshot() if ts else {}
    mk = market_overview(snap)
    fz = _index_frozen_now(now)
    if mk.get("live") and fz >= INDEX_FROZEN_S:
        mk["live"] = False
        mk["note"] = (f"Index price has not changed for {fz} s while the market is open: feed fault, so it is not "
                      f"shown as live.")
    rr = research_results() or {}
    board = option_board(snap, now) if mk.get("live") else {"available": False, "rows": []}
    atm_ce = atm_pe = None
    if board.get("available"):
        e0 = board["expiries"][0]["expiry"] if board["expiries"] else None
        for r in board["rows"]:
            if r["expiry"] == e0 and r["strike"] == board["atm"]:
                if r["type"] == "CE":
                    atm_ce = r.get("ltp")
                else:
                    atm_pe = r.get("ltp")
    strat_open = _rows("SELECT * FROM scalp_paper_trades WHERE source='STRATEGY' AND status='OPEN' ORDER BY id DESC")
    if not strat_open:
        strat_open = _rows("SELECT * FROM scalp_paper_trades WHERE source='PRACTICE' AND status='OPEN' ORDER BY id DESC")
    signal = None
    movement = current_movement(now) if mk.get("live") else None
    if strat_open:
        t = strat_open[0]
        q = _live_quote(t["token"])
        bid = float(q["best_bid"]) if q and q["fresh"] and q.get("best_bid") else None
        status = "HOLD"
        if bid is not None and ((t["target_price"] and bid >= t["target_price"]) or (t["stop_price"] and bid <= t["stop_price"])):
            status = "EXIT"
        signal = {"action": f"BUY {t['side']}", "contract": t["symbol"], "strike": t["strike"], "expiry": t["expiry"],
                  "side": t["side"], "entry": t["entry_price"], "target": t["target_price"], "stop": t["stop_price"],
                  "signal_time": t["opened_at"], "exit_by": t.get("exit_by"), "current": bid, "quote_live": bid is not None,
                  "status": status, "strategy": t["strategy"], "paper": True, "note": t.get("note"),
                  "practice": t["source"] == "PRACTICE",
                  "exit_recommendation": (f"EXIT now at bid {bid:.2f}" if status == "EXIT" else
                                          f"HOLD — sell at {str(t.get('exit_by') or '')[11:16]}"
                                          + (f", or earlier if the bid falls to {t['stop_price']:.2f}" if t["stop_price"] else "")
                                          if t["strategy"] == "MR1" else
                                          f"HOLD — exit at target {t['target_price']}, stop {t['stop_price']}"
                                          + (f" or {t['exit_by'][11:16]}" if t.get("exit_by") else ""))}
    if not mk.get("live"):
        decision, reason = "NO_DATA", mk.get("note") or "Market data is not live."
    elif signal and signal.get("practice"):
        decision = "PRACTICE_" + signal["action"].replace(" ", "_")
        reason = "PRACTICE signal (not proven) — paper only, never real money."
    elif signal:
        decision, reason = signal["action"].replace(" ", "_"), f"PAPER signal from {signal['strategy']}"
    elif movement:
        decision = "MOVEMENT_UNCERTAIN"
        reason = (f"Movement detected at {movement['bar']}: NIFTY burst {movement['burst']} "
                  f"({movement['points']:+.1f} points in 3 minutes). Direction: {DIRECTION_UNCERTAIN}. "
                  "No BUY CE / BUY PE until a direction method passes unseen-data tests.")
    elif not STRATEGIES:
        decision = "NO_TRADE"
        reason = (f"No scalping strategy has passed validation yet ({rr.get('n_tested', 0)} ideas tested, "
                  f"{len(rr.get('passed') or [])} passed)."
                  + (" Movement alerts are ON: when the momentum-burst detector fires "
                     f"({PRACTICE['P1']['window'][0]}–{PRACTICE['P1']['window'][1]}) this page shows it with "
                     f"Direction: {DIRECTION_UNCERTAIN} — no BUY is generated." if PRACTICE else "")
                  + (" Day memory practice signals (P2, NOT VALIDATED, paper only) are ON 09:20–15:00: a BUY CE / "
                     "BUY PE card appears when the rule calls." if "P2" in PRACTICE else "")
                  + _orderflow_progress())
    elif not _in_window(now, "09:30", "14:40"):
        decision, reason = "NO_TRADE", "Outside the 09:30–14:40 signal window."
    else:
        decision, reason = "NO_TRADE", "No valid setup right now."
    shown = strat_open[0]["id"] if signal else None
    pos = [p for p in positions() if p["id"] != shown]          # the signal card already shows that trade
    for p in pos:
        st = "HOLD"
        b_ = p.get("bid_now")
        if b_ is not None and ((p.get("target_price") and b_ >= p["target_price"]) or (p.get("stop_price") and b_ <= p["stop_price"])):
            st = "EXIT"
        p["advice"] = st
    recent = [t for t in trades(limit=5) if str(t.get("closed_at") or "")[:10] == now.date().isoformat()]
    return {"server_time": now.isoformat(timespec="seconds"), "decision": decision, "reason": reason, "signal": signal,
            "market": {k: mk.get(k) for k in ("live", "spot", "chg_pct", "chg_pts", "day_high", "day_low", "age_sec", "exchange_time")},
            "atm": {"strike": board.get("atm"), "ce_ltp": atm_ce, "pe_ltp": atm_pe,
                    "expiry": board["expiries"][0]["expiry"] if board.get("available") and board["expiries"] else None},
            "positions": pos, "closed_today": recent, "movement": movement,
            "mode": "PAPER", "validation": {"tested": rr.get("n_tested", 0), "passed": rr.get("passed") or []},
            "practice": practice_stats(now),
            "engine": engine_status()}


def practice_stats(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Results of the visible PRACTICE signals (paper only)."""
    now = now or _now()
    allrows = _rows("SELECT * FROM scalp_paper_trades WHERE source='PRACTICE' AND status='CLOSED'")
    rows = [r for r in allrows if r.get("strategy") not in ("P2", "MR1")]
    mr1 = [r for r in allrows if r.get("strategy") == "MR1"]
    p2 = [r for r in allrows if r.get("strategy") == "P2"]
    today = [r for r in rows if str(r["closed_at"])[:10] == now.date().isoformat()]

    def agg(x):
        if not x:
            return {"n": 0, "wins": 0, "net_rs": 0.0}
        # A5 audit B3 (16 Dec 2026): the total uses each row's charges at the dated rates of its close day
        # (rows closed before 14 Dec were stored with STT 0.10 %); stored rows are never rewritten.
        return {"n": len(x), "wins": sum(1 for r in x if (r["net_rs"] or 0) > 0),
                "net_rs": _net_at_current_charges(x),
                "net_rs_stored": round(sum(r["net_rs"] or 0 for r in x), 2),
                "late_exits": sum(1 for r in x if str(r.get("exit_reason") or "").startswith("TIME LATE"))}
    in_window = _in_window(now, *PRACTICE["P1"]["window"]) if PRACTICE else False
    alerts = _movement["count"] if _movement["day"] == now.date().isoformat() else 0
    return {"enabled": bool(PRACTICE), "rule": PRACTICE["P1"]["rule"] if PRACTICE else None,
            "direction": DIRECTION_UNCERTAIN if PRACTICE and PRACTICE["P1"].get("direction") == "UNCERTAIN" else None,
            "alerts_today": alerts,
            "evidence": PRACTICE["P1"]["evidence"] if PRACTICE else None,
            "window": PRACTICE["P1"]["window"] if PRACTICE else None, "in_window": in_window,
            "today": agg(today), "all": agg(rows),
            "p2": ({"enabled": True, "title": PRACTICE["P2"]["title"], "rule": PRACTICE["P2"]["rule"],
                    "evidence": PRACTICE["P2"]["evidence"], "window": PRACTICE["P2"]["window"],
                    "today": agg([r for r in p2 if str(r["closed_at"])[:10] == now.date().isoformat()]),
                    "all": agg(p2),
                    "last_call": _dm.get("last") if _dm.get("day") == now.date().isoformat() else None}
                   if "P2" in PRACTICE else {"enabled": False}),
            "mr1": _mr1_view(now, agg, mr1) if "MR1" in PRACTICE else {"enabled": False}}


def _mr1_view(now: datetime, agg, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    from .fade_live import status
    return {"enabled": True, **{k: PRACTICE["MR1"][k] for k in ("title", "rule", "evidence", "window")}, **status(now),
            "today": agg([r for r in rows if str(r["closed_at"])[:10] == now.date().isoformat()]), "all": agg(rows)}


def engine_status() -> Dict[str, Any]:
    """Monitoring: proves the per-minute evaluation is running and shows the last trigger of each candidate."""
    ts = _last_eval_minute.get("ts")
    return {"last_bar_evaluated": str(ts)[11:16] if ts is not None else None, "evaluated_at": _last_eval_minute.get("at"),
            "bar_close_to_eval_sec": _last_eval_minute.get("lag_sec"),
            "pending_lag_sec": _last_eval_minute.get("pending_lag_sec"),
            "strategies": list(STRATEGIES), "practice": list(PRACTICE), "shadow": list(SHADOW),
            "last_signals": {k: {kk: v.get(kk) for kk in ("source", "time", "bar", "side", "strike")} | {"ok": (v.get("result") or {}).get("ok")}
                             for k, v in _last_signal.items()}}
