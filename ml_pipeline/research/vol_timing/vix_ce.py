"""
VIX-1 — positional fear-unwind, BUYER ONLY: after an India VIX spike, buy the ATM CE at the close and sell it after
H trading days (fear premium unwinds, NIFTY tends to recover). Frozen in docs/EXPERIMENT_REGISTRY.md (row VIX-1,
17 Dec 2026) before any number was computed.

Data (read-only): db/custom.db candles INDIAVIX ONE_DAY (2024-01-02..2026-12-14) and option_eod closes (<= 2026-12-15).
Spike at close t: VIX_t / mean(VIX_{t-20..t-1}) >= TH.  Primary TH = 1.15, H = 5, fill 1x.
Trade: K = 50-pt strike nearest the underlying close; expiry = nearest expiry AFTER the exit day; buy CE at close(t)
  + fill, sell at close(t+H) - fill; fill = max(0.50, 0.25 % of price) per side (2x = stress); dated charges for 65
  units. Skip if a close or volume is 0. One position at a time; next entry allowed on the exit day.
Baseline: always-CE, same mechanics (enter whenever flat) -> removes the period's upward drift.
Stage 1 (descriptive): NIFTY 5-day return after spike days vs all days (VIX period, bhavcopy underlying).
PASS (primary only) = n >= 15 AND mean net > 0 AND mean > always-CE mean AND t >= 1.65 AND mean > 0 in both halves
  (split 2025-09-30) AND >= 60 % of spike months with a trade have positive total. Other cells descriptive only.
CLI: python -m ml_pipeline.research.vol_timing.vix_ce
"""
import json, math, sqlite3
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline.research.vol_timing.straddle_vt import load, fill, DB, Q

OUT = PROJECT_ROOT / "data" / "research_vix1"
SPLIT = "2025-09-30"
PRIMARY = dict(TH=1.15, H=5)
GRID_H, GRID_TH = (3, 5, 10), (1.10, 1.15, 1.25, None)


def vix():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    v = pd.read_sql("select substr(timestamp,1,10) d, close from candles where symbol='INDIAVIX' and "
                    "timeframe='ONE_DAY' and timestamp <= '2026-12-15' order by 1", c).set_index("d").close
    return v / v.shift(1).rolling(20).mean()


def candidates(S, px, exps, H, ratio):
    dates = list(S.index); rows = []
    for i in range(len(dates) - H):
        t, x = dates[i], dates[i + H]
        if t not in ratio.index or not np.isfinite(ratio[t]):
            continue
        e = next((e for e in exps[t] if e > x), None)
        if e is None:
            continue
        K = round(S[t] / 50) * 50
        a, b = px.get((t, e, float(K), "CE")), px.get((x, e, float(K), "CE"))
        if a is None or b is None or min(a[0], a[1], b[0], b[1]) <= 0:
            continue
        r = dict(t=t, x=x, expiry=e, K=K, S=float(S[t]), S_x=float(S[x]), ce0=a[0], ce1=b[0],
                 ratio=float(ratio[t]), idx_ret=float(S[x] / S[t] - 1))
        for X in (1, 2):
            buy, sell = a[0] + fill(a[0], X), max(b[0] - fill(b[0], X), 0.0)
            r[f"net{X}"] = sell - buy - float(costs.charges_per_unit(buy, sell, t, q=Q))
        rows.append(r)
    return pd.DataFrame(rows)


def select(cand, th):
    out, free = [], ""
    for r in cand.itertuples(index=False):
        if r.t < free or (th is not None and not r.ratio >= th):
            continue
        out.append(r._asdict()); free = r.x
    return pd.DataFrame(out)


def stats(tr, X=1):
    if len(tr) == 0:
        return dict(n=0)
    v = tr[f"net{X}"].to_numpy(); sd = v.std(ddof=1) if len(v) > 1 else float("nan")
    m = tr.assign(m=tr.t.str[:7]).groupby("m")[f"net{X}"].sum()
    return dict(n=len(v), mean_unit=round(v.mean(), 2), mean_lot=round(v.mean() * Q), total_lot=round(v.sum() * Q),
                win=round((v > 0).mean(), 3), t=round(v.mean() / (sd / math.sqrt(len(v))), 2) if sd > 0 else None,
                first_half=round(tr[tr.t <= SPLIT][f"net{X}"].mean() * Q) if (tr.t <= SPLIT).any() else None,
                second_half=round(tr[tr.t > SPLIT][f"net{X}"].mean() * Q) if (tr.t > SPLIT).any() else None,
                months=len(m), months_pos_share=round(float((m > 0).mean()), 2),
                by_month_lot={k: round(v * Q) for k, v in m.items()})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S, px, exps = load(); ratio = vix()
    rep = dict(created_at=pd.Timestamp.now().isoformat(timespec="seconds"), primary=PRIMARY, grid={})
    common = [d for d in S.index if d in ratio.index and np.isfinite(ratio[d])]
    Sx = S[common]
    fwd = (Sx.shift(-5) / Sx - 1).dropna(); sp = ratio[fwd.index] >= PRIMARY["TH"]
    rep["stage1_idx_5d"] = dict(spike_n=int(sp.sum()), spike_mean_pct=round(fwd[sp].mean() * 100, 3),
                                spike_up_share=round(float((fwd[sp] > 0).mean()), 3),
                                all_mean_pct=round(fwd.mean() * 100, 3), all_up_share=round(float((fwd > 0).mean()), 3))
    prim = base = None
    for H in GRID_H:
        cand = candidates(S, px, exps, H, ratio)
        for th in GRID_TH:
            tr = select(cand, th)
            for X in (1, 2):
                rep["grid"][f"H{H}_th{th}_{X}x"] = stats(tr, X)
            if H == PRIMARY["H"] and th == PRIMARY["TH"]: prim = tr
            if H == PRIMARY["H"] and th is None: base = tr
    sp_, sb = stats(prim), stats(base)
    g = dict(G1_n=sp_["n"] >= 15, G2_mean_pos=sp_.get("mean_unit", -1) > 0,
             G3_beats_alwaysCE=sp_.get("mean_unit", -1e9) > sb.get("mean_unit", 1e9), G4_t=(sp_.get("t") or 0) >= 1.65,
             G5_halves=(sp_.get("first_half") or -1) > 0 and (sp_.get("second_half") or -1) > 0,
             G6_months=sp_.get("months_pos_share", 0) >= 0.60)
    g["verdict"] = "PASS" if all(g.values()) else "FAIL"
    rep.update(gates=g, primary_stats=sp_, baseline_alwaysCE=sb)
    prim.to_csv(OUT / "trades_primary.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: rep[k] for k in ("stage1_idx_5d", "gates", "primary_stats", "baseline_alwaysCE")}, indent=1,
                     default=str))
    for k, v in rep["grid"].items():
        if k.endswith("_1x"):
            print(f"{k:22s} n={v.get('n'):3} mean/lot={v.get('mean_lot')} win={v.get('win')} t={v.get('t')} "
                  f"halves={v.get('first_half')}/{v.get('second_half')}")


if __name__ == "__main__":
    main()
