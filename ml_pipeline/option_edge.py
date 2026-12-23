"""
Option-P&L edge model (V14) — "Is buying a NIFTY CE / PE worth it RIGHT NOW?"
=============================================================================
Instead of predicting index direction, this learns the expected NET premium P&L of buying the ATM
CE or PE at a decision time, using only information known at that time. Target = premium P&L after
time decay, IV and full costs (calibrated pricer; real 1-min premiums used to verify).

Decision slots: every 15 minutes 09:30-14:30 (entry at the bar OPEN at the slot time).
Exit variants: T60 (60 min), T120 (120 min), EOD (15:10), each with a protective premium stop -35%
checked on 5-min closes. Expiry: nearest weekly, skipping expiry-day (0 DTE) -> next weekly.

Validation: walk-forward by trading day (5 blocks, model never sees the test days), thresholds picked on
the first 60% of out-of-sample days, judged on the last 40% (holdout). One position at a time, max 2 per day.
A variant is VALIDATED only if the holdout is positive with PF >= 1.2, >= 40 trades, bootstrap CI > 0
and the selection period is also positive. Otherwise the live engine keeps NO TRADE.

CLI: python -m ml_pipeline.option_edge build | train | report
"""
import json
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, MODELS_DIR, LOT_SIZE_NIFTY
from .db_manager import get_connection, load_candles_with_futures_volume
from .option_pricing import Pricer, SessionCalendar, ensure_vix_history, load_calibration, b76, tau
from .option_backtest import expiry_table, pick_expiry, costs, metrics

logger = logging.getLogger("OptionEdge")
MODELS = MODELS_DIR
DATA_PATH = MODELS / "option_edge_slots.pkl"
MODEL_PATH = MODELS / "option_edge_model.pkl"
REPORT_PATH = MODELS / "option_edge_report.json"
SLOT_TIMES = [f"{h:02d}:{m:02d}" for h in range(9, 15) for m in (0, 15, 30, 45)
              if "09:30" <= f"{h:02d}:{m:02d}" <= "14:30"]
EXITS = {"T60": 60, "T120": 120, "EOD": None}
STOP_FRAC = 0.35
LAST_EXIT = "15:10"
FEATURES = ["tod_min", "dte", "iv_now", "rv_6", "rv_day", "rv_prev_day", "rv6_iv", "rvday_iv",
            "or_width", "range_so_far", "ret_open_atr", "ret_30m_atr", "ret_60m_atr", "pos_in_range",
            "gap_rng", "ext_ema20_atr", "ema20_slope_atr", "prev_ret", "prev_close_loc", "vix_chg",
            "fii_fut_ratio", "fii_fut_ratio_chg5", "client_fut_ratio", "fii_opt_net", "pcr_prev",
            "dist_call_wall_atr", "dist_put_wall_atr", "breakeven_move_atr"]


# ─── context tables (daily, known before the session) ───────────────────────
def daily_context() -> pd.DataFrame:
    conn = get_connection()
    try:
        po = pd.read_sql("SELECT * FROM participant_oi", conn)
    except Exception:
        po = pd.DataFrame()
    eod = pd.read_sql("""SELECT date, expiry, strike, optionType, oi FROM option_eod
                         WHERE optionType IN ('CE','PE') AND oi > 0""", conn)
    conn.close()
    ctx = pd.DataFrame()
    if not po.empty:
        f = po[po.client_type == "FII"].set_index("date")
        c = po[po.client_type == "Client"].set_index("date")
        ctx["fii_fut_ratio"] = f.fut_idx_long / (f.fut_idx_long + f.fut_idx_short)
        ctx["client_fut_ratio"] = c.fut_idx_long / (c.fut_idx_long + c.fut_idx_short)
        # FII index options: (call long - call short) - (put long - put short), scaled -> bullish if > 0
        ctx["fii_opt_net"] = ((f.opt_idx_call_long - f.opt_idx_call_short) - (f.opt_idx_put_long - f.opt_idx_put_short)) / \
                             (f.opt_idx_call_long + f.opt_idx_call_short + f.opt_idx_put_long + f.opt_idx_put_short)
        ctx = ctx.sort_index()
        ctx["fii_fut_ratio_chg5"] = ctx["fii_fut_ratio"].diff(5)
    if not eod.empty:
        rows = []
        for d, g in eod.groupby("date"):
            e = sorted(g.expiry.unique())
            near = g[g.expiry == (e[1] if len(e) > 1 and e[0] == d else e[0])]
            ce, pe = near[near.optionType == "CE"], near[near.optionType == "PE"]
            rows.append({"date": d, "pcr_prev": pe.oi.sum() / max(ce.oi.sum(), 1),
                         "call_wall": float(ce.loc[ce.oi.idxmax(), "strike"]) if len(ce) else np.nan,
                         "put_wall": float(pe.loc[pe.oi.idxmax(), "strike"]) if len(pe) else np.nan})
        w = pd.DataFrame(rows).set_index("date")
        ctx = ctx.join(w, how="outer") if len(ctx) else w
    ctx.index = pd.to_datetime(ctx.index).date
    return ctx.sort_index()


