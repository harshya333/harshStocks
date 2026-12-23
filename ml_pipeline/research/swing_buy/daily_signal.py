"""
Part BL — BUY one ATM CE or PE at the close, hold 1 / 3 / 5 trading days, direction from a daily index signal.
Rules fixed in SCALP_RESEARCH "Part BL" before any number was computed. Research only, read-only (NSE bhavcopy option_eod).

Signals at close t (index = bhavcopy underlying close):  MOM5 / MOM20: side = sign(S_t - S_{t-N});
  REV1 / REV5: the opposite of sign(S_t - S_{t-N}). Up -> buy CE, down -> buy PE (REV: down -> CE, up -> PE).
Trade: K = 50-pt strike nearest S_t; expiry = nearest expiry whose date is AFTER the exit day (never held into expiry
  day); buy at close(t) + FILL, sell at close(t+H) - FILL; dated charges (costs.py) for 65 units; result per 65 units.
  One position at a time: the next entry is the exit day. Skip a day if a close or volume is 0 on either day.
Baselines (same mechanics): always CE, always PE.
Stages: dev 2 Jun 2025 - 31 Mar 2026 picks ONE of the 12 (signal x H): mean > 0, >= 60 % of months > 0, beats both
  baselines, best mean / stdev. Then ONE run on holdout A (8 Jul 2024 - 30 May 2025, never used) and holdout B
  (1 Apr - 10 Dec 2026). PASS = in EACH holdout mean > 0 and > both baselines; pooled holdout day-bootstrap (2000,
  seed 7) one-sided 2.5 % > 0; pooled mean > 0 with +-2.00 fills.
CLI: python -m ml_pipeline.research.swing_buy.daily_signal dev|holdout
"""
import json, sqlite3, sys
from pathlib import Path
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

HERE = Path(__file__).resolve().parent
DB = PROJECT_ROOT / "db" / "custom.db"
DEV = ("2025-06-02", "2026-03-31"); HA = ("2024-07-08", "2025-05-30"); HB = ("2026-04-01", "2026-12-10")
FILL, FILL_HI, Q = 0.50, 2.00, 65
SIGNALS = {"MOM5": (5, +1), "MOM20": (20, +1), "REV1": (1, -1), "REV5": (5, -1)}
HOLDS = (1, 3, 5)


def load():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql("select date,expiry,strike,optionType side,close,volume,underlying from option_eod "
                     "where optionType in ('CE','PE')", c)
    S = df.groupby("date").underlying.median().astype(float).sort_index()
    px = df.set_index(["date", "expiry", "strike", "side"])[["close", "volume"]].sort_index()
    exps = df.groupby("date").expiry.apply(lambda s: sorted(set(s)))
    return S, px, exps


def trades(S, px, exps, lo, hi, H, side_fn, fill=FILL):
    dates = list(S.index); pos = {d: i for i, d in enumerate(dates)}
    def get(d, e, k, s):
        try:
            r = px.loc[(d, e, float(k), s)]
        except KeyError:
            return None
        r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
        return float(r["close"]) if (r["close"] > 0 and (r["volume"] or 0) > 0) else None
    out, i = [], 0
    while i < len(dates) - H:
        t = dates[i]
        if not (lo <= t <= hi):
            i += 1; continue
        side = side_fn(i)
        if side is None:
            i += 1; continue
        x = dates[i + H]
        e = next((e for e in exps[t] if e > x), None)
        K = round(S[t] / 50) * 50
        p0 = get(t, e, K, side) if e else None
        p1 = get(x, e, K, side) if p0 else None
        if p0 is None or p1 is None:
            i += 1; continue
        buy, sell = p0 + fill, max(p1 - fill, 0.05)
        net = (sell - buy - float(costs.charges_per_unit(buy, sell, t, Q))) * Q
        out.append({"t": t, "x": x, "side": side, "v": net})
        i += H
    return pd.DataFrame(out)


def side_fn_for(S, sig):
    if sig == "CE": return lambda i: "CE"
    if sig == "PE": return lambda i: "PE"
    n, sgn = SIGNALS[sig]; vals = S.to_numpy()
    def f(i):
        if i < n or vals[i] == vals[i - n]:
            return None
        up = (vals[i] > vals[i - n]) == (sgn > 0)
        return "CE" if up else "PE"
    return f


