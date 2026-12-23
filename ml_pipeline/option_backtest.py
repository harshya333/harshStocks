"""
Premium-based backtester for NIFTY 50 CE/PE BUYING (Step 1).
==============================================================
Every strategy is judged on what an option buyer actually earns: option premium at entry and exit for a
chosen strike and expiry, minus full costs — not on index points.

Pricing per trade:
  * REAL  — 1-minute option candles (option_history.option_candles) when the contract has prints at the
            entry and exit minute (available from Oct-2026 onwards, growing daily).
  * MODEL — calibrated Black-76 (option_pricing.Pricer): IV = prior India VIX x ratio(days-to-expiry) x skew,
            session-theta share s fitted from real candles; IV held constant entry -> exit.
  The model is checked against REAL premiums on the overlapping trades (report: model_vs_real).

Costs (per unit, premium points; lot = 65): brokerage Rs 20/order + 18% GST, STT 0.1% on sell premium,
exchange 0.03503% + GST, stamp 0.003% on buy, SEBI fee negligible, plus a half-spread on each side.

Strategies re-scored (entry = OPEN of the bar after the signal bar; exit = the existing index barrier rule
+1.2 ATR / -0.7 ATR / 6 bars, stop checked first, never overnight):
  RANDOM_CE / RANDOM_PE  every eligible bar        (what "no skill" costs an option buyer)
  STAGE_*                V13 movement stages        (EARLY/CONFIRMED UP -> CE, DN -> PE)
  V12_MODEL              walk-forward out-of-sample model signals with gates
  ORACLE                 labels with perfect hindsight (upper bound, NOT tradable)
Variants: strike ATM / ITM1 / OTM1 x expiry rule (nearest weekly / skip expiry-day -> next weekly).

CLI: python -m ml_pipeline.option_backtest [--quick]   -> models/option_backtest_report.json
"""
import contextlib
import io
import json
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, MODELS_DIR, LOT_SIZE_NIFTY, COST_INDEX_PTS
from .db_manager import get_connection, load_candles_with_futures_volume
from .features import build_features, calc_atr
from .labeler import generate_triple_barrier_labels
from .market_state import movement_stages
from .option_pricing import Pricer, SessionCalendar, ensure_vix_history, load_calibration, b76, tau

logger = logging.getLogger("OptionBacktest")
REPORT_PATH = MODELS_DIR / "option_backtest_report.json"
LOT = LOT_SIZE_NIFTY
TGT_ATR, STP_ATR, HORIZON = 1.2, 0.7, 6


def costs(p_in, p_out, half_spread):
    p_in, p_out = np.asarray(p_in, float), np.asarray(p_out, float)
    return (2 * half_spread + 2 * 20 * 1.18 / LOT + 0.001 * p_out
            + 0.0003503 * 1.18 * (p_in + p_out) + 0.00003 * p_in)


# ─── expiry calendar from real exchange data ────────────────────────────────
def expiry_table() -> Dict[date, List[date]]:
    """For each trading date: the NIFTY option expiries that were actually listed (from bhavcopy),
    so holiday-shifted expiries are exact. Falls back to registered contracts for dates after bhavcopy."""
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT date, expiry FROM option_eod WHERE optionType IN ('CE','PE')").fetchall()
    reg = [r[0] for r in conn.execute("SELECT DISTINCT expiry FROM option_contracts WHERE instrument='OPTIDX'").fetchall()]
    conn.close()
    t: Dict[date, List[date]] = {}
    for d, e in rows:
        t.setdefault(date.fromisoformat(d), []).append(date.fromisoformat(e))
    t = {d: sorted(v) for d, v in t.items()}
    t["_registered"] = sorted(date.fromisoformat(e) for e in reg)
    return t


def pick_expiry(day: date, table, rule: str) -> date:
    exps = [e for e in table.get(day, table["_registered"]) if e >= day]
    if not exps:
        return None
    if rule == "skip0" and exps[0] == day and len(exps) > 1:
        return exps[1]
    return exps[0]