# ─── slot dataset ───────────────────────────────────────────────────────────
def _rv(r: np.ndarray) -> float:
    r = r[np.isfinite(r)]
    return float(np.sqrt(np.mean(r ** 2) * 75 * 252)) if len(r) >= 2 else np.nan


def intraday_atr(g: pd.DataFrame) -> pd.Series:
    """Average 5-min bar range of TODAY's bars (resets daily) — the ATR used by the slot features."""
    return (g["high"] - g["low"]).rolling(14, min_periods=5).mean()


def day_hist(prev: pd.DataFrame, rng_hist: List[float], vix: pd.Series, d: date) -> dict:
    """Pre-session facts for day d from the previous session's 5-min bars and recent daily ranges."""
    pr = np.diff(np.log(prev["close"].to_numpy(float)))
    v_prev = vix[vix.index < pd.Timestamp(d)]
    return {"avg_rng": float(np.mean(rng_hist[-10:])), "prev_close": float(prev["close"].iloc[-1]),
            "prev_closes": prev["close"].to_numpy(float)[-30:], "rv_prev": _rv(pr),
            "prev_ret": float(prev["close"].iloc[-1] / prev["open"].iloc[0] - 1) * 100,
            "prev_close_loc": float((prev["close"].iloc[-1] - prev["low"].min()) / max(prev["high"].max() - prev["low"].min(), 1)),
            "vix_chg": float(v_prev.iloc[-1] / v_prev.iloc[-2] - 1) if len(v_prev) > 1 else 0.0}


def prev_context(ctx: pd.DataFrame, d: date) -> dict:
    prior = [x for x in ctx.index if x < d] if len(ctx) else []
    return ctx.loc[prior[-1]].to_dict() if prior else {}


