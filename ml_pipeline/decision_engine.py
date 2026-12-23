"""
Decision Engine (V13) — trading decision SUPPORT for NIFTY index options
=======================================================================
Combines, for the last CLOSED 5-min candle:
  data quality -> risk state -> event/news vetoes -> market regime -> early-movement
  stage -> ML model -> empirical scenarios -> trade plan -> position size -> exit advice

Principles (all enforced in code):
  * A BUY is issued only for a setup with a VALIDATED out-of-sample edge
    (models/setup_edges.json, rebuilt by `python -m ml_pipeline.decision_engine fit`)
    or when the ML model itself passed validation. Otherwise the action is NO_TRADE
    and the full plan is still shown, marked HYPOTHETICAL, so you can watch it.
  * Scenario probabilities are EMPIRICAL: how NIFTY actually behaved after the same
    stage in the same intraday regime (history up to the fit date), with calibration
    measured on held-out days.
  * Delayed / stale data is labelled as such and blocks new trades.
"""

import json
import logging
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import (
    MODELS_DIR, LOT_SIZE_NIFTY, COST_INDEX_PTS, PAPER_TRADING_MODE, MAX_DAILY_LOSS,
    RISK_CAPITAL, RISK_PER_TRADE_PCT, MAX_DRAWDOWN_PCT, MAX_CONSEC_LOSSES, MIN_RR_T2,
    EVENT_BLOCK_BEFORE_MIN, EVENT_BLOCK_AFTER_MIN, NEWS_VETO_MIN_IMPACT, VIX_SPIKE_PCT,
    NIFTY_EXTREME_MOVE_PCT, LABEL_FIRST_ENTRY_MIN, LABEL_LAST_ENTRY_MIN,
)
from .features import build_features
from .market_state import movement_stages, intraday_regime, stage_of_last_bar

logger = logging.getLogger("Decision")
DELTA = 0.5
SCENARIO_PATH = MODELS_DIR / "scenario_model.json"
EDGES_PATH = MODELS_DIR / "setup_edges.json"
STAGE_ORDER = ["REVERSAL_UP", "CONFIRMED_UP", "EARLY_UP", "FALSE_BREAK_UP", "EXHAUSTION_UP",
               "REVERSAL_DN", "CONFIRMED_DN", "EARLY_DN", "FALSE_BREAK_DN", "EXHAUSTION_DN"]
STAGE_TEXT = {
    "EARLY": "Early opportunity: first impulse out of a tight range, not yet extended",
    "CONFIRMED": "Confirmed: the bar after the breakout held beyond the breakout level",
    "FALSE_BREAK": "False-breakout risk: pierced the range but closed back inside / failed",
    "EXHAUSTION": "Momentum exhaustion: long extended run, overbought/oversold, momentum stalling",
    "REVERSAL": "Trend reversal: decisive opposite bar right after exhaustion",
}


# ═══ 1. Empirical scenario model (+ setup edge table) ═════════════════════════

def _stage_key(st: pd.DataFrame) -> pd.Series:
    key = pd.Series("NONE", index=st.index, dtype=object)
    for s in reversed(STAGE_ORDER):          # earlier in list = higher priority -> assign last
        key[st[s]] = s
    return key


def _outcome_labels(df: pd.DataFrame, t_atr: float, s_atr: float, h: int):
    import contextlib, io
    from .labeler import generate_triple_barrier_labels
    with contextlib.redirect_stdout(io.StringIO()):
        _, m = generate_triple_barrier_labels(df, target_atr=t_atr, stop_atr=s_atr, horizon=h)
    return m


