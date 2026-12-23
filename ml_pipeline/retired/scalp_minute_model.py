"""
Interim scalping model on Angel One history — NIFTY 50 ATM CE/PE buying, research (pre-registered: docs/SCALP_RESEARCH.md
Part M, committed before this was run). Uses the ~254 days of NIFTY 1-minute candles Angel provides plus India VIX.
Labels are model-priced ATM premium paths (calibrated Black-76); test trades on days with real 1-min option candles are
replayed on real prices. Nothing here places orders. Output: ml_pipeline/models/scalp_minute_model.json

CLI: python -m ml_pipeline.scalp_minute_model run
"""
import json
import logging
import sqlite3
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR, LOT_SIZE_NIFTY
from .option_backtest import expiry_table, pick_expiry
from .option_pricing import Pricer, b76, tau
from .orderflow_features import LGB_PARAMS, charges_per_unit, _boot_days
from .scalp_research import load_index

logger = logging.getLogger("ScalpMinuteModel")
OUT = MODELS_DIR / "scalp_minute_model.json"

WINDOW = ("09:30", "14:45")
COSTS = {"base": {"hs": 0.25, "slip": 0.5}, "pess": {"hs": 0.5, "slip": 1.0}}
CANDIDATES = {"y10": {"T": 10.0, "S": 10.0, "N": 5, "thr": 0.62, "tf": 59.0},
              "y15": {"T": 15.0, "S": 15.0, "N": 10, "thr": 0.59, "tf": 56.0},
              "y20": {"T": 20.0, "S": 20.0, "N": 15, "thr": 0.575, "tf": 54.5}}
MAXN = max(c["N"] for c in CANDIDATES.values())
FIRST_TEST, BLOCK = 120, 20
COOLDOWN, MAX_DAY = 2, 10
FEATURES = ["r1", "r3", "r5", "r10", "r15", "r30", "d_e9", "d_e21", "d_e50", "e9_e21", "rsi", "pos15", "pos30", "body",
            "atr_pct", "atr_ratio", "day_move", "day_range", "mins", "dte", "iv", "rv_iv", "gap", "prev_ret", "side"]