def slot_features(day_bars: pd.DataFrame, k: int, ctx_prev: dict, hist: dict, pricer: Pricer, dte: int,
                  expiry: date, day: date) -> dict:
    """Features at slot bar index k (bars < k are closed; entry at open of bar k). Shared with live."""
    closes = day_bars["close"].to_numpy(float)
    highs, lows = day_bars["high"].to_numpy(float), day_bars["low"].to_numpy(float)
    o0 = float(day_bars["open"].iloc[0])
    atr = hist["atr"]
    S = float(day_bars["open"].iloc[k])
    r = np.diff(np.log(closes[:k])) if k >= 2 else np.array([])
    iv_now = pricer.iv(day, max(dte, 1), 0, "CE")
    rv6, rvd = _rv(r[-6:]), _rv(r)
    hi, lo = highs[:k].max(), lows[:k].min()
    orr = (highs[:6].max() - lows[:6].min()) / hist["avg_rng"] if k >= 6 else np.nan
    ema = pd.Series(np.r_[hist["prev_closes"], closes[:k]]).ewm(span=20, adjust=False).mean().to_numpy()
    # breakeven: index move for ATM to cover 60-min decay + costs (pricer, constant IV)
    ts = day_bars["ts"].iloc[k].to_pydatetime()
    T0, T1 = tau(ts, expiry, pricer.cal, pricer.s), tau(ts + timedelta(minutes=60), expiry, pricer.cal, pricer.s)
    K = round(S / 50) * 50
    p0 = float(b76(S, K, T0, iv_now, 1))
    mv = np.arange(0, 400, 2.0)
    p1 = b76(S + mv, K, max(T1, 1e-7), iv_now, 1)
    net = p1 - p0 - costs(p0, p1, pricer.c.get("half_spread_pts", 0.5))
    be = float(mv[np.argmax(net > 0)]) if (net > 0).any() else 400.0
    call_w, put_w = ctx_prev.get("call_wall", np.nan), ctx_prev.get("put_wall", np.nan)
    return {
        "tod_min": (ts.hour * 60 + ts.minute) - 555, "dte": dte, "iv_now": iv_now, "rv_6": rv6, "rv_day": rvd,
        "rv_prev_day": hist["rv_prev"], "rv6_iv": rv6 / iv_now if iv_now else np.nan,
        "rvday_iv": rvd / iv_now if iv_now else np.nan, "or_width": orr,
        "range_so_far": (hi - lo) / hist["avg_rng"], "ret_open_atr": (closes[k - 1] - o0) / atr,
        "ret_30m_atr": (closes[k - 1] - closes[max(k - 7, 0)]) / atr,
        "ret_60m_atr": (closes[k - 1] - closes[max(k - 13, 0)]) / atr,
        "pos_in_range": (closes[k - 1] - lo) / (hi - lo) if hi > lo else 0.5,
        "gap_rng": (o0 - hist["prev_close"]) / hist["avg_rng"],
        "ext_ema20_atr": (closes[k - 1] - ema[-1]) / atr, "ema20_slope_atr": (ema[-1] - ema[-4]) / atr,
        "prev_ret": hist["prev_ret"], "prev_close_loc": hist["prev_close_loc"], "vix_chg": hist["vix_chg"],
        "fii_fut_ratio": ctx_prev.get("fii_fut_ratio", np.nan), "fii_fut_ratio_chg5": ctx_prev.get("fii_fut_ratio_chg5", np.nan),
        "client_fut_ratio": ctx_prev.get("client_fut_ratio", np.nan), "fii_opt_net": ctx_prev.get("fii_opt_net", np.nan),
        "pcr_prev": ctx_prev.get("pcr_prev", np.nan),
        "dist_call_wall_atr": (call_w - S) / atr if np.isfinite(call_w) else np.nan,
        "dist_put_wall_atr": (S - put_w) / atr if np.isfinite(put_w) else np.nan,
        "breakeven_move_atr": be / atr, "_S": S, "_K": K, "_iv": iv_now, "_ts": ts,
    }


