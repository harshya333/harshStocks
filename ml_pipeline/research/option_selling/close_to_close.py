"""
Part BI — find a selling method that profits: ATM straddle / iron fly sold at the close, bought back at the next
close (NSE bhavcopy `option_eod`, closes only: the bhavcopy OPEN is biased, see SCALP_RESEARCH owner recheck 14 Dec).
Rules fixed in this file and in SCALP_RESEARCH "Part BI" before any number was computed. Research only, read-only.

Candidates (fixed): A straddle; B iron fly (wings +-300); C straddle + VRP filter; D iron fly + VRP filter.
  K = 50-pt strike nearest the NIFTY close on t; expiry = nearest expiry > t; hold close(t) -> close(t+1).
  Fills: every leg sold at close - 0.25, bought at close + 0.25 (sensitivity: +-1.00). Dated charges (costs.py).
  VRP filter: R = straddle / (0.798 * S * sigma10 * sqrt(n)); sigma10 = stdev of the last 10 daily log returns,
  n = weekdays from t (excl.) to expiry (incl.). Sell only if R > median R of the previous 40 nights (causal).
Stages: dev t in 2 Jun 2025 - 31 Mar 2026 picks ONE candidate (mean > 0, >= 60 % months > 0, best mean/stdev);
  holdout t in 1 Apr - 9 Dec 2026, run once: PASS = mean > 0, night-bootstrap (2000, seed 7) one-sided 2.5 % > 0,
  >= 5 of 8 months > 0 (months with >= 10 nights), mean > 0 at +-1.00 fills.
CLI: python -m ml_pipeline.research.option_selling.close_to_close dev|holdout
"""
import json, sqlite3, sys
from pathlib import Path
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

HERE = Path(__file__).resolve().parent
DB = PROJECT_ROOT / "db" / "custom.db"
DEV = ("2025-06-02", "2026-03-31"); HOLD = ("2026-04-01", "2026-12-09")
FILL, FILL_HI, WING = 0.25, 1.00, 300
CANDS = {"A_straddle": (False, False), "B_ironfly": (True, False), "C_straddle_vrp": (False, True), "D_ironfly_vrp": (True, True)}


def load():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql("select date,expiry,strike,optionType side,close,volume,underlying,lot from option_eod", c)
    return df


def nights(df, fill=FILL):
    dates = sorted(df.date.unique())
    und = df.groupby("date").underlying.first().astype(float)
    lr = np.log(und).diff()
    px = df.set_index(["date", "expiry", "strike", "side"])[["close", "volume", "lot"]].sort_index()
    def get(d, e, k, s):
        try:
            r = px.loc[(d, e, float(k), s)]
        except KeyError:
            return None
        r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
        return r if (r["close"] > 0 and (r["volume"] or 0) > 0) else None
    out = []
    for i, (t, t1) in enumerate(zip(dates[:-1], dates[1:])):
        if (pd.Timestamp(t1) - pd.Timestamp(t)).days > 4:
            continue
        exps = sorted(e for e in df.loc[df.date == t, "expiry"].unique() if e > t)
        if not exps:
            continue
        e = exps[0]; S = float(und[t]); K = round(S / 50) * 50
        legs = {"CE": (K, -1), "PE": (K, -1)}; wings = {"CE": (K + WING, +1), "PE": (K - WING, +1)}
        rec = {"t": t, "e": e}
        q = None; ok = True; vals = {}
        for name, (side_k, sgn) in [("sCE", legs["CE"]), ("sPE", legs["PE"]), ("wCE", wings["CE"]), ("wPE", wings["PE"])]:
            s = name[1:]
            a, b = get(t, e, side_k, s), get(t1, e, side_k, s)
            if a is None or b is None:
                vals[name] = None; continue
            vals[name] = (float(a["close"]), float(b["close"])); q = int(a["lot"])
        if vals["sCE"] is None or vals["sPE"] is None or q is None:
            continue
        def leg_net(v, short):
            p0, p1 = v
            if short:
                sale, buy = p0 - fill, p1 + fill
            else:
                buy, sale = p0 + fill, p1 - fill
            return (sale - buy) - float(costs.charges_per_unit(buy, sale, t, q))
        straddle = leg_net(vals["sCE"], True) + leg_net(vals["sPE"], True)
        fly = straddle + leg_net(vals["wCE"], False) + leg_net(vals["wPE"], False) if vals["wCE"] and vals["wPE"] else np.nan
        sig = lr.loc[:t].iloc[-10:].std() if i >= 10 else np.nan
        n = max(1, int(np.busday_count(np.datetime64(t) + 1, np.datetime64(e) + 1)))
        prem = vals["sCE"][0] + vals["sPE"][0]
        R = prem / (0.798 * S * sig * np.sqrt(n)) if sig and np.isfinite(sig) else np.nan
        out.append({**rec, "lot": q, "straddle": straddle * q, "ironfly": fly * q, "R": R, "prem": prem})
    N = pd.DataFrame(out)
    N["R_med40"] = N["R"].shift(1).rolling(40, min_periods=40).median()
    N["vrp_ok"] = N["R"] > N["R_med40"]
    return N


