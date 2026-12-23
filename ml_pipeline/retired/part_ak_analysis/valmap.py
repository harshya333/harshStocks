"""DESCRIPTION ONLY, after the Part AK verdict: does the plain 'day trend -> rest of day' effect hold on the validation
days (1 May - 9 Dec 2026) as it did on the development days? No rule is chosen from this."""
import numpy as np, pandas as pd
from load import load5
C, O, H, L, vix = load5()
good = C.notna().sum(axis=1) >= 70
C, O = C[good].ffill(axis=1), O[good]
vp = vix.reindex(C.index).shift(1)
rows = []
for d in C.index:
    c = C.loc[d].to_numpy(float); op = O.loc[d].to_numpy(float)[0]; v = vp.loc[d]
    for s in range(8, 63, 3):
        sig = v / 100 * c[s] / np.sqrt(252) * np.sqrt((s + 1) / 75)
        rows.append({"day": d, "s": s, "z": (c[s] - op) / sig, "fwd": c[74] - c[s]})
R = pd.DataFrame(rows).dropna()
R["set"] = np.where(R.day < "2026-05-01", "dev", "val")
R["hit"] = (np.sign(R.z) == np.sign(R.fwd)).astype(float)
R["sp"] = np.sign(R.z) * R.fwd
R["zb"] = pd.cut(R.z.abs(), [0, 0.5, 0.75, 1.0, 1.5, 10])
pd.set_option("display.width", 200); pd.set_option("display.precision", 3)
print("all rows, 10:00-14:30 every 15 min -> close")
print(R.groupby("set").agg(days=("day", "nunique"), hit=("hit", "mean"), mean_pts=("sp", "mean")).to_string())
print("\nby |z| bin")
print(R.groupby(["set", "zb"], observed=True).agg(n=("hit", "size"), hit=("hit", "mean"), mean_pts=("sp", "mean")).unstack(0).to_string())
print("\nby month (all strengths)")
m = R.groupby(R.day.str[:7]).agg(hit=("hit", "mean"), mean_pts=("sp", "mean"))
print(m.T.to_string())

print("\n=== regime persistence (description, all 376 days): trailing-N-day momentum hit -> next day's hit")
D = R.groupby("day").agg(hit=("hit", "mean"), sp=("sp", "mean")).sort_index()
for N in (10, 20, 40):
    tr = D.hit.rolling(N).mean().shift(1)
    ok = tr.notna()
    hi, lo = D.hit[ok & (tr > 0.55)], D.hit[ok & (tr < 0.45)]
    mid = D.hit[ok & (tr >= 0.45) & (tr <= 0.55)]
    corr = np.corrcoef(tr[ok], D.hit[ok])[0, 1]
    print(f"N={N:2d}: corr {corr:+.3f} | trailing>0.55: {len(hi)} days, next-day hit {hi.mean():.3f} | 0.45-0.55: {len(mid)} days, {mid.mean():.3f} | <0.45: {len(lo)} days, {lo.mean():.3f}")
