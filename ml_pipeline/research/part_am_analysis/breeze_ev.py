"""DEVELOPMENT ONLY (Breeze days <= 2026-08-31). Per live P1 burst trigger (r2 on Angel 1-min index candles):
option-chain state from Breeze 1-s bars at T-1 s, and the index move over 2/5/10/20 min. FUT files never read."""
import sys, glob, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline import scalp_research as sr
from ml_pipeline import history_bench as hb
DEV_LAST = "2026-08-31"
idx = {str(d): g for d, g in sr.load_index().items()}
days = [d for d in hb.breeze_days() if d <= DEV_LAST and d in idx]
print("dev days", len(days), days[0], days[-1])
def series(df, col):
    ts = pd.to_datetime(df["datetime"])
    s = pd.Series(pd.to_numeric(df[col], errors="coerce").to_numpy(float), index=ts)
    return s[~s.index.duplicated(keep="last")].sort_index()
rows = []
for day in days:
    ddir = hb.BREEZE_DIR / day
    files = [p for p in ddir.glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
    exps = sorted({p.name[:-7].split("_")[2] for p in files if p.name[:-7].split("_")[2] >= day})
    if not exps: continue
    X = {}
    for p in files:
        side, k, e = p.name[:-7].split("_")
        if e != exps[0]: continue
        df = pd.read_csv(p, usecols=["datetime", "close", "volume", "open_interest"])
        X[(float(k), side)] = {c: series(df, c) for c in ("close", "volume", "open_interest")}
    g = idx[day]; hm = g.index.strftime("%H:%M"); c = g["close"].to_numpy(float)
    atr, e9, e21 = g["atr"].to_numpy(float), g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    def oi_at(K, T):
        ce = [X[(K + d, "CE")]["open_interest"].loc[:T - pd.Timedelta(seconds=1)] for d in (-100, -50, 0, 50, 100) if (K + d, "CE") in X]
        pe = [X[(K + d, "PE")]["open_interest"].loc[:T - pd.Timedelta(seconds=1)] for d in (-100, -50, 0, 50, 100) if (K + d, "PE") in X]
        if len(ce) < 5 or len(pe) < 5 or any(len(s) == 0 for s in ce + pe): return np.nan
        a, b = sum(s.iloc[-1] for s in pe), sum(s.iloc[-1] for s in ce)
        return (a - b) / (a + b) if a + b > 0 else np.nan
    def vol_in(K, side, t0, t1):
        tot = 0.0
        for d in (-100, -50, 0, 50, 100):
            s = X.get((K + d, side))
            if s is None: return np.nan
            tot += s["volume"].loc[t0:t1 - pd.Timedelta(seconds=1)].sum()
        return tot
    for i in range(3, len(g)):
        if not (sr.R2_WINDOW[0] <= hm[i] <= sr.R2_WINDOW[1]): continue
        s = sr.r2_trigger(c, atr, e9, e21, None, None, i)
        if s is None: continue
        sg = 1 if s == "CE" else -1
        T = g.index[i] + pd.Timedelta(seconds=60)
        K = float(np.floor(c[i] / 50 + 0.5) * 50)
        r = {"day": day, "i": i, "hm": hm[i], "sg": sg, "K": K, "r3": c[i] - c[i - 3], "atr": atr[i]}
        r["oi_level"] = oi_at(K, T)
        r["oi_level_15"] = oi_at(K, T - pd.Timedelta(minutes=15))
        K0 = float(np.floor(c[min(14, len(c) - 1)] / 50 + 0.5) * 50)
        r["oi_open"] = oi_at(K0, pd.Timestamp(f"{day} 09:30:00"))
        vc, vp = vol_in(K, "CE", T - pd.Timedelta(minutes=3), T), vol_in(K, "PE", T - pd.Timedelta(minutes=3), T)
        r["vol_asym3"] = (vc - vp) / (vc + vp) if np.isfinite(vc + vp) and vc + vp > 0 else np.nan
        vc15, vp15 = vol_in(K, "CE", T - pd.Timedelta(minutes=15), T), vol_in(K, "PE", T - pd.Timedelta(minutes=15), T)
        r["vol_asym15"] = (vc15 - vp15) / (vc15 + vp15) if np.isfinite(vc15 + vp15) and vc15 + vp15 > 0 else np.nan
        r["day_move"] = c[i] - c[0]
        for h in (2, 5, 10, 20):
            r[f"y{h}"] = c[i + h] - c[i] if i + h < len(c) else np.nan
        rows.append(r)
    print(day, len(rows), flush=True)
pd.DataFrame(rows).to_pickle("breeze_dev_events.pkl")
