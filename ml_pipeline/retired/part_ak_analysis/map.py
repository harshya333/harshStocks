"""Predictability map on the DEVELOPMENT days only (before 2026-05-01).
For decision bars every 15 min (10:00 .. 14:30 closes), sign agreement and IC of simple mechanism features with the
forward index move at several horizons. Day-clustered t-stats; month-by-month stability."""
import numpy as np, pandas as pd, sys
from scipy.stats import spearmanr
from load import load5

DEV_END = "2026-05-01"
C, O, H, L, vix = load5()
good = C.notna().sum(axis=1) >= 70
C, O, H, L = C[good], O[good], H[good], L[good]
C = C.ffill(axis=1)
dev = C.index < DEV_END
C, O, H, L = C[dev], O[dev], H[dev], L[dev]
days = list(C.index)
prev_close = C[74].shift(1)
vix_prev = vix.reindex(days).shift(1)      # yesterday's VIX close (known at the open)

# decision = close of bar s (time 09:15 + 5*(s+1) min). s=8 -> 10:00 ... s=62 -> 14:30
DEC = list(range(8, 63, 3))
HZ = {"15m": 3, "30m": 6, "60m": 12, "90m": 18, "close": None}
rows = []
for d in days:
    c = C.loc[d].to_numpy(float); o = O.loc[d].to_numpy(float); h = H.loc[d].to_numpy(float); l = L.loc[d].to_numpy(float)
    op = o[0]
    for s in DEC:
        x = c[s]
        r = {"day": d, "s": s}
        for k, hz in HZ.items():
            e = 74 if hz is None else s + hz
            r["f_" + k] = c[e] - x if e <= 74 else np.nan
        for Lm in (15, 30, 60, 120):
            b = Lm // 5
            r[f"mom{Lm}"] = x - c[s - b] if s - b >= 0 else np.nan
        r["mom_day"] = x - op
        for Lm in (30, 60, 120):
            b = Lm // 5
            if s - b >= 0:
                seg = c[s - b:s + 1]
                path = np.abs(np.diff(seg)).sum()
                net = seg[-1] - seg[0]
                r[f"ser{Lm}"] = np.sign(net) * abs(net) / path if path > 0 else 0.0
            else:
                r[f"ser{Lm}"] = np.nan
        seg = c[:s + 1]; path = np.abs(np.diff(np.r_[op, seg])).sum(); net = x - op
        r["ser_day"] = np.sign(net) * abs(net) / path if path > 0 else 0.0
        hi, lo = np.nanmax(h[:s + 1]), np.nanmin(l[:s + 1])
        r["pos_range"] = (x - lo) / (hi - lo) - 0.5 if hi > lo else 0.0
        r["dev_twap"] = x - np.nanmean(c[:s + 1])
        r["gap"] = op - prev_close.loc[d]
        r["vix_prev"] = vix_prev.loc[d]
        rows.append(r)
R = pd.DataFrame(rows)
R["month"] = R.day.str[:7]
feats = ["mom15", "mom30", "mom60", "mom120", "mom_day", "ser30", "ser60", "ser120", "ser_day", "pos_range", "dev_twap", "gap"]
print(f"dev days {len(days)} ({days[0]} .. {days[-1]}), rows {len(R)}")

def clustered_t(a, b, day):
    """t-stat of mean(sign agreement - 0.5) with day clusters."""
    v = (np.sign(a) == np.sign(b)).astype(float) - 0.5
    g = pd.Series(v).groupby(np.asarray(day)).sum()
    n = len(v); m = v.mean()
    resid = pd.Series(v - m).groupby(np.asarray(day)).sum()
    se = np.sqrt((resid ** 2).sum()) / n
    return m / se if se > 0 else np.nan

out = []
for k in HZ:
    y = R["f_" + k]
    for f in feats:
        x = R[f]
        ok = x.notna() & y.notna() & (x != 0) & (y != 0)
        if ok.sum() < 200: continue
        hit = (np.sign(x[ok]) == np.sign(y[ok])).mean()
        ic = spearmanr(x[ok], y[ok]).correlation
        t = clustered_t(x[ok].to_numpy(), y[ok].to_numpy(), R.day[ok].to_numpy())
        mic = R[ok].groupby("month").apply(lambda g: spearmanr(g[f], g["f_" + k]).correlation if len(g) > 20 else np.nan)
        same = (np.sign(mic.dropna()) == np.sign(ic)).mean()
        out.append({"hz": k, "feat": f, "n": int(ok.sum()), "hit": round(hit, 3), "IC": round(ic, 3), "t_day": round(t, 2),
                    "months_same_sign": f"{(np.sign(mic.dropna()) == np.sign(ic)).sum()}/{mic.notna().sum()}"})
M = pd.DataFrame(out)
pd.set_option("display.width", 200)
for k in HZ:
    print("\n=== horizon", k)
    print(M[M.hz == k].drop(columns="hz").sort_values("IC", key=abs, ascending=False).to_string(index=False))
R.to_pickle("dev_rows.pkl")
