"""
Volatility straddle scalp — buy ATM CE + ATM PE (same strike/expiry) when a model predicts a profitable move. Research only,
pre-registered in docs/SCALP_RESEARCH.md Part N (committed before this was run). NIFTY option buying only; no orders.
Output: ml_pipeline/models/scalp_straddle_model.json

CLI: python -m ml_pipeline.scalp_straddle_model run
"""
import json
import logging
import sqlite3
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR, LOT_SIZE_NIFTY
from .option_backtest import expiry_table, pick_expiry
from .option_pricing import Pricer, b76, tau
from .orderflow_features import LGB_PARAMS, charges_per_unit, _boot_days
from .scalp_minute_model import day_features, WINDOW, COSTS, FIRST_TEST, BLOCK, COOLDOWN, MAX_DAY
from .scalp_research import load_index

logger = logging.getLogger("ScalpStraddle")
OUT = MODELS_DIR / "scalp_straddle_model.json"
CANDIDATES = {"Z10": {"T": 10.0, "S": 10.0, "N": 10}, "Z15": {"T": 15.0, "S": 10.0, "N": 15},
              "Z20": {"T": 20.0, "S": 10.0, "N": 15}}
MAXN = max(c["N"] for c in CANDIDATES.values())
MIN_PRED = 1.0
ABS = ["r1", "r3", "r5", "r10", "r15", "r30", "d_e9", "d_e21", "d_e50", "e9_e21", "rsi", "pos15", "pos30", "body",
       "day_move", "gap", "prev_ret"]
FEATURES = ABS + ["atr_pct", "atr_ratio", "day_range", "mins", "dte", "iv", "rv_iv"]


def straddle_features(g, prev, dte, iv_ce, iv_pe) -> pd.DataFrame:
    F = day_features(g, prev, dte, iv_ce, iv_pe)
    F = F[F["side_name"] == "CE"].copy()
    for k in ABS:
        F[k] = F[k].abs()
    F["iv"] = (iv_ce + iv_pe) / 2
    return F


def legs_charges(entry, ex):
    """Charges per straddle unit: two legs, value split evenly (fixed brokerage per leg dominates)."""
    return 2 * charges_per_unit(entry / 2, ex / 2)


