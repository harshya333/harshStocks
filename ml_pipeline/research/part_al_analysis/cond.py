"""Phase C — can any condition close the gap? (description on all 11 sessions; LODO predictions as in decay.py)
Conditions: recent movement (|30 s move| quintile), time of day, and lot size (fixed brokerage spread over more units)."""
import numpy as np, pandas as pd
import decay as Dm                                    # re-uses F, prep, ridge_fit (prints its tables first)
D = Dm.D
FIX = (40.0 + 0.18 * 40.0)                            # Rs per round trip that does not scale with quantity
out = []
for L in (0, 5):
    for h in (30, 60, 120, 300):
        y = f"y_L{L}_h{h}"
        d = D.dropna(subset=[y]); d = d[d[y] != 0].copy()
        pred = np.full(len(d), np.nan)
        for k in Dm.days:
            tr, te = d[d.day != k], d[d.day == k]
            Xtr, Xte = Dm.prep(tr, te)
            pred[np.flatnonzero((d.day == k).to_numpy())] = Xte @ Dm.ridge_fit(Xtr, tr[y].to_numpy() / tr[y].std())
        d["pred"] = pred
        d["mv"] = pd.qcut(d.idx_ret30.abs().rank(method="first"), 5, labels=["q1 calm", "q2", "q3", "q4", "q5 busy"])
        d["strong"] = d.pred.abs() >= d.pred.abs().quantile(0.8)
        for lots in (1, 10):
            adj = FIX / 65 - FIX / (65 * lots)
            for cond, g in list(d.groupby("mv", observed=True)) + [("top 20% |prediction|", d[d.strong]),
                                                                    ("busy q5 AND top 20%", d[d.strong & (d.mv == "q5 busy")])]:
                up = g[y] > 0
                ce, pe = g[f"ce_L{L}_h{h}"] + adj, g[f"pe_L{L}_h{h}"] + adj
                right, wrong = np.where(up, ce, pe), np.where(up, pe, ce)
                R, W = np.nanmean(right), np.nanmean(wrong)
                call = np.where(g.pred > 0, ce, pe)                    # what the model would actually have earned
                out.append({"L": L, "h": h, "lots": lots, "cond": cond, "n": len(g),
                            "achieved_hit": np.mean(np.sign(g.pred) == np.sign(g[y])),
                            "breakeven_hit": -W / (R - W) if R > W else np.nan, "model_net_per_unit": np.nanmean(call)})
O = pd.DataFrame(out)
O["gap"] = O.achieved_hit - O.breakeven_hit
pd.set_option("display.width", 250); pd.set_option("display.precision", 3)
print("\n=== conditions closest to paying (largest achieved - breakeven), any L / h / lots")
print(O.sort_values("gap", ascending=False).head(14).to_string(index=False))
print("\n=== L=5 s (a human or API reaction), 1 lot, by condition")
print(O[(O.L == 5) & (O.lots == 1)].pivot_table(index="cond", columns="h", values=["achieved_hit", "breakeven_hit", "model_net_per_unit"]).round(3).to_string())
O.to_pickle("cond.pkl")
