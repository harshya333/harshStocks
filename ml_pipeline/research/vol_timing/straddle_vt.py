"""
VOL-1 — positional volatility timing, BUYER ONLY: buy ATM CE + ATM PE (a long straddle) at the close when the
options are cheap relative to how much NIFTY has actually been moving; sell both after H trading days.
Rules frozen in docs/EXPERIMENT_REGISTRY.md (row VOL-1, 17 Dec 2026) before any number was computed.

Why it can differ from Part N (intraday straddle, FAIL on cost): over 5 days the round-trip cost is ~1 % of the
straddle, against a typical 5-day NIFTY move of ~2 %; and volatility SIZE is the one thing this project has found
predictable (R4, Part AS PASS). The buyer profits when realised volatility over the hold beats the implied vol paid.

Data: db/custom.db option_eod (NSE bhavcopy closes), read-only, dates <= 2026-12-15 (>= 16 Dec is protected).
Trade: t = close; K = 50-pt strike nearest the underlying close; expiry = nearest expiry AFTER the exit day; buy both
  legs at close(t) + fill, sell at close(t+H) - fill; fill per leg per side = max(0.50, 0.25 % of price) (1x) or 2x;
  dated charges (costs.py) per leg for 65 units. Skip if any close or volume is 0. One position at a time.
Signal: IV_t = Black-76 implied vol of the straddle (F from put-call parity, r = 0, T = calendar days / 365);
  RV10_t = annualised stdev of the last 10 daily log returns of the underlying (sqrt 252), past only.
  Enter when IV_t / RV10_t <= THETA.  Primary: H = 5, THETA = 1.0, fill 1x.
Baseline: same mechanics entering whenever flat (unconditional long straddle).
Periods: dev 2024-07-08 .. 2025-09-30; holdout 2025-10-01 .. 2026-12-15.
PASS (primary only) = n_holdout >= 15 AND mean net > 0 in dev AND in holdout AND holdout mean > holdout baseline mean
  AND holdout t-stat (non-overlapping trades) >= 1.65. Other H / THETA / 2x cells are descriptive only.
CLI: python -m ml_pipeline.research.vol_timing.straddle_vt
"""
import json, math, sqlite3
from pathlib import Path
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT

DB = PROJECT_ROOT / "db" / "custom.db"
OUT = PROJECT_ROOT / "data" / "research_vol1"
CAP = "2026-12-15"
DEV = ("2024-07-08", "2025-09-30"); HOLD = ("2025-10-01", CAP)
Q = 65
PRIMARY = dict(H=5, THETA=1.0, FILLX=1)
GRID_H, GRID_TH = (3, 5, 10), (0.8, 1.0, 1.2, None)  # None = baseline (always enter)


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def b76_straddle(F, K, T, s):
    if s <= 0 or T <= 0:
        return abs(F - K)
    v = s * math.sqrt(T); d1 = (math.log(F / K) + 0.5 * v * v) / v; d2 = d1 - v
    c = F * ncdf(d1) - K * ncdf(d2)
    return c + (c - (F - K))  # put by parity, r = 0


def implied(F, K, T, price):
    lo, hi = 1e-4, 3.0
    if price <= abs(F - K) or T <= 0:
        return float("nan")
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if b76_straddle(F, K, T, m) > price: hi = m
        else: lo = m
    return 0.5 * (lo + hi)


def load():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql("select date,expiry,strike,optionType side,close,volume,underlying from option_eod "
                     "where optionType in ('CE','PE') and date <= ?", c, params=(CAP,))
    assert df.date.max() <= CAP
    S = df.groupby("date").underlying.median().astype(float).sort_index()
    px = {(r.date, r.expiry, float(r.strike), r.side): (float(r.close), float(r.volume or 0))
          for r in df.itertuples(index=False)}
    exps = df.groupby("date").expiry.apply(lambda s: sorted(set(s)))
    return S, px, exps


def fill(p, x):
    return x * max(0.50, 0.0025 * p)