def stats(X):
    if X.empty:
        return {"n": 0, "mean": float("nan")}
    v = X["v"].to_numpy(float)
    m = X.groupby(X["t"].str[:7])["v"].mean()
    cum = np.cumsum(v)
    return {"n": int(len(v)), "mean": float(v.mean()), "total": float(v.sum()), "win": float((v > 0).mean()),
            "worst": float(v.min()), "best": float(v.max()), "max_dd": float((np.maximum.accumulate(cum) - cum).max()),
            "sharpe": float(v.mean() / v.std()) if v.std() else 0.0, "months_pos": int((m > 0).sum()),
            "months": int(len(m)), "ce_share": float((X.side == "CE").mean())}


def boot(v, seed=7):
    rng = np.random.default_rng(seed)
    return float(np.quantile(v[rng.integers(0, len(v), (2000, len(v)))].mean(1), 0.025))


def run(stage):
    S, px, exps = load()
    rep = {"protocol": "SCALP_RESEARCH Part BL", "stage": stage}
    if stage == "dev":
        out = HERE / "part_bl_dev_report.json"
        rows = {}
        for H in HOLDS:
            base = {b: stats(trades(S, px, exps, *DEV, H, side_fn_for(S, b))) for b in ("CE", "PE")}
            rows[f"base_H{H}"] = base
            for sig in SIGNALS:
                st = stats(trades(S, px, exps, *DEV, H, side_fn_for(S, sig)))
                st["ok"] = bool(st["n"] and st["mean"] > 0 and st["months_pos"] >= 0.6 * st["months"]
                                and st["mean"] > base["CE"]["mean"] and st["mean"] > base["PE"]["mean"])
                rows[f"{sig}_H{H}"] = st
        rep["results"] = rows
        ok = {k: r for k, r in rows.items() if not k.startswith("base") and r["ok"]}
        rep["chosen"] = max(ok, key=lambda k: ok[k]["sharpe"]) if ok else None
        rep["verdict"] = "GO_TO_HOLDOUT" if ok else "NO_GO"
    else:
        out = HERE / "part_bl_holdout_report.json"
        assert not out.exists(), "holdout already run once"
        ch = json.loads((HERE / "part_bl_dev_report.json").read_text())["chosen"]; assert ch, "dev chose nothing"
        sig, H = ch.split("_H")[0], int(ch.split("_H")[1])
        rep["chosen"] = ch; chk = {}; pool, pool_hi = [], []
        for name, rng_ in (("A", HA), ("B", HB)):
            X = trades(S, px, exps, *rng_, H, side_fn_for(S, sig))
            base = {b: stats(trades(S, px, exps, *rng_, H, side_fn_for(S, b)))["mean"] for b in ("CE", "PE")}
            st = stats(X); rep[name] = {**st, "base_CE": base["CE"], "base_PE": base["PE"]}
            chk[f"{name}_mean>0"] = st["mean"] > 0
            chk[f"{name}_beats_baselines"] = st["mean"] > max(base.values())
            pool.append(X["v"].to_numpy(float))
            pool_hi.append(trades(S, px, exps, *rng_, H, side_fn_for(S, sig), FILL_HI)["v"].to_numpy(float))
        v = np.concatenate(pool); rep["pooled_boot2.5"] = boot(v); rep["pooled_mean_fill2"] = float(np.concatenate(pool_hi).mean())
        chk["boot2.5>0"] = rep["pooled_boot2.5"] > 0; chk["fill2>0"] = rep["pooled_mean_fill2"] > 0
        rep["checks"] = chk; rep["verdict"] = "PASS" if all(chk.values()) else "FAIL"
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = run(sys.argv[1])
    if sys.argv[1] == "dev":
        for k, s in r["results"].items():
            if k.startswith("base"):
                print(k, {b: f"n {x['n']} mean {x['mean']:.0f}" for b, x in s.items()})
            else:
                print(f"{k:10s} n {s['n']:3d} mean {s['mean']:6.0f} total {s['total']:8.0f} win {s['win']:.0%} "
                      f"worst {s['worst']:6.0f} DD {s['max_dd']:6.0f} months+ {s['months_pos']}/{s['months']} CE {s['ce_share']:.0%} ok {s['ok']}")
        print("chosen", r["chosen"], r["verdict"])
    else:
        print(json.dumps({k: r[k] for k in r if k not in ("protocol",)}, indent=1, default=str))
