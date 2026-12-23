"""Deeper look at intraday momentum on DEVELOPMENT days only: strength bins, time of day, horizon split, regimes."""
import numpy as np, pandas as pd
from load import load5
DEV_END = "2026-05-01"
C, O, H, L, vix = load5()
good = C.notna().sum(axis=1) >= 70
C, O = C[good].ffill(axis=1), O[good]
C, O = C[C.index < DEV_END], O[O.index < DEV_END]
days = list(C.index)
prev_close = C[74].shift(1)
vixp = vix.reindex(days).shift(1)
rows = []
for d in days:
    c = C.loc[d].to_numpy(float); op = O.loc[d].to_numpy(float)[0]
    for s in range(8, 63, 3):
        x = c[s]
        sig_day = vixp.loc[d] / 100 * x / np.sqrt(252)            # VIX-implied 1-day sigma in points
        rows.append({"day": d, "s": s, "t": f"{9 + (15 + 5*(s+1))//60}:{(15 + 5*(s+1))%60:02d}",
                     "mom_day": x - op, "mom_pc": x - prev_close.loc[d],
                     "z": (x - op) / (sig_day * np.sqrt((s + 1) / 75)) if sig_day > 0 else np.nan,
                     "to1500": c[68] - x if s < 68 else np.nan, "to1525": c[74] - x, "last25": c[74] - c[68],
                     "f60": c[min(s + 12, 74)] - x, "vix": vixp.loc[d], "wd": pd.Timestamp(d).weekday()})
R = pd.DataFrame(rows).dropna(subset=["z"])
R["sgn"] = np.sign(R.mom_day)
def summ(g, col):
    v = g.sgn * g[col]
    return pd.Series({"n": len(g), "hit": (np.sign(g[col]) == g.sgn).mean(), "mean_pts": v.mean(), "med_pts": v.median()})
pd.set_option("display.width", 200); pd.set_option("display.precision", 3)
print("=== strength bins (|z| = day move / VIX-implied sigma so far), signed forward move to 15:25 and to 15:00")
R["zb"] = pd.cut(R.z.abs(), [0, 0.25, 0.5, 0.75, 1.0, 1.5, 10])
print(R.groupby("zb", observed=True).apply(lambda g: pd.concat([summ(g, "to1525").add_suffix("_cl"), summ(g, "to1500")[["hit", "mean_pts"]].add_suffix("_15")])).to_string())
print("\n=== by decision time (all strengths), to 15:25")
print(R.groupby("t").apply(lambda g: summ(g, "to1525")).to_string())
print("\n=== by decision time, |z| >= 0.5 only")
print(R[R.z.abs() >= 0.5].groupby("t").apply(lambda g: summ(g, "to1525")).to_string())
print("\n=== the last 25 minutes alone (15:00 -> 15:25) by day move sign at 15:00")
L15 = R[R.s == 62]  # 14:30 rows exist; use day move at 14:30 to predict last25
print(summ(L15, "last25").to_string())
print("\n=== prev-close based move (gap + day) vs open-based, to 15:25")
R["sgn_pc"] = np.sign(R.mom_pc)
print("open-based hit", (np.sign(R.to1525) == R.sgn).mean(), " prev-close-based hit", (np.sign(R.to1525) == R.sgn_pc).mean())
print("\n=== VIX regime (|z|>=0.5), to 15:25")
R["vb"] = pd.qcut(R.vix, 3)
print(R[R.z.abs() >= 0.5].groupby("vb", observed=True).apply(lambda g: summ(g, "to1525")).to_string())
print("\n=== weekday (|z|>=0.5), to 15:25")
print(R[R.z.abs() >= 0.5].groupby("wd").apply(lambda g: summ(g, "to1525")).to_string())
print("\n=== by month (|z|>=0.5, decision 12:00-13:00), to 15:25")
sub = R[(R.z.abs() >= 0.5) & R.s.between(32, 44)]
print(sub.groupby(sub.day.str[:7]).apply(lambda g: summ(g, "to1525")).to_string())
R.to_pickle("dev_deep.pkl")
