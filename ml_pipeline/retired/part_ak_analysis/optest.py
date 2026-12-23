"""Rough option money of the dev trades with Black-76 (IV = 0.91 x VIX, unchanged; session theta share 0.75).
Only a feasibility guide: real option prices on the Breeze days are the real test."""
import sys, numpy as np, pandas as pd
from datetime import date, datetime, timedelta
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline.option_pricing import b76
from ml_pipeline.orderflow_features import charges_per_unit
import strat as S
def next_expiry(d):
    d = date.fromisoformat(d)
    wd = 3 if d < date(2025, 9, 1) else 1                    # Thursday weeklies until Aug 2025, then Tuesday
    k = (wd - d.weekday()) % 7
    e = d + timedelta(days=k)
    return e + timedelta(days=7) if e == d else e            # never the contract expiring today
def tau(day, hhmm, exp):
    d = date.fromisoformat(day)
    n_after = np.busday_count(d + timedelta(days=1), exp + timedelta(days=1))
    h, m = map(int, hhmm.split(":")); mins_left = max(0, (15 * 60 + 30) - (h * 60 + m))
    return (0.75 * mins_left / 375 + n_after) / 252
def money(T):
    out = []
    for r in T.itertuples():
        c = S.C.loc[r.day].to_numpy(float); v = S.vixp.loc[r.day] / 100 * 0.91
        F0, F1 = c[r.s], c[S.EXIT_S]; K = round(F0 / 50) * 50; cp = 1 if r.dir > 0 else -1
        exp = next_expiry(r.day)
        t_in = tau(r.day, f"{9 + (15 + 5*(r.s+1))//60}:{(15 + 5*(r.s+1))%60:02d}", exp); t_out = tau(r.day, "15:20", exp)
        p0, p1 = float(b76(F0, K, t_in, v, cp)), float(b76(F1, K, t_out, v, cp))
        buy, sell = p0 + 0.15, max(p1 - 0.15, 0.05)
        out.append({"day": r.day, "prem": p0, "gross": p1 - p0, "net": sell - buy - float(charges_per_unit(buy, sell)), "pts": r.pts})
    return pd.DataFrame(out)
for name, T in (("E1 12:00 |z|>=0.5", S.run(S.S12, 0.5)), ("E2 11:30-13:30 |z|>=0.75", S.run(S.W, 0.75)),
                ("E2 11:30-13:30 |z|>=0.5", S.run(S.W, 0.5))):
    M = money(T)
    t = M.net.mean() / (M.net.std(ddof=1) / np.sqrt(len(M)))
    print(f"{name:28s} n={len(M)} premium~{M.prem.median():.0f}  net/unit mean {M.net.mean():6.2f} med {M.net.median():6.2f} "
          f"hit {(M.net>0).mean():.3f} t={t:4.2f}  months+ {(M.groupby(M.day.str[:7]).net.mean()>0).sum()}/{M.day.str[:7].nunique()}")
