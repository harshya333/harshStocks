"""Part BB: move anatomy from the WHOLE option chain (pre-registered, docs/SCALP_RESEARCH.md Part BB).

What changes in the chain (IV, skew, term, straddle, OI ladder, writing, volume ladder, chain book, spreads, heavy-stock
breadth, VIX) before a NIFTY move, and does any of it tell UP from DOWN in advance?  Read-only on data/flow_1s.
Run:  python -m ml_pipeline.research.chain_anatomy.anatomy [scan|algo]
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from math import erf
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
FLOW = ROOT / "data" / "flow_1s"
HERE = Path(__file__).parent
CACHE = ROOT / "data" / "chain_anatomy"
OUT = HERE / "chain_anatomy_report.json"

DISCOVERY = ["2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"]
CONFIRM = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"]
EXTRA = ["2026-12-10"]
N_SEC = 22501                       # 09:15:00 .. 15:30:00
STEP = 5                            # feature grid (s)
FIRST, LAST = 900, 20700            # 09:30:00 .. 15:00:00 (onsets / controls end at 14:55 = 20400)
LAST_ONSET = 20400
UP, DN, HORIZON, GAP = 25.0, 10.0, 300, 600
UP2, DN2 = 40.0, 15.0
LAGS = [0, 30, 60, 120, 300]
CTRL_EVERY, CTRL_AWAY = 30, 300
N_SHUFFLE = 200
SEED = 7
WEIGHTS = {"HDFCBANK-EQ": 13.0, "ICICIBANK-EQ": 9.0, "RELIANCE-EQ": 9.0, "INFY-EQ": 5.0, "BHARTIARTL-EQ": 4.5,
           "LT-EQ": 4.0, "ITC-EQ": 3.5, "TCS-EQ": 3.0, "AXISBANK-EQ": 3.0, "SBIN-EQ": 3.0}
NEW_FAMILY = ("iv_", "skew", "term", "straddle", "comp", "oi_", "write", "vshare", "otm_vshare", "book_", "spread",
              "breadth", "stk_lead", "vix")
COLS = ["ts", "token", "kind", "symbol", "strike", "expiry", "ltp", "best_bid", "best_ask", "tot_buy_qty",
        "tot_sell_qty", "volume", "oi"]


# ─── loading: one wide per-second panel per day ──────────────────────────────
def _sec(ts: pd.Series) -> np.ndarray:
    t = pd.to_datetime(ts)
    return ((t.dt.hour * 3600 + t.dt.minute * 60 + t.dt.second) - (9 * 3600 + 15 * 60)).to_numpy()


def _ffill(a: np.ndarray) -> np.ndarray:
    idx = np.where(np.isfinite(a), np.arange(len(a)), 0)
    np.maximum.accumulate(idx, out=idx)
    out = a[idx]
    out[: np.argmax(np.isfinite(a))] = np.nan if np.isfinite(a).any() else np.nan
    return out


def _series(g: pd.DataFrame, col: str) -> np.ndarray:
    a = np.full(N_SEC, np.nan)
    v = pd.to_numeric(g[col], errors="coerce").to_numpy(float)
    s = g["_s"].to_numpy()
    ok = (s >= 0) & (s < N_SEC)
    a[s[ok]] = v[ok]
    return _ffill(a)


def load_day(day: str) -> dict:
    cp = CACHE / f"{day}.pkl"
    if cp.exists():
        return pd.read_pickle(cp)
    d = pd.read_csv(FLOW / f"{day}.csv.gz", usecols=COLS)
    d["_s"] = _sec(d["ts"])
    P = {"day": day}
    P["X"] = _series(d[d.kind == "IDX"], "ltp")
    P["VIX"] = _series(d[d.kind == "VIX"], "ltp")
    P["stk"] = {s: _series(g, "ltp") for s, g in d[d.kind == "EQ"].groupby("symbol")}
    o = d[d.kind.isin(["CE", "PE"])].copy()
    exps = sorted(o.expiry.dropna().unique())
    e1 = next((e for e in exps if e > day), None) if day in exps else next((e for e in exps if e >= day), None)
    later = [e for e in exps if e > e1] if e1 else []
    P["e1"], P["e2"] = e1, (later[0] if later else None)
    P["opt"] = {}
    for (e, k, s), g in o[o.expiry.isin([P["e1"], P["e2"]])].groupby(["expiry", "kind", "strike"]):
        bid, ask, ltp = (_series(g, c) for c in ("best_bid", "best_ask", "ltp"))
        mid = np.where((bid > 0) & (ask > 0) & (ask >= bid) & (ask - bid <= 0.2 * np.maximum(ltp, 1) + 2),
                       (bid + ask) / 2, ltp)
        P["opt"][(e, k, float(s))] = {"mid": mid, "bid": bid, "ask": ask, "oi": _series(g, "oi"),
                                      "vol": _series(g, "volume"), "tb": _series(g, "tot_buy_qty"),
                                      "ts": _series(g, "tot_sell_qty")}
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(P, cp)
    return P


# ─── Black-76 implied volatility (vectorised Newton) ─────────────────────────
_ncdf = np.vectorize(lambda x: 0.5 * (1 + erf(x / np.sqrt(2))))


def _N(x):
    return 0.5 * (1 + np.vectorize(erf)(x / np.sqrt(2)))


def implied_vol(price, F, K, T, call: bool):
    price, F, K, T = (np.asarray(v, float) for v in (price, F, K, T))
    sig = np.full(price.shape, 0.15)
    for _ in range(25):
        st = sig * np.sqrt(T)
        d1 = (np.log(F / K) + 0.5 * st ** 2) / st
        d2 = d1 - st
        model = F * _N(d1) - K * _N(d2) if call else K * _N(-d2) - F * _N(-d1)
        vega = F * np.exp(-0.5 * d1 ** 2) / np.sqrt(2 * np.pi) * np.sqrt(T)
        sig = np.clip(sig - (model - price) / np.maximum(vega, 1e-8), 0.005, 3.0)
    intrinsic = np.maximum(F - K, 0) if call else np.maximum(K - F, 0)
    bad = ~np.isfinite(price) | (price <= intrinsic + 0.05) | ~np.isfinite(F) | (T <= 0)
    return np.where(bad, np.nan, sig)


def _years_to(expiry: str, day: str, secs: np.ndarray) -> np.ndarray:
    end = datetime.fromisoformat(expiry + "T15:30:00")
    now = datetime.fromisoformat(day + "T09:15:00")
    return np.maximum(((end - now).total_seconds() - secs) / (365.0 * 86400), 1e-6)


# ─── features on the 5-s grid ────────────────────────────────────────────────
def _get(P, e, kind, k, f, s):
    c = P["opt"].get((e, kind, float(k)))
    return np.full(np.shape(s), np.nan) if c is None else c[f][s]


def _sum_strikes(P, e, kind, ks, f, s):
    tot = np.zeros(len(s))
    for j in range(len(s)):
        v = [P["opt"][(e, kind, float(k))][f][s[j]] for k in ks[j] if (e, kind, float(k)) in P["opt"]]
        tot[j] = np.nansum(v) if v else np.nan
    return tot


def features(P: dict) -> pd.DataFrame:
    day, X, e1, e2 = P["day"], P["X"], P["e1"], P["e2"]
    s = np.arange(FIRST - 900, N_SEC, STEP)
    s = s[s >= 905]                                            # need 900 s of history for 15-min changes
    s = s[np.isfinite(X[s]) & np.isfinite(X[s - 900])]         # coding fix (crash, no result seen): index missing
    K = np.round(X[s] / 50) * 50
    F = {}
    for e in (e1, e2):
        if e is None:
            continue
        cand = []
        for off in (-100, -50, 0, 50, 100):
            kk = K + off
            cand.append(kk + np.array([_get(P, e, "CE", k, "mid", [t])[0] - _get(P, e, "PE", k, "mid", [t])[0]
                                       for k, t in zip(kk, s)]))
        F[e] = np.nanmedian(np.vstack(cand), axis=0)
    r = pd.DataFrame({"s": s, "X": X[s], "K": K})

    def atm_iv(e, sec, k):
        T = _years_to(e, day, sec)
        c = np.array([_get(P, e, "CE", kk, "mid", [t])[0] for kk, t in zip(k, sec)])
        p = np.array([_get(P, e, "PE", kk, "mid", [t])[0] for kk, t in zip(k, sec)])
        Fe = np.interp(sec, s, F[e])
        return np.nanmean(np.vstack([implied_vol(c, Fe, k, T, True), implied_vol(p, Fe, k, T, False)]), axis=0)

    T1 = _years_to(e1, day, s)
    r["iv_atm"] = atm_iv(e1, s, K)
    for w in (60, 300):
        r[f"iv_chg{w}"] = r["iv_atm"] - atm_iv(e1, s - w, K)
    pe_lo = np.array([_get(P, e1, "PE", k - 100, "mid", [t])[0] for k, t in zip(K, s)])
    ce_hi = np.array([_get(P, e1, "CE", k + 100, "mid", [t])[0] for k, t in zip(K, s)])
    r["skew"] = implied_vol(pe_lo, F[e1], K - 100, T1, False) - implied_vol(ce_hi, F[e1], K + 100, T1, True)
    for w in (60, 300):
        sw = s - w
        pl = np.array([_get(P, e1, "PE", k - 100, "mid", [t])[0] for k, t in zip(K, sw)])
        ch = np.array([_get(P, e1, "CE", k + 100, "mid", [t])[0] for k, t in zip(K, sw)])
        Fw, Tw = np.interp(sw, s, F[e1]), _years_to(e1, day, sw)
        r[f"skew_chg{w}"] = r["skew"] - (implied_vol(pl, Fw, K - 100, Tw, False) - implied_vol(ch, Fw, K + 100, Tw, True))
    r["term"] = atm_iv(e2, s, K) - r["iv_atm"] if e2 in F else np.nan
    st = lambda sec: np.array([_get(P, e1, "CE", k, "mid", [t])[0] + _get(P, e1, "PE", k, "mid", [t])[0] for k, t in zip(K, sec)])
    r["straddle"] = st(s)
    r["straddle_chg300"] = r["straddle"] - st(s - 300)
    rng = np.array([np.nanmax(X[t - 600:t + 1]) - np.nanmin(X[t - 600:t + 1]) for t in s])
    r["comp_range10_over_straddle"] = rng / r["straddle"]
    above = [np.arange(k, k + 201, 50) for k in K]
    below = [np.arange(k - 200, k + 1, 50) for k in K]
    for w in (300, 900):
        ce = _sum_strikes(P, e1, "CE", above, "oi", s) - _sum_strikes(P, e1, "CE", above, "oi", s - w)
        pe = _sum_strikes(P, e1, "PE", below, "oi", s) - _sum_strikes(P, e1, "PE", below, "oi", s - w)
        r[f"oi_ce_above_chg{w}"], r[f"oi_pe_below_chg{w}"] = ce, pe
        r[f"oi_pe_minus_ce_chg{w}"] = pe - ce
    wr = {}
    for kind, ks in (("CE", above), ("PE", below)):
        tot = np.zeros(len(s))
        for off in range(5):
            kk = np.array([x[off] for x in ks])
            doi = np.array([_get(P, e1, kind, k, "oi", [t])[0] - _get(P, e1, kind, k, "oi", [t - 300])[0] for k, t in zip(kk, s)])
            dpr = np.array([_get(P, e1, kind, k, "mid", [t])[0] - _get(P, e1, kind, k, "mid", [t - 300])[0] for k, t in zip(kk, s)])
            tot += np.nan_to_num(doi * -np.sign(dpr))
        wr[kind] = tot
    r["write_pe_minus_ce"] = wr["PE"] - wr["CE"]
    near = [np.arange(k - 100, k + 101, 50) for k in K]
    otm_c = [np.arange(k + 100, k + 301, 50) for k in K]
    otm_p = [np.arange(k - 300, k - 99, 50) for k in K]
    for w in (60, 300):
        vc = _sum_strikes(P, e1, "CE", near, "vol", s) - _sum_strikes(P, e1, "CE", near, "vol", s - w)
        vp = _sum_strikes(P, e1, "PE", near, "vol", s) - _sum_strikes(P, e1, "PE", near, "vol", s - w)
        r[f"vshare_ce{w}"] = (vc - vp) / (vc + vp)
        oc = _sum_strikes(P, e1, "CE", otm_c, "vol", s) - _sum_strikes(P, e1, "CE", otm_c, "vol", s - w)
        op = _sum_strikes(P, e1, "PE", otm_p, "vol", s) - _sum_strikes(P, e1, "PE", otm_p, "vol", s - w)
        r[f"otm_vshare_ce{w}"] = (oc - op) / (oc + op)
    allk = [np.arange(k - 300, k + 301, 50) for k in K]

    def book(sec):
        cb = _sum_strikes(P, e1, "CE", allk, "tb", sec) - _sum_strikes(P, e1, "CE", allk, "ts", sec)
        pb = _sum_strikes(P, e1, "PE", allk, "tb", sec) - _sum_strikes(P, e1, "PE", allk, "ts", sec)
        tot = (_sum_strikes(P, e1, "CE", allk, "tb", sec) + _sum_strikes(P, e1, "CE", allk, "ts", sec)
               + _sum_strikes(P, e1, "PE", allk, "tb", sec) + _sum_strikes(P, e1, "PE", allk, "ts", sec))
        return (cb - pb) / tot
    r["book_ce_minus_pe"] = book(s)
    r["book_ce_minus_pe_chg60"] = r["book_ce_minus_pe"] - book(s - 60)
    r["spread_ce"] = np.array([_get(P, e1, "CE", k, "ask", [t])[0] - _get(P, e1, "CE", k, "bid", [t])[0] for k, t in zip(K, s)])
    r["spread_pe"] = np.array([_get(P, e1, "PE", k, "ask", [t])[0] - _get(P, e1, "PE", k, "bid", [t])[0] for k, t in zip(K, s)])
    rets = {n: a[s] / a[s - 60] - 1 for n, a in P["stk"].items() if n in WEIGHTS}
    if rets:
        R = np.vstack(list(rets.values()))
        r["breadth_up60"] = np.nanmean(R > 0, axis=0)
        wts = np.array([WEIGHTS[n] for n in rets])
        r["stk_lead60"] = 100 * (np.nansum(R * wts[:, None], axis=0) / wts.sum()) - 100 * (X[s] / X[s - 60] - 1)
    for w in (60, 300):
        r[f"vix_chg{w}"] = P["VIX"][s] - P["VIX"][s - w]
    # reference (not new): price momentum, realised range, efficiency ratio
    r["ref_ret60"], r["ref_ret300"] = X[s] - X[s - 60], X[s] - X[s - 300]
    r["ref_range600"] = rng
    er = []
    for t in s:
        g = X[max(0, t - 1800):t + 1:60]
        path = np.nansum(np.abs(np.diff(g)))
        er.append(abs(g[-1] - g[0]) / path if path > 0 else np.nan)
    r["ref_er1800"] = er
    r["day"] = day
    return r


# ─── events ──────────────────────────────────────────────────────────────────
def onsets(X: np.ndarray, up: float, dn: float):
    out, last = [], -10 ** 9
    for s in range(FIRST, LAST_ONSET + 1):
        if s < last + GAP or not np.isfinite(X[s]):
            continue
        w = X[s + 1:s + HORIZON + 1] - X[s]
        hu = np.flatnonzero(w >= up)
        hd = np.flatnonzero(w <= -dn)
        hdu = np.flatnonzero(w <= -up)
        hud = np.flatnonzero(w >= dn)
        if len(hu) and (not len(hd) or hu[0] < hd[0]):
            out.append((s, 1)); last = s
        elif len(hdu) and (not len(hud) or hdu[0] < hud[0]):
            out.append((s, -1)); last = s
    return out


def freeze_share(X: np.ndarray) -> float:
    x = X[FIRST:LAST]
    same = np.r_[False, np.diff(x) == 0]
    run = np.zeros(len(x), int)
    for i in range(1, len(x)):
        run[i] = run[i - 1] + 1 if same[i] else 0
    return float(np.mean(run >= 10))


# ─── scan ────────────────────────────────────────────────────────────────────
def auc(pos, neg):
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    pos, neg = pos[np.isfinite(pos)], neg[np.isfinite(neg)]
    if len(pos) < 5 or len(neg) < 5:
        return None
    rk = pd.Series(np.r_[pos, neg]).rank().to_numpy()
    return float((rk[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def samples(days, up, dn):
    """Per day: feature rows at t0 - L for every onset and lag; control rows."""
    ev, ctl, info = [], [], {}
    for day in days:
        P = load_day(day)
        fp = CACHE / f"{day}_feat.pkl"
        Fd = pd.read_pickle(fp) if fp.exists() else features(P)
        if not fp.exists():
            Fd.to_pickle(fp)
        Fd = Fd.set_index("s")
        on = onsets(P["X"], up, dn)
        info[day] = {"onsets_up": sum(1 for _, d in on if d > 0), "onsets_down": sum(1 for _, d in on if d < 0),
                     "index_frozen_share": round(freeze_share(P["X"]), 3), "e1": P["e1"], "e2": P["e2"]}
        for t0, dr in on:
            for L in LAGS:
                g = (t0 - L) // STEP * STEP
                if g in Fd.index:
                    ev.append({**Fd.loc[g].to_dict(), "t0": t0, "lag": L, "dir": dr})
        times = np.array([t for t, _ in on])
        for c in range(FIRST, LAST_ONSET + 1, CTRL_EVERY):
            if len(times) and np.min(np.abs(times - c)) < CTRL_AWAY:
                continue
            if c in Fd.index:
                ctl.append({**Fd.loc[c].to_dict(), "t0": c})
    return pd.DataFrame(ev), pd.DataFrame(ctl), info


def feat_cols(df):
    return [c for c in df.columns if c not in ("s", "X", "K", "day", "t0", "lag", "dir") and pd.api.types.is_numeric_dtype(df[c])]


def scan_table(ev, ctl):
    rows = []
    for f in feat_cols(ev):
        for L in LAGS:
            e = ev[ev.lag == L]
            rows.append({"feature": f, "lag": L, "warn": auc(e[f], ctl[f]),
                         "dir": auc(e[e.dir > 0][f], e[e.dir < 0][f])})
    return pd.DataFrame(rows)


def passes(d, c, kind):
    m = d.merge(c, on=["feature", "lag"], suffixes=("_d", "_c"))
    m = m[(m.lag >= 30) & m[f"{kind}_d"].notna() & m[f"{kind}_c"].notna()]
    ok = ((m[f"{kind}_d"] - 0.5).abs() >= 0.12) & ((m[f"{kind}_c"] - 0.5).abs() >= 0.08) & \
         (np.sign(m[f"{kind}_d"] - 0.5) == np.sign(m[f"{kind}_c"] - 0.5))
    return m[ok]


def shuffled(ev, ctl, rng):
    ev2, ctl2 = ev.copy(), ctl.copy()
    # direction: permute UP/DOWN among a day's onsets (all lags of one onset move together)
    for day, g in ev2.groupby("day"):
        keys = g.drop_duplicates("t0")[["t0", "dir"]]
        perm = dict(zip(keys.t0, rng.permutation(keys.dir.to_numpy())))
        ev2.loc[g.index, "dir"] = g.t0.map(perm).to_numpy()
    # warning: swap event / control roles at random within a day, keeping counts
    allr = pd.concat([ev2.assign(_e=1), ctl2.assign(_e=0, lag=-1)], ignore_index=True)
    out_e, out_c = [], []
    for day, g in allr.groupby("day"):
        t_e = g[g._e == 1].t0.unique()
        pool = g.t0.unique()
        pick = set(rng.choice(pool, size=min(len(t_e), len(pool)), replace=False))
        ctl_rows = g[(g._e == 0) & ~g.t0.isin(pick)]
        ev_rows = g[g._e == 1]
        fake = g[(g._e == 0) & g.t0.isin(pick)]
        fake_e = pd.concat([fake.assign(lag=L) for L in LAGS])
        fake_e["dir"] = rng.choice([-1, 1], size=len(fake_e))
        out_e.append(fake_e)
        out_c.append(pd.concat([ctl_rows, ev_rows[ev_rows.lag == 0]]))
    return ev2, pd.concat(out_e, ignore_index=True), pd.concat(out_c, ignore_index=True)


def run_scan(up=UP, dn=DN):
    ev_d, ctl_d, info_d = samples(DISCOVERY, up, dn)
    ev_c, ctl_c, info_c = samples(CONFIRM, up, dn)
    sd, sc = scan_table(ev_d, ctl_d), scan_table(ev_c, ctl_c)
    real = {k: passes(sd, sc, k) for k in ("warn", "dir")}
    rng = np.random.default_rng(SEED)
    chance = {"warn": [], "dir": []}
    for _ in range(N_SHUFFLE):
        evd2, fe_d, fc_d = shuffled(ev_d, ctl_d, rng)
        evc2, fe_c, fc_c = shuffled(ev_c, ctl_c, rng)
        chance["dir"].append(len(passes(_dir_only(evd2), _dir_only(evc2), "dir")))
        chance["warn"].append(len(passes(_warn_only(fe_d, fc_d), _warn_only(fe_c, fc_c), "warn")))
    rep = {"part": "BB", "events": {"up": up, "down": dn}, "days_discovery": info_d, "days_confirm": info_c,
           "n_onsets": {"discovery": int(ev_d.t0.nunique()) if len(ev_d) else 0,
                        "confirm": int(ev_c.t0.nunique()) if len(ev_c) else 0},
           "tests_per_kind": int(len(sd[sd.lag >= 30])),
           "real_passes": {k: v.to_dict("records") for k, v in real.items()},
           "chance_passes": {k: {"mean": float(np.mean(v)), "p95": float(np.percentile(v, 95))} for k, v in chance.items()},
           "top_discovery": {k: _top(sd, sc, k) for k in ("warn", "dir")}}
    return rep, (ev_d, ctl_d, ev_c, ctl_c, sd, sc)


def _dir_only(ev):
    rows = []
    for f in feat_cols(ev):
        for L in LAGS:
            e = ev[ev.lag == L]
            rows.append({"feature": f, "lag": L, "dir": auc(e[e.dir > 0][f], e[e.dir < 0][f])})
    return pd.DataFrame(rows)


def _warn_only(ev, ctl):
    rows = []
    for f in feat_cols(ev):
        for L in LAGS:
            rows.append({"feature": f, "lag": L, "warn": auc(ev[ev.lag == L][f], ctl[f])})
    return pd.DataFrame(rows)


def _top(sd, sc, k, n=12):
    m = sd.merge(sc, on=["feature", "lag"], suffixes=("_d", "_c"))
    m = m[m.lag >= 30].dropna(subset=[f"{k}_d"])
    m["dist"] = (m[f"{k}_d"] - 0.5).abs()
    return m.sort_values("dist", ascending=False).head(n)[["feature", "lag", f"{k}_d", f"{k}_c"]].round(3).to_dict("records")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rep, _ = run_scan()
    rep2, _ = run_scan(UP2, DN2)
    rep["secondary_40_15"] = {k: rep2[k] for k in ("n_onsets", "real_passes", "chance_passes", "top_discovery")}
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: rep[k] for k in ("n_onsets", "tests_per_kind", "chance_passes")}, default=str))
    for k in ("warn", "dir"):
        print(k, "REAL passes:", len(rep["real_passes"][k]))
        for r in rep["real_passes"][k][:20]:
            print("   ", {a: (round(b, 3) if isinstance(b, float) else b) for a, b in r.items()})
        print(k, "top discovery:", rep["top_discovery"][k][:8])
    print("secondary 40/15:", rep["secondary_40_15"]["n_onsets"], {k: len(v) for k, v in rep["secondary_40_15"]["real_passes"].items()},
          rep["secondary_40_15"]["chance_passes"])


if __name__ == "__main__" and (len(sys.argv) == 1 or sys.argv[1] == "scan"):
    main()


# ─── algorithm step (pre-registered; runs only if a DIRECTION hint passed) ───
def algo():
    from sklearn.linear_model import LogisticRegression
    from ml_pipeline.orderflow_features import charges_per_unit
    rep = json.loads(OUT.read_text())
    hints = [(r["feature"], int(r["lag"])) for r in rep["real_passes"]["dir"]]
    if not hints:
        return {"ran": False}
    ev_d, _, _ = samples(DISCOVERY, UP, DN)
    Xtr, ytr = [], None
    cols = []
    for f, L in hints:
        e = ev_d[ev_d.lag == L].set_index("t0")
        cols.append(e[f].rename(f"{f}@{L}"))
    D = pd.concat(cols, axis=1).join(ev_d[ev_d.lag == 0].drop_duplicates("t0").set_index("t0")["dir"]).dropna()
    m = LogisticRegression().fit(D.drop(columns="dir").to_numpy(), (D["dir"] > 0).astype(int))
    trades = []
    for day in CONFIRM:
        P = load_day(day)
        Fd = pd.read_pickle(CACHE / f"{day}_feat.pkl").set_index("s")
        X = P["X"]
        busy_until = -1
        for t in range(FIRST, LAST_ONSET + 1, CTRL_EVERY):
            if t <= busy_until:
                continue
            vals = []
            for f, L in hints:
                g = (t - L) // STEP * STEP
                vals.append(Fd[f].get(g, np.nan))
            if not np.all(np.isfinite(vals)):
                continue
            p = float(m.predict_proba(np.array([vals]))[0, 1])
            side = "CE" if p >= 0.60 else "PE" if p <= 0.40 else None
            if side is None or not np.isfinite(X[t]):
                continue
            k = float(np.round(X[t] / 50) * 50)
            c = P["opt"].get((P["e1"], side, k))
            if c is None:
                continue
            ent = c["ask"][t + 1]
            sgn = 1 if side == "CE" else -1
            w = (X[t + 1:t + HORIZON + 1] - X[t]) * sgn
            hit = np.flatnonzero((w >= 40) | (w <= -15))
            te = t + 1 + (hit[0] if len(hit) else HORIZON - 1)
            ex = c["bid"][min(te + 1, N_SEC - 1)]
            if not (np.isfinite(ent) and np.isfinite(ex) and ent > 0):
                continue
            net = ex - ent - float(charges_per_unit(ent, ex))
            trades.append({"day": day, "t": t, "side": side, "p": round(p, 3), "entry": ent, "exit": ex, "net": round(net, 2)})
            busy_until = te
    T = pd.DataFrame(trades)
    out = {"ran": True, "hints": hints, "coef": m.coef_.tolist(), "trades": int(len(T))}
    if len(T):
        rng = np.random.default_rng(SEED)
        by = {d: g.net.to_numpy() for d, g in T.groupby("day")}
        ds = list(by)
        boot = [np.concatenate([by[d] for d in rng.choice(ds, len(ds))]).mean() for _ in range(2000)]
        out.update(mean_net=round(float(T.net.mean()), 3), win=round(float((T.net > 0).mean()), 3),
                   by_day={d: round(float(v.mean()), 2) for d, v in by.items()}, sides=T.side.value_counts().to_dict(),
                   boot5=round(float(np.percentile(boot, 5)), 3))
    rep["algo"] = out
    OUT.write_text(json.dumps(rep, indent=1, default=str))
    return out


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "algo":
    print(algo())
