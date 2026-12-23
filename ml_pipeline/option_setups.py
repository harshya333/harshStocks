"""
Option-buying setups for the live engine (V14) — NIFTY 50 CE/PE buying only.
=============================================================================
ATC — Afternoon Trend Continuation (the only setup that survived the option-P&L tests):
  * Window: decision slots 12:00, 12:15 … 14:30 (entry at the slot candle's open), max 1 trade per day.
  * Condition 1: NIFTY has moved >= X_ATR (1.0) intraday-ATRs from today's open  -> direction (CE up / PE down)
  * Condition 2: today's realised volatility / option implied volatility >= R_MIN (0.6)
                 (the day is "using" the volatility options are priced for -> premium is not overpriced)
  * Option: ATM strike, nearest weekly expiry (on expiry day -> next weekly).
  * Exit: 15:10, or premium stop -35% (on a 5-min close). No targets — trend days are held.
Evidence (model-priced premiums, 359 days, costs included): +6.7 pts/trade (n=242), positive in both halves,
also under pessimistic pricing (+3.4); direction beats random on the same moments (p<0.01). BUT the 95% CI
still includes 0 and real-premium history is short -> status CANDIDATE: auto paper-traded with REAL quotes
(buy at ask, sell at bid). Promoted to a live BUY only after >= 30 real paper trades with expectancy > 0
and PF >= 1.2 (see validation_status()).
"""
import json
import logging
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd
import requests

from .config import PROJECT_ROOT, MODELS_DIR, LOT_SIZE_NIFTY, BASE_URL, RISK_CAPITAL, RISK_PER_TRADE_PCT
from .db_manager import get_connection
from .option_pricing import Pricer, SessionCalendar, ensure_vix_history, load_calibration, b76, b76_greeks, tau
from .option_backtest import expiry_table, pick_expiry, costs
from .option_edge import slot_features, intraday_atr, day_hist, prev_context, daily_context, _rv

logger = logging.getLogger("OptionSetups")
ATC = {"name": "ATC", "title": "Afternoon Trend Continuation", "window": ("12:00", "14:30"), "X_ATR": 1.0,
       "R_MIN": 0.6, "STOP_FRAC": 0.35, "EXIT": "15:10", "MIN_PAPER_TRADES": 30, "MIN_PF": 1.2}
BACKTEST_PATH = MODELS_DIR / "atc_evidence.json"

_pricer: Optional[Pricer] = None
_pricer_day: Optional[date] = None
_ctx_cache: Dict = {}


def clean(o):
    """Recursively replace NaN/inf with None so FastAPI can serialise the result."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def pricer() -> Pricer:
    global _pricer, _pricer_day
    if _pricer is None or _pricer_day != date.today():
        _pricer = Pricer(load_calibration(), SessionCalendar(), ensure_vix_history())
        _pricer_day = date.today()
    return _pricer


def _init_table():
    conn = get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS option_paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT, setup TEXT, day DATE, side TEXT, expiry DATE, strike REAL, token TEXT,
        symbol TEXT, entry_time DATETIME, spot_entry REAL, entry_ltp REAL, entry_fill REAL, iv_model REAL,
        stop_premium REAL, exit_time DATETIME, exit_ltp REAL, exit_fill REAL, exit_reason TEXT,
        costs REAL, net_pts REAL, net_rs_per_lot REAL, features TEXT, status TEXT DEFAULT 'OPEN')""")
    conn.commit()
    conn.close()


# ─── quotes ─────────────────────────────────────────────────────────────────
def contract(expiry: date, strike: float, side: str) -> Optional[tuple]:
    conn = get_connection()
    r = conn.execute("SELECT token, symbol FROM option_contracts WHERE instrument='OPTIDX' AND expiry=? AND strike=? AND optionType=?",
                     (expiry.isoformat(), float(strike), side)).fetchone()
    conn.close()
    return r


def quote(client, token: str) -> Optional[dict]:
    """Live FULL quote: ltp, best bid / ask (a buyer pays the ask, sells at the bid)."""
    try:
        r = requests.post(f"{BASE_URL}/rest/secure/angelbroking/market/v1/quote/", headers=client.get_auth_headers(),
                          json={"mode": "FULL", "exchangeTokens": {"NFO": [str(token)]}}, timeout=8)
        f = ((r.json().get("data") or {}).get("fetched") or [None])[0]
    except Exception as e:
        logger.warning("option quote failed: %s", e)
        return None
    if not f:
        return None
    depth = f.get("depth") or {}
    bid = float(((depth.get("buy") or [{}])[0]).get("price") or 0)
    ask = float(((depth.get("sell") or [{}])[0]).get("price") or 0)
    ltp = float(f.get("ltp") or 0)
    return {"ltp": ltp, "bid": bid if bid > 0 else None, "ask": ask if ask > 0 else None,
            "oi": f.get("opnInterest"), "volume": f.get("tradeVolume"), "time": datetime.now().isoformat(timespec="seconds")}


