"""Description: expiry days (1 and 8 Dec, nearest contract = 0 days to expiry) against the other 9 sessions."""
import numpy as np, pandas as pd
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    import decay as Dm
D = Dm.D
EXP = {"2026-12-01", "2026-12-08"}
out = []
for L in (0, 5):
    for h in (10, 30, 60, 120, 300):
        y = f"y_L{L}_h{h}"
        d = D.dropna(subset=[y]); d = d[d[y] != 0].copy()
        pred = np.full(len(d), np.nan)
        for k in Dm.days:
            tr, te = d[d.day != k], d[d.day == k]
            Xtr, Xte = Dm.prep(tr, te)
            pred[np.flatnonzero((d.day == k).to_numpy())] = Xte @ Dm.ridge_fit(Xtr, tr[y].to_numpy() / tr[y].std())
        d["pred"] = pred
        for name, g in (("expiry (2 days)", d[d.day.isin(EXP)]), ("other (9 days)", d[~d.day.isin(EXP)])):
            up = g[y] > 0
            ce, pe = g[f"ce_L{L}_h{h}"], g[f"pe_L{L}_h{h}"]
            R, W = np.nanmean(np.where(up, ce, pe)), np.nanmean(np.where(up, pe, ce))
            out.append({"L": L, "h": h, "days": name, "E|move|": g[y].abs().mean(),
                        "achieved_hit": np.mean(np.sign(g.pred) == np.sign(g[y])),
                        "breakeven_hit": -W / (R - W) if R > W else np.nan,
                        "model_net": np.nanmean(np.where(g.pred > 0, ce, pe)), "random_net": np.nanmean((ce + pe) / 2)})
O = pd.DataFrame(out)
pd.set_option("display.width", 220); pd.set_option("display.precision", 3)
print(O.to_string(index=False))
S = D[["day"]].copy()