def series(N, cand):
    fly, vrp = CANDS[cand]
    v = N["ironfly" if fly else "straddle"].copy()
    if vrp:
        v = v.where(N["vrp_ok"])           # filtered nights = no trade (NaN, not counted)
    return pd.DataFrame({"t": N["t"], "v": v}).dropna()


def stats(X, min_month=1):
    v = X["v"].to_numpy(float)
    m = X.groupby(X["t"].str[:7])["v"].agg(["count", "mean"])
    m = m[m["count"] >= min_month]
    rng = np.random.default_rng(7)
    boot = v[rng.integers(0, len(v), (2000, len(v)))].mean(1) if len(v) > 1 else np.array([np.nan])
    cum = np.cumsum(v)
    return {"nights": int(len(v)), "mean_lot": float(v.mean()), "total_lot": float(v.sum()), "win": float((v > 0).mean()),
            "worst": float(v.min()), "best": float(v.max()), "max_dd": float((np.maximum.accumulate(cum) - cum).max()),
            "boot_2.5": float(np.quantile(boot, 0.025)), "sharpe_night": float(v.mean() / v.std()) if v.std() else 0.0,
            "months_pos": int((m["mean"] > 0).sum()), "months": int(len(m)),
            "by_month": {k: round(float(x)) for k, x in m["mean"].items()}}


def run(stage):
    df = load()
    N, Nhi = nights(df), nights(df, FILL_HI)
    lo, hi = DEV if stage == "dev" else HOLD
    sel = lambda X: X[(X["t"] >= lo) & (X["t"] <= hi)]
    rep = {"protocol": "SCALP_RESEARCH Part BI", "stage": stage, "range": [lo, hi], "candidates": {}}
    for c in CANDS:
        rep["candidates"][c] = stats(sel(series(N, c)), 1 if stage == "dev" else 10)
        rep["candidates"][c]["mean_lot_fill_1.00"] = float(sel(series(Nhi, c))["v"].mean())
    out = HERE / f"part_bi_{stage}_report.json"
    if stage == "dev":
        ok = {c: s for c, s in rep["candidates"].items() if s["mean_lot"] > 0 and s["months_pos"] >= 0.6 * s["months"]}
        rep["chosen"] = max(ok, key=lambda c: ok[c]["sharpe_night"]) if ok else None
        rep["verdict"] = "GO_TO_HOLDOUT" if ok else "NO_GO"
    else:
        dev = json.loads((HERE / "part_bi_dev_report.json").read_text())
        ch = dev["chosen"]; assert ch, "dev chose nothing"
        assert not out.exists(), "holdout already run once"
        s = rep["candidates"][ch]
        chk = {"mean>0": s["mean_lot"] > 0, "boot2.5>0": s["boot_2.5"] > 0, "months>=5of8": s["months_pos"] >= 5,
               "fill1.00>0": s["mean_lot_fill_1.00"] > 0}
        rep.update(chosen=ch, checks=chk, verdict="PASS" if all(chk.values()) else "FAIL")
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = run(sys.argv[1])
    for c, s in r["candidates"].items():
        print(f"{c:16s} nights {s['nights']:3d} mean/lot {s['mean_lot']:7.0f} total {s['total_lot']:8.0f} win {s['win']:.0%} "
              f"worst {s['worst']:7.0f} DD {s['max_dd']:7.0f} boot2.5 {s['boot_2.5']:6.0f} months+ {s['months_pos']}/{s['months']} "
              f"fill1.00 {s['mean_lot_fill_1.00']:6.0f}")
    print("chosen", r.get("chosen"), "verdict", r["verdict"], r.get("checks", ""))