# ─── live features (same code path as the backtest) ─────────────────────────
def _today_frames(candles: pd.DataFrame, now: datetime, spot_live: Optional[float]):
    c = candles.copy()
    c["ts"] = pd.to_datetime(c["timestamp"])
    c = c[(c["ts"].dt.strftime("%H:%M") >= "09:15") & (c["ts"].dt.strftime("%H:%M") <= "15:25")]
    c = c[c["ts"] + timedelta(minutes=5) <= now]                   # closed bars only
    c["day"] = c["ts"].dt.date
    today = now.date()
    g = c[c["day"] == today].reset_index(drop=True)
    prior_days = sorted(d for d in c["day"].unique() if d < today)
    if len(g) < 6 or len(prior_days) < 5:
        return None
    prev = c[c["day"] == prior_days[-1]].reset_index(drop=True)
    rng_hist = [float(c.loc[c["day"] == d, "high"].max() - c.loc[c["day"] == d, "low"].min()) for d in prior_days[-10:]]
    # the forming bar = entry bar; its open = live price (or last close)
    slot_ts = g["ts"].iloc[-1] + timedelta(minutes=5)
    o = float(spot_live) if spot_live else float(g["close"].iloc[-1])
    g = pd.concat([g, pd.DataFrame([{"ts": slot_ts, "open": o, "high": o, "low": o, "close": o}])], ignore_index=True)
    return g, prev, rng_hist


def evaluate(candles: pd.DataFrame, now: Optional[datetime] = None, spot_live: Optional[float] = None) -> Dict:
    return clean(_evaluate(candles, now, spot_live))


def _evaluate(candles: pd.DataFrame, now: Optional[datetime] = None, spot_live: Optional[float] = None) -> Dict:
    """ATC status for the current decision slot. Always returns the conditions so the dashboard can show
    how close the market is to a setup."""
    now = now or datetime.now()
    out = {"setup": ATC["name"], "title": ATC["title"], "status": "INACTIVE", "side": None, "conditions": [],
           "validation": validation_status(), "evidence": _evidence()}
    try:
        fr = _today_frames(candles, now, spot_live)
    except Exception as e:
        out["error"] = str(e)
        return out
    if fr is None:
        out["reason"] = "not enough bars today / history"
        return out
    g, prev, rng_hist = fr
    pr = pricer()
    d = now.date()
    table = expiry_table()
    expiry = pick_expiry(d, table, "skip0")
    if expiry is None:
        out["reason"] = "no option expiry found (refresh contracts)"
        return out
    dte = pr.cal.sessions_between(d, expiry)
    global _ctx_cache
    if _ctx_cache.get("day") != d:
        _ctx_cache = {"day": d, "ctx": daily_context()}
    pctx = prev_context(_ctx_cache["ctx"], d)
    hist = day_hist(prev, rng_hist, pr.vix, d)
    k = len(g) - 1
    tr = intraday_atr(g.iloc[:k])
    hist["atr"] = float(tr.iloc[-1]) if len(tr) and np.isfinite(tr.iloc[-1]) else float((prev["high"] - prev["low"]).tail(14).mean())
    f = slot_features(g, k, pctx, hist, pr, dte, expiry, d)
    slot = g["ts"].iloc[k].strftime("%H:%M")
    in_window = ATC["window"][0] <= slot <= ATC["window"][1]
    on_slot = slot.endswith(("00", "15", "30", "45"))
    move = f["ret_open_atr"]
    side = "CE" if move > ATC["X_ATR"] else ("PE" if move < -ATC["X_ATR"] else None)
    traded_today = _trade_today(d)
    out["conditions"] = [
        {"name": "Time window 12:00–14:30 (15-min slot)", "value": slot, "pass": bool(in_window and on_slot)},
        {"name": f"Move from open ≥ {ATC['X_ATR']} ATR", "value": round(float(move), 2), "pass": side is not None},
        {"name": f"Realised ÷ implied vol ≥ {ATC['R_MIN']}", "value": round(float(f["rvday_iv"]), 2),
         "pass": bool(f["rvday_iv"] >= ATC["R_MIN"])},
        {"name": "No ATC trade yet today", "value": "traded" if traded_today else "none", "pass": not traded_today},
    ]
    strength = "STRONG" if f["rvday_iv"] >= 0.9 else ("NORMAL" if f["rvday_iv"] >= 0.8 else "BASE")
    out.update({"slot": slot, "dte": dte, "expiry": str(expiry), "features": {k2: (round(float(v), 4) if isinstance(v, (int, float, np.floating)) and np.isfinite(v) else None)
                                                                              for k2, v in f.items() if not k2.startswith("_")},
                "strength": strength, "spot_entry": round(float(f["_S"]), 2)})
    ready = side is not None and f["rvday_iv"] >= ATC["R_MIN"] and not traded_today
    if ready and in_window and on_slot:
        out["status"] = "ACTIVE"
    elif ready and in_window:
        out["status"] = "WAIT_SLOT"
    elif side is not None or f["rvday_iv"] >= ATC["R_MIN"]:
        out["status"] = "WATCH"
    out["side"] = side
    if side:
        out["option_plan"] = option_plan(side, f["_S"], expiry, dte, f["_iv"], now)
    return out


