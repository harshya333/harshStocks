"""Post-hoc, in-sample description (not Part AN's verdict): strong lead_chg5 rows -> buy ATM CE (x>+p90) or PE
(x<-p90); Part AL's executable nets per unit (ask at t+5, bid at t+5+h, full charges)."""
import numpy as np, pandas as pd
from ml_pipeline.research.part_an_analysis import move_start as M
from ml_pipeline import trade_gate as tg
days = sorted(p.name[:10] for p in tg.FLOW_DIR.glob("*.csv.gz") if M.FIRST_DAY <= p.name[:10] <= M.LAST_DAY)
parts = []
for d in days:
    t = M.session_table(d)[["day", "i", "dir", "lead_chg5"]]
    r = M.al_rows(d)[["i"] + [f"{s}{h}" for s in ("ce", "pe") for h in tg.HORIZONS] + [f"y{h}" for h in tg.HORIZONS]]
    parts.append(t.merge(r, on="i", how="left"))
T = pd.concat(parts, ignore_index=True)
q = T.lead_chg5.abs().quantile(0.9)
up, dn = T[T.lead_chg5 > q], T[T.lead_chg5 < -q]
print("p90 |lead_chg5| =", round(q, 2), " CE rows", len(up), " PE rows", len(dn))
for h in tg.HORIZONS:
    net = pd.concat([up[f"ce{h}"], dn[f"pe{h}"]])
    day = pd.concat([up.day, dn.day])
    idx = pd.concat([up[f"y{h}"], -dn[f"y{h}"]])
    per_day = net.groupby(day).mean()
    print(f"h={h:3d}s  index pts in call dir {idx.mean():+.2f} (right {np.mean(idx > 0):.3f})  ATM net/unit {net.mean():+.2f}"
          f"  days >0: {(per_day > 0).sum()}/{len(per_day)}  win {np.mean(net > 0):.3f}")