# ─── trades: index entry/exit with the existing barrier rule ────────────────
def index_trades(df: pd.DataFrame, entries: pd.Series, side: str, m1: pd.DataFrame) -> pd.DataFrame:
    """entries: boolean Series on df.index (signal bars). Returns entry/exit time & index level."""
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    ts = pd.to_datetime(df["timestamp"]).to_numpy()
    day = pd.to_datetime(df["timestamp"]).dt.date.to_numpy()
    atr = calc_atr(df["high"], df["low"], df["close"], period=14).to_numpy(float)
    d = 1 if side == "CE" else -1
    out = []
    m1i = m1.set_index("timestamp") if m1 is not None and not m1.empty else None
    for i in np.flatnonzero(entries.to_numpy()):
        if i + 1 >= len(df) or day[i + 1] != day[i] or not np.isfinite(atr[i]):
            continue
        entry = o[i + 1]
        tgt, stp = max(TGT_ATR * atr[i], 8.0), max(STP_ATR * atr[i], 8.0 * STP_ATR / TGT_ATR)
        res, exit_px, exit_ts = "timeout", None, None
        j = i + 1
        while j < len(df) and j <= i + HORIZON and day[j] == day[i]:
            adverse = (entry - l[j]) if d > 0 else (h[j] - entry)
            favour = (h[j] - entry) if d > 0 else (entry - l[j])
            if adverse >= stp:
                res, exit_px = "stop", entry - d * stp
            elif favour >= tgt:
                res, exit_px = "target", entry + d * tgt
            if res != "timeout":
                exit_ts = pd.Timestamp(ts[j])
                # exact minute the level was touched, from 1-min index bars when available
                if m1i is not None:
                    win = m1i.loc[exit_ts: exit_ts + pd.Timedelta(minutes=4)]
                    if len(win):
                        hit = (win["low"] <= exit_px) if (res == "stop") == (d > 0) else (win["high"] >= exit_px)
                        exit_ts = win.index[np.argmax(hit.to_numpy())] if hit.any() else exit_ts + pd.Timedelta(minutes=2)
                else:
                    exit_ts = exit_ts + pd.Timedelta(minutes=2)
                break
            j += 1
        if res == "timeout":
            j = min(j - 1, len(df) - 1)
            while day[j] != day[i]:
                j -= 1
            exit_px, exit_ts = c[j], pd.Timestamp(ts[j]) + pd.Timedelta(minutes=4)
        out.append({"i": i, "day": day[i], "side": side, "entry_ts": pd.Timestamp(ts[i + 1]), "entry_spot": entry,
                    "exit_ts": exit_ts, "exit_spot": exit_px, "result": res,
                    "index_pts": d * (exit_px - entry)})
    return pd.DataFrame(out)


