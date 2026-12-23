"""Part AU amendment 3: what known by 09:30 decides a 'snap-back' (fade) day vs a 'trend' (follow) day?
Target per day: fade share of big-move minutes from 09:30 (days with >= 5 such minutes), as in regime_persist.
Features known at 09:30: gap, first-15-min move and range, previous day range and net move, ATM straddle / F scaled by
sqrt(days to expiry) (implied-volatility proxy), first-15-min realised vs that implied, days to expiry, weekday.
Learn: Breeze dev days May-Jul; check: Aug + recorder days with data at 09:15-09:30. Discovery only, no rule.
Run: python -m ml_pipeline.research.move_hints.regime_drivers
"""
import json
import sys

import numpy as np
import pandas as pd

from ml_pipeline.research.move_hints import move_hints as mh
from ml_pipeline.research.move_hints.regime_persist import day_score, rec_rows
from ml_pipeline.research.move_hints.stretch_history import rows as dev_rows
from ml_pipeline.research.part_as_analysis.candle_size import BENCH_DIR, dev_days, dev_series

OUT = mh.ROOT / "ml_pipeline" / "models" / "move_hints" / "regime_drivers_report.json"
FEATS = ["gap", "open15_move", "open15_range", "prev_range", "prev_move", "abs_prev_move", "iv_proxy",
         "rv_vs_iv", "dte", "weekday", "abs_gap"]


def base_feats(x, prev, straddle, dte, day):
    f = {"day": day}
    o = x[:900]
    o = o[np.isfinite(o)]
    if len(o) < 600:
        return None
    f["open15_move"] = float(o[-1] - o[0])
    f["open15_range"] = float(o.max() - o.min())
    if prev is not None:
        p = prev[np.isfinite(prev)]
        f["gap"] = float(o[0] - p[-1])
        f["prev_range"] = float(p.max() - p.min())
        f["prev_move"] = float(p[-1] - p[0])
    else:
        f["gap"] = f["prev_range"] = f["prev_move"] = np.nan
    f["abs_gap"] = abs(f["gap"]) if np.isfinite(f["gap"]) else np.nan
    f["abs_prev_move"] = abs(f["prev_move"]) if np.isfinite(f["prev_move"]) else np.nan
    t = max(dte, 0) + 0.3
    f["iv_proxy"] = float(straddle / o[-1] / np.sqrt(t) * 1e4) if straddle else np.nan
    exp_move15 = straddle / np.sqrt(t * 25) if straddle else np.nan   # rough: 25 quarter-hours a day
    f["rv_vs_iv"] = float(f["open15_range"] / exp_move15) if straddle else np.nan
    f["dte"] = float(dte)
    f["weekday"] = float(pd.Timestamp(day).weekday())
    return f


def breeze_days():
    out, prev, prev_day = [], None, None
    for d in dev_days():
        b = pd.read_pickle(BENCH_DIR / f"{d}.pkl")
        x = np.asarray(dev_series(d), float)[:mh.N]
        tb = b["table"]
        r = tb[(tb["t"] >= "09:29:00") & (tb["t"] <= "09:31:00")]
        strad = float((r["ce_entry"] + r["pe_entry"]).iloc[0]) if len(r) else None
        dte = (pd.Timestamp(b["meta"]["expiry"]) - pd.Timestamp(d)).days
        pv = prev if prev_day is not None and (pd.Timestamp(d) - pd.Timestamp(prev_day)).days <= 4 else None
        f = base_feats(x, pv, strad, dte, d)
        S = pd.DataFrame(dev_rows(d))
        if f is not None and len(S):
            fr, nb = day_score(S)
            f.update(fade=fr, big=nb, src="breeze")
            out.append(f)
        prev, prev_day = x, d
    return out