def option_plan(side: str, spot: float, expiry: date, dte: int, iv: float, now: datetime, live_quote: dict = None) -> Dict:
    pr = pricer()
    K = round(spot / 50) * 50
    cp = 1 if side == "CE" else -1
    T = tau(now, expiry, pr.cal, pr.s)
    F = spot * np.exp(pr.c.get("carry_annual", 0.06) * max((expiry - now.date()).days, 0) / 365.0)
    model_prem = float(b76(F, K, T, iv, cp))
    gk = b76_greeks(F, K, T, iv, cp)
    prem = (live_quote or {}).get("ask") or (live_quote or {}).get("ltp") or model_prem
    stop_prem = prem * (1 - ATC["STOP_FRAC"])
    risk_lot = (prem - stop_prem) * LOT_SIZE_NIFTY + float(costs(prem, stop_prem, 0.5)) * LOT_SIZE_NIFTY
    max_risk = RISK_CAPITAL * RISK_PER_TRADE_PCT / 100.0
    # index move to break even by 15:10 (constant IV)
    exit_dt = now.replace(hour=15, minute=10, second=0, microsecond=0)
    T1 = tau(exit_dt, expiry, pr.cal, pr.s)
    mv = np.arange(0, 600, 2.0)
    p1 = b76(F + cp * mv, K, max(T1, 1e-8), iv, cp)
    be = mv[np.argmax(p1 - prem - costs(prem, p1, 0.5) > 0)] if (p1 - prem - costs(prem, p1, 0.5) > 0).any() else None
    con = contract(expiry, K, side)
    return {"instrument": con[1] if con else f"NIFTY {expiry:%d%b%y} {int(K)} {side}", "token": con[0] if con else None,
            "side": side, "strike": K, "expiry": str(expiry), "days_to_expiry": dte,
            "premium_model": round(model_prem, 1), "premium_live": (live_quote or {}).get("ltp"),
            "bid": (live_quote or {}).get("bid"), "ask": (live_quote or {}).get("ask"),
            "iv_used_pct": round(iv * 100, 1), "greeks": {k: round(v, 4) for k, v in gk.items()},
            "stop_premium": round(stop_prem, 1), "exit_time": ATC["EXIT"],
            "breakeven_index_move_by_exit": float(be) if be is not None else None,
            "lots_by_risk": int(max_risk // risk_lot) if risk_lot > 0 else 0, "risk_per_lot_rs": round(risk_lot, 0),
            "rules": ["Buy at market (ask) on this slot only — do not chase later",
                      f"Stop: premium closes a 5-min bar <= {stop_prem:.1f} (-35%) -> exit",
                      "No targets: hold to 15:10 (trend days pay at the close)",
                      "Exit everything by 15:10 — never hold overnight"]}


# ─── automatic paper trading with REAL quotes ───────────────────────────────
def _trade_today(d: date) -> bool:
    _init_table()
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) FROM option_paper_trades WHERE setup='ATC' AND day=?", (d.isoformat(),)).fetchone()[0]
    conn.close()
    return n > 0


