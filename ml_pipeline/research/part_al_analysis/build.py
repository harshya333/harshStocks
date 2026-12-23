"""Phase B data: per recorder session, 1-s arrays -> 5-s sample rows with causal features, forward index moves at many
horizons, and the EXECUTABLE ATM CE / PE round-trip nets (real ask in, real bid out, full charges) at each horizon."""
import sys, glob, numpy as np, pandas as pd
sys.path.insert(0, "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2")
from ml_pipeline.orderflow_features import charges_per_unit
FLOW = "C:/Users/HarshadP/Downloads/Stock/optionscorrectworking2/data/flow_1s"
HZ = (1, 2, 5, 10, 30, 60, 120, 300)
LAGS = (0, 5)
N = 22501
def grid(day): return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")
def arr(g, col, G):
    return g.set_index("ts")[col].astype(float).reindex(G).ffill(limit=10).to_numpy()
def ofi(b, a, qb, qa):
    e = np.zeros_like(b)
    pb, pa, pqb, pqa = b[:-1], a[:-1], qb[:-1], qa[:-1]
    cb, ca, cqb, cqa = b[1:], a[1:], qb[1:], qa[1:]
    e[1:] = np.where(cb >= pb, cqb, 0) - np.where(cb <= pb, pqb, 0) - np.where(ca <= pa, cqa, 0) + np.where(ca >= pa, pqa, 0)
    return np.nan_to_num(e)
def wsum(x, i, w):
    c = np.r_[0, np.cumsum(np.nan_to_num(x))]
    return c[i + 1] - c[np.maximum(i + 1 - w, 0)]
rows = []
for p in sorted(glob.glob(f"{FLOW}/*.csv.gz")):
    day = p[-17:-7]
    df = pd.read_csv(p, usecols=["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1",
                                 "ask_qty1", "bid_qty5", "ask_qty5", "volume"], dtype={"token": str, "kind": str, "expiry": str})
    df = df[df.kind.isin(["IDX", "CE", "PE", "EQ"])]
    df["ts"] = pd.to_datetime(df.ts)
    G = grid(day)
    df = df[(df.ts >= G[0]) & (df.ts <= G[-1])].sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    ix = arr(df[df.kind == "IDX"], "ltp", G)
    exps = sorted(e for e in df.loc[df.kind == "CE", "expiry"].dropna().unique() if e >= day)
    opt = df[df.kind.isin(["CE", "PE"]) & (df.expiry == exps[0])]
    strikes = sorted(set(opt.strike.dropna()))
    B = {}
    for (k, side), g in opt.groupby(["strike", "kind"]):
        bid, ask = arr(g, "best_bid", G), arr(g, "best_ask", G)
        bad = ~((bid > 0) & (ask >= bid))
        bid[bad], ask[bad] = np.nan, np.nan
        qb, qa = arr(g, "bid_qty1", G), arr(g, "ask_qty1", G)
        q5b, q5a = arr(g, "bid_qty5", G), arr(g, "ask_qty5", G)
        ltp, vol = arr(g, "ltp", G), arr(g, "volume", G)
        dv = np.r_[0, np.clip(np.diff(vol), 0, None)]
        pb, pa = np.r_[np.nan, bid[:-1]], np.r_[np.nan, ask[:-1]]
        sv = dv * np.where(ltp >= pa, 1, np.where(ltp <= pb, -1, 0))
        dep = (qb + q5b - qa - q5a) / (qb + q5b + qa + q5a)
        B[(k, side)] = {"bid": bid, "ask": ask, "mid": (bid + ask) / 2, "ofi": ofi(bid, ask, qb, qa),
                        "sv": np.nan_to_num(sv), "dep": dep, "depth": np.nanmedian(qb + qa)}
    eq = df[df.kind == "EQ"]
    smid, sofi = [], []
    for _, g in eq.groupby("token"):
        b, a = arr(g, "best_bid", G), arr(g, "best_ask", G)
        m = np.log((b + a) / 2)
        smid.append(m); qb, qa = arr(g, "bid_qty1", G), arr(g, "ask_qty1", G)
        o = ofi(b, a, qb, qa); sofi.append(o / (np.nanmedian(qb + qa) + 1))
    smid, sofi = (np.vstack(smid), np.vstack(sofi)) if smid else (np.full((1, N), np.nan), np.full((1, N), np.nan))
    for i in range(900, 20701, 5):                                   # 09:30:00 .. 15:00:00 every 5 s
        S = ix[i]
        if not np.isfinite(S): continue
        K = round(S / 50) * 50
        ce, pe = B.get((K, "CE")), B.get((K, "PE"))
        if ce is None or pe is None or not (np.isfinite(ce["mid"][i]) and np.isfinite(pe["mid"][i])): continue
        r = {"day": day, "i": i, "S": S}
        for w in (5, 30, 120):
            r[f"idx_ret{w}"] = S - ix[i - w]
            r[f"stk_ret{w}"] = np.nanmean(smid[:, i] - smid[:, i - w]) * 1e4
            r[f"ofi_opt{w}"] = (wsum(ce["ofi"], i, w) - wsum(pe["ofi"], i, w)) / (ce["depth"] + pe["depth"] + 1)
            r[f"sv_opt{w}"] = (wsum(ce["sv"], i, w) - wsum(pe["sv"], i, w)) / (ce["depth"] + pe["depth"] + 1)
            r[f"ofi_stk{w}"] = np.nansum(sofi[:, max(i - w + 1, 0):i + 1])
        r["lead"] = (K + ce["mid"][i] - pe["mid"][i]) - S
        r["lead_chg5"] = r["lead"] - ((K + ce["mid"][i - 5] - pe["mid"][i - 5]) - ix[i - 5])
        r["dep_opt"] = ce["dep"][i] - pe["dep"][i]
        for L in LAGS:
            for h in HZ:
                a, b = i + L, i + L + h
                r[f"y_L{L}_h{h}"] = ix[b] - ix[a] if b < N else np.nan
                if b < N:
                    for side, bk in (("ce", ce), ("pe", pe)):
                        buy, sell = bk["ask"][a], bk["bid"][b]
                        r[f"{side}_L{L}_h{h}"] = (sell - buy - float(charges_per_unit(buy, sell))
                                                  if np.isfinite(buy) and np.isfinite(sell) else np.nan)
        rows.append(r)
    print(day, "rows so far", len(rows), flush=True)
pd.DataFrame(rows).to_pickle("samples.pkl")
