"""Recorder sessions (25 Nov - 9 Dec; SEEN data, description only): at each live P1 burst trigger, Part AL's 18 causal
order-book features and oi_level (ATM +/-100 PE vs CE OI), against the index move over 2/5/10/20 min."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline import scalp_research as sr
S = pd.read_pickle("C:/Users/HarshadP/AppData/Local/Temp/claude/s/428125093593/scratchpad/final/samples.pkl")
idx = {str(d): g for d, g in sr.load_index().items()}
F = ["idx_ret30", "idx_ret120", "stk_ret30", "stk_ret120", "ofi_opt30", "ofi_opt120", "sv_opt30", "sv_opt120",
     "ofi_stk30", "ofi_stk120", "lead", "lead_chg5", "dep_opt"]
rows = []
for day in sorted(S.day.unique()):
    if day not in idx: print("no candles", day); continue
    g = idx[day]; hm = g.index.strftime("%H:%M"); c = g["close"].to_numpy(float)
    atr, e9, e21 = g["atr"].to_numpy(float), g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    sd = S[S.day == day].set_index("i")
    for i in range(3, len(g)):
        if not (sr.R2_WINDOW[0] <= hm[i] <= sr.R2_WINDOW[1]): continue
        s = sr.r2_trigger(c, atr, e9, e21, None, None, i)
        if s is None: continue
        sec = int((g.index[i] + pd.Timedelta(seconds=60) - pd.Timestamp(f"{day} 09:15:00")).total_seconds())
        sec5 = sec - sec % 5
        if sec5 not in sd.index: continue
        r = {"day": day, "hm": hm[i], "sg": 1 if s == "CE" else -1, **sd.loc[sec5, F].to_dict()}
        for h in (2, 5, 10, 20):
            r[f"y{h}"] = c[i + h] - c[i] if i + h < len(c) else np.nan
        rows.append(r)
E = pd.DataFrame(rows)
print("triggers", len(E), "days", E.day.nunique())
print("burst continuation:", {h: round(float(np.mean(np.sign(E[f'y{h}']) == E.sg)), 3) for h in (2, 5, 10, 20)})
print("\nsign rule accuracy at triggers (feature sign -> UP), and on how many days > 0.5:")
for f in F:
    out = []
    for h in (2, 5, 10, 20):
        ok = E[[f, f"y{h}"]].dropna(); ok = ok[(ok[f] != 0) & (ok[f"y{h}"] != 0)]
        acc = np.mean(np.sign(ok[f]) == np.sign(ok[f"y{h}"]))
        out.append(f"h{h}:{acc:.3f}")
    print(f"  {f:11s}", " ".join(out))
E.to_pickle("rec_events.pkl")
