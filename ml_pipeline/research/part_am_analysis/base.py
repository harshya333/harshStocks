"""After the live P1 burst trigger (r2), does NIFTY continue or reverse over 2-20 min? Index 1-min candles, all days."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline import scalp_research as sr
idx = sr.load_index()
rows = []
for d, g in idx.items():
    hm = g.index.strftime("%H:%M"); c = g["close"].to_numpy(float)
    atr, e9, e21 = g["atr"].to_numpy(float), g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    for i in range(3, len(g)):
        if not (sr.R2_WINDOW[0] <= hm[i] <= sr.R2_WINDOW[1]): continue
        s = sr.r2_trigger(c, atr, e9, e21, None, None, i)
        if s is None: continue
        sg = 1 if s == "CE" else -1
        r = {"day": d, "i": i, "hm": hm[i], "sg": sg, "r3": (c[i] - c[i - 3]) * sg, "atr": atr[i]}
        for h in (2, 5, 10, 20):
            r[f"f{h}"] = (c[i + h] - c[i]) * sg if i + h < len(c) else np.nan
        rows.append(r)
E = pd.DataFrame(rows)
E["month"] = pd.to_datetime(E.day).dt.to_period("M")
print("days", len(idx), "from", min(idx), "to", max(idx), "| triggers", len(E), "per day", round(len(E) / len(idx), 2))
for h in (2, 5, 10, 20):
    x = E[f"f{h}"].dropna()
    print(f"h={h:2d} min: continue {np.mean(x > 0):.3f}  reverse {np.mean(x < 0):.3f}  mean {x.mean():+.2f} pts  median {x.median():+.2f}")
print("\nby month, continuation share at 5 / 10 min, n:")
print(E.groupby("month").agg(n=("f5", "size"), c5=("f5", lambda v: np.mean(v.dropna() > 0)), c10=("f10", lambda v: np.mean(v.dropna() > 0))).round(3).T.to_string())
E.to_pickle("events_index.pkl")
