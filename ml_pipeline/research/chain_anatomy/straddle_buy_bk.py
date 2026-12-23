"""Part BK: BUY ATM CE + PE together when the 10-min range warning is ON (Part BC-2 rules, run early on Sep-Nov 2026).
Pre-registered in SCALP_RESEARCH "Part BK" before this file was run. Research only, read-only, ONE run.

Days: Breeze 1-s, 1 Sep - 24 Nov 2026 (Reserve-A; opened before only for the Part BF close->next-day selling check,
never for intraday buying). August 2026 only sets September's threshold.
Rows every 30 s, 09:30 - 14:40. W = 10-min range of the synthetic forward (past only). ON = W >= previous month's
90th percentile. Buy ATM CE + ATM PE (K = nearest 50 to F) at close + 0.15 each, sell after 15 / 20 min at close - 0.15
each. Dated charges (costs.py, STT 0.15 %), 65 units a lot.
GO (BC-2 rule): mean net > 0, day-bootstrap 5 % > 0 (2000, seed 7), more than half of the months > 0.
Also shown: one-position-at-a-time trades (what the app would actually take) in Rs per lot.
CLI: python -m ml_pipeline.research.chain_anatomy.straddle_buy_bk
"""
import json
import numpy as np
import pandas as pd
from ml_pipeline import costs
from ml_pipeline import history_bench as hb
from ml_pipeline.research.chain_anatomy import anatomy as A
from ml_pipeline.research.chain_anatomy.range_warning import wrange
from ml_pipeline.research.model_v2 import model_v2 as mv

OUT = A.HERE / "part_bk_report.json"
DAYS = ("2026-08-01", "2026-11-24")
HZ = (15, 20)
LAST_S = 19500            # 14:40
HALF, LOT = 0.15, 65


def day_rows(d):
    x, _, _ = mv.load(d)
    calls, puts, _ = hb.read_day(d)
    W = wrange(x)
    out = []
    for s in range(A.FIRST, LAST_S + 1, 30):
        r = {"day": d, "i": s, "W": W[s]}
        if np.isfinite(x[s]):
            K = 50.0 * round(x[s] / 50.0)
            for h in HZ:
                tot = 0.0
                for book in (calls, puts):
                    p = book.get(K)
                    j = s + 60 * h
                    if p is None or j >= len(p) or not (np.isfinite(p[s]) and np.isfinite(p[j])) or p[s] <= 0.5:
                        tot = np.nan; break
                    ent, ex = p[s] + HALF, max(p[j] - HALF, 0.05)
                    tot += ex - ent - float(costs.charges_per_unit(ent, ex, d, LOT))
                r[f"s{h}"] = tot
        out.append(r)
    return out


def main():
    assert not OUT.exists(), "Part BK already run once"
    days = [d for d in mv.all_days() if DAYS[0] <= d <= DAYS[1]]
    D = pd.DataFrame([r for d in days for r in day_rows(d)])
    D["month"] = D.day.str[:7]
    months = sorted(D.month.unique())
    D["on"] = np.nan
    for i, m in enumerate(months[1:], 1):
        thr = np.nanpercentile(D[D.month == months[i - 1]].W, 90)
        D.loc[D.month == m, "on"] = (D[D.month == m].W >= thr).astype(float)
    T = D[D.on == 1]
    rep = {"part": "BK", "days": len([d for d in days if d >= "2026-09-01"]), "months": months[1:], "h": {}}
    for h in HZ:
        v = T[f"s{h}"].dropna()
        dd, mm = T.loc[v.index, "day"], T.loc[v.index, "month"]
        by = {d: v[dd == d].to_numpy() for d in dd.unique()}
        rng = np.random.default_rng(7)
        boot5 = float(np.percentile([np.concatenate([by[k] for k in rng.choice(list(by), len(by))]).mean()
                                     for _ in range(2000)], 5))
        bm = {m: round(float(v[mm == m].mean()) * LOT) for m in sorted(mm.unique())}
        off = float(D[D.on == 0][f"s{h}"].mean())
        go = bool(v.mean() > 0 and boot5 > 0 and sum(x > 0 for x in bm.values()) > len(bm) / 2)
        # one position at a time: take an ON row only after the previous trade has closed
        trades, free = [], {}
        for _, r in T.dropna(subset=[f"s{h}"]).sort_values(["day", "i"]).iterrows():
            if r.i >= free.get(r.day, 0):
                trades.append((r.day, r[f"s{h}"] * LOT)); free[r.day] = r.i + 60 * h
        tv = np.array([t for _, t in trades])
        rep["h"][h] = {"rows_on": int(len(v)), "mean_rs_lot": round(float(v.mean()) * LOT), "boot5_rs_lot": round(boot5 * LOT),
                       "by_month_rs_lot": bm, "off_mean_rs_lot": round(off * LOT), "verdict": "GO" if go else "NO_GO",
                       "app_trades": int(len(tv)), "app_mean_rs": round(float(tv.mean())) if len(tv) else None,
                       "app_total_rs": round(float(tv.sum())) if len(tv) else None,
                       "app_win": round(float((tv > 0).mean()), 2) if len(tv) else None}
    rep["verdict"] = "GO" if any(r["verdict"] == "GO" for r in rep["h"].values()) else "NO_GO"
    OUT.write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