def recorder_days():
    days = sorted(p.name[:10] for p in mh.FLOW_DIR.glob("2026-*.csv.gz") if p.name[:10] >= "2026-11-25")
    out, prev, prev_day = [], None, None
    for d in days:
        df = pd.read_csv(mh.FLOW_DIR / f"{d}.csv.gz", usecols=["ts", "kind", "strike", "expiry", "ltp"],
                         dtype={"kind": str, "expiry": str})
        df = df[df["kind"].isin(["IDX", "CE", "PE"])]
        s = ((pd.to_datetime(df["ts"]) - pd.Timestamp(f"{d} 09:15:00")).dt.total_seconds()).to_numpy()
        df = df.assign(s=s)
        ix = df[df.kind == "IDX"]
        x = np.full(mh.N, np.nan)
        ok = (ix.s >= 0) & (ix.s < mh.N)
        x[ix.s[ok].astype(int).to_numpy()] = pd.to_numeric(ix.ltp[ok], errors="coerce").to_numpy(float)
        x = mh.ffill(mh.mask_frozen(x))
        strad, dte = None, None
        w = df[(df.s >= 880) & (df.s <= 920) & df.kind.isin(["CE", "PE"])]
        if len(w) and np.isfinite(x[899]):
            exp = sorted(w.expiry.dropna().unique())[0]
            k = 50 * round(x[899] / 50)
            ww = w[(w.expiry == exp) & (w.strike.astype(float) == k)]
            ce = pd.to_numeric(ww[ww.kind == "CE"].ltp, errors="coerce").median()
            pe = pd.to_numeric(ww[ww.kind == "PE"].ltp, errors="coerce").median()
            if np.isfinite(ce) and np.isfinite(pe):
                strad = float(ce + pe)
                dte = (pd.Timestamp(exp[:10]) - pd.Timestamp(d)).days
        pv = prev if prev_day is not None and (pd.Timestamp(d) - pd.Timestamp(prev_day)).days <= 4 else None
        f = base_feats(x, pv, strad, dte if dte is not None else np.nan, d) if strad else None
        S = pd.DataFrame(rec_rows(d))
        if f is not None and len(S):
            fr, nb = day_score(S)
            f.update(fade=fr, big=nb, src="recorder")
            out.append(f)
        prev, prev_day = x, d
    return out


def main():
    D = pd.DataFrame(breeze_days() + recorder_days())
    D = D[D.fade.notna()]
    learn = D[(D.src == "breeze") & (D.day < "2026-08-01")]
    chk_a = D[(D.src == "breeze") & (D.day >= "2026-08-01")]
    chk_r = D[D.src == "recorder"]
    res = []
    for f in FEATS:
        def rho(S):
            S = S[[f, "fade"]].dropna()
            return (round(float(S[f].rank().corr(S["fade"].rank())), 3), len(S)) if len(S) >= 6 else (None, len(S))
        rl, nl = rho(learn); ra, na = rho(chk_a); rr, nr = rho(chk_r)
        L = learn[[f, "fade"]].dropna()
        med = L[f].median()
        split = [round(float(L[L[f] <= med].fade.mean()), 3), round(float(L[L[f] > med].fade.mean()), 3)]
        res.append({"feature": f, "learn_rho": rl, "n_learn": nl, "aug_rho": ra, "n_aug": na, "recorder_rho": rr,
                    "n_recorder": nr, "learn_fade_low_vs_high_half": split, "learn_median": round(float(med), 3)})
    res.sort(key=lambda e: -abs(e["learn_rho"] or 0))
    rep = {"part": "AU-A3", "status": "DISCOVERY", "days": {"learn": len(learn), "aug": len(chk_a), "recorder": len(chk_r)},
           "fade_mean": {"learn": round(float(learn.fade.mean()), 3), "aug": round(float(chk_a.fade.mean()), 3),
                         "recorder": round(float(chk_r.fade.mean()), 3)},
           "features": res, "recorder_table": chk_r.round(3).to_dict("records")}
    OUT.write_text(json.dumps(rep, indent=1, default=float))
    sys.stdout.reconfigure(encoding="utf-8")
    print(rep["days"], rep["fade_mean"])
    for e in res:
        print(f"{e['feature']:14s} learn rho {e['learn_rho']} (n{e['n_learn']}) | aug {e['aug_rho']} (n{e['n_aug']}) | rec {e['recorder_rho']} (n{e['n_recorder']}) | learn fade low/high half {e['learn_fade_low_vs_high_half']} med {e['learn_median']}")
    print(chk_r[["day", "fade", "big", "gap", "open15_move", "open15_range", "prev_range", "iv_proxy", "rv_vs_iv", "dte"]].round(2).to_string())


if __name__ == "__main__":
    main()
