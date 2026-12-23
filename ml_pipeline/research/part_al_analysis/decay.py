"""Phase B/C — how long does direction information last, and what accuracy would pay for an ATM option round trip?"""
import numpy as np, pandas as pd
from scipy.stats import spearmanr
D = pd.read_pickle("samples.pkl")
HZ = (1, 2, 5, 10, 30, 60, 120, 300)
F = ["idx_ret5", "idx_ret30", "idx_ret120", "stk_ret5", "stk_ret30", "stk_ret120", "ofi_opt5", "ofi_opt30",
     "ofi_opt120", "sv_opt5", "sv_opt30", "sv_opt120", "ofi_stk5", "ofi_stk30", "ofi_stk120", "lead", "lead_chg5", "dep_opt"]
days = sorted(D.day.unique())
pd.set_option("display.width", 250); pd.set_option("display.precision", 3)

print("=== extraction check: contemporaneous correlation with the index move over the SAME past 5 / 30 s")
for f, y in (("ofi_opt5", "idx_ret5"), ("sv_opt5", "idx_ret5"), ("ofi_stk5", "idx_ret5"), ("stk_ret5", "idx_ret5"),
             ("lead_chg5", "idx_ret5"), ("ofi_opt30", "idx_ret30"), ("sv_opt30", "idx_ret30"), ("ofi_stk30", "idx_ret30")):
    ok = D[[f, y]].dropna()
    print(f"  {f:10s} vs {y:10s}: spearman {spearmanr(ok[f], ok[y]).correlation:+.3f}")

def ridge_fit(X, y, alpha=1.0):
    return np.linalg.solve(X.T @ X + alpha * np.eye(X.shape[1]), X.T @ y)
def prep(train, test):
    mu, sd = train[F].mean(), train[F].std().replace(0, 1)
    return ((train[F] - mu) / sd).fillna(0).clip(-5, 5).to_numpy(), ((test[F] - mu) / sd).fillna(0).clip(-5, 5).to_numpy()

res = []
for L in (0, 5):
    for h in HZ:
        y = f"y_L{L}_h{h}"
        d = D.dropna(subset=[y])
        d = d[d[y] != 0]
        # breakeven from REAL executable nets
        ce, pe = d[f"ce_L{L}_h{h}"], d[f"pe_L{L}_h{h}"]
        okn = ce.notna() & pe.notna()
        up = d[y] > 0
        right = np.where(up, ce, pe)[okn]; wrong = np.where(up, pe, ce)[okn]
        R, W = np.nanmean(right), np.nanmean(wrong)
        pstar = -W / (R - W) if R > W else np.nan
        # LODO ridge
        hits, cors, ins = [], [], []
        pred_all = np.full(len(d), np.nan)
        for k in days:
            tr, te = d[d.day != k], d[d.day == k]
            if len(te) == 0: continue
            Xtr, Xte = prep(tr, te)
            b = ridge_fit(Xtr, tr[y].to_numpy() / tr[y].std())
            p = Xte @ b
            pred_all[np.flatnonzero((d.day == k).to_numpy())] = p
        hit = np.mean(np.sign(pred_all) == np.sign(d[y]))
        Xa, _ = prep(d, d); ba = ridge_fit(Xa, d[y].to_numpy() / d[y].std())
        hit_in = np.mean(np.sign(Xa @ ba) == np.sign(d[y]))
        # per-day OOS hit, and how many days above 0.5
        pdays = pd.Series(np.sign(pred_all) == np.sign(d[y].to_numpy())).groupby(d.day.to_numpy()).mean()
        res.append({"L": L, "h": h, "E|move|": d[y].abs().mean(), "right_net": R, "wrong_net": W, "breakeven_hit": pstar,
                    "LODO_hit": hit, "insample_hit": hit_in, "days_LODO>0.5": f"{(pdays > 0.5).sum()}/{len(pdays)}",
                    "LODO_corr": np.corrcoef(pred_all, d[y])[0, 1]})
R = pd.DataFrame(res)
print("\n=== information decay vs the accuracy an ATM CE/PE round trip needs (real bid/ask, full charges)")
print(R.to_string(index=False))

print("\n=== best single feature per horizon (L=0): pooled IC, and on how many of 11 days its IC has that sign")
for h in HZ:
    y = f"y_L0_h{h}"
    best = []
    for f in F:
        per = D.groupby("day").apply(lambda g: spearmanr(g[f], g[y], nan_policy="omit").correlation)
        pooled = spearmanr(D[f], D[y], nan_policy="omit").correlation
        best.append((abs(pooled), f, pooled, int((np.sign(per.dropna()) == np.sign(pooled)).sum()), per.notna().sum()))
    best.sort(reverse=True)
    print(f"  h={h:3d}s: " + "; ".join(f"{f} {p:+.3f} ({s}/{n})" for _, f, p, s, n in best[:4]))
R.to_pickle("decay.pkl")
