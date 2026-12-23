"""DEVELOPMENT ONLY. Spot-vol response during the burst: ATM implied vol change over the 3 trigger minutes (Breeze
1-s option closes, synthetic forward), and whether it separates continuation from reversal."""
import sys, numpy as np, pandas as pd
from datetime import datetime
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline import history_bench as hb
from ml_pipeline.option_pricing import implied_vol
E = pd.read_pickle("breeze_dev_events50.pkl")
out = []
for day, g in E.groupby("day"):
    calls, puts, expiry = hb.read_day(day)
    if not calls: continue
    n = hb.grid_len(day)
    F = hb.synthetic_forward(calls, puts, n)
    t0 = pd.Timestamp(f"{day} 09:15:00"); exp_t = pd.Timestamp(f"{expiry} 15:30:00")
    for _, r in g.iterrows():
        T = int((pd.Timestamp(f"{day} {r.hm}:00") + pd.Timedelta(seconds=60) - t0).total_seconds())
        if T - 180 < 0 or T >= n: out.append(np.nan); continue
        f1, f0 = F[T], F[T - 180]
        K = float(np.floor(f1 / 50 + 0.5) * 50)
        if K not in calls or K not in puts or not np.isfinite(f1 + f0): out.append(np.nan); continue
        iv = []
        for s in (T - 180, T):
            tt = max((exp_t - (t0 + pd.Timedelta(seconds=s))).total_seconds() / 86400 / 365, 1e-4)
            f = F[s]
            a = implied_vol(calls[K][s], f, K, tt, 1); b = implied_vol(puts[K][s], f, K, tt, -1)
            iv.append(np.nanmean([a, b]))
        out.append(iv[1] - iv[0])
E["div"] = out
E["vr"] = E["div"] * E["sg"]           # > 0: vol rose with an up-burst / fell with a down-burst (unusual spot-vol sign)
E["month"] = pd.to_datetime(E.day).dt.to_period("M")
ok = E.dropna(subset=["vr"])
print("coverage", round(E.vr.notna().mean(), 3), "n", len(ok), "| share vr>0 (unusual):", round(float((ok.vr > 0).mean()), 3))
for name, m in (("vr>0 (unusual)", ok.vr > 0), ("vr<=0 (normal)", ok.vr <= 0)):
    s = ok[m]
    print(f"{name:15s} n {len(s):4d}  continuation", {h: round(float(np.mean(np.sign(s[f'y{h}']) == s.sg)), 3) for h in (2, 5, 10, 20)})
ok["q"] = pd.qcut(ok.vr, 5, labels=False)
print("continuation at 10 min by vr quintile:", ok.groupby("q").apply(lambda s: round(float(np.mean(np.sign(s.y10) == s.sg)), 3)).to_dict())
print("by month, continuation h10 for vr>0 / vr<=0:", {str(mo): (round(float(np.mean(np.sign(s[s.vr > 0].y10) == s[s.vr > 0].sg)), 3), round(float(np.mean(np.sign(s[s.vr <= 0].y10) == s[s.vr <= 0].sg)), 3)) for mo, s in ok.groupby("month")})
E.to_pickle("breeze_dev_events_vol.pkl")