def _exit_pnl(day_bars, k, side, K, expiry, iv, pricer, minutes, hs):
    """Premium path on 5-min closes from entry (open of bar k) to exit; protective stop STOP_FRAC."""
    cp = 1 if side == "CE" else -1
    ts0 = day_bars["ts"].iloc[k].to_pydatetime()
    S0 = float(day_bars["open"].iloc[k])
    fwd = np.exp(pricer.c.get("carry_annual", 0.06) * max((expiry - ts0.date()).days, 0) / 365.0)
    p0 = float(b76(S0 * fwd, K, tau(ts0, expiry, pricer.cal, pricer.s), iv, cp))
    last = day_bars.index[day_bars["ts"].dt.strftime("%H:%M") <= "15:05"]
    end_i = len(last) - 1 if minutes is None else min(k + minutes // 5 - 1, len(last) - 1)
    if end_i < k:
        return np.nan, np.nan, np.nan
    seg = day_bars.iloc[k:end_i + 1]
    tse = [t.to_pydatetime() + timedelta(minutes=5) for t in seg["ts"]]
    T = np.array([tau(t, expiry, pricer.cal, pricer.s) for t in tse])
    carry = pricer.c.get("carry_annual", 0.06)
    F = seg["close"].to_numpy(float) * np.exp(carry * max((expiry - ts0.date()).days, 0) / 365.0)
    px = b76(F, K, np.maximum(T, 1e-8), iv, cp)
    hit = np.flatnonzero(px <= p0 * (1 - STOP_FRAC))
    p1 = float(px[hit[0]]) if len(hit) else float(px[-1])
    return p1 - p0 - float(costs(p0, p1, hs)), p0, (tse[hit[0]] if len(hit) else tse[-1])


def build_dataset(save: bool = True) -> pd.DataFrame:
    df = load_candles_with_futures_volume("NIFTY", "FIVE_MINUTE").reset_index(drop=True)
    df["ts"] = pd.to_datetime(df["timestamp"])
    df = df[(df["ts"].dt.strftime("%H:%M") >= "09:15") & (df["ts"].dt.strftime("%H:%M") <= "15:25")]
    df["day"] = df["ts"].dt.date
    calib = load_calibration()
    pricer = Pricer(calib, SessionCalendar(), ensure_vix_history())
    hs = calib.get("half_spread_pts", 0.5)
    table = expiry_table()
    ctx = daily_context()
    vix = pricer.vix
    days = sorted(df["day"].unique())
    rows = []
    prev = None
    rng_hist: List[float] = []
    for d in days:
        g = df[df["day"] == d].reset_index(drop=True)
        if len(g) < 60:
            prev = None
            continue
        if prev is not None and len(rng_hist) >= 5:
            tr = intraday_atr(g)
            prev_tr = (prev["high"] - prev["low"]).tail(14).mean()
            hist = day_hist(prev, rng_hist, vix, d)
            pctx = prev_context(ctx, d)
            expiry = pick_expiry(d, table, "skip0")
            if expiry is not None:
                dte = pricer.cal.sessions_between(d, expiry)
                hm = g["ts"].dt.strftime("%H:%M")
                for st in SLOT_TIMES:
                    ks = np.flatnonzero(hm.to_numpy() == st)
                    if not len(ks):
                        continue
                    k = int(ks[0])
                    hist["atr"] = float(tr.iloc[k - 1]) if k >= 1 and np.isfinite(tr.iloc[k - 1]) else prev_tr
                    f = slot_features(g, k, pctx, hist, pricer, dte, expiry, d)
                    f.update({"day": d, "slot": st, "expiry": expiry})
                    for side in ("CE", "PE"):
                        for ex, mins in EXITS.items():
                            pnl, p0, xts = _exit_pnl(g, k, side, f["_K"], expiry, f["_iv"], pricer, mins, hs)
                            f[f"pnl_{side}_{ex}"] = pnl
                            if ex == "T60":
                                f[f"prem_{side}"] = p0
                    rows.append(f)
        rng_hist.append(float(g["high"].max() - g["low"].min()))
        prev = g
    D = pd.DataFrame(rows)
    if save:
        D.to_pickle(DATA_PATH)
    logger.info("Slot dataset: %d slots over %d days", len(D), D["day"].nunique() if len(D) else 0)
    return D


# ─── walk-forward model ─────────────────────────────────────────────────────
LGB = dict(n_estimators=250, learning_rate=0.03, num_leaves=7, min_child_samples=80, subsample=0.8,
           subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbosity=-1, n_jobs=-1)


def _fit(X, y, seeds=(1, 2, 3)):
    import lightgbm as lgb
    return [lgb.LGBMRegressor(**LGB, random_state=s).fit(X, y) for s in seeds]


def _pred(ms, X):
    return np.mean([m.predict(X) for m in ms], axis=0)


def walk_forward(D: pd.DataFrame, target: str, blocks: int = 5, min_train_frac: float = 0.35) -> pd.Series:
    days = sorted(D["day"].unique())
    n0 = int(len(days) * min_train_frac)
    out = pd.Series(np.nan, index=D.index)
    for b in np.array_split(np.array(days[n0:], dtype=object), blocks):
        tr = D["day"] < b[0]
        te = D["day"].isin(b)
        ok = tr & D[target].notna()
        if ok.sum() < 300:
            continue
        ms = _fit(D.loc[ok, FEATURES], D.loc[ok, target])
        out[te] = _pred(ms, D.loc[te, FEATURES])
    return out


def simulate(D: pd.DataFrame, pred: Dict[str, pd.Series], th: float, exit_name: str, max_per_day: int = 2,
             sides=("CE", "PE")) -> pd.DataFrame:
    """One position at a time; take the best side if its predicted EV > th."""
    mins = EXITS[exit_name] or 10 ** 6
    trades = []
    for d, g in D.groupby("day"):
        busy_until, n = None, 0
        for i, r in g.sort_values("slot").iterrows():
            if n >= max_per_day:
                break
            if busy_until is not None and r["_ts"] < busy_until:
                continue
            cands = [(pred[s].loc[i], s) for s in sides if np.isfinite(pred[s].loc[i])]
            if not cands:
                continue
            ev, s = max(cands)
            if ev <= th or not np.isfinite(r[f"pnl_{s}_{exit_name}"]):
                continue
            trades.append({"day": d, "slot": r["slot"], "side": s, "pred": ev, "net": r[f"pnl_{s}_{exit_name}"]})
            busy_until = r["_ts"] + timedelta(minutes=min(mins, 400))
            n += 1
    return pd.DataFrame(trades)


def train_and_validate(D: Optional[pd.DataFrame] = None) -> Dict:
    D = D if D is not None else pd.read_pickle(DATA_PATH)
    D = D.dropna(subset=["pnl_CE_T60", "pnl_PE_T60"]).reset_index(drop=True)
    days = sorted(D["day"].unique())
    rep = {"generated": datetime.now().isoformat(timespec="seconds"), "n_slots": int(len(D)), "n_days": len(days),
           "session_theta_share": load_calibration().get("session_theta_share"), "variants": {}}
    best = None
    for ex in EXITS:
        pred = {s: walk_forward(D, f"pnl_{s}_{ex}") for s in ("CE", "PE")}
        oos = pred["CE"].notna()
        oos_days = sorted(D.loc[oos, "day"].unique())
        cut = oos_days[int(len(oos_days) * 0.6)]
        sel, hold = D[oos & (D["day"] < cut)], D[oos & (D["day"] >= cut)]
        # baseline: buy every slot (both sides) — what no skill costs
        base = pd.concat([D.loc[oos, f"pnl_CE_{ex}"], D.loc[oos, f"pnl_PE_{ex}"]])
        grid = np.round(np.arange(-2.0, 12.01, 0.5), 2)
        scores = []
        for th in grid:
            t = simulate(sel, {s: pred[s] for s in pred}, th, ex)
            if len(t) >= 25:
                scores.append((t["net"].sum(), th, len(t)))
        if not scores:
            rep["variants"][ex] = {"error": "no threshold gives >= 25 selection trades"}
            continue
        _, th, _ = max(scores)
        ts, th_ = simulate(sel, pred, th, ex), simulate(hold, pred, th, ex)
        corr = {s: float(np.corrcoef(pred[s][oos], D.loc[oos, f"pnl_{s}_{ex}"])[0, 1]) for s in pred}
        mh = metrics(th_["net"], th_["day"]) if len(th_) else {"n": 0}
        ms_ = metrics(ts["net"], ts["day"]) if len(ts) else {"n": 0}
        ok = (mh.get("n", 0) >= 40 and mh.get("expectancy_pts", -1) > 0 and mh.get("profit_factor", 0) >= 1.2
              and mh.get("ci95_pts", [-1])[0] > 0 and ms_.get("expectancy_pts", -1) > 0)
        rep["variants"][ex] = {"threshold_ev_pts": float(th), "oos_pred_corr": {k: round(v, 3) for k, v in corr.items()},
                               "baseline_all_slots": metrics(base.reset_index(drop=True), pd.concat([D.loc[oos, "day"]] * 2).reset_index(drop=True)),
                               "selection": ms_, "holdout": mh, "validated": bool(ok),
                               "holdout_sides": th_["side"].value_counts().to_dict() if len(th_) else {}}
        if ok and (best is None or mh["expectancy_pts"] > rep["variants"][best]["holdout"]["expectancy_pts"]):
            best = ex
    rep["validated_variant"] = best
    # final models on all data (used live; live BUY only if validated_variant is not None)
    final = {}
    for ex in EXITS:
        final[ex] = {s: _fit(D[FEATURES], D[f"pnl_{s}_{ex}"].fillna(0)) for s in ("CE", "PE")}
    import cloudpickle
    MODEL_PATH.write_bytes(cloudpickle.dumps({"models": final, "features": FEATURES, "report": rep}))
    REPORT_PATH.write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "build":
        D = build_dataset()
        print(D.shape)
    elif cmd == "train":
        print(json.dumps(train_and_validate(), indent=1, default=str))
    else:
        print(REPORT_PATH.read_text() if REPORT_PATH.exists() else "no report")
