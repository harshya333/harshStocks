"""Part AZ: 30-120 minute holds, research only (pre-registered, SCALP_RESEARCH Part AZ). Dev days <= 31 Aug.
Run: python -m ml_pipeline.research.model_v2.long_hold
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.model_v2 import model_v2 as mv
from ml_pipeline.research.model_v2 import premium_paths as pp

HORIZONS = [30, 60, 90, 120]
OUT = mv.HERE / "long_hold_dev.json"


def main():
    pp.HORIZONS = HORIZONS
    pp.LAST_DECISION_S = 14700                   # 13:20
    days = [d for d in mv.all_days() if d <= mv.DEV_LAST]
    B = mv.build(days)
    D = pd.concat([pp.add_labels(d, B[B.day == d]) for d in days], ignore_index=True)
    rep = {"part": "AZ", "rows": int(len(D)), "h": {}}
    for h in HORIZONS:
        c, p = D[f"ce{h}"], D[f"pe{h}"]
        H = D.dropna(subset=[f"ce{h}", f"pe{h}"]).copy()
        H["ce_net"], H["pe_net"] = H[f"ce{h}"], H[f"pe{h}"]
        sides, res = {}, {}
        for mo in mv.TEST_MONTHS:
            tr, S = H[H.month < mo], H[H.month == mo]
            mc, mpe = mv.fit(tr)
            sd, _ = mv.decide(mc, mpe, S)
            sides[mo] = (S, sd, mv.baselines(S, tr))
            res[mo] = mv.summ(S, sd)
        P = pd.concat([sides[m][0] for m in mv.PRIMARY])
        g = mv.summ(P, np.concatenate([sides[m][1] for m in mv.PRIMARY]))
        base = {k: mv.summ(P, np.concatenate([sides[m][2][k] for m in mv.PRIMARY]))
                for k in ("RANDOM", "CE", "PE", "MOM5", "REV5")}
        m = np.concatenate([sides[m][1] for m in mv.PRIMARY]) != 0
        b1 = None
        if m.sum() >= 5:
            ps = np.concatenate([sides[mm][1] for mm in mv.PRIMARY])[m]
            net = np.where(ps > 0, P.ce_net.to_numpy()[m], P.pe_net.to_numpy()[m])
            dd = P.day.to_numpy()[m]
            ud = np.unique(dd)
            by = {d: net[dd == d] for d in ud}
            rng = np.random.default_rng(mv.SEED)
            b1 = float(np.quantile([np.concatenate([by[d] for d in rng.choice(ud, len(ud))]).mean() for _ in range(mv.N_BOOT)], 0.01))
        checks = {"trades>=100": g.get("trades", 0) >= 100, "mean>0": g.get("mean_net", -1) > 0, "boot1>0": (b1 or -1) > 0,
                  "jul>0": res["2026-07"].get("mean_net", -1) > 0, "aug>0": res["2026-08"].get("mean_net", -1) > 0,
                  "beats_random": g.get("edge_vs_random", -1) > 0}
        rep["h"][h] = {"uncond": {"ce": round(float(c.mean()), 3), "pe": round(float(p.mean()), 3),
                                  "random": round(float(((c + p) / 2).mean()), 3),
                                  "by_month_random": {mo: round(float(((c + p) / 2)[D.month == mo].mean()), 3) for mo in sorted(D.month.unique())},
                                  "by_month_ce": {mo: round(float(c[D.month == mo].mean()), 3) for mo in sorted(D.month.unique())}},
                       "M1_folds": res, "M1_primary": g, "boot1": b1, "baselines_primary": base, "checks": checks,
                       "verdict": "GO" if all(checks.values()) else "NO_GO"}
    OUT.write_text(json.dumps(rep, indent=1))
    sys.stdout.reconfigure(encoding="utf-8")
    for h, v in rep["h"].items():
        u, g = v["uncond"], v["M1_primary"]
        print(f"h={h}: uncond CE {u['ce']} PE {u['pe']} random {u['random']} | CE by month {u['by_month_ce']}")
        print(f"   M1 Jul+Aug n {g.get('trades')} net {g.get('mean_net')} win {g.get('win')} b1 {v['boot1'] and round(v['boot1'],3)} months {g.get('by_month')} edge {g.get('edge_vs_random')}")
        print("   baselines", {k: b.get("mean_net") for k, b in v["baselines_primary"].items()}, "->", v["verdict"])


if __name__ == "__main__":
    main()
