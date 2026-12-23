"""Post-hoc description (not part of Part AN's verdict): the live view. At ANY row, given the sign/size of an input,
how often does an UP-start vs a DOWN-start follow? (rows unweighted; days pooled)"""
import numpy as np, pandas as pd
from ml_pipeline.research.part_an_analysis import move_start as M
from ml_pipeline import trade_gate as tg
days = sorted(p.name[:10] for p in tg.FLOW_DIR.glob("*.csv.gz") if M.FIRST_DAY <= p.name[:10] <= M.LAST_DAY)
T = pd.concat([M.session_table(d) for d in days], ignore_index=True)
print("all rows", len(T), "UP-start share", round((T.dir == 1).mean(), 3), "DOWN-start share", round((T.dir == -1).mean(), 3))
for f in ["idx_ret60", "idx_ret30", "lead_chg5"]:
    x = T[f]
    q = x.abs().quantile(0.9)
    for lab, m in [("x>0", x > 0), ("x<0", x < 0), ("x>+p90", x > q), ("x<-p90", x < -q)]:
        s = T[m]
        print(f"{f:10s} {lab:7s} n={len(s):6d}  UP-start {np.mean(s.dir == 1):.3f}  DOWN-start {np.mean(s.dir == -1):.3f}  per-day UP>DOWN "
              f"{sum(1 for d, g in s.groupby('day') if (g.dir == 1).mean() > (g.dir == -1).mean())}/{s.day.nunique()}")