# ─── option pricing of trades ───────────────────────────────────────────────
def price_trades(tr: pd.DataFrame, pricer: Pricer, table, strike_mode: str, exp_rule: str,
                 half_spread: float, real: pd.DataFrame) -> pd.DataFrame:
    if tr.empty:
        return tr
    t = tr.copy()
    sgn = np.where(t["side"] == "CE", 1, -1)
    atm = (t["entry_spot"] / 50).round() * 50
    off = {"ATM": 0, "ITM1": -50, "OTM1": 50}[strike_mode]
    t["strike"] = atm + sgn * off
    t["expiry"] = [pick_expiry(d, table, exp_rule) for d in t["day"]]
    t = t[t["expiry"].notna()].copy()
    cal = pricer.cal
    t["dte"] = [cal.sessions_between(d, e) for d, e in zip(t["day"], t["expiry"])]
    steps = [{"ATM": 0, "ITM1": 0, "OTM1": 1}[strike_mode]] * len(t)
    t["iv"] = [pricer.iv(d, n, s, sd) for d, n, s, sd in zip(t["day"], t["dte"], steps, t["side"])]
    carry = pricer.c.get("carry_annual", 0.06)
    cp = np.where(t["side"] == "CE", 1, -1)

    def model_px(ts_col, spot_col):
        T = np.array([tau(x.to_pydatetime(), e, cal, pricer.s) for x, e in zip(t[ts_col], t["expiry"])])
        F = t[spot_col].to_numpy() * np.exp(carry * np.array([(e - x.date()).days for x, e in zip(t[ts_col], t["expiry"])]) / 365.0)
        px = b76(F, t["strike"].to_numpy(), T, t["iv"].to_numpy(), cp)
        intrinsic = np.where(cp > 0, np.maximum(t[spot_col] - t["strike"], 0), np.maximum(t["strike"] - t[spot_col], 0))
        return np.where(T <= 0, intrinsic, px)

    t["p_in"] = model_px("entry_ts", "entry_spot")
    t["p_out"] = model_px("exit_ts", "exit_spot")
    t["src"] = "model"
    # real premiums where both minutes exist for that exact contract
    if real:
        key_in = list(zip(t["expiry"], t["strike"], t["side"], t["entry_ts"]))
        key_out = list(zip(t["expiry"], t["strike"], t["side"], t["exit_ts"].dt.floor("min")))
        rin = np.array([real.get(k, (np.nan, np.nan))[0] for k in key_in])      # minute OPEN at entry
        rout = np.array([real.get(k, (np.nan, np.nan))[1] for k in key_out])    # minute CLOSE at exit
        t["real_in"], t["real_out"] = rin, rout
    else:
        t["real_in"], t["real_out"] = np.nan, np.nan
    t["cost"] = costs(t["p_in"], t["p_out"], half_spread)
    t["net"] = t["p_out"] - t["p_in"] - t["cost"]
    ok = np.isfinite(t["real_in"]) & np.isfinite(t["real_out"]) & (t["real_in"] > 0)
    t["real_net"] = np.where(ok, t["real_out"] - t["real_in"] - costs(t["real_in"], t["real_out"], half_spread), np.nan)
    t["proxy_net"] = 0.5 * t["index_pts"] - 0.5 * COST_INDEX_PTS      # the method used until now (premium pts)
    t["strike_mode"], t["exp_rule"] = strike_mode, exp_rule
    return t


def load_real_minutes() -> Dict:
    conn = get_connection()
    oc = pd.read_sql("SELECT timestamp, expiry, strike, optionType, open, close FROM option_candles", conn)
    conn.close()
    if oc.empty:
        return {}
    oc["timestamp"] = pd.to_datetime(oc["timestamp"])
    oc["expiry"] = pd.to_datetime(oc["expiry"]).dt.date
    return {(e, float(k), s, ts): (o, c) for e, k, s, ts, o, c in
            zip(oc["expiry"], oc["strike"], oc["optionType"], oc["timestamp"], oc["open"], oc["close"])}


# ─── metrics ────────────────────────────────────────────────────────────────
def metrics(net: pd.Series, days: pd.Series, rng=np.random.default_rng(1)) -> Dict:
    net = pd.Series(net).dropna()
    if len(net) == 0:
        return {"n": 0}
    rs = net * LOT
    eq = rs.cumsum()
    win, loss = net[net > 0], net[net <= 0]
    daily = rs.groupby(pd.Series(days).loc[net.index].values).sum()
    boot = [rng.choice(net.values, len(net)).mean() for _ in range(1000)] if len(net) >= 10 else [np.nan]
    return {"n": int(len(net)), "win_rate": round(float((net > 0).mean()), 3),
            "avg_win_pts": round(float(win.mean()), 2) if len(win) else 0.0,
            "avg_loss_pts": round(float(loss.mean()), 2) if len(loss) else 0.0,
            "expectancy_pts": round(float(net.mean()), 2),
            "expectancy_rs_per_lot": round(float(net.mean() * LOT), 0),
            "ci95_pts": [round(float(np.nanpercentile(boot, 2.5)), 2), round(float(np.nanpercentile(boot, 97.5)), 2)],
            "profit_factor": round(float(win.sum() / -loss.sum()), 2) if loss.sum() < 0 else 99.0,
            "realised_rr": round(float(win.mean() / -loss.mean()), 2) if len(win) and loss.mean() < 0 else None,
            "max_drawdown_rs_per_lot": round(float((eq.cummax() - eq).max()), 0),
            "total_rs_per_lot": round(float(rs.sum()), 0),
            "sharpe_daily_ann": round(float(daily.mean() / daily.std() * np.sqrt(252)), 2) if daily.std() > 0 else None,
            "trades_per_day": round(len(net) / max(len(daily), 1), 2)}


