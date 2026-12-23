"""
TREND-1 — positional breakout with a trailing exit, BUYER ONLY (Donchian style). Frozen in docs/EXPERIMENT_REGISTRY.md
(row TREND-1, 17 Dec 2026) before any number was computed.

Rule at the close t (closes only): flat and close_t > max(close of the previous N days) -> buy ATM CE;
  flat and close_t < min(previous N closes) -> buy ATM PE. Long exit: close_t < min(previous M closes); short exit:
  close_t > max(previous M closes). After an exit the same close may open the opposite position. Primary N=20, M=10.
Stage 1 (index, Yahoo NIFTY daily 2007-09-17..2026-12-14): trade return = S_exit/S_entry - 1 (short: inverted).
  Stage-1 holds if the mean trade return > 0 in each era 2007-2013, 2014-2019, 2020-2026.
Stage 2 (options, option_eod <= 2026-12-15, signals from the bhavcopy underlying): K = 50-pt strike nearest the close;
  expiry = nearest with >= 14 calendar days left; roll (sell, buy new ATM >= 14 days) when <= 3 calendar days are left;
  fill = max(0.50, 0.25 % of price) per side (2x = stress); dated charges per leg for 65 units. A missing exit / roll
  price waits for the next close (counted). Trade net = sum over its legs.
PASS = Stage 1 holds AND Stage 2: n >= 15, mean net > 0, t >= 1.65, mean > 0 in both halves (split 2025-09-30).
Descriptive only: (N, M) = (10, 5), (55, 20); long / short split; 2x fills.
CLI: python -m ml_pipeline.research.vol_timing.breakout
"""
import json, math
import numpy as np, pandas as pd
from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline.research.vol_timing.straddle_vt import load, fill, Q

OUT = PROJECT_ROOT / "data" / "research_trend1"
YAHOO = PROJECT_ROOT / "data" / "index_history" / "NIFTY_daily_yahoo.csv"
SPLIT = "2025-09-30"
GRID = ((20, 10), (10, 5), (55, 20))
ERAS = (("2007", "2013-12-31"), ("2014", "2019-12-31"), ("2020", "2026-12-15"))


def signals(close, N, M):
    """List of (side, entry_idx, exit_idx or None)."""
    c = close.to_numpy(); out, pos = [], None
    for i in range(N, len(c)):
        if pos is not None:
            side, ei = pos
            lo, hi = c[i - M:i].min(), c[i - M:i].max()
            if (side == "CE" and c[i] < lo) or (side == "PE" and c[i] > hi):
                out.append((side, ei, i)); pos = None
        if pos is None:
            if c[i] > c[i - N:i].max(): pos = ("CE", i)
            elif c[i] < c[i - N:i].min(): pos = ("PE", i)
    if pos is not None:
        out.append((pos[0], pos[1], None))
    return out


def stage1(N, M):
    y = pd.read_csv(YAHOO).dropna(subset=["close"])
    y = y[y.date <= "2026-12-15"].set_index("date").close
    d = y.index; rows = []
    for side, a, b in signals(y, N, M):
        if b is None: continue
        r = y.iloc[b] / y.iloc[a] - 1
        rows.append(dict(side=side, t=d[a], x=d[b], days=b - a, ret=r if side == "CE" else -r))
    t = pd.DataFrame(rows); res = dict(n=len(t), mean_pct=round(t.ret.mean() * 100, 3), win=round((t.ret > 0).mean(), 3))
    for nm, (lo, hi) in zip(("2007-13", "2014-19", "2020-26"), ERAS):
        s = t[(t.t >= lo) & (t.t <= hi)]
        res[nm] = dict(n=len(s), mean_pct=round(s.ret.mean() * 100, 3), win=round((s.ret > 0).mean(), 3),
                       CE_mean_pct=round(s[s.side == "CE"].ret.mean() * 100, 3),
                       PE_mean_pct=round(s[s.side == "PE"].ret.mean() * 100, 3))
    res["holds"] = all(res[k]["mean_pct"] > 0 for k in ("2007-13", "2014-19", "2020-26"))
    res["median_days"] = float(t.days.median())
    return res


