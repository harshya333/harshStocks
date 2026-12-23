import numpy as np, pandas as pd
E = pd.read_pickle("breeze_dev_events.pkl")
E["month"] = pd.to_datetime(E.day).dt.to_period("M")
print("events", len(E), "days", E.day.nunique(), "| coverage:", {c: round(E[c].notna().mean(), 3) for c in ("oi_level", "oi_level_15", "oi_open", "vol_asym3", "vol_asym15")})
print("burst continuation:", {h: round(float(np.mean(np.sign(E[f'y{h}']) == E.sg)), 3) for h in (2, 5, 10, 20)})
def acc(sig, y):
    ok = np.isfinite(sig) & np.isfinite(y) & (sig != 0) & (y != 0)
    return np.mean(np.sign(sig[ok]) == np.sign(y[ok])), ok.sum()
E["oi_chg"] = E.oi_level - E.oi_level_15
E["vol3_dir"] = E.vol_asym3 * E.sg            # >0: options volume leaned with the burst
cands = {"oi_level": E.oi_level, "oi_open": E.oi_open, "oi_chg": E.oi_chg, "vol_asym3": E.vol_asym3,
         "vol_asym15": E.vol_asym15, "-vol_asym3": -E.vol_asym3, "burst(follow)": E.sg.astype(float), "day_move": E.day_move}
print("\nsign rule -> UP accuracy (all triggers):")
for k, s in cands.items():
    print(f"  {k:14s}", " ".join(f"h{h}:{acc(s.to_numpy(float), E[f'y{h}'].to_numpy(float))[0]:.3f}" for h in (2, 5, 10, 20)),
          "| n", acc(s.to_numpy(float), E["y10"].to_numpy(float))[1])
print("\noi_level by month (h=10 / h=20) and by day-level agreement:")
for m, g in E.groupby("month"):
    print(f"  {m}: n {len(g):4d} days {g.day.nunique():2d}  h10 {acc(g.oi_level.to_numpy(float), g.y10.to_numpy(float))[0]:.3f}  h20 {acc(g.oi_level.to_numpy(float), g.y20.to_numpy(float))[0]:.3f}")
d = E.groupby("day").apply(lambda g: acc(g.oi_level.to_numpy(float), g.y10.to_numpy(float))[0])
print("  days with oi_level h10 acc > 0.5:", int((d > 0.5).sum()), "of", int(d.notna().sum()))
print("\noi_level strength buckets (|oi_level| quintile) h10 / h20:")
E["q"] = pd.qcut(E.oi_level.abs(), 5, labels=False)
for q, g in E.groupby("q"):
    print(f"  q{int(q)} |oi| {g.oi_level.abs().min():.2f}-{g.oi_level.abs().max():.2f}: h10 {acc(g.oi_level.to_numpy(float), g.y10.to_numpy(float))[0]:.3f} h20 {acc(g.oi_level.to_numpy(float), g.y20.to_numpy(float))[0]:.3f} n {len(g)}")
print("\nmean index points in oi_level's direction:", {h: round(float(np.nanmean(np.sign(E.oi_level) * E[f'y{h}'])), 2) for h in (2, 5, 10, 20)})