# ─── features (shared with the live engine) ────────────────────────────────
def day_features(g: pd.DataFrame, prev: Optional[pd.DataFrame], dte: int, iv_ce: float, iv_pe: float) -> pd.DataFrame:
    """One row per bar and side; directional features signed (+1 CE / -1 PE). g: one session of 1-min OHLC (index ts)."""
    o, h, l, c = (g[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    s = pd.Series(c)
    atr = pd.Series(h - l).rolling(14, min_periods=5).mean().to_numpy()
    atr5 = pd.Series(h - l).rolling(5, min_periods=3).mean().to_numpy()
    atr30 = pd.Series(h - l).rolling(30, min_periods=10).mean().to_numpy()
    e9, e21, e50 = (s.ewm(span=k, adjust=False).mean().to_numpy() for k in (9, 21, 50))
    d = s.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    hi15, lo15 = pd.Series(h).rolling(15, min_periods=5).max().to_numpy(), pd.Series(l).rolling(15, min_periods=5).min().to_numpy()
    hi30, lo30 = pd.Series(h).rolling(30, min_periods=10).max().to_numpy(), pd.Series(l).rolling(30, min_periods=10).min().to_numpy()
    lr = np.log(s).diff()
    rv = (lr.rolling(30, min_periods=10).std() * np.sqrt(375 * 252)).to_numpy()
    run_hi, run_lo = np.maximum.accumulate(h), np.minimum.accumulate(l)
    with np.errstate(invalid="ignore", divide="ignore"):
        def ret(k):
            out = np.full_like(c, np.nan)
            out[k:] = (c[k:] - c[:-k]) / atr[k:]
            return out
        base = {"r1": ret(1), "r3": ret(3), "r5": ret(5), "r10": ret(10), "r15": ret(15), "r30": ret(30),
                "d_e9": (c - e9) / atr, "d_e21": (c - e21) / atr, "d_e50": (c - e50) / atr, "e9_e21": (e9 - e21) / atr,
                "rsi": rsi - 50, "pos15": (c - lo15) / (hi15 - lo15) - 0.5, "pos30": (c - lo30) / (hi30 - lo30) - 0.5,
                "body": (c - o) / (h - l), "day_move": (c - o[0]) / atr}
        neutral = {"atr_pct": atr / c * 100, "atr_ratio": atr5 / atr30, "day_range": (run_hi - run_lo) / atr,
                   "mins": (g.index.hour * 60 + g.index.minute - 555).to_numpy(float), "dte": np.full_like(c, dte)}
        gap = prev_ret = np.nan
        if prev is not None and len(prev):
            pc = float(prev["close"].iloc[-1])
            gap = (o[0] - pc) / pc * 100
            prev_ret = (pc / float(prev["open"].iloc[0]) - 1) * 100
    rows = []
    for side, cp, iv in (("CE", 1.0, iv_ce), ("PE", -1.0, iv_pe)):
        f = {k: cp * v for k, v in base.items()}
        f.update(neutral)
        f.update(iv=np.full_like(c, iv), rv_iv=rv / iv, gap=np.full_like(c, cp * gap), prev_ret=np.full_like(c, cp * prev_ret),
                 side=np.full_like(c, cp))
        df = pd.DataFrame(f, index=g.index)
        df["side_name"], df["i"] = side, np.arange(len(c))
        rows.append(df)
    return pd.concat(rows)


# ─── model-priced labels ───────────────────────────────────────────────────
def day_labels(g: pd.DataFrame, d: date, e: date, pr: Pricer, iv_ce: float, iv_pe: float) -> Dict[str, Dict[str, np.ndarray]]:
    """For every bar i (entry at bar i+1 open, strike from close i): target-first label, net (base / pess), exit bar count."""
    n = len(g)
    o, h, l, c = (g[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    fwd = np.exp(pr.c.get("carry_annual", 0.067) * max((e - d).days, 0) / 365.0)
    ts = g.index.to_pydatetime()
    T_open = np.array([tau(t, e, pr.cal, pr.s) for t in ts])
    T_end = np.array([tau(t + timedelta(minutes=1), e, pr.cal, pr.s) for t in ts])
    K = np.round(c / 50.0) * 50.0
    idx = np.arange(n)[:, None] + 1 + np.arange(MAXN)[None, :]          # bars i+1 .. i+MAXN
    valid = idx < n
    idxc = np.minimum(idx, n - 1)
    out = {}
    for side, cp, iv in (("CE", 1, iv_ce), ("PE", -1, iv_pe)):
        e0 = np.minimum(np.arange(n) + 1, n - 1)
        p0 = b76(o[e0] * fwd, K, np.maximum(T_open[e0], 1e-8), iv, cp)
        Tm = np.maximum(T_end[idxc], 1e-8)
        Kb = K[:, None]
        p_hi = b76(h[idxc] * fwd, Kb, Tm, iv, cp)
        p_lo = b76(l[idxc] * fwd, Kb, Tm, iv, cp)
        p_cl = b76(c[idxc] * fwd, Kb, Tm, iv, cp)
        fav, adv = (p_hi, p_lo) if cp == 1 else (p_lo, p_hi)
        res = {}
        for name, cd in CANDIDATES.items():
            N = cd["N"]
            ok = valid[:, N - 1] & (np.arange(n) + 1 < n)
            for ck, cc in COSTS.items():
                hs, slip = cc["hs"], cc["slip"]
                entry = p0 + hs
                ht = (fav[:, :N] - hs) >= (entry[:, None] + cd["T"])
                hsx = (adv[:, :N] - hs) <= (entry[:, None] - cd["S"])
                t_i = np.where(ht.any(1), ht.argmax(1), 10 ** 6)
                s_i = np.where(hsx.any(1), hsx.argmax(1), 10 ** 6)
                stop_first = s_i <= t_i
                hit_s = stop_first & (s_i < 10 ** 6)
                hit_t = (~stop_first) & (t_i < 10 ** 6)
                adv_px = np.take_along_axis(adv[:, :N], np.minimum(s_i, N - 1)[:, None], 1)[:, 0] - hs
                ex = np.where(hit_t, entry + cd["T"],
                              np.where(hit_s, np.minimum(adv_px, entry - cd["S"]) - slip, p_cl[:, N - 1] - hs))
                ex = np.maximum(ex, 0.05)
                net = ex - entry - charges_per_unit(entry, ex)
                k = np.where(hit_t, t_i, np.where(hit_s, s_i, N - 1)) + 1
                if ck == "base":
                    res[name] = np.where(ok, hit_t.astype(float), np.nan)
                    res[f"{name}_exit"] = k
                res[f"{name}_net_{ck}"] = np.where(ok, net, np.nan)
        res["K"] = K
        out[side] = res
    return out


def build_dataset() -> pd.DataFrame:
    days_map = load_index()
    days = sorted(days_map)
    pr, table = Pricer(), expiry_table()
    parts, prev = [], None
    for d in days:
        g = days_map[d]
        e = pick_expiry(d, table, "skip0")
        if e is None:
            prev = g
            continue
        dte = pr.cal.sessions_between(d, e)
        iv_ce, iv_pe = pr.iv(d, max(dte, 1), 0, "CE"), pr.iv(d, max(dte, 1), 0, "PE")
        F = day_features(g, prev, dte, iv_ce, iv_pe)
        L = day_labels(g, d, e, pr, iv_ce, iv_pe)
        for side in ("CE", "PE"):
            m = F["side_name"] == side
            for k, v in L[side].items():
                F.loc[m, k] = v
        hm = F.index.strftime("%H:%M")
        F = F[(hm >= WINDOW[0]) & (hm <= WINDOW[1])].copy()
        F["day"], F["expiry"], F["t"] = d.isoformat(), e.isoformat(), F.index
        parts.append(F.reset_index(drop=True))
        prev = g
    return pd.concat(parts, ignore_index=True)


# ─── walk-forward + simulation ─────────────────────────────────────────────
def simulate(te: pd.DataFrame, p: np.ndarray, name: str) -> List[dict]:
    cd = CANDIDATES[name]
    x = te.assign(p=p)
    x = x[(x.p >= cd["thr"]) & x[name].notna()].sort_values(["day", "i", "p"], ascending=[True, True, False])
    trades = []
    for day, gday in x.groupby("day", sort=True):
        busy, n = -1, 0
        for r in gday.itertuples():
            if n >= MAX_DAY:
                break
            if r.i < busy:
                continue
            trades.append({"day": day, "t": str(r.t), "side": r.side_name, "K": float(r.K), "i": int(r.i), "p": float(r.p),
                           "y": int(getattr(r, name)), "net": float(getattr(r, f"{name}_net_base")),
                           "net_pess": float(getattr(r, f"{name}_net_pess")), "bars": int(getattr(r, f"{name}_exit"))})
            busy = r.i + int(getattr(r, f"{name}_exit")) + 1 + COOLDOWN
            n += 1
    return trades


def real_check(trades: pd.DataFrame, name: str) -> Dict:
    """Replay test trades on real 1-min option candles (nearest available expiry with data) for the same strike/side."""
    if trades.empty:
        return {"n": 0}
    cd = CANDIDATES[name]
    days = sorted(trades.day.unique())
    c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    q = pd.read_sql(f"SELECT timestamp, expiry, strike, optionType, open, high, low, close FROM option_candles "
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
    hs, slip = COSTS["base"]["hs"], COSTS["base"]["slip"]
    q = q[q.expiry == q.day.map(near)]
    groups = {k: x.set_index("ts").sort_index() for k, x in q.groupby(["day", "strike", "optionType"])}
    res = []
    for r in trades.itertuples():
        s = groups.get((r.day, float(r.K), r.side))
        if s is None:
            continue
        t0 = pd.Timestamp(r.t) + timedelta(minutes=1)
        path = s.loc[t0: t0 + timedelta(minutes=cd["N"] - 1)]
        if len(path) < cd["N"] or t0 not in s.index:
            continue
        entry = float(s.loc[t0, "open"]) + hs
        hi, lo, cl = (path[k].to_numpy(float) - hs for k in ("high", "low", "close"))
        ht, hx = np.flatnonzero(hi >= entry + cd["T"]), np.flatnonzero(lo <= entry - cd["S"])
        ti, si = (ht[0] if len(ht) else 10 ** 6), (hx[0] if len(hx) else 10 ** 6)
        if si <= ti and si < 10 ** 6:
            ex = min(lo[si], entry - cd["S"]) - slip
        elif ti < 10 ** 6:
            ex = entry + cd["T"]
        else:
            ex = cl[-1]
        ex = max(ex, 0.05)
        res.append({"day": r.day, "net_real": ex - entry - float(charges_per_unit(entry, ex)), "net_model": r.net})
    R = pd.DataFrame(res)
    if R.empty:
        return {"n": 0}
    return {"n": int(len(R)), "days": int(R.day.nunique()), "exp_real": round(float(R.net_real.mean()), 3),
            "exp_model_same_trades": round(float(R.net_model.mean()), 3),
            "corr_model_real": round(float(R[["net_real", "net_model"]].corr().iloc[0, 1]), 3) if len(R) > 2 else None}


def evaluate(name: str, P: pd.DataFrame, T: pd.DataFrame) -> Dict:
    from sklearn.metrics import roc_auc_score
    cd = CANDIDATES[name]
    test_days = sorted(P.day.unique())
    auc = float(roc_auc_score(P.y, P.p)) if P.y.nunique() > 1 else None
    gP = {d: P[P.day == d] for d in test_days}

    def auc_of(ds):
        s = pd.concat([gP[d] for d in ds])
        return roc_auc_score(s.y, s.p) if s.y.nunique() > 1 else None
    ab = _boot_days(test_days, auc_of, n=300)
    r = {"test_days": len(test_days), "first": test_days[0], "last": test_days[-1], "threshold": cd["thr"],
         "auc": round(auc, 4) if auc else None, "auc_ci_low": round(float(np.percentile(ab, 2.5)), 4) if len(ab) else None,
         "base_rate_pct": round(100 * float(P.y.mean()), 1)}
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
              "exp_pts_pessimistic": round(float(T.net_pess.mean()), 3), "rs_per_lot": round(float(T.net.mean()) * LOT_SIZE_NIFTY),
              "pf": round(float(w.sum() / -l.sum()), 3) if l.sum() < 0 else None,
              "target_first_pct": round(100 * float(T.y.mean()), 1),
              "H1_exp": round(float(T[T.day < half].net.mean()), 3) if (T.day < half).any() else None,
              "H2_exp": round(float(T[T.day >= half].net.mean()), 3) if (T.day >= half).any() else None,
              "exp_boot_low_98_5": round(float(np.percentile(eb, 1.5)), 3) if len(eb) else None,
              "avg_bars_held": round(float(T.bars.mean()), 1)}
    r["trades"] = tm
    r["real_price_check"] = real_check(T, name) if len(T) else {"n": 0}
    rc = r["real_price_check"]
    r["checks"] = {
        ">= 200 trades": tm["n"] >= 200,
        "expectancy > 0 (base)": (tm.get("exp_pts") or -1) > 0,
        "expectancy >= 0 (pessimistic)": (tm.get("exp_pts_pessimistic") if tm.get("exp_pts_pessimistic") is not None else -1) >= 0,
        "PF >= 1.2": (tm.get("pf") or 0) >= 1.2,
        "both halves > 0": (tm.get("H1_exp") or -1) > 0 and (tm.get("H2_exp") or -1) > 0,
        f"target-first >= {cd['tf']:g}%": (tm.get("target_first_pct") or 0) >= cd["tf"],
        "AUC >= 0.53 and CI low > 0.50": (auc or 0) >= 0.53 and (r["auc_ci_low"] or 0) > 0.50,
        "98.5% day-bootstrap low of expectancy > 0": (tm.get("exp_boot_low_98_5") if tm.get("exp_boot_low_98_5") is not None else -1) > 0,
        "real-price expectancy > 0 (if >= 30 real trades)": rc.get("n", 0) < 30 or (rc.get("exp_real") or -1) > 0}
    r["pass"] = all(r["checks"].values())
    return r


def run() -> Dict:
    import lightgbm as lgb
    D = build_dataset()
    days = sorted(D.day.unique())
    rep = {"generated_at": datetime.now().isoformat(timespec="seconds"), "protocol": "docs/SCALP_RESEARCH.md Part M",
           "days": len(days), "first_day": days[0], "last_day": days[-1], "rows": int(len(D)),
           "unconditional": {n: {"target_first_pct": round(100 * float(D[n].mean()), 1),
                                 "net_pts": round(float(D[f"{n}_net_base"].mean()), 3)} for n in CANDIDATES},
           "candidates": {}}
    starts = list(range(FIRST_TEST, len(days), BLOCK))
    for name in CANDIDATES:
        Dn = D[D[name].notna()]
        preds, trades = [], []
        for s0 in starts:
            tr, te = Dn[Dn.day.isin(days[:s0])], Dn[Dn.day.isin(days[s0:s0 + BLOCK])]
            if te.empty:
                continue
            m = lgb.LGBMClassifier(**LGB_PARAMS).fit(tr[FEATURES], tr[name].astype(int))
            p = m.predict_proba(te[FEATURES])[:, 1]
            preds.append(pd.DataFrame({"day": te.day.values, "y": te[name].astype(int).values, "p": p}))
            trades += simulate(te, p, name)
        P, T = pd.concat(preds), pd.DataFrame(trades)
        rep["candidates"][name] = evaluate(name, P, T)
        logger.info("%s: %s", name, rep["candidates"][name]["trades"])
    passed = {k: v for k, v in rep["candidates"].items() if v["pass"]}
    if passed:
        best = max(passed, key=lambda k: passed[k]["trades"]["exp_boot_low_98_5"])
        rep.update(status="PASS", chosen=best)
    else:
        rep.update(status="FAIL", chosen=None)
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        r = run()
        print(json.dumps({k: v for k, v in r.items() if k != "candidates"}, indent=1))
        for k, v in r["candidates"].items():
            print(k, json.dumps({"auc": v["auc"], "trades": v["trades"], "real": v["real_price_check"], "pass": v["pass"]}))
    else:
        print(__doc__)