def candidates(S, px, exps, H):
    """Every day's would-be trade (entry, exit, IV, RV10, gross and net per unit at 1x and 2x)."""
    dates = list(S.index); lr = np.log(S).diff()
    rows = []
    for i in range(10, len(dates) - H):
        t, x = dates[i], dates[i + H]
        e = next((e for e in exps[t] if e > x), None)
        if e is None:
            continue
        K = round(S[t] / 50) * 50
        legs = [px.get((d, e, float(K), s)) for d in (t, x) for s in ("CE", "PE")]
        if any(l is None or l[0] <= 0 or l[1] <= 0 for l in legs):
            continue
        c0, p0, c1, p1 = (l[0] for l in legs)
        T = ((pd.Timestamp(e) - pd.Timestamp(t)).days + 0.25) / 365.0
        F = K + c0 - p0
        iv = implied(F, K, T, c0 + p0)
        rv = float(lr.iloc[i - 9:i + 1].std(ddof=1) * math.sqrt(252))
        rvf = float(lr.iloc[i + 1:i + H + 1].std(ddof=0) * math.sqrt(252)) if H > 1 else float("nan")
        r = dict(t=t, x=x, expiry=e, K=K, S=float(S[t]), c0=c0, p0=p0, c1=c1, p1=p1, iv=iv, rv10=rv,
                 ratio=iv / rv if rv > 0 else float("nan"), rv_fwd=rvf, gross=(c1 + p1) - (c0 + p0))
        for X in (1, 2):
            net = 0.0
            for b0, b1 in ((c0, c1), (p0, p1)):
                buy, sell = b0 + fill(b0, X), max(b1 - fill(b1, X), 0.0)
                net += sell - buy - float(costs.charges_per_unit(buy, sell, t, q=Q))
            r[f"net{X}"] = net
        rows.append(r)
    return pd.DataFrame(rows)


def select(cand, dates, lo, hi, theta):
    """Non-overlapping: enter when flat and the signal holds; next entry allowed on the exit day."""
    out, free = [], ""
    for r in cand[(cand.t >= lo) & (cand.t <= hi)].itertuples(index=False):
        if r.t < free:
            continue
        if theta is not None and not (r.ratio <= theta):
            continue
        out.append(r._asdict()); free = r.x
    return pd.DataFrame(out)


def stats(tr, X):
    if len(tr) == 0:
        return dict(n=0)
    v = tr[f"net{X}"].to_numpy()
    sd = v.std(ddof=1) if len(v) > 1 else float("nan")
    return dict(n=len(v), mean_unit=round(v.mean(), 2), mean_lot=round(v.mean() * Q, 0),
                total_lot=round(v.sum() * Q, 0), win=round((v > 0).mean(), 3),
                t=round(v.mean() / (sd / math.sqrt(len(v))), 2) if len(v) > 1 and sd > 0 else None,
                median_unit=round(float(np.median(v)), 2), worst_lot=round(v.min() * Q, 0),
                best_lot=round(v.max() * Q, 0))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S, px, exps = load(); dates = list(S.index)
    rep = dict(created_at=pd.Timestamp.now().isoformat(timespec="seconds"), primary=PRIMARY, dev=DEV, holdout=HOLD,
               days=len(dates), first=dates[0], last=dates[-1], grid={})
    prim_tr = {}
    for H in GRID_H:
        cand = candidates(S, px, exps, H)
        rep.setdefault("candidates", {})[H] = dict(
            n=len(cand), ratio_median=round(float(cand.ratio.median()), 3),
            share_ratio_le_1=round(float((cand.ratio <= 1).mean()), 3),
            corr_ratio_vs_fwd_rv_over_iv=round(float(np.corrcoef(cand.ratio, cand.rv_fwd / cand.iv)[0, 1]), 3)
            if H > 1 else None)
        for th in GRID_TH:
            for nm, (lo, hi) in (("dev", DEV), ("holdout", HOLD)):
                tr = select(cand, dates, lo, hi, th)
                for X in (1, 2):
                    rep["grid"][f"H{H}_th{th}_{nm}_{X}x"] = stats(tr, X)
                if H == PRIMARY["H"] and th in (PRIMARY["THETA"], None):
                    prim_tr[(th, nm)] = tr
    d, h, b = (prim_tr[(1.0, "dev")], prim_tr[(1.0, "holdout")], prim_tr[(None, "holdout")])
    sd, sh, sb = stats(d, 1), stats(h, 1), stats(b, 1)
    g = dict(G1_n=sh.get("n", 0) >= 15, G2_dev_pos=sd.get("mean_unit", -1) > 0,
             G2_hold_pos=sh.get("mean_unit", -1) > 0,
             G3_beats_base=sh.get("mean_unit", -1e9) > sb.get("mean_unit", 1e9),
             G4_t=(sh.get("t") or 0) >= 1.65)
    g["verdict"] = "PASS" if all(g.values()) else "FAIL"
    rep["gates"] = g; rep["primary_stats"] = dict(dev=sd, holdout=sh, holdout_baseline=sb)
    for (th, nm), tr in prim_tr.items():
        if len(tr):
            tr.to_csv(OUT / f"trades_H5_th{th}_{nm}.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(dict(gates=g, primary=rep["primary_stats"], candidates=rep["candidates"]), indent=1,
                     default=str))


if __name__ == "__main__":
    main()