def leg_net(b0, s1, day, X):
    buy, sell = b0 + fill(b0, X), max(s1 - fill(s1, X), 0.0)
    return sell - buy - float(costs.charges_per_unit(buy, sell, day, q=Q))


def stage2(S, px, exps, N, M):
    dates = list(S.index); waits = 0; rows = []

    def pick(t):
        e = next((e for e in exps[t] if (pd.Timestamp(e) - pd.Timestamp(t)).days >= 14), None)
        if e is None: return None
        K = float(round(S[t] / 50) * 50)
        return (e, K)

    def price(t, e, K, side, need_vol):
        r = px.get((t, e, K, side))
        if r is None or r[0] <= 0 or (need_vol and r[1] <= 0): return None
        return r[0]

    for side, a, b in signals(S, N, M):
        if b is None: continue
        t = dates[a]; c = pick(t)
        if c is None: continue
        e, K = c; p0 = price(t, e, K, side, True)
        if p0 is None: continue
        legs = []; net = {1: 0.0, 2: 0.0}; i = a + 1; done = False
        while not done and i < len(dates):
            d = dates[i]
            exit_now = i >= b; roll_now = (pd.Timestamp(e) - pd.Timestamp(d)).days <= 3
            if exit_now or roll_now:
                p1 = price(d, e, K, side, False)
                if p1 is None and d < e:
                    waits += 1; i += 1; continue
                if p1 is None: p1 = max(0.0, (S[d] - K) if side == "CE" else (K - S[d]))  # expired: intrinsic
                for X in (1, 2): net[X] += leg_net(p0, p1, dates[a] if not legs else legs[-1][0], X)
                legs.append((d, e, K, p0, p1))
                if exit_now: done = True
                else:
                    c = pick(d)
                    p0 = price(d, c[0], c[1], side, True) if c else None
                    if p0 is None: done = True  # cannot re-buy: position closed at the roll
                    else: e, K = c
            i += 1
        if legs:
            rows.append(dict(side=side, t=dates[a], x=legs[-1][0], legs=len(legs), days=b - a,
                             idx_ret=round(S[dates[b]] / S[dates[a]] - 1, 4), net1=net[1], net2=net[2],
                             legs_detail=str(legs)))
    return pd.DataFrame(rows), waits


def st(tr, X=1):
    v = tr[f"net{X}"].to_numpy(); sd = v.std(ddof=1)
    return dict(n=len(v), mean_lot=round(v.mean() * Q), total_lot=round(v.sum() * Q), win=round((v > 0).mean(), 3),
                t=round(v.mean() / (sd / math.sqrt(len(v))), 2), best_lot=round(v.max() * Q), worst_lot=round(v.min() * Q),
                first_half_lot=round(tr[tr.t <= SPLIT][f"net{X}"].mean() * Q),
                second_half_lot=round(tr[tr.t > SPLIT][f"net{X}"].mean() * Q),
                CE=dict(n=int((tr.side == "CE").sum()), mean_lot=round(tr[tr.side == "CE"][f"net{X}"].mean() * Q)),
                PE=dict(n=int((tr.side == "PE").sum()), mean_lot=round(tr[tr.side == "PE"][f"net{X}"].mean() * Q)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S, px, exps = load()
    rep = dict(created_at=pd.Timestamp.now().isoformat(timespec="seconds"), cells={})
    for N, M in GRID:
        s1 = stage1(N, M); tr, waits = stage2(S, px, exps, N, M)
        rep["cells"][f"N{N}_M{M}"] = dict(stage1=s1, stage2_1x=st(tr, 1), stage2_2x=st(tr, 2), waits=waits)
        if (N, M) == (20, 10):
            tr.to_csv(OUT / "trades_primary.csv", index=False)
            p = rep["cells"]["N20_M10"]; s2 = p["stage2_1x"]
            g = dict(G0_stage1=s1["holds"], G1_n=s2["n"] >= 15, G2_mean=s2["mean_lot"] > 0, G3_t=s2["t"] >= 1.65,
                     G4_halves=s2["first_half_lot"] > 0 and s2["second_half_lot"] > 0)
            g["verdict"] = "PASS" if all(g.values()) else "FAIL"; rep["gates"] = g
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