def day_labels(g: pd.DataFrame, d: date, e: date, pr: Pricer, iv_ce: float, iv_pe: float) -> Dict[str, np.ndarray]:
    n = len(g)
    o, h, l, c = (g[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    fwd = np.exp(pr.c.get("carry_annual", 0.067) * max((e - d).days, 0) / 365.0)
    ts = g.index.to_pydatetime()
    T_open = np.array([tau(t, e, pr.cal, pr.s) for t in ts])
    T_end = np.array([tau(t + timedelta(minutes=1), e, pr.cal, pr.s) for t in ts])
    K = np.round(c / 50.0) * 50.0
    idx = np.arange(n)[:, None] + 1 + np.arange(MAXN)[None, :]
    valid = idx < n
    idxc = np.minimum(idx, n - 1)
    Kb, Tm = K[:, None], np.maximum(T_end[idxc], 1e-8)

    def strad(S, T):
        return b76(S * fwd, Kb if np.ndim(S) == 2 else K, T, iv_ce, 1) + b76(S * fwd, Kb if np.ndim(S) == 2 else K, T, iv_pe, -1)
    e0 = np.minimum(np.arange(n) + 1, n - 1)
    v0 = strad(o[e0], np.maximum(T_open[e0], 1e-8))
    vh, vl, vc = strad(h[idxc], Tm), strad(l[idxc], Tm), strad(c[idxc], Tm)
    crossed = (l[idxc] <= Kb) & (h[idxc] >= Kb)
    vk = strad(np.where(crossed, Kb / fwd, c[idxc]), Tm)
    vmax = np.maximum(vh, vl)
    vmin = np.where(crossed, np.minimum(np.minimum(vh, vl), vk), np.minimum(vh, vl))
    res = {"K": K}
    for name, cd in CANDIDATES.items():
        N = cd["N"]
        ok = valid[:, N - 1]
        for ck, cc in COSTS.items():
            hs2, slip2 = 2 * cc["hs"], 2 * cc["slip"]
            entry = v0 + hs2
            ht = (vmax[:, :N] - hs2) >= (entry[:, None] + cd["T"])
            hx = (vmin[:, :N] - hs2) <= (entry[:, None] - cd["S"])
            t_i = np.where(ht.any(1), ht.argmax(1), 10 ** 6)
            s_i = np.where(hx.any(1), hx.argmax(1), 10 ** 6)
            stop_first = s_i <= t_i
            hit_s, hit_t = stop_first & (s_i < 10 ** 6), (~stop_first) & (t_i < 10 ** 6)
            low_px = np.take_along_axis(vmin[:, :N], np.minimum(s_i, N - 1)[:, None], 1)[:, 0] - hs2
            ex = np.where(hit_t, entry + cd["T"], np.where(hit_s, np.minimum(low_px, entry - cd["S"]) - slip2, vc[:, N - 1] - hs2))
            ex = np.maximum(ex, 0.1)
            net = ex - entry - legs_charges(entry, ex)
            res[f"{name}_net_{ck}"] = np.where(ok, net, np.nan)
            if ck == "base":
                res[f"{name}_hit"] = np.where(ok, hit_t.astype(float), np.nan)
                res[f"{name}_exit"] = np.where(hit_t, t_i, np.where(hit_s, s_i, N - 1)) + 1
    return res


def build_dataset() -> pd.DataFrame:
    days_map = load_index()
    pr, table = Pricer(), expiry_table()
    parts, prev = [], None
    for d in sorted(days_map):
        g = days_map[d]
        e = pick_expiry(d, table, "skip0")
        if e is None:
            prev = g
            continue
        dte = pr.cal.sessions_between(d, e)
        iv_ce, iv_pe = pr.iv(d, max(dte, 1), 0, "CE"), pr.iv(d, max(dte, 1), 0, "PE")
        F = straddle_features(g, prev, dte, iv_ce, iv_pe)
        for k, v in day_labels(g, d, e, pr, iv_ce, iv_pe).items():
            F[k] = v
        hm = F.index.strftime("%H:%M")
        F = F[(hm >= WINDOW[0]) & (hm <= WINDOW[1])].copy()
        F["day"], F["t"] = d.isoformat(), F.index
        parts.append(F.reset_index(drop=True))
        prev = g
    return pd.concat(parts, ignore_index=True)


def simulate(te: pd.DataFrame, pred: np.ndarray, name: str) -> List[dict]:
    x = te.assign(pred=pred)
    x = x[(x.pred > MIN_PRED) & x[f"{name}_net_base"].notna()].sort_values(["day", "i"])
    trades = []
    for day, gd in x.groupby("day"):
        busy, n = -1, 0
        for r in gd.itertuples():
            if n >= MAX_DAY:
                break
            if r.i < busy:
                continue
            trades.append({"day": day, "t": str(r.t), "K": float(r.K), "pred": float(r.pred),
                           "hit": int(getattr(r, f"{name}_hit")), "net": float(getattr(r, f"{name}_net_base")),
                           "net_pess": float(getattr(r, f"{name}_net_pess")), "bars": int(getattr(r, f"{name}_exit"))})
            busy = r.i + int(getattr(r, f"{name}_exit")) + 1 + COOLDOWN
            n += 1
    return trades


def real_check(T: pd.DataFrame, name: str) -> Dict:
    if T.empty:
        return {"n": 0}
    cd = CANDIDATES[name]
    days = sorted(T.day.unique())
    c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    q = pd.read_sql(f"SELECT timestamp, expiry, strike, optionType, open, close FROM option_candles "
                    f"WHERE substr(timestamp,1,10) IN ({','.join('?' * len(days))})", c, params=days)
    c.close()
    if q.empty:
        return {"n": 0}
    q["ts"] = pd.to_datetime(q["timestamp"])
    q["day"] = q.ts.dt.date.astype(str)
    q = q[q.expiry > q.day]
    cnt = q.groupby(["day", "expiry"]).size()
    near = {}
    for (d, e), k in cnt.items():
        if k >= 2000 and (d not in near or e < near[d]):
            near[d] = e
    q = q[q.expiry == q.day.map(near)]
    G = {k: x.set_index("ts").sort_index() for k, x in q.groupby(["day", "strike", "optionType"])}
    hs2, slip2 = 2 * COSTS["base"]["hs"], 2 * COSTS["base"]["slip"]
    res = []
    for r in T.itertuples():
        ce, pe = G.get((r.day, r.K, "CE")), G.get((r.day, r.K, "PE"))
        if ce is None or pe is None:
            continue
        t0 = pd.Timestamp(r.t) + timedelta(minutes=1)
        idx = pd.date_range(t0, periods=cd["N"], freq="1min")
        if t0 not in ce.index or t0 not in pe.index:
            continue
        v = (ce["close"].reindex(idx) + pe["close"].reindex(idx)).to_numpy(float)
        if np.isnan(v).any():
            continue
        entry = float(ce.loc[t0, "open"] + pe.loc[t0, "open"]) + hs2
        mk = v - hs2
        ht, hx = np.flatnonzero(mk >= entry + cd["T"]), np.flatnonzero(mk <= entry - cd["S"])
        ti, si = (ht[0] if len(ht) else 10 ** 6), (hx[0] if len(hx) else 10 ** 6)
        ex = (mk[si] - slip2) if (si <= ti and si < 10 ** 6) else (entry + cd["T"] if ti < 10 ** 6 else mk[-1])
        res.append({"day": r.day, "net_real": ex - entry - float(legs_charges(entry, ex)), "net_model": r.net})
    R = pd.DataFrame(res)
    if R.empty:
        return {"n": 0}
    return {"n": int(len(R)), "days": int(R.day.nunique()), "exp_real": round(float(R.net_real.mean()), 3),
            "exp_model_same_trades": round(float(R.net_model.mean()), 3)}


def evaluate(name: str, P: pd.DataFrame, T: pd.DataFrame) -> Dict:
    from scipy.stats import spearmanr
    test_days = sorted(P.day.unique())
    rho = float(spearmanr(P.pred, P.y).correlation)
    gP = {d: P[P.day == d] for d in test_days}
    rb = _boot_days(test_days, lambda ds: spearmanr(pd.concat([gP[d] for d in ds]).pred,
                                                    pd.concat([gP[d] for d in ds]).y).correlation, n=300)
    r = {"test_days": len(test_days), "first": test_days[0], "last": test_days[-1], "spearman": round(rho, 4),
         "spearman_ci_low": round(float(np.percentile(rb, 2.5)), 4) if len(rb) else None,
         "pred_max": round(float(P.pred.max()), 3), "pred_p99": round(float(P.pred.quantile(0.99)), 3)}
    tm = {"n": 0}
    if len(T):
        w, l = T.net[T.net > 0], T.net[T.net <= 0]
        half = test_days[len(test_days) // 2]
        gT = {d: T.net[T.day == d].to_numpy() for d in test_days}

        def exp_of(ds):
            v = np.concatenate([gT[d] for d in ds])
            return float(v.mean()) if len(v) else None
        eb = _boot_days(test_days, exp_of)
        tm = {"n": int(len(T)), "days_traded": int(T.day.nunique()), "exp_pts": round(float(T.net.mean()), 3),
              "exp_pts_pessimistic": round(float(T.net_pess.mean()), 3), "rs_per_lot_pair": round(float(T.net.mean()) * LOT_SIZE_NIFTY),
              "pf": round(float(w.sum() / -l.sum()), 3) if l.sum() < 0 else None, "target_pct": round(100 * float(T.hit.mean()), 1),
              "H1_exp": round(float(T[T.day < half].net.mean()), 3) if (T.day < half).any() else None,
              "H2_exp": round(float(T[T.day >= half].net.mean()), 3) if (T.day >= half).any() else None,
              "exp_boot_low_98_5": round(float(np.percentile(eb, 1.5)), 3) if len(eb) else None}
    r["trades"] = tm
    r["real_price_check"] = rc = real_check(T, name) if len(T) else {"n": 0}
    r["checks"] = {
        ">= 200 trades": tm["n"] >= 200, "expectancy > 0 (base)": (tm.get("exp_pts") or -1) > 0,
        "expectancy >= 0 (pessimistic)": (tm.get("exp_pts_pessimistic") if tm.get("exp_pts_pessimistic") is not None else -1) >= 0,
        "PF >= 1.2": (tm.get("pf") or 0) >= 1.2,
        "both halves > 0": (tm.get("H1_exp") or -1) > 0 and (tm.get("H2_exp") or -1) > 0,
        "98.5% day-bootstrap low of expectancy > 0": (tm.get("exp_boot_low_98_5") if tm.get("exp_boot_low_98_5") is not None else -1) > 0,
        "Spearman > 0 and CI low > 0": rho > 0 and (r["spearman_ci_low"] or 0) > 0,
        "real-price expectancy > 0 (if >= 30 real trades)": rc.get("n", 0) < 30 or (rc.get("exp_real") or -1) > 0}
    r["pass"] = all(r["checks"].values())
    return r


def run() -> Dict:
    import lightgbm as lgb
    D = build_dataset()
    days = sorted(D.day.unique())
    rep = {"generated_at": datetime.now().isoformat(timespec="seconds"), "protocol": "docs/SCALP_RESEARCH.md Part N",
           "days": len(days), "first_day": days[0], "last_day": days[-1], "rows": int(len(D)),
           "unconditional": {n: {"target_pct": round(100 * float(D[f"{n}_hit"].mean()), 1),
                                 "net_pts": round(float(D[f"{n}_net_base"].mean()), 3),
                                 "net_pts_pess": round(float(D[f"{n}_net_pess"].mean()), 3)} for n in CANDIDATES},
           "candidates": {}}
    starts = list(range(FIRST_TEST, len(days), BLOCK))
    params = {k: v for k, v in LGB_PARAMS.items()}
    for name in CANDIDATES:
        y = f"{name}_net_base"
        Dn = D[D[y].notna()]
        preds, trades = [], []
        for s0 in starts:
            tr, te = Dn[Dn.day.isin(days[:s0])], Dn[Dn.day.isin(days[s0:s0 + BLOCK])]
            if te.empty:
                continue
            m = lgb.LGBMRegressor(**params).fit(tr[FEATURES], tr[y])
            pred = m.predict(te[FEATURES])
            preds.append(pd.DataFrame({"day": te.day.values, "y": te[y].values, "pred": pred}))
            trades += simulate(te, pred, name)
        P, T = pd.concat(preds), pd.DataFrame(trades)
        rep["candidates"][name] = evaluate(name, P, T)
        # diagnostic (not part of the verdict): realised net by predicted-net decile
        P["dec"] = pd.qcut(P.pred.rank(method="first"), 10, labels=False)
        rep["candidates"][name]["diag_net_by_pred_decile"] = P.groupby("dec").y.mean().round(3).tolist()
        logger.info("%s: %s", name, rep["candidates"][name]["trades"])
    passed = {k: v for k, v in rep["candidates"].items() if v["pass"]}
    rep.update(status="PASS" if passed else "FAIL",
               chosen=max(passed, key=lambda k: passed[k]["trades"]["exp_boot_low_98_5"]) if passed else None)
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        r = run()
        print(json.dumps({k: v for k, v in r.items() if k != "candidates"}, indent=1))
        for k, v in r["candidates"].items():
            print(k, json.dumps({x: v[x] for x in ("spearman", "spearman_ci_low", "pred_max", "pred_p99", "trades",
                                                   "real_price_check", "pass", "diag_net_by_pred_decile")}))
    else:
        print(__doc__)