def fit_scenario_model(df: pd.DataFrame) -> Dict[str, Any]:
    """Fit bucket statistics on ALL history, and report calibration measured fit-on-H1 / test-on-H2."""
    df = df.reset_index(drop=True)
    X = build_features(df)
    st = movement_stages(X, df)
    key = _stage_key(st)
    reg = intraday_regime(X)
    atr = X["atr_14"].replace(0, np.nan)
    day = pd.to_datetime(df["timestamp"]).dt.date
    fwd = (df["close"].shift(-6) - df["close"]) / atr
    fwd[day.shift(-6) != day] = np.nan                         # same session only
    outs = {k: _outcome_labels(df, k, 0.7, 12) for k in (1.0, 2.0, 3.0)}
    valid = outs[1.0]["status"] != "skip"
    frame = pd.DataFrame({"stage": key, "regime": reg, "fwd": fwd, "day": day, "valid": valid})
    for k, m in outs.items():
        frame[f"up{int(k)}"] = (m["outcome_ce"] == "win").astype(float)
        frame[f"dn{int(k)}"] = (m["outcome_pe"] == "win").astype(float)
        frame[f"upstop{int(k)}"] = (m["outcome_ce"] == "loss").astype(float)
        frame[f"dnstop{int(k)}"] = (m["outcome_pe"] == "loss").astype(float)
    frame = frame[frame["valid"] & frame["fwd"].notna()]

    def stats(g: pd.DataFrame) -> Dict[str, Any]:
        q = g["fwd"].quantile([0.1, 0.25, 0.5, 0.75, 0.9])
        return {"n": int(len(g)), "q10": round(float(q[0.1]), 2), "q25": round(float(q[0.25]), 2),
                "q50": round(float(q[0.5]), 2), "q75": round(float(q[0.75]), 2), "q90": round(float(q[0.9]), 2),
                **{f"p_{c}": round(float(g[c].mean()), 3) for c in
                   ["up1", "up2", "up3", "dn1", "dn2", "dn3", "upstop1", "dnstop1"]}}

    def build(fr: pd.DataFrame) -> Dict[str, Any]:
        b = {"ALL": stats(fr)}
        for (s, r), g in fr.groupby(["stage", "regime"]):
            if len(g) >= 60:
                b[f"{s}|{r}"] = stats(g)
        for s, g in fr.groupby("stage"):
            if len(g) >= 60:
                b[f"{s}|*"] = stats(g)
        for r, g in fr.groupby("regime"):
            if len(g) >= 60:
                b[f"*|{r}"] = stats(g)
        return b

    days = sorted(frame["day"].unique())
    cut = days[len(days) // 2]
    h1, h2 = frame[frame["day"] < cut], frame[frame["day"] >= cut]
    b1 = build(h1)
    # calibration on H2 using H1 buckets
    cov, brier_m, brier_0, n = 0, 0.0, 0.0, 0
    base_p = b1["ALL"]["p_up1"]
    for (s, r), g in h2.groupby(["stage", "regime"]):
        bk = _lookup(b1, s, r)
        inside = ((g["fwd"] >= bk["q10"]) & (g["fwd"] <= bk["q90"])).sum()
        cov += int(inside); n += len(g)
        brier_m += float(((g["up1"] - bk["p_up1"]) ** 2).sum())
        brier_0 += float(((g["up1"] - base_p) ** 2).sum())
    model = {"fitted_at": datetime.now().isoformat(timespec="seconds"), "n_bars": int(len(frame)),
             "buckets": build(frame),
             "calibration_h2": {"q10_q90_coverage": round(cov / max(n, 1), 3), "target_coverage": 0.80,
                                "brier_p_up1": round(brier_m / max(n, 1), 4),
                                "brier_baseline_constant": round(brier_0 / max(n, 1), 4)}}
    SCENARIO_PATH.write_text(json.dumps(model, indent=1))
    return model


def fit_setup_edges(df: pd.DataFrame) -> Dict[str, Any]:
    """Out-of-sample edge of each stage, H1 and H2 separately, after costs."""
    from .research_v13 import stages_report
    rows = stages_report(df.reset_index(drop=True), build_features(df.reset_index(drop=True)))
    edges = {}
    for r in rows:
        if r["barrier"] != "1.2/0.7/6":
            continue
        k = f"{r['stage']}->{r['trade']}"
        h1, h2 = r["H1"], r["H2"]
        ok = all(h.get("n", 0) >= 40 and h.get("avg", -1) > 0 and h.get("pf", 0) >= 1.15 for h in (h1, h2))
        edges[k] = {"H1": h1, "H2": h2, "validated_edge": bool(ok)}
    out = {"fitted_at": datetime.now().isoformat(timespec="seconds"), "cost_index_pts": COST_INDEX_PTS, "edges": edges}
    EDGES_PATH.write_text(json.dumps(out, indent=1))
    return out


def _lookup(buckets: Dict[str, Any], stage: str, regime: str) -> Dict[str, Any]:
    for k in (f"{stage}|{regime}", f"{stage}|*", f"*|{regime}", "ALL"):
        if k in buckets:
            return {**buckets[k], "bucket": k}
    return {"n": 0, "bucket": "none"}


_scen_cache: Dict[str, Any] = {}


def _load_json(path: Path) -> Dict[str, Any]:
    key = str(path)
    try:
        mt = path.stat().st_mtime
        if key in _scen_cache and _scen_cache[key][0] == mt:
            return _scen_cache[key][1]
        v = json.loads(path.read_text())
        _scen_cache[key] = (mt, v)
        return v
    except Exception:
        return {}


# ═══ 2. Risk state (from the paper-trade ledger) ══════════════════════════════

def risk_state(now: Optional[datetime] = None) -> Dict[str, Any]:
    from .db_manager import get_connection
    now = now or datetime.now()
    try:
        conn = get_connection()
        t = pd.read_sql_query("SELECT entry_time, exit_time, net_pnl FROM paper_trades ORDER BY exit_time", conn)
        conn.close()
    except Exception:
        t = pd.DataFrame(columns=["entry_time", "exit_time", "net_pnl"])
    t = t.dropna(subset=["net_pnl"])
    today = t[t["exit_time"].astype(str).str[:10] == now.strftime("%Y-%m-%d")]
    pnl_today = float(today["net_pnl"].sum()) if len(today) else 0.0
    streak = 0
    for v in today["net_pnl"].iloc[::-1]:
        if v < 0:
            streak += 1
        else:
            break
    eq = RISK_CAPITAL + t["net_pnl"].cumsum() if len(t) else pd.Series([RISK_CAPITAL])
    peak = max(float(eq.max()), RISK_CAPITAL)
    dd_pct = (peak - float(eq.iloc[-1])) / peak * 100 if len(eq) else 0.0
    halt = []
    if pnl_today <= -MAX_DAILY_LOSS:
        halt.append(f"Daily loss limit hit (Rs.{-pnl_today:,.0f} >= Rs.{MAX_DAILY_LOSS:,.0f})")
    if streak >= MAX_CONSEC_LOSSES:
        halt.append(f"{streak} losses in a row today (limit {MAX_CONSEC_LOSSES}) — stop for the day")
    if dd_pct >= MAX_DRAWDOWN_PCT:
        halt.append(f"EMERGENCY: drawdown {dd_pct:.1f}% >= {MAX_DRAWDOWN_PCT}% — trading halted until reviewed")
    return {"capital": RISK_CAPITAL, "equity": round(float(eq.iloc[-1]), 0), "pnl_today": round(pnl_today, 0),
            "trades_today": int(len(today)), "loss_streak_today": streak, "drawdown_pct": round(dd_pct, 2),
            "max_risk_per_trade_rs": round(RISK_CAPITAL * RISK_PER_TRADE_PCT / 100, 0),
            "limits": {"daily_loss_rs": MAX_DAILY_LOSS, "max_consec_losses": MAX_CONSEC_LOSSES,
                       "max_drawdown_pct": MAX_DRAWDOWN_PCT, "risk_per_trade_pct": RISK_PER_TRADE_PCT},
            "halted": bool(halt), "halt_reasons": halt}


# ═══ 3. Main decision ═════════════════════════════════════════════════════════

def _fmt(x: float) -> float:
    return round(float(x), 1)


def _nearest_levels(direction: int, spot: float, cands: List[float], above_min: float) -> List[float]:
    if direction > 0:
        return sorted(c for c in cands if c and c > spot + above_min)
    return sorted((c for c in cands if c and c < spot - above_min), reverse=True)


def build_decision(candles: pd.DataFrame, ml: Dict[str, Any], ctx: Dict[str, Any], news: List[Dict[str, Any]],
                   events: List[Dict[str, Any]], chain: Dict[str, Any], now: Optional[datetime] = None,
                   stream: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    now = now or datetime.now()
    stream = stream or {}
    tick_idx = stream.get("index") or {}
    ticks_live = bool(tick_idx.get("live"))
    c = candles.reset_index(drop=True)
    # closed candles only
    last_ts = pd.to_datetime(c["timestamp"].iloc[-1])
    if last_ts + timedelta(minutes=5) > now:
        c = c.iloc[:-1]
        last_ts = pd.to_datetime(c["timestamp"].iloc[-1])
    X = build_features(c)
    st = movement_stages(X, c)
    reg_series = intraday_regime(X)
    row, last = X.iloc[-1], c.iloc[-1]
    spot, atr = float(last["close"]), float(row.get("atr_14", 15.0)) or 15.0
    regime = str(reg_series.iloc[-1])
    stages = stage_of_last_bar(st)
    box_hi, box_lo = float(st["box_hi"].iloc[-1]), float(st["box_lo"].iloc[-1])
    ema9 = float(c["close"].ewm(span=9, adjust=False).mean().iloc[-1])
    vwap = row.get("vwap")
    vwap = float(vwap) if vwap is not None and not (isinstance(vwap, float) and math.isnan(vwap)) else None
    day_mask = pd.to_datetime(c["timestamp"]).dt.date == last_ts.date()
    day_hi, day_lo = float(c.loc[day_mask, "high"].max()), float(c.loc[day_mask, "low"].min())
    prev = c.loc[pd.to_datetime(c["timestamp"]).dt.date < last_ts.date()]
    pdh = float(prev.groupby(pd.to_datetime(prev["timestamp"]).dt.date)["high"].max().iloc[-1]) if len(prev) else None
    pdl = float(prev.groupby(pd.to_datetime(prev["timestamp"]).dt.date)["low"].min().iloc[-1]) if len(prev) else None
    mins = last_ts.hour * 60 + last_ts.minute - 555

    no_trade: List[str] = []
    warnings: List[str] = []

    # ── data quality ──
    age_sec = (now - (last_ts + timedelta(minutes=5))).total_seconds()
    ix = (ctx or {}).get("indices", {})
    dq = {"last_closed_candle": str(last_ts), "candle_age_sec": int(age_sec),
          "candles_fresh": age_sec <= 450, "quotes_freshness": ix.get("freshness", "UNKNOWN"),
          "quotes_feed_age_min": ix.get("feed_age_min"),
          "global_data": "DELAYED (~15 min, Yahoo) — context only",
          "fii_dii": f"EOD {((ctx or {}).get('fii_dii') or {}).get('date')}",
          "tick_stream": {"connected": (stream.get("stream") or {}).get("connected"),
                          "index_tick_age_sec": tick_idx.get("age_sec"), "live": ticks_live}}
    if ticks_live:
        dq["quotes_freshness"] = "LIVE (ticks)"
    if not dq["candles_fresh"]:
        no_trade.append("DATA: last closed candle is not fresh — market closed, holiday, or feed down")
    if ix.get("freshness") != "LIVE" and not ticks_live:
        no_trade.append("DATA: index quotes are not live")
    if not (LABEL_FIRST_ENTRY_MIN <= mins <= LABEL_LAST_ENTRY_MIN):
        no_trade.append("TIME: outside the 9:25–14:45 decision window (no fresh entries near open/close)")

    # ── risk ──
    risk = risk_state(now)
    if risk["halted"]:
        no_trade += [f"RISK: {r}" for r in risk["halt_reasons"]]
    nifty_q = (ix.get("indices") or {}).get("NIFTY", {})
    vix = ix.get("vix") or {}
    if vix.get("chg_pct") is not None and vix["chg_pct"] >= VIX_SPIKE_PCT:
        no_trade.append(f"EMERGENCY: India VIX up {vix['chg_pct']:.1f}% today — volatility shock")
    if nifty_q.get("chg_pct") is not None and abs(nifty_q["chg_pct"]) >= NIFTY_EXTREME_MOVE_PCT:
        no_trade.append(f"EMERGENCY: NIFTY {nifty_q['chg_pct']:+.1f}% today — extreme move regime")

    # ── events & news ──
    for e in events or []:
        if e.get("impact") == "HIGH" and -EVENT_BLOCK_AFTER_MIN <= e.get("minutes_away", 9999) <= EVENT_BLOCK_BEFORE_MIN:
            no_trade.append(f"EVENT: {e['name']} ({e['minutes_away']:+d} min) — wait for the reaction")
    fresh_unpriced = [n for n in (news or []) if n.get("impact", 0) >= NEWS_VETO_MIN_IMPACT and n.get("reaction") == "PENDING"
                      and (now - pd.to_datetime(n["published_at"])).total_seconds() < 1200]
    if fresh_unpriced:
        no_trade.append(f"NEWS: high-impact headline < 20 min old, market reaction not yet clear: \"{fresh_unpriced[0]['title'][:90]}\"")
    event_driven = bool(fresh_unpriced) or any(abs(e.get("minutes_away", 9999)) <= 120 for e in events or [] if e.get("impact") == "HIGH")

    # ── regime (composite) ──
    ra = (ctx or {}).get("risk_appetite", {})
    vol_state = "HIGH" if regime == "HIGH_VOL" or (vix.get("level") or 0) >= 20 else "LOW" if regime == "LOW_VOL" else "NORMAL"
    trend = "STRONG_BULL" if regime == "TREND_UP" else "STRONG_BEAR" if regime == "TREND_DOWN" else "SIDEWAYS"
    regime_block = {"intraday": regime, "trend": trend, "volatility": vol_state, "event_driven": event_driven,
                    "risk_appetite": ra.get("label", "UNKNOWN"), "risk_drivers": ra.get("drivers", []),
                    "sector_rotation": ix.get("rotation"),
                    "breadth": {k: (ctx.get("breadth") or {}).get(k) for k in ("advancers", "decliners", "heavyweight_contribution_pct")},
                    "strategy_note": {
                        "TREND_UP": "Trend day: only consider pullback entries in the trend direction; never fade.",
                        "TREND_DOWN": "Trend day: only consider pullback entries in the trend direction; never fade.",
                        "RANGE": "Range: breakouts fail more often than not here — prefer NO TRADE.",
                        "HIGH_VOL": "High volatility: wider stops needed -> smaller size; most setups lose to costs.",
                        "LOW_VOL": "Low volatility: moves too small to pay option costs — NO TRADE.",
                    }.get(regime, "")}

    # ── early-movement stages + historical evidence ──
    edges = _load_json(EDGES_PATH).get("edges", {})
    stage_info = {}
    for d, name in (("UP", "bullish"), ("DN", "bearish")):
        s = stages[d]
        if s == "NONE":
            continue
        side = "CE" if (d == "UP" and s in ("EARLY", "CONFIRMED")) or (d == "DN" and s in ("FALSE_BREAK", "EXHAUSTION", "REVERSAL")) else "PE"
        if s == "REVERSAL":
            side = "PE" if d == "DN" else "CE"
        ek = f"{s}_{d}->{side}"
        e = edges.get(ek, {})
        stage_info[name] = {"stage": s, "meaning": STAGE_TEXT[s], "implied_trade": f"BUY_{side}",
                            "historical_H1": e.get("H1"), "historical_H2": e.get("H2"),
                            "validated_edge": bool(e.get("validated_edge", False))}
        if not e.get("validated_edge"):
            h2 = e.get("H2") or {}
            if h2.get("n"):
                warnings.append(f"{s}_{d}: historically {h2.get('avg'):+.1f} pts/trade after costs "
                                f"(win {h2.get('win', 0)*100:.0f}%, n={h2.get('n')}) — no proven edge")

    evidence = []
    r1, cpos, rsi = float(row.get("ret1_atr", 0)), float(row.get("close_position", 0.5)), float(row.get("rsi_14", 50))
    vsr = row.get("volume_surge_ratio")
    evidence.append(f"Last candle {r1:+.2f} ATR, closed at {cpos*100:.0f}% of its range, RSI {rsi:.0f}")
    if vsr is not None and not (isinstance(vsr, float) and math.isnan(vsr)):
        evidence.append(f"Relative volume (NIFTY fut) {float(vsr):.2f}x")
    evidence.append(f"Price {spot - ema9:+.1f} pts vs EMA9; 30-min run {float(row.get('run_up_atr_6',0)):.1f} ATR up / {float(row.get('run_dn_atr_6',0)):.1f} ATR down")
    if vwap:
        evidence.append(f"NIFTY {'above' if spot > vwap else 'below'} VWAP {vwap:.1f}")
    evidence.append(f"6-bar range {box_lo:.1f}–{box_hi:.1f} ({(box_hi-box_lo)/atr:.1f} ATR)")

    # ── direction bias (explained, not a trade by itself) ──
    p_ce = float((ml.get("probabilities") or {}).get("BUY_CE", 0)) / 100
    p_pe = float((ml.get("probabilities") or {}).get("BUY_PE", 0)) / 100
    score, why = 0.0, []
    if stages["UP"] in ("EARLY", "CONFIRMED"): score += 1; why.append(f"bullish stage {stages['UP']}")
    if stages["DN"] in ("EARLY", "CONFIRMED"): score -= 1; why.append(f"bearish stage {stages['DN']}")
    if stages["UP"] in ("EXHAUSTION", "FALSE_BREAK") or stages["DN"] == "REVERSAL": score -= 0.5; why.append("upside exhaustion / failed breakout")
    if stages["DN"] in ("EXHAUSTION", "FALSE_BREAK") or stages["UP"] == "REVERSAL": score += 0.5; why.append("downside exhaustion / failed breakdown")
    if regime == "TREND_UP": score += 0.5; why.append("intraday uptrend")
    if regime == "TREND_DOWN": score -= 0.5; why.append("intraday downtrend")
    if p_ce > p_pe + 0.1: score += 0.5; why.append(f"model CE {p_ce*100:.0f}% > PE {p_pe*100:.0f}%")
    if p_pe > p_ce + 0.1: score -= 0.5; why.append(f"model PE {p_pe*100:.0f}% > CE {p_ce*100:.0f}%")
    if ra.get("label") == "RISK_ON": score += 0.25; why.append("global risk-on")
    if ra.get("label") == "RISK_OFF": score -= 0.25; why.append("global risk-off")
    bias = "BULLISH" if score >= 1 else "BEARISH" if score <= -1 else "NEUTRAL"
    direction = 1 if bias == "BULLISH" else -1 if bias == "BEARISH" else (1 if score >= 0 else -1)

    # ── scenarios (empirical) ──
    sm = _load_json(SCENARIO_PATH)
    skey = next((s for s in STAGE_ORDER if bool(st[s].iloc[-1])), "NONE")
    bk = _lookup(sm.get("buckets", {}), skey, regime) if sm else {"n": 0}
    up = direction > 0
    pT = {k: bk.get(f"p_{'up' if up else 'dn'}{k}") for k in (1, 2, 3)}
    p_stop_first = bk.get(f"p_{'up' if up else 'dn'}stop1")

    # ── trade plan (always built; HYPOTHETICAL unless a validated edge exists) ──
    d = direction
    lv = []
    if chain:
        lv += [chain.get("ce_wall"), chain.get("pe_wall")]
    lv += [day_hi, day_lo, pdh, pdl]
    struct_stop = box_lo - 0.1 * atr if d > 0 else box_hi + 0.1 * atr
    stop = struct_stop if abs(spot - struct_stop) <= 1.2 * atr else spot - d * 0.7 * atr
    if abs(spot - stop) < 0.5 * atr:
        stop = spot - d * 0.5 * atr
    t1 = spot + d * 1.0 * atr
    near = _nearest_levels(d, spot, [x for x in lv if x], 1.2 * atr)
    t2 = near[0] if near and abs(near[0] - spot) <= 2.5 * atr else spot + d * 2.0 * atr
    t3_c = [x for x in near if abs(x - spot) > abs(t2 - spot) + 0.5 * atr]
    t3 = t3_c[0] if t3_c and abs(t3_c[0] - spot) <= 4 * atr else spot + d * 3.0 * atr
    risk_pts = abs(spot - stop)
    rr = {f"T{i}": round(abs(t - spot) / risk_pts, 2) for i, t in enumerate((t1, t2, t3), 1)}
    conservative = (max(box_hi, ema9) if d > 0 else min(box_lo, ema9))
    if (conservative - spot) * d >= 0:
        conservative = spot - d * 0.3 * atr
    prem = (chain or {}).get("ce_ltp" if d > 0 else "pe_ltp") or ml.get("ce_premium" if d > 0 else "pe_premium") or 0.0
    atm_strike = round(spot / 50.0) * 50.0
    live_opt = next((o for o in stream.get("options", []) if o.get("live") and o.get("strike") == atm_strike
                     and o.get("type") == ("CE" if d > 0 else "PE")), None)
    if live_opt:
        prem = float(live_opt["ltp"])                       # real-time premium from the tick stream
    sym = (chain or {}).get("ce_symbol" if d > 0 else "pe_symbol")
    # V14: premium at a NIFTY level priced with the calibrated option model (IV from India VIX x
    # days-to-expiry ratio, time decay to +30 min, real expiry calendar) instead of "0.5 x index move".
    _opt_px, _basis = None, 0.0
    try:
        from .option_setups import pricer as _pricer
        from .option_backtest import expiry_table, pick_expiry
        from .option_pricing import b76, tau
        _pr = _pricer()
        _exp = pick_expiry(now.date(), expiry_table(), "skip0")
        if _exp is not None:
            _dte = _pr.cal.sessions_between(now.date(), _exp)
            _side = "CE" if d > 0 else "PE"
            _iv = _pr.iv(now.date(), max(_dte, 1), 0, _side)
            _fwd = np.exp(_pr.c.get("carry_annual", 0.06) * max((_exp - now.date()).days, 0) / 365.0)
            _t_now = tau(now, _exp, _pr.cal, _pr.s)
            _t_30 = tau(now + timedelta(minutes=30), _exp, _pr.cal, _pr.s)
            _now_model = float(b76(spot * _fwd, atm_strike, _t_now, _iv, d))
            _opt_px = lambda lvl: float(b76(lvl * _fwd, atm_strike, max(_t_30, 1e-8), _iv, d))
            if not prem:
                prem = round(_now_model, 1)
            _basis = prem - _now_model                 # keep the live premium as the anchor
    except Exception as e:
        warnings.append(f"option pricer unavailable ({str(e)[:60]}) — premiums use the 0.5-delta approximation")

    def to_prem(level):
        if not prem:
            return None
        if _opt_px is not None:
            return round(max(0.05, _opt_px(level) + _basis), 1)
        return round(max(0.05, prem + DELTA * (level - spot) * d), 1)
    risk_per_lot = (DELTA * risk_pts + COST_INDEX_PTS * DELTA) * LOT_SIZE_NIFTY
    if _opt_px is not None:
        risk_per_lot = (prem - (to_prem(stop) or prem)) * LOT_SIZE_NIFTY + 2.5 * LOT_SIZE_NIFTY
    lots = int(risk["max_risk_per_trade_rs"] // risk_per_lot) if risk_per_lot > 0 else 0

    setup_ek = None
    for dd, nm in (("UP", "bullish"), ("DN", "bearish")):
        si = stage_info.get(nm)
        if si and si["implied_trade"] == ("BUY_CE" if d > 0 else "BUY_PE"):
            setup_ek = si
    validated_setup = bool(setup_ek and setup_ek["validated_edge"])
    model_ok = bool(ml.get("validated")) and ml.get("signal") == ("BUY_CE" if d > 0 else "BUY_PE")

    if not (validated_setup or model_ok):
        no_trade.append("EDGE: no setup or model with a validated out-of-sample edge right now "
                        "(historical backtests of these patterns lose money after costs)")
    if bias == "NEUTRAL":
        no_trade.append("SETUP: no clear direction — evidence is mixed")
    if rr["T2"] < MIN_RR_T2:
        no_trade.append(f"RISK/REWARD: only 1:{rr['T2']} to T2 (minimum 1:{MIN_RR_T2})")
    if lots < 1:
        no_trade.append(f"SIZE: 1 lot risks Rs.{risk_per_lot:,.0f} > max Rs.{risk['max_risk_per_trade_rs']:,.0f} per trade")
    if regime == "LOW_VOL":
        no_trade.append("REGIME: low volatility — expected move too small to cover option costs")

    action = "NO_TRADE" if no_trade else ("BUY_CE" if d > 0 else "BUY_PE")

    # ── V14: option-buying setup (ATC) judged on OPTION P&L, with a real option plan ──
    setup_block = None
    try:
        from .option_setups import evaluate as _eval_setup
        setup_block = _eval_setup(candles, now, float(tick_idx["ltp"]) if ticks_live else None)
    except Exception as e:
        warnings.append(f"Option-setup engine error: {str(e)[:100]}")
    if setup_block and setup_block.get("status") == "ACTIVE":
        hard = [r for r in no_trade if r.split(":")[0] in ("DATA", "RISK", "EMERGENCY", "EVENT", "NEWS")]
        val = setup_block.get("validation") or {}
        if val.get("validated") and not hard:
            action = "BUY_CE" if setup_block["side"] == "CE" else "BUY_PE"
            no_trade = []
            op_ = setup_block.get("option_plan") or {}
            plan.update({"hypothetical": False, "instrument": op_.get("instrument", plan["instrument"]),
                         "direction": "CE (bullish)" if setup_block["side"] == "CE" else "PE (bearish)",
                         "setup": "ATC", "option_plan": op_,
                         "holding_period": "Hold to 15:10; premium stop -35% on a 5-min close; no targets"})
        else:
            if (setup_block["side"] == "CE") != (d > 0):
                plan["note"] = (f"SUPERSEDED: the ATC setup (the only setup with option-P&L evidence) points "
                                f"{setup_block['side']}. This stage-based plan has NO proven edge — ignore it.")
            warnings.append(f"ATC setup ACTIVE ({setup_block['side']}, {setup_block.get('strength')}) — "
                            f"{val.get('state', 'CANDIDATE')} ({val.get('paper_trades', 0)}/{val.get('required', 30)} "
                            "real-quote paper trades). Paper-traded automatically; not a real-money signal yet.")

    # Real-time (between candle closes): has the confirmation level already been crossed?
    live_block = None
    if ticks_live:
        lp = float(tick_idx["ltp"])
        conf_lvl = spot + d * 0.2 * atr
        live_block = {"spot": lp, "move_since_last_close_pts": round(lp - spot, 1),
                      "confirmation_level": _fmt(conf_lvl),
                      "confirmation_crossed_now": bool((lp - conf_lvl) * d > 0),
                      "stop_breached_now": bool((lp - stop) * d < 0),
                      "note": "Live tick view — the plan is re-evaluated at the next 5-min close; "
                              "a cross here is an EARLY WARNING, not a confirmed entry."}
    side_txt = "CE (bullish)" if d > 0 else "PE (bearish)"
    plan = {
        "hypothetical": action == "NO_TRADE",
        "instrument": sym or f"NIFTY ATM {'CE' if d > 0 else 'PE'}",
        "direction": side_txt,
        "entry": {
            "aggressive": {"index_range": [_fmt(spot - 0.1 * atr), _fmt(spot + 0.1 * atr)], "premium": prem or None,
                           "how": "At market on the next candle open, only if the confirmation below is already true"},
            "conservative": {"index_range": sorted([_fmt(conservative - 0.1 * atr), _fmt(conservative + 0.1 * atr)]),
                             "premium": to_prem(conservative), "how": "Limit order on a pullback to the breakout level / EMA9"},
            "confirmation": (f"5-min close {'above' if d > 0 else 'below'} {_fmt(spot + d * 0.2 * atr)} "
                             f"with relative volume >= 1.2x and NIFTY {'above' if d > 0 else 'below'} VWAP"
                             + (f" ({vwap:.1f})" if vwap else "")),
        },
        "stop_loss": {"index": _fmt(stop), "premium": to_prem(stop), "risk_index_pts": _fmt(risk_pts)},
        "targets": [
            {"name": "T1", "index": _fmt(t1), "premium": to_prem(t1), "rr": rr["T1"], "p_hit_hist": pT[1], "action": "Book 50%, move stop to entry"},
            {"name": "T2", "index": _fmt(t2), "premium": to_prem(t2), "rr": rr["T2"], "p_hit_hist": pT[2], "action": "Book 25%, trail stop 1 ATR behind price"},
            {"name": "T3", "index": _fmt(t3), "premium": to_prem(t3), "rr": rr["T3"], "p_hit_hist": pT[3], "action": "Exit the rest"},
        ],
        "p_stop_before_T1_hist": p_stop_first,
        "holding_period": "15–60 min; exit everything by 15:15; time-stop after 12 candles without T1",
        "invalidation": [
            f"5-min close back {'below' if d > 0 else 'above'} {_fmt(box_hi if d > 0 else box_lo)} (breakout level) -> exit",
            f"Close {'below' if d > 0 else 'above'} VWAP" + (f" {vwap:.1f}" if vwap else "") + " after entry -> exit",
            "India VIX jumps > 5% intraday or a high-impact headline against the trade -> exit / tighten",
            "No progress to T1 within 12 candles -> exit (time stop)",
        ],
        "position": {"lots": max(lots, 0), "lot_size": LOT_SIZE_NIFTY, "risk_per_lot_rs": round(risk_per_lot, 0),
                     "max_risk_rs": risk["max_risk_per_trade_rs"], "rule": f"risk <= {RISK_PER_TRADE_PCT}% of capital"},
        "do_not": ["Do not average down / add to a losing position", "Do not move the stop further away",
                   "Do not re-enter the same move after a stop-out within 15 min"],
    }

    atr_r = lambda q: _fmt(spot + q * atr) if q is not None else None
    scenarios = {
        "bucket_used": bk.get("bucket"), "sample_size": bk.get("n"),
        "best": {"what": f"Momentum continues {'up' if d > 0 else 'down'} toward T2/T3",
                 "index_level": _fmt(t2), "premium": to_prem(t2), "probability_hist": pT[2],
                 "confirmation": plan["entry"]["confirmation"],
                 "action": "If in the trade: book 50% at T1, 25% at T2, trail the rest. If not: do not chase after T1 is hit."},
        "base": {"what": "Most likely 30-min path (middle 50% of historical outcomes)",
                 "index_range": [atr_r(bk.get("q25")), atr_r(bk.get("q75"))], "median": atr_r(bk.get("q50")),
                 "probability_hist": 0.5,
                 "action": "Sideways/choppy: no edge -> stay flat; if in a trade, honour the time stop."},
        "worst": {"what": "Move fails / reverses",
                  "index_level": atr_r(bk.get("q10") if d > 0 else bk.get("q90")),
                  "stop_level": _fmt(stop), "premium_at_stop": to_prem(stop),
                  "probability_hist": p_stop_first,
                  "action": "Exit at the stop. Never widen it, never average down."},
        "calibration_on_unseen_days": (sm or {}).get("calibration_h2"),
    }

    return {
        "symbol": "NIFTY", "decided_for_candle": str(last_ts), "generated_at": now.isoformat(timespec="seconds"),
        "spot": spot, "atr_pts": _fmt(atr),
        "action": action, "bias": bias, "bias_reasons": why, "live": live_block,
        "no_trade_reasons": no_trade, "warnings": warnings,
        "data_quality": dq, "regime": regime_block,
        "early_detection": {"stages": stage_info, "evidence": evidence},
        "model": {k: ml.get(k) for k in ("signal", "confidence", "probabilities", "validated", "reason")},
        "plan": plan, "scenarios": scenarios, "option_setup": setup_block,
        "levels": {"day_high": day_hi, "day_low": day_lo, "prev_day_high": pdh, "prev_day_low": pdl,
                   "ce_oi_wall": (chain or {}).get("ce_wall"), "pe_oi_wall": (chain or {}).get("pe_wall"),
                   "pcr_atm10": (chain or {}).get("pcr"), "vwap": vwap},
        "news": (news or [])[:8], "events": (events or [])[:6], "risk": risk,
        "paper_mode": PAPER_TRADING_MODE,
    }


# ═══ 4. Exit advice for an open position ═════════════════════════════════════

def exit_advice(candles: pd.DataFrame, pos: Dict[str, Any], news: List[Dict[str, Any]] = None,
                ctx: Dict[str, Any] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    """pos = {side:'CE'|'PE', entry_spot, entry_premium, stop, t1, t2, t3, entry_time, booked_t1, booked_t2}"""
    now = now or datetime.now()
    c = candles.reset_index(drop=True)
    if pd.to_datetime(c["timestamp"].iloc[-1]) + timedelta(minutes=5) > now:
        c = c.iloc[:-1]
    X = build_features(c)
    st = movement_stages(X, c)
    stg = stage_of_last_bar(st)
    d = 1 if pos["side"] == "CE" else -1
    last = c.iloc[-1]
    px, hi, lo = float(last["close"]), float(last["high"]), float(last["low"])
    atr = float(X["atr_14"].iloc[-1])
    ema9 = float(c["close"].ewm(span=9, adjust=False).mean().iloc[-1])
    entry_t = pd.to_datetime(pos["entry_time"])
    bars = int((pd.to_datetime(last["timestamp"]) - entry_t).total_seconds() // 300)
    fav_hi = hi if d > 0 else lo
    stop = float(pos["stop"])
    actions, reasons = [], []
    new_stop = stop

    if (lo - stop) * d <= 0 if d > 0 else (hi - stop) * d <= 0:
        return {"action": "EXIT", "reasons": [f"Stop {stop} hit"], "new_stop": stop}
    if (fav_hi - float(pos["t3"])) * d >= 0:
        return {"action": "EXIT", "reasons": ["T3 reached — exit the rest"], "new_stop": stop}
    if (fav_hi - float(pos["t2"])) * d >= 0 and not pos.get("booked_t2"):
        actions.append("BOOK_PARTIAL_25"); reasons.append("T2 reached — book 25%")
        new_stop = max(stop, px - atr) if d > 0 else min(stop, px + atr)
    if (fav_hi - float(pos["t1"])) * d >= 0 and not pos.get("booked_t1"):
        actions.append("BOOK_PARTIAL_50"); reasons.append("T1 reached — book 50%")
        new_stop = max(new_stop, float(pos["entry_spot"])) if d > 0 else min(new_stop, float(pos["entry_spot"]))
    if pos.get("booked_t1") and (px - ema9) * d < 0:
        return {"action": "EXIT", "reasons": ["Momentum lost after T1 (close crossed EMA9 against the trade)"], "new_stop": new_stop}
    if (d > 0 and stg["UP"] in ("EXHAUSTION", "FALSE_BREAK")) or (d < 0 and stg["DN"] in ("EXHAUSTION", "FALSE_BREAK")):
        actions.append("TIGHTEN_STOP"); reasons.append(f"{stg['UP' if d > 0 else 'DN']} in the trade's direction — protect profits")
        new_stop = max(new_stop, px - 0.5 * atr) if d > 0 else min(new_stop, px + 0.5 * atr)
    if (d > 0 and stg["DN"] in ("REVERSAL", "EARLY", "CONFIRMED")) or (d < 0 and stg["UP"] in ("REVERSAL", "EARLY", "CONFIRMED")):
        return {"action": "EXIT", "reasons": ["Opposite-direction move has started"], "new_stop": new_stop}
    if bars >= 12 and not pos.get("booked_t1"):
        return {"action": "EXIT", "reasons": ["Time stop: 12 candles without reaching T1"], "new_stop": new_stop}
    if now.hour * 60 + now.minute >= 15 * 60 + 15:
        return {"action": "EXIT", "reasons": ["15:15 — no overnight option buying"], "new_stop": new_stop}
    adverse_news = [n for n in (news or []) if n.get("impact", 0) >= NEWS_VETO_MIN_IMPACT
                    and (n.get("polarity", 0) * d) < 0 and pd.to_datetime(n["published_at"]) >= entry_t]
    if adverse_news:
        actions.append("TIGHTEN_STOP"); reasons.append(f"High-impact news against the trade: {adverse_news[0]['title'][:80]}")
        new_stop = max(new_stop, px - 0.4 * atr) if d > 0 else min(new_stop, px + 0.4 * atr)
    if new_stop != stop and "TIGHTEN_STOP" not in actions:
        actions.append("MOVE_STOP")
    if not actions:
        actions.append("HOLD"); reasons.append("Trade intact: above stop, momentum not lost")
    reasons.append("Do NOT add to this position")
    return {"action": "+".join(actions), "reasons": reasons, "new_stop": round(new_stop, 1), "bars_held": bars,
            "unrealised_index_pts": round((px - float(pos["entry_spot"])) * d, 1)}


if __name__ == "__main__":
    import sys, warnings
    warnings.filterwarnings("ignore"); logging.disable(logging.INFO)
    from .db_manager import load_candles_with_futures_volume
    if len(sys.argv) > 1 and sys.argv[1] == "fit":
        df = load_candles_with_futures_volume("NIFTY", "FIVE_MINUTE")
        sm = fit_scenario_model(df)
        print("scenario buckets:", len(sm["buckets"]), "| calibration on unseen days:", sm["calibration_h2"])
        ed = fit_setup_edges(df)
        print("validated setups:", [k for k, v in ed["edges"].items() if v["validated_edge"]] or "NONE")