# ─── strategy entries ───────────────────────────────────────────────────────
def strategy_entries(df, X, y, meta, quick=False) -> Dict[str, tuple]:
    valid = (meta["status"] != "skip")
    st = movement_stages(X, df)
    ent = {
        "RANDOM_CE": (valid, "CE"), "RANDOM_PE": (valid, "PE"),
        "STAGE_EARLY_UP": (st["EARLY_UP"] & valid, "CE"), "STAGE_CONFIRMED_UP": (st["CONFIRMED_UP"] & valid, "CE"),
        "STAGE_EARLY_DN": (st["EARLY_DN"] & valid, "PE"), "STAGE_CONFIRMED_DN": (st["CONFIRMED_DN"] & valid, "PE"),
        "ORACLE_CE": ((y == 1) & valid, "CE"), "ORACLE_PE": ((y == 2) & valid, "PE"),
    }
    if not quick:
        from .train import walk_forward_oos, choose_thresholds, SELECTION_FRACTION
        days = pd.to_datetime(df["timestamp"]).dt.date.to_numpy()
        with contextlib.redirect_stdout(io.StringIO()):
            oos = walk_forward_oos(X, y, meta, days)
        oos_days = sorted(oos["day"].unique())
        cut = oos_days[int(len(oos_days) * SELECTION_FRACTION)]
        th_ce, th_pe = choose_thresholds(oos[oos["day"] < cut])
        ce = pd.Series(False, index=df.index)
        pe = pd.Series(False, index=df.index)
        busy = -1
        for _, r in oos.sort_values("pos").iterrows():
            if r["pos"] <= busy:
                continue
            if r["p1"] >= th_ce and r["p1"] > r["p2"] and r["gate_ce"]:
                ce.iloc[int(r["pos"])] = True
                busy = r["pos"] + HORIZON
            elif r["p2"] >= th_pe and r["p2"] > r["p1"] and r["gate_pe"]:
                pe.iloc[int(r["pos"])] = True
                busy = r["pos"] + HORIZON
        ent["V12_MODEL_CE"] = (ce, "CE")
        ent["V12_MODEL_PE"] = (pe, "PE")
        ent["_v12_meta"] = {"thresholds": [th_ce, th_pe], "oos_start": str(oos_days[0]), "holdout_start": str(cut)}
    return ent


