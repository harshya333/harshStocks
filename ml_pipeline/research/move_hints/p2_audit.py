"""Part AV: full audit of the P2 / Day-memory rule on Breeze development days (<= 31 Aug), descriptive.
Uses day_memory.day_events (the exact live rule) on the synthetic forward F and the history-bench nets (Changli
exits) at the event second. Splits results by causal market type, push location, stop vs expected noise, time, call.
Read-only; changes no running test. Run: python -m ml_pipeline.research.move_hints.p2_audit
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline import day_memory as dm
from ml_pipeline.research.move_hints import move_hints as mh
from ml_pipeline.research.part_as_analysis.candle_size import BENCH_DIR, dev_days, dev_series

OUT = mh.ROOT / "ml_pipeline" / "models" / "move_hints" / "p2_audit_report.json"


def er(x, s, w=1800):
    """Efficiency ratio over the last w seconds on a 60-s grid: net move / path length (0 = chop, 1 = straight)."""
    if s - w < 0:
        return np.nan
    g = x[s - w:s + 1:60]
    g = g[np.isfinite(g)]
    if len(g) < 10:
        return np.nan
    path = np.abs(np.diff(g)).sum()
    return float(abs(g[-1] - g[0]) / path) if path > 0 else np.nan


def rows():
    out = []
    for d in dev_days():
        b = pd.read_pickle(BENCH_DIR / f"{d}.pkl")
        x = np.asarray(dev_series(d), float)
        E = dm.day_events(x)
        if E.empty:
            continue
        T = b["table"][["i", "t", "ce_net", "pe_net"]]
        E = E.merge(T, on="i", how="left")
        for _, e in E.iterrows():
            s = int(e.i)
            past = x[:s + 1]
            hi, lo = np.nanmax(past[:-60]) if s > 120 else np.nan, np.nanmin(past[:-60]) if s > 120 else np.nan
            new_ext = (e.dir > 0 and x[s] >= hi) or (e.dir < 0 and x[s] <= lo)
            w = x[max(0, s - 900):s + 1]
            rng15 = float(np.nanmax(w) - np.nanmin(w))
            r = {"day": d, "month": d[:7], "i": s, "t": e.t, "dir": int(e.dir), "call": int(e.call), "state": e.state,
                 "er30": er(x, s), "new_extreme": bool(new_ext), "range15": rng15,
                 "from_open": float(x[s] - x[np.isfinite(x)][0]),
                 "ce_net": e.ce_net, "pe_net": e.pe_net, "outcome": int(e.outcome)}
            out.append(r)
    return pd.DataFrame(out)


def grp(S, by):
    o = {}
    for k, G in S.groupby(by, observed=True):
        o[str(k)] = {"trades": int(len(G)), "mean_net": round(float(G.net.mean()), 2),
                     "win_share": round(float((G.net > 0).mean()), 3), "random_net": round(float(G.rnd.mean()), 2),
                     "edge_vs_random": round(float((G.net - G.rnd).mean()), 2)}
    return o


def main():
    R = rows()
    R = R.dropna(subset=["ce_net", "pe_net"])
    R["rnd"] = (R.ce_net + R.pe_net) / 2
    C = R[R.call != 0].copy()
    C["net"] = np.where(C.call > 0, C.ce_net, C.pe_net)
    C["market"] = pd.cut(C.er30, [-0.01, 0.2, 0.4, 1.01], labels=["chop(<0.2)", "mixed", "trend(>0.4)"])
    C["noise"] = pd.cut(C.range15, [0, 30, 50, 1e9], labels=["range15<30", "30-50", ">50"])
    C["kind"] = np.where(C.call == C.dir, "FOLLOW", "FADE")
    C["where"] = np.where(C.new_extreme, "at new day high/low", "inside range")
    C["stretch"] = pd.cut(C.from_open * C.dir, [-1e9, -40, 40, 1e9], labels=["push back toward open", "near open", "push away from open (stretch)"])
    C["hour"] = C.t.astype(str).str[:2]
    rep = {"part": "AV", "days": int(R.day.nunique()), "push_events": int(len(R)), "calls": int(len(C)),
           "all": grp(C.assign(a="all"), "a")["all"]}
    for k in ("kind", "market", "where", "stretch", "noise", "hour", "month"):
        rep[k] = grp(C, k)
    combos = grp(C, ["kind", "market"])
    rep["kind_x_market"] = combos
    rep["kind_x_where"] = grp(C, ["kind", "where"])
    OUT.write_text(json.dumps(rep, indent=1))
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"days {rep['days']}, push events {rep['push_events']}, calls {rep['calls']}; all {rep['all']}")
    for k in ("kind", "market", "where", "stretch", "noise", "hour", "month", "kind_x_market", "kind_x_where"):
        print("==", k)
        for g, v in rep[k].items():
            print(f"   {g:40s} n {v['trades']:4d}  net {v['mean_net']:6.2f}  win {v['win_share']:.2f}  random {v['random_net']:6.2f}  edge {v['edge_vs_random']:6.2f}")


if __name__ == "__main__":
    main()