def paper_step(candles: pd.DataFrame, client, now: Optional[datetime] = None, spot_live: Optional[float] = None) -> Dict:
    """Called every ~20 s by the server during market hours: opens an ATC paper trade on an ACTIVE slot,
    manages the stop on 5-min closes and exits at 15:10 — all with real bid/ask quotes."""
    _init_table()
    now = now or datetime.now()
    res = {"opened": None, "closed": []}
    conn = get_connection()
    open_rows = conn.execute("SELECT id, token, stop_premium, entry_fill, side, expiry, strike FROM option_paper_trades "
                             "WHERE status='OPEN'").fetchall()
    conn.close()
    hm = now.strftime("%H:%M")
    for tid, tok, stop_p, entry_fill, side, exp, k in open_rows:
        q = quote(client, tok) if tok else None
        if not q:
            continue
        reason = None
        if hm >= ATC["EXIT"]:
            reason = "TIME 15:10"
        elif now.minute % 5 == 0 and now.second < 40 and q["ltp"] <= stop_p:
            reason = "STOP -35%"
        if reason:
            fill = q["bid"] or q["ltp"]
            c = float(costs(entry_fill, fill, 0.0))
            net = fill - entry_fill - c
            conn = get_connection()
            conn.execute("""UPDATE option_paper_trades SET exit_time=?, exit_ltp=?, exit_fill=?, exit_reason=?, costs=?,
                            net_pts=?, net_rs_per_lot=?, status='CLOSED' WHERE id=?""",
                         (now.isoformat(timespec="seconds"), q["ltp"], fill, reason, c, net, net * LOT_SIZE_NIFTY, tid))
            conn.commit()
            conn.close()
            res["closed"].append({"id": tid, "reason": reason, "net_pts": round(net, 2)})
            logger.info("ATC paper trade %d closed (%s): %.2f pts", tid, reason, net)
    ev = _evaluate(candles, now, spot_live)
    late = True
    if ev.get("slot"):
        slot_dt = datetime.combine(now.date(), datetime.strptime(ev["slot"], "%H:%M").time())
        late = not (0 <= (now - slot_dt).total_seconds() <= 120)      # never enter late on a delayed feed
    if ev["status"] == "ACTIVE" and not late and ev.get("option_plan", {}).get("token"):
        plan = ev["option_plan"]
        q = quote(client, plan["token"])
        if q and q["ltp"] > 0:
            fill = q["ask"] or q["ltp"]
            conn = get_connection()
            conn.execute("""INSERT INTO option_paper_trades (setup, day, side, expiry, strike, token, symbol, entry_time,
                            spot_entry, entry_ltp, entry_fill, iv_model, stop_premium, features, status)
                            VALUES ('ATC',?,?,?,?,?,?,?,?,?,?,?,?,?,'OPEN')""",
                         (now.date().isoformat(), plan["side"], plan["expiry"], plan["strike"], plan["token"], plan["instrument"],
                          now.isoformat(timespec="seconds"), ev.get("spot_entry"), q["ltp"], fill,
                          plan["iv_used_pct"] / 100, fill * (1 - ATC["STOP_FRAC"]), json.dumps(ev["features"])))
            conn.commit()
            conn.close()
            res["opened"] = {"symbol": plan["instrument"], "fill": fill}
            logger.info("ATC paper trade opened: %s at %.2f (ask)", plan["instrument"], fill)
    return res


def validation_status() -> Dict:
    """Live promotion rule: CANDIDATE until >= 30 closed real-quote paper trades with expectancy > 0 and PF >= 1.2."""
    _init_table()
    conn = get_connection()
    t = pd.read_sql("SELECT * FROM option_paper_trades WHERE setup='ATC' AND status='CLOSED'", conn)
    conn.close()
    n = len(t)
    st = {"paper_trades": n, "required": ATC["MIN_PAPER_TRADES"]}
    if n:
        w, l = t.net_pts[t.net_pts > 0].sum(), -t.net_pts[t.net_pts <= 0].sum()
        st.update({"expectancy_pts": round(float(t.net_pts.mean()), 2), "win_rate": round(float((t.net_pts > 0).mean()), 3),
                   "profit_factor": round(float(w / l), 2) if l > 0 else None, "total_rs_per_lot": round(float(t.net_rs_per_lot.sum()), 0)})
    st["validated"] = bool(n >= ATC["MIN_PAPER_TRADES"] and st.get("expectancy_pts", -1) > 0
                           and (st.get("profit_factor") or 0) >= ATC["MIN_PF"])
    st["state"] = "VALIDATED" if st["validated"] else "CANDIDATE — paper trading with real quotes"
    return st


def _evidence() -> Dict:
    try:
        return clean(json.loads(BACKTEST_PATH.read_text()))
    except Exception:
        return {}


def paper_trades(limit: int = 50) -> list:
    _init_table()
    conn = get_connection()
    t = pd.read_sql(f"SELECT * FROM option_paper_trades ORDER BY id DESC LIMIT {int(limit)}", conn)
    conn.close()
    return clean(t.drop(columns=["features"]).to_dict("records"))


