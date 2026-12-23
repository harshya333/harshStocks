"""Part AX: ATM premium-return model with flexible time exits (2-20 min), no stop (pre-registered, SCALP_RESEARCH
Part AX). Development days <= 31 Aug only. Run: python -m ml_pipeline.research.model_v2.premium_paths dev
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline import history_bench as hb
from ml_pipeline.orderflow_features import charges_per_unit
from ml_pipeline.research.model_v2 import model_v2 as mv

HORIZONS = [2, 5, 10, 15, 20]
LAST_DECISION_S = 19500          # 14:40
HALF = 0.15
OUT = mv.HERE / "premium_dev_result.json"


def add_labels(day: str, D: pd.DataFrame) -> pd.DataFrame:
    calls, puts, _ = hb.read_day(day)
    x, _, _ = mv.load(day)
    D = D[D.i <= LAST_DECISION_S].copy()
    for h in HORIZONS:
        D[f"ce{h}"] = np.nan
        D[f"pe{h}"] = np.nan
    for idx, r in D.iterrows():
        s = int(r.i)
        if not np.isfinite(x[s]):
            continue
        K = 50.0 * round(x[s] / 50.0)
        for book, col in ((calls, "ce"), (puts, "pe")):
            p = book.get(K)
            if p is None or not np.isfinite(p[s]) or p[s] <= 0.5:
                continue
            ent = p[s] + HALF
            for h in HORIZONS:
                j = s + 60 * h
                if j < len(p) and np.isfinite(p[j]):
                    ex = max(p[j] - HALF, 0.05)
                    D.at[idx, f"{col}{h}"] = ex - ent - float(charges_per_unit(ent, ex))
    return D


def main():
    days = [d for d in mv.all_days() if d <= mv.DEV_LAST]
    B = mv.build(days)
    D = pd.concat([add_labels(d, B[B.day == d]) for d in days], ignore_index=True)
    D["vr"] = D.rv300 / D.ivp
    rep = {"part": "AX", "stage": "dev", "days": len(days), "rows": int(len(D)), "unconditional": {}, "by_vr_decile": {},
           "by_p15_decile": {}, "models": {}}
    D["vr_dec"] = pd.qcut(D.vr, 10, labels=False, duplicates="drop")
    D["p15_dec"] = pd.qcut(D.p15, 10, labels=False, duplicates="drop")
    for h in HORIZONS:
        c, p = D[f"ce{h}"], D[f"pe{h}"]
        avg = (c + p) / 2
        rep["unconditional"][h] = {"ce": round(float(c.mean()), 3), "pe": round(float(p.mean()), 3),
                                   "random": round(float(avg.mean()), 3), "n": int(avg.notna().sum()),
                                   "by_month_random": {m: round(float(avg[D.month == m].mean()), 3) for m in sorted(D.month.unique())},
                                   "best_side_hindsight": round(float(np.fmax(c, p).mean()), 3)}
        rep["by_vr_decile"][h] = {int(k): round(float(avg[D.vr_dec == k].mean()), 3) for k in sorted(D.vr_dec.dropna().unique())}
        rep["by_p15_decile"][h] = {int(k): round(float(avg[D.p15_dec == k].mean()), 3) for k in sorted(D.p15_dec.dropna().unique())}
        H = D.dropna(subset=[f"ce{h}", f"pe{h}"]).copy()
        H["ce_net"], H["pe_net"] = H[f"ce{h}"], H[f"pe{h}"]
        res, sides = {}, {}
        for mo in mv.TEST_MONTHS:
            tr, S = H[H.month < mo], H[H.month == mo]
            mc, mp = mv.fit(tr)
            side, _ = mv.decide(mc, mp, S)
            res[mo] = {"M1": mv.summ(S, side), "RANDOM": mv.summ(S, mv.baselines(S, tr)["RANDOM"]),
                       "RV_HIGH_RANDOM": mv.summ(S, mv.baselines(S, tr)["RV_HIGH_RANDOM"])}
            sides[mo] = (S, side, mv.baselines(S, tr))
        P = pd.concat([sides[m][0] for m in mv.PRIMARY])
        ps = np.concatenate([sides[m][1] for m in mv.PRIMARY])
        g = mv.summ(P, ps)
        # 1 % day-bootstrap point
        m = ps != 0
        net = np.where(ps[m] > 0, P.ce_net.to_numpy()[m], P.pe_net.to_numpy()[m])
        b1 = None
        if m.sum() >= 5:
            rng = np.random.default_rng(mv.SEED)
            dd = P.day.to_numpy()[m]
            ud = np.unique(dd)
            by = {d: net[dd == d] for d in ud}
            ms = [np.concatenate([by[d] for d in rng.choice(ud, len(ud))]).mean() for _ in range(mv.N_BOOT)]
            b1 = round(float(np.quantile(ms, 0.01)), 3)
        g["boot1"] = b1
        checks = {"trades>=100": g.get("trades", 0) >= 100, "mean>0": g.get("mean_net", -1) > 0,
                  "boot1>0": (b1 or -1) > 0, "jul>0": res["2026-07"]["M1"].get("mean_net", -1) > 0,
                  "aug>0": res["2026-08"]["M1"].get("mean_net", -1) > 0, "beats_random": g.get("edge_vs_random", -1) > 0}
        rep["models"][h] = {"folds": res, "primary": g,
                            "primary_RANDOM": mv.summ(P, np.concatenate([sides[m][2]["RANDOM"] for m in mv.PRIMARY])),
                            "primary_RV_HIGH_RANDOM": mv.summ(P, np.concatenate([sides[m][2]["RV_HIGH_RANDOM"] for m in mv.PRIMARY])),
                            "checks": checks, "verdict": "GO" if all(checks.values()) else "NO_GO"}
    OUT.write_text(json.dumps(rep, indent=1))
    sys.stdout.reconfigure(encoding="utf-8")
    print("rows", rep["rows"])
    for h in HORIZONS:
        u = rep["unconditional"][h]
        mm = rep["models"][h]
        print(f"h={h:2d}m uncond CE {u['ce']} PE {u['pe']} random {u['random']} (months {u['by_month_random']}) hindsight-best {u['best_side_hindsight']}")
        print(f"      vr deciles {rep['by_vr_decile'][h]}")
        print(f"      p15 deciles {rep['by_p15_decile'][h]}")
        g = mm["primary"]
        print(f"      M1 Jul+Aug n {g.get('trades')} net {g.get('mean_net')} win {g.get('win')} b1 {g.get('boot1')} rnd-same {g.get('random_same_rows')} months {g.get('by_month')} | RANDOM {mm['primary_RANDOM'].get('mean_net')} | RV_HIGH {mm['primary_RV_HIGH_RANDOM'].get('mean_net')} n {mm['primary_RV_HIGH_RANDOM'].get('trades')} -> {mm['verdict']}")


if __name__ == "__main__":
    main()
