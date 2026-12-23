"""Description only: ATM CE and PE traded volume around big NIFTY moves (Part AN's start rule), recorder days."""
import sys, numpy as np, pandas as pd
from ml_pipeline import outcome_ledger as ol, trade_gate as tg
from ml_pipeline.research.part_ap_analysis import pre_burst as pb
from ml_pipeline.research.part_an_analysis import move_start as ms

PRE, POST, BIN = 180, 180, 10
days = sorted(p.name[:10] for p in tg.FLOW_DIR.glob("*.csv.gz"))
days = [d for d in days if "2026-11-25" <= d <= "2026-12-09"]
rows = []
for day in days:
    raw = pb.read_day(day); grid = ol.second_grid(day); n = len(grid)
    ix = raw[raw.kind == "IDX"].set_index("ts")["ltp"].astype(float).reindex(grid).ffill(limit=10).to_numpy()
    opts = raw[raw.kind.isin(["CE", "PE"])]
    exp = sorted(str(e) for e in opts.expiry.dropna().unique() if str(e) >= day)[0]
    dv = {}
    for (k, side), g in opts[opts.expiry == exp].groupby(["strike", "kind"]):
        g = g.set_index("ts"); new = grid.isin(g.index)
        vol = g["volume"].astype(float).reindex(grid).ffill().to_numpy()
        d = np.clip(np.nan_to_num(np.diff(vol, prepend=vol[0])), 0, None); d[~new] = 0
        last = np.maximum.accumulate(np.where(new, np.arange(n), -10**9)).astype(float)
        gap = np.arange(n) - np.r_[np.nan, last[:-1]]
        d[new & ~(gap <= 10)] = 0
        dv[(float(k), side)] = d
    # move starts: +20 before -5 within 600 s; first second of each episode (gap 30 s)
    q = {1: [], -1: []}
    for i in range(1800, 20400):                      # 09:45 - 14:55 so the 30-min baseline exists
        s = ms.start_dir(ix, i)
        if s: q[s].append(i)
    for sg, idxs in q.items():
        idxs = np.array(idxs)
        if not len(idxs): continue
        firsts = idxs[np.r_[True, np.diff(idxs) > 30]]
        for T in firsts:
            K = float(np.floor(ix[T] / 50 + 0.5) * 50)
            if (K, "CE") not in dv or (K, "PE") not in dv: continue
            ce, pe = dv[(K, "CE")], dv[(K, "PE")]
            base_c, base_p = ce[T - 1800:T - PRE].mean(), pe[T - 1800:T - PRE].mean()
            if base_c <= 0 or base_p <= 0 or T + POST >= n: continue
            r = {"day": day, "T": T, "dir": sg}
            w = np.arange(-PRE, POST)
            r["ce"] = ce[T + w] / base_c; r["pe"] = pe[T + w] / base_p; r["ix"] = ix[T + w] - ix[T]
            rows.append(r)
    print(day, len(q[1]), len(q[-1]), flush=True)
pd.to_pickle(rows, sys.argv[1])
print("moves", len(rows))