def run(quick: bool = False, s_override: float = None, half_spread: float = None) -> Dict:
    df = load_candles_with_futures_volume("NIFTY", "FIVE_MINUTE").reset_index(drop=True)
    X = build_features(df)
    with contextlib.redirect_stdout(io.StringIO()):
        y, meta = generate_triple_barrier_labels(df)
    conn = get_connection()
    m1 = pd.read_sql("SELECT timestamp, high, low, close FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE'", conn)
    conn.close()
    m1["timestamp"] = pd.to_datetime(m1["timestamp"])
    m1 = m1.drop_duplicates("timestamp").sort_values("timestamp")

    calib = load_calibration()
    if s_override is not None:
        calib["session_theta_share"] = s_override
    hs = half_spread if half_spread is not None else calib.get("half_spread_pts", 0.5)
    pricer = Pricer(calib, SessionCalendar(), ensure_vix_history())
    table = expiry_table()
    real = load_real_minutes()
    ents = strategy_entries(df, X, y, meta, quick=quick)
    v12meta = ents.pop("_v12_meta", None)

    all_days = sorted(pd.to_datetime(df["timestamp"]).dt.date.unique())
    half = all_days[len(all_days) // 2]
    report = {"generated": datetime.now().isoformat(timespec="seconds"), "session_theta_share": pricer.s,
              "half_spread_pts": hs, "lot": LOT, "days": [str(all_days[0]), str(all_days[-1])], "h2_start": str(half),
              "v12": v12meta, "results": {}, "model_vs_real": {}, "by_dte": {}, "by_hour": {}}
    frames = []
    for name, (mask, side) in ents.items():
        it = index_trades(df, mask, side, m1)
        if it.empty:
            continue
        for sm in ("ATM", "ITM1", "OTM1"):
            for er in ("nearest", "skip0"):
                if quick and (sm != "ATM"):
                    continue
                p = price_trades(it, pricer, table, sm, er, hs, real)
                p["strategy"] = name
                frames.append(p)
    T = pd.concat(frames, ignore_index=True)
    T["half"] = np.where(T["day"] < half, "H1", "H2")
    for (name, sm, er), g in T.groupby(["strategy", "strike_mode", "exp_rule"]):
        key = f"{name}|{sm}|{er}"
        report["results"][key] = {
            "ALL": metrics(g["net"], g["day"]), "H1": metrics(g.loc[g.half == "H1", "net"], g["day"]),
            "H2": metrics(g.loc[g.half == "H2", "net"], g["day"]),
            "index_proxy_expectancy_pts": round(float(g["proxy_net"].mean()), 2),
            "avg_premium_paid": round(float(g["p_in"].mean()), 1),
        }
        r = g[np.isfinite(g["real_net"])]
        if len(r) >= 5:
            report["model_vs_real"][key] = {
                "n": int(len(r)), "real": metrics(r["real_net"], r["day"]), "model_same_trades": metrics(r["net"], r["day"]),
                "mean_abs_err_entry_premium": round(float((r["p_in"] - r["real_in"]).abs().mean()), 2),
                "mean_err_pnl_pts": round(float((r["net"] - r["real_net"]).mean()), 2),
                "corr_pnl": round(float(np.corrcoef(r["net"], r["real_net"])[0, 1]), 3) if len(r) > 2 else None}
    base = T[(T["strike_mode"] == "ATM") & (T["exp_rule"] == "nearest")]
    for name in ("RANDOM_CE", "RANDOM_PE", "V12_MODEL_CE", "V12_MODEL_PE", "ORACLE_CE", "ORACLE_PE"):
        g = base[base["strategy"] == name]
        if g.empty:
            continue
        report["by_dte"][name] = {str(k): metrics(v["net"], v["day"]) for k, v in g.groupby(g["dte"].clip(upper=5))}
        report["by_hour"][name] = {str(k): metrics(v["net"], v["day"]) for k, v in g.groupby(g["entry_ts"].dt.hour)}
    REPORT_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=1, default=str))
    T.to_pickle(MODELS_DIR / "option_backtest_trades.pkl")
    return report


def print_summary(rep: Dict):
    print(f"\nsession-theta share s={rep['session_theta_share']}  half-spread={rep['half_spread_pts']}  days {rep['days']}  H2 from {rep['h2_start']}")
    print(f"{'strategy|strike|expiry':42s} {'n':>6s} {'win%':>5s} {'exp pts':>8s} {'Rs/lot':>7s} {'CI95':>15s} {'PF':>5s} {'H1 exp':>7s} {'H2 exp':>7s} {'proxy':>6s}")
    for k, v in rep["results"].items():
        a = v["ALL"]
        if a.get("n", 0) == 0:
            continue
        print(f"{k:42s} {a['n']:6d} {100*a['win_rate']:5.1f} {a['expectancy_pts']:8.2f} {a['expectancy_rs_per_lot']:7.0f} "
              f"{str(a['ci95_pts']):>15s} {a['profit_factor']:5.2f} {v['H1'].get('expectancy_pts', float('nan')):7.2f} "
              f"{v['H2'].get('expectancy_pts', float('nan')):7.2f} {v['index_proxy_expectancy_pts']:6.2f}")
    if rep["model_vs_real"]:
        print("\nMODEL vs REAL premiums on the same trades:")
        for k, v in rep["model_vs_real"].items():
            print(f"  {k:42s} n={v['n']:4d} real exp {v['real']['expectancy_pts']:7.2f}  model exp {v['model_same_trades']['expectancy_pts']:7.2f}"
                  f"  |entry prem err| {v['mean_abs_err_entry_premium']:5.2f}  pnl corr {v['corr_pnl']}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    args = sys.argv[1:]
    s = None
    if "--s" in args:
        s = float(args[args.index("--s") + 1])
    rep = run(quick="--quick" in args, s_override=s)
    print_summary(rep)