# ─── evidence: the exact ATC rule replayed on model, pessimistic and REAL premiums ──
def rule_trades(D: pd.DataFrame, X: float = None, R: float = None, window=None, perm_rng=None) -> pd.DataFrame:
    X = ATC["X_ATR"] if X is None else X
    R = ATC["R_MIN"] if R is None else R
    w0, w1 = window or ATC["window"]
    out = []
    for d, g in D[(D.slot >= w0) & (D.slot <= w1)].groupby("day"):
        for _, r in g.sort_values("slot").iterrows():
            if not (r.rvday_iv >= R):
                continue
            s = "CE" if r.ret_open_atr > X else ("PE" if r.ret_open_atr < -X else None)
            if s is None:
                continue
            if perm_rng is not None:
                s = perm_rng.choice(["CE", "PE"])
            v = r[f"pnl_{s}_EOD"]
            if np.isfinite(v):
                out.append({"day": d, "slot": r.slot, "side": s, "net": v, "K": r["_K"], "expiry": r["expiry"],
                            "dte": r["dte"], "ts": r["_ts"]})
            break
    return pd.DataFrame(out)


def real_premium_replay(trades: pd.DataFrame, half_spread: float = 0.5) -> pd.DataFrame:
    """Replay trades on REAL 1-minute option candles: entry = open of the slot minute, stop -35% checked on
    5-min closes, exit = close of the 15:09 minute. Only trades whose contract has candles that day."""
    conn = get_connection()
    rows = []
    for _, t in trades.iterrows():
        q = pd.read_sql("""SELECT timestamp, open, close FROM option_candles WHERE expiry=? AND strike=? AND optionType=?
                           AND timestamp >= ? AND timestamp <= ? ORDER BY timestamp""", conn,
                        params=(str(t["expiry"]), float(t["K"]), t["side"], str(t["ts"]),
                                str(t["day"]) + " 15:09:00"))
        if len(q) < 10 or str(q["timestamp"].iloc[0])[11:16] != t["slot"]:
            continue
        q["timestamp"] = pd.to_datetime(q["timestamp"])
        p0 = float(q["open"].iloc[0])
        closes5 = q[q["timestamp"].dt.minute % 5 == 4]
        hit = closes5[closes5["close"] <= p0 * (1 - ATC["STOP_FRAC"])]
        p1 = float(hit["close"].iloc[0]) if len(hit) else float(q["close"].iloc[-1])
        rows.append({**t.to_dict(), "real_in": p0, "real_out": p1, "stopped": bool(len(hit)),
                     "real_net": p1 - p0 - float(costs(p0, p1, half_spread))})
    conn.close()
    return pd.DataFrame(rows)


def build_evidence() -> Dict:
    from .option_backtest import metrics
    from .option_edge import DATA_PATH
    D = pd.read_pickle(DATA_PATH)
    days = sorted(D.day.unique())
    half = days[len(days) // 2]
    t = rule_trades(D)
    rng = np.random.default_rng(7)
    perm = [rule_trades(D, perm_rng=rng)["net"].mean() for _ in range(200)]
    ev = {"rule": {k: v for k, v in ATC.items()}, "days": [str(days[0]), str(days[-1])],
          "all": metrics(t["net"], t["day"]), "H1": metrics(t[t.day < half]["net"], t[t.day < half]["day"]),
          "H2": metrics(t[t.day >= half]["net"], t[t.day >= half]["day"]),
          "permutation_p": round(float(np.mean(np.array(perm) >= t["net"].mean())), 3),
          "random_direction_same_moments_pts": round(float(np.mean(perm)), 2)}
    pp = DATA_PATH.with_name("option_edge_slots_pessimistic.pkl")
    if pp.exists():
        tp = rule_trades(pd.read_pickle(pp))
        ev["pessimistic"] = metrics(tp["net"], tp["day"])
    rp = real_premium_replay(t)
    if len(rp):
        ev["real_premium"] = metrics(rp["real_net"], rp["day"])
        ev["real_premium"]["model_same_trades_pts"] = round(float(rp["net"].mean()), 2)
        ev["real_premium"]["trades"] = rp[["day", "slot", "side", "K", "real_in", "real_out", "stopped", "real_net", "net"]] \
            .round(2).astype({"day": str}).to_dict("records")
    else:
        ev["real_premium"] = {"n": 0}
    ev = clean(ev)
    BACKTEST_PATH.write_text(json.dumps(ev, indent=1, default=str))
    return ev


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    if (sys.argv[1] if len(sys.argv) > 1 else "") == "evidence":
        e = build_evidence()
        print(json.dumps({k: v for k, v in e.items() if k != "real_premium"}, indent=1, default=str))
        print("REAL PREMIUM:", json.dumps(e.get("real_premium"), indent=1, default=str))
