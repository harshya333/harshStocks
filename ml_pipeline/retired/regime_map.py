"""
Part AA — next-session regime map from public option positioning (Stage A, description only).
Pre-registered in docs/SCALP_RESEARCH.md Part AA (7 Dec 2026, 5a895e6), committed BEFORE this code; every number below
is fixed by that text.

Question: when the groups that delta-hedge (FII + Pro) hold less long NIFTY gamma than usual, does the next session's
index carry on more from one 15- or 30-minute block to the next? Both signs are tested.

Reads (read-only, db/custom.db):
  participant_oi — date, client_type and the four index-option columns only (the futures columns are never selected);
  option_eod     — CE/PE rows only (FUT rows are never selected);
  candles        — NIFTY FIVE_MINUTE bars.
Writes: ml_pipeline/models/regime_map/regime_map_report.json, once.
No model, no signal, no order. Nothing imports this module (ML server, recorder, EOD job, UI, ATC, Part X, Part Z,
the order-flow test).

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.regime_map run       # Stage A runs once: refuses if the report already exists
  python -m ml_pipeline.regime_map status
"""
import json
import logging
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR

logger = logging.getLogger("RegimeMap")

REPORT_DIR = MODELS_DIR / "regime_map"
REPORT = REPORT_DIR / "regime_map_report.json"
VERSION = 1                                         # Part AA as committed in 5a895e6

HEDGERS = ("FII", "Pro")
POSITION_COLS = ("opt_idx_call_long", "opt_idx_call_short", "opt_idx_put_long", "opt_idx_put_short")
SIGMA_LO, SIGMA_HI = 0.01, 3.0
OPEN_DAYS = 0.26                                    # 09:15 -> 15:30 of an expiry day, in days
YEAR_DAYS = 365.0
LOOKBACK = 60                                       # earlier h values behind the causal median
MIN_BARS, FIRST_MIN, LAST_MIN = 70, 0, 370          # bars must run from 09:15 (minute 0) to 15:25 (minute 370)
HORIZONS = {15: 25, 30: 12}                         # block minutes -> blocks (09:15-15:30 and 09:15-15:15)
MIN_PAIRS = 8
MORNING_END_MIN = 165                               # 12:00, before ATC's 12:00-15:10 hours
NAIVE_FRACTION = 0.5
MIN_SIGN_GROUP = 30
N_PERM, SEED = 10_000, 7
ALPHA = 0.05
BREAK_DATE = "2025-10-01"                           # after the idea-29 break dates (3 Jul, 1 Sep, 1 Oct 2025)
LESS, MORE, TREND, RANGE = "LESS_LONG", "MORE_LONG", "TREND", "RANGE"


# ─── loading (read-only; option columns and CE/PE rows only) ───────────────────────────────────────────────────
def load_positions(con) -> pd.DataFrame:
    return pd.read_sql("SELECT date, client_type, " + ", ".join(POSITION_COLS) + " FROM participant_oi", con)


def load_options(con) -> pd.DataFrame:
    return pd.read_sql("SELECT date, expiry, strike, optionType, settle, underlying, oi FROM option_eod "
                       "WHERE optionType IN ('CE', 'PE')", con)


def load_bars(con) -> Dict[str, pd.DataFrame]:
    b = pd.read_sql("SELECT timestamp, open, high, low, close FROM candles "
                    "WHERE symbol = 'NIFTY' AND timeframe = 'FIVE_MINUTE' ORDER BY timestamp", con)
    if b.empty:
        return {}
    ts = b["timestamp"].astype(str)
    b["date"] = ts.str[:10]
    b["minute"] = ts.str[11:13].astype(int) * 60 + ts.str[14:16].astype(int) - (9 * 60 + 15)
    return {d: g[["minute", "open", "high", "low", "close"]].reset_index(drop=True)
            for d, g in b.groupby("date", sort=True)}


# ─── Black-76 with r = 0 ────────────────────────────────────────────────────────────────────────────────────────
def _ncdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black76(F: float, K: float, T: float, sigma: float, kind: str) -> float:
    v = sigma * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    if kind == "CE":
        return F * _ncdf(d1) - K * _ncdf(d2)
    return K * _ncdf(-d2) - F * _ncdf(-d1)


def straddle_iv(F: float, K: float, T: float, target: float) -> Optional[float]:
    """Sigma in [0.01, 3.0] at which call + put equals target (bisection); None when there is no solution."""
    if not (F > 0 and K > 0 and T > 0 and math.isfinite(target)):
        return None

    def gap(s):
        return black76(F, K, T, s, "CE") + black76(F, K, T, s, "PE") - target

    lo, hi = SIGMA_LO, SIGMA_HI
    if gap(lo) > 0 or gap(hi) < 0:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if gap(mid) > 0:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-10:
            break
    return 0.5 * (lo + hi)


def gamma76(F: float, K, T: float, sigma: float) -> np.ndarray:
    K = np.asarray(K, float)
    v = sigma * math.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    return np.exp(-0.5 * d1 * d1) / math.sqrt(2.0 * math.pi) / (F * v)


# ─── hedger gamma share h: EOD data of day d, gamma at the open of the next session s ───────────────────────────
def day_gamma(rows: pd.DataFrame, d: str, s: str) -> Dict:
    """rows = the CE/PE rows of option_eod dated d. Sum of OI x gamma at s's open, calls and puts, with one straddle IV
    per expiry from the strike nearest spot that has both legs."""
    out = {"spot": np.nan, "gamma_call": np.nan, "gamma_put": np.nan, "expiries_used": 0, "expiries_no_iv": 0,
           "expiries_past": 0, "iv_strike_not_nearest": 0, "front_iv": np.nan}
    if rows is None or rows.empty:
        return out
    S = float(rows["underlying"].iloc[0])
    out["spot"] = S
    r = rows[(rows["strike"] > 0) & (rows["oi"] > 0) & (rows["expiry"] > d)]
    d0, s0 = pd.Timestamp(d), pd.Timestamp(s)
    gc = gp = 0.0
    for e, g in r.groupby("expiry", sort=True):
        e0 = pd.Timestamp(e)
        t_open = ((e0 - s0).days + OPEN_DAYS) / YEAR_DAYS
        if t_open <= 0:
            out["expiries_past"] += 1
            continue
        ce = g[g["optionType"] == "CE"].set_index("strike")["settle"]
        pe = g[g["optionType"] == "PE"].set_index("strike")["settle"]
        both = np.array(sorted(set(ce.index[ce > 0]) & set(pe.index[pe > 0])), float)
        if both.size == 0:
            out["expiries_no_iv"] += 1
            continue
        k = float(both[np.argmin(np.abs(both - S))])                 # ties go to the lower strike
        every = np.array(sorted(g["strike"].unique()), float)
        if k != float(every[np.argmin(np.abs(every - S))]):
            out["iv_strike_not_nearest"] += 1
        sigma = straddle_iv(S, k, (e0 - d0).days / YEAR_DAYS, float(ce[k] + pe[k]))
        if sigma is None:
            out["expiries_no_iv"] += 1
            continue
        w = g["oi"].to_numpy(float) * gamma76(S, g["strike"].to_numpy(float), t_open, sigma)
        is_call = (g["optionType"] == "CE").to_numpy()
        gc += float(w[is_call].sum())
        gp += float(w[~is_call].sum())
        if out["expiries_used"] == 0:
            out["front_iv"] = sigma
        out["expiries_used"] += 1
    if out["expiries_used"]:
        out["gamma_call"], out["gamma_put"] = gc, gp
    return out


def net_shares(pos: pd.DataFrame) -> Optional[Dict[str, Dict[str, float]]]:
    """pos = participant_oi rows of one date. Per group: (long - short) / all groups' long, for index calls and puts."""
    if pos is None or pos.empty:
        return None
    g = pos.set_index("client_type")
    if any(h not in g.index for h in HEDGERS):
        return None
    tc, tp = float(g["opt_idx_call_long"].sum()), float(g["opt_idx_put_long"].sum())
    if not (tc > 0 and tp > 0):
        return None
    return {"call": {k: float(g.at[k, "opt_idx_call_long"] - g.at[k, "opt_idx_call_short"]) / tc for k in g.index},
            "put": {k: float(g.at[k, "opt_idx_put_long"] - g.at[k, "opt_idx_put_short"]) / tp for k in g.index}}


def hedger_share(shares: Optional[Dict], gamma_call: float, gamma_put: float) -> float:
    if shares is None or not (np.isfinite(gamma_call) and np.isfinite(gamma_put)) or gamma_call + gamma_put <= 0:
        return np.nan
    hc = sum(shares["call"][k] for k in HEDGERS)
    hp = sum(shares["put"][k] for k in HEDGERS)
    return float((hc * gamma_call + hp * gamma_put) / (gamma_call + gamma_put))


def assign_regimes(sessions: Sequence[str], h: Dict[str, float]) -> Dict[str, Dict]:
    """Session s gets LESS_LONG when h of the previous session d is below the median of the 60 earlier h values
    (sessions that have an h), else MORE_LONG; without 60 earlier values it gets no regime."""
    have = [d for d in sessions if np.isfinite(h.get(d, np.nan))]
    where = {d: j for j, d in enumerate(have)}
    out = {}
    for i in range(1, len(sessions)):
        s, d = sessions[i], sessions[i - 1]
        hd = h.get(d, np.nan)
        rec = {"prev": d, "h": hd, "median60": np.nan, "regime": None}
        j = where.get(d)
        if j is not None and j >= LOOKBACK:
            med = float(np.median([h[x] for x in have[j - LOOKBACK:j]]))
            rec["median60"] = med
            rec["regime"] = LESS if hd < med else MORE
        out[s] = rec
    return out


def naive_regime(bars: Optional[pd.DataFrame]) -> Optional[str]:
    """TREND when the session's |close - open| >= 0.5 x (high - low) on its 5-minute bars, else RANGE."""
    if bars is None or bars.empty:
        return None
    o, c = float(bars["open"].iloc[0]), float(bars["close"].iloc[-1])
    hi, lo = float(bars["high"].max()), float(bars["low"].min())
    if not np.all(np.isfinite([o, c, hi, lo])) or hi < lo:
        return None
    return TREND if abs(c - o) >= NAIVE_FRACTION * (hi - lo) else RANGE


# ─── outcome: continuation of block returns inside session s ────────────────────────────────────────────────────
def usable(bars: Optional[pd.DataFrame]) -> bool:
    return (bars is not None and len(bars) >= MIN_BARS and int(bars["minute"].iloc[0]) == FIRST_MIN
            and int(bars["minute"].iloc[-1]) == LAST_MIN)


def block_returns(bars: pd.DataFrame, width: int, n_blocks: int) -> Tuple[np.ndarray, int]:
    """r_k = ln(P_k / P_(k-1)); P_k = close of the last bar starting before block k's end; P_(-1) = the 09:15 open.
    Also returns how many blocks have no bar of their own (their return is 0 under this rule)."""
    starts = bars["minute"].to_numpy(int)
    closes = bars["close"].to_numpy(float)
    ends = width * np.arange(1, n_blocks + 1)
    last = np.searchsorted(starts, ends, side="left") - 1
    P = np.where(last >= 0, closes[np.maximum(last, 0)], np.nan)
    prev = np.concatenate([[float(bars["open"].iloc[0])], P[:-1]])
    ok = np.isfinite(P) & np.isfinite(prev) & (P > 0) & (prev > 0)
    r = np.full(n_blocks, np.nan)
    r[ok] = np.log(P[ok] / prev[ok])
    own = np.searchsorted(starts, ends, side="left") - np.searchsorted(starts, ends - width, side="left")
    return r, int((own == 0).sum())


def pair_mask(width: int, n_blocks: int, morning: bool) -> np.ndarray:
    """Pairs (k, k+1); morning keeps the pairs whose second block ends by 12:00."""
    k = np.arange(n_blocks - 1)
    return (width * (k + 2) <= MORNING_END_MIN) if morning else np.ones(n_blocks - 1, bool)


def continuation(r: np.ndarray, mask: Optional[np.ndarray] = None) -> float:
    """Pearson correlation of consecutive block returns; NaN with fewer than 8 valid pairs."""
    r = np.asarray(r, float)
    x, y = r[:-1], r[1:]
    if mask is not None:
        x, y = x[mask], y[mask]
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < MIN_PAIRS:
        return np.nan
    x, y = x[ok], y[ok]
    if np.std(x) == 0 or np.std(y) == 0:
        return np.nan
    return float(np.corrcoef(x, y)[0, 1])


def realised_vol(bars: pd.DataFrame) -> float:
    """Standard deviation of 5-minute log returns, in percent."""
    lr = np.diff(np.log(bars["close"].to_numpy(float)))
    return float(np.std(lr, ddof=1) * 100) if lr.size >= 2 else np.nan


# ─── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────
def perm_test(vals, is_a, n_perm: int = N_PERM, seed: int = SEED) -> Dict:
    """Mean of group a minus mean of group b; two-sided permutation p from shuffled labels (sessions weigh 1 each)."""
    v, a = np.asarray(vals, float), np.asarray(is_a, bool)
    ok = np.isfinite(v)
    v, a = v[ok], a[ok]
    na, nb = int(a.sum()), int((~a).sum())
    res = {"n_a": na, "n_b": nb, "mean_a": np.nan, "mean_b": np.nan, "delta": np.nan, "p": np.nan}
    if na == 0 or nb == 0:
        return res
    obs = float(v[a].mean() - v[~a].mean())
    res.update(mean_a=float(v[a].mean()), mean_b=float(v[~a].mean()), delta=obs)
    rng = np.random.default_rng(seed)
    tot, hits = float(v.sum()), 0
    for _ in range(n_perm):
        sa = float(v[rng.permutation(a)].sum())
        if abs(sa / na - (tot - sa) / nb) >= abs(obs) - 1e-12:
            hits += 1
    res["p"] = (hits + 1) / (n_perm + 1)
    return res


def holm(p: Dict) -> Dict:
    keys = sorted((k for k in p if np.isfinite(p[k])), key=lambda k: p[k])
    out = {k: np.nan for k in p}
    running = 0.0
    for i, k in enumerate(keys):
        running = max(running, min(1.0, (len(keys) - i) * p[k]))
        out[k] = running
    return out


def pooled_slope(x, y) -> Dict:
    """OLS slope (with intercept) of the next block's return on this block's, pooled over sessions."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if x.size < 3 or np.var(x) == 0:
        return {"slope": np.nan, "pairs": int(x.size)}
    xm, ym = x - x.mean(), y - y.mean()
    return {"slope": float((xm * ym).sum() / (xm * xm).sum()), "pairs": int(x.size)}


def _pairs(rets: Dict, sessions: Sequence[str], width: int, mask: Optional[np.ndarray] = None):
    xs, ys = [], []
    for s in sessions:
        r = rets.get((s, width))
        if r is None:
            continue
        x, y = r[:-1], r[1:]
        if mask is not None:
            x, y = x[mask], y[mask]
        xs.append(x)
        ys.append(y)
    return (np.concatenate(xs), np.concatenate(ys)) if xs else (np.array([]), np.array([]))


# ─── the analysis ───────────────────────────────────────────────────────────────────────────────────────────────
def session_table(con) -> Tuple[pd.DataFrame, pd.DataFrame, Dict, Dict]:
    pos, opt, bars = load_positions(con), load_options(con), load_bars(con)
    sessions = sorted(bars)
    nxt = {sessions[i]: sessions[i + 1] for i in range(len(sessions) - 1)}
    opt_by = {d: g for d, g in opt.groupby("date", sort=True)}
    pos_by = {d: g for d, g in pos.groupby("date", sort=True)}
    h, grows = {}, []
    for d in sessions[:-1]:
        gm = day_gamma(opt_by.get(d), d, nxt[d])
        sh = net_shares(pos_by.get(d))
        h[d] = hedger_share(sh, gm["gamma_call"], gm["gamma_put"])
        grows.append({"date": d, "next": nxt[d], "h": h[d], "positions": sh is not None,
                      "hedger_call_share": sum(sh["call"][k] for k in HEDGERS) if sh else np.nan,
                      "hedger_put_share": sum(sh["put"][k] for k in HEDGERS) if sh else np.nan, **gm})
    reg = assign_regimes(sessions, h)
    rows, rets = [], {}
    for s in sessions[1:]:
        b, rec = bars[s], reg[s]
        row = {"session": s, "prev": rec["prev"], "h": rec["h"], "median60": rec["median60"],
               "regime": rec["regime"], "naive": naive_regime(bars.get(rec["prev"])), "bars": int(len(b)),
               "usable": usable(b)}
        if row["usable"]:
            for w, n in HORIZONS.items():
                r, empty = block_returns(b, w, n)
                rets[(s, w)] = r
                row[f"c{w}"] = continuation(r)
                row[f"c{w}_morning"] = continuation(r, pair_mask(w, n, True))
                row[f"empty_blocks{w}"] = empty
            row["rv"] = realised_vol(b)
        rows.append(row)
    T = pd.DataFrame(rows)
    columns = ["session", "prev", "h", "median60", "regime", "naive", "bars", "usable", "rv"]
    columns += [f"{a}{w}{b}" for w in HORIZONS for a, b in (("c", ""), ("c", "_morning"), ("empty_blocks", ""))]
    for col in columns:
        if col not in T:
            T[col] = np.nan
    T["usable"] = T["usable"].fillna(False).astype(bool)
    G = pd.DataFrame(grows)
    meta = {"position_days": int(pos["date"].nunique()) if not pos.empty else 0,
            "option_days": int(opt["date"].nunique()) if not opt.empty else 0,
            "candle_sessions": len(sessions), "first_session": sessions[0] if sessions else None,
            "last_session": sessions[-1] if sessions else None}
    return T, G, rets, meta


def describe(S: pd.DataFrame, rets: Dict, n_perm: int = N_PERM) -> Dict:
    """Gamma split and naive split for one sample of sessions (each with a regime and usable bars)."""
    out = {"sessions": int(len(S)), "first": S["session"].min() if len(S) else None,
           "last": S["session"].max() if len(S) else None,
           "less_long": int((S["regime"] == LESS).sum()), "more_long": int((S["regime"] == MORE).sum()),
           "trend": int((S["naive"] == TREND).sum()), "range": int((S["naive"] == RANGE).sum())}
    N = S[S["naive"].notna()]
    for w in HORIZONS:
        c = f"c{w}"
        groups = {LESS: S.loc[S["regime"] == LESS, "session"], MORE: S.loc[S["regime"] == MORE, "session"],
                  TREND: N.loc[N["naive"] == TREND, "session"], RANGE: N.loc[N["naive"] == RANGE, "session"]}
        out[f"{w}m"] = {
            "gamma": perm_test(S[c], S["regime"] == LESS, n_perm),
            "naive": perm_test(N[c], N["naive"] == TREND, n_perm),
            "pooled_slope": {k: pooled_slope(*_pairs(rets, v, w)) for k, v in groups.items()},
        }
    out["rv_pct_per_5min"] = {LESS: float(S.loc[S["regime"] == LESS, "rv"].mean()),
                              MORE: float(S.loc[S["regime"] == MORE, "rv"].mean()),
                              TREND: float(N.loc[N["naive"] == TREND, "rv"].mean()),
                              RANGE: float(N.loc[N["naive"] == RANGE, "rv"].mean())}
    return out


def primary_extras(P: pd.DataFrame, rets: Dict, base: Dict, n_perm: int = N_PERM) -> Dict:
    """Holm over the two horizons, the two halves, the morning pairs, the sign split (all on the primary sample)."""
    ex = {}
    ex["p_holm"] = holm({f"{w}m": base[f"{w}m"]["gamma"]["p"] for w in HORIZONS})
    P = P.sort_values("session")
    half = len(P) // 2
    older, newer = P.iloc[:half], P.iloc[half:]
    ex["halves"] = {"older": {"first": older["session"].min() if len(older) else None,
                              "last": older["session"].max() if len(older) else None, "sessions": int(len(older))},
                    "newer": {"first": newer["session"].min() if len(newer) else None,
                              "last": newer["session"].max() if len(newer) else None, "sessions": int(len(newer))}}
    for w in HORIZONS:
        c = f"c{w}"
        ex["halves"][f"{w}m"] = {"older": perm_test(older[c], older["regime"] == LESS, n_perm),
                                 "newer": perm_test(newer[c], newer["regime"] == LESS, n_perm)}
    morning = {}
    for w, n in HORIZONS.items():
        mask = pair_mask(w, n, True)
        less = P.loc[P["regime"] == LESS, "session"]
        more = P.loc[P["regime"] == MORE, "session"]
        morning[f"{w}m"] = {
            "pairs_per_session": int(mask.sum()),
            "pairs_ending_after_12:00_per_session": int((~mask).sum()),
            "gamma": perm_test(P[f"c{w}_morning"], P["regime"] == LESS, n_perm),
            "pooled_slope": {LESS: pooled_slope(*_pairs(rets, less, w, mask)),
                             MORE: pooled_slope(*_pairs(rets, more, w, mask))},
            "note": (None if mask.sum() >= MIN_PAIRS else
                     f"continuation not computable: {int(mask.sum())} pairs per session, below the {MIN_PAIRS}-pair "
                     f"minimum; pooled slopes shown instead"),
        }
    ex["morning"] = morning
    neg = P["h"] < 0
    n_neg, n_pos = int(neg.sum()), int((~neg).sum())
    sign = {"share_h_below_0": float(neg.mean()) if len(P) else np.nan, "h_below_0": n_neg, "h_at_or_above_0": n_pos}
    if min(n_neg, n_pos) >= MIN_SIGN_GROUP:
        for w in HORIZONS:
            sign[f"{w}m"] = perm_test(P[f"c{w}"], neg, n_perm)
    else:
        sign["note"] = f"not computed: the smaller sign group has {min(n_neg, n_pos)} sessions (< {MIN_SIGN_GROUP})"
    ex["sign_split"] = sign
    return ex


def decide(base: Dict, extras: Dict) -> Dict:
    """The fixed Stage A rule: Holm p < 0.05, same sign in both halves, and |delta| above the naive split's."""
    res = {}
    for w in HORIZONS:
        k = f"{w}m"
        p = extras["p_holm"].get(k, np.nan)
        old = extras["halves"][k]["older"]["delta"]
        new = extras["halves"][k]["newer"]["delta"]
        dg, dn = base[k]["gamma"]["delta"], base[k]["naive"]["delta"]
        c1 = bool(np.isfinite(p) and p < ALPHA)
        c2 = bool(np.isfinite(old) and np.isfinite(new) and old != 0 and np.sign(old) == np.sign(new))
        c3 = bool(np.isfinite(dg) and np.isfinite(dn) and abs(dg) > abs(dn))
        res[k] = {"holm_p_below_0.05": c1, "same_sign_both_halves": c2, "bigger_than_naive": c3,
                  "all_three": c1 and c2 and c3}
    worth = any(res[f"{w}m"]["all_three"] for w in HORIZONS)
    res["worth_stage_b"] = worth
    res["verdict"] = ("a regime difference worth a Stage B; a Stage B still needs its own pre-registration and the "
                      "owner's yes" if worth else
                      "idea 33 closes: no usable regime from public option positioning")
    return res


def analyse(con, n_perm: int = N_PERM) -> Dict:
    T, G, rets, meta = session_table(con)
    with_regime = T[T["regime"].notna() & T["usable"]]
    samples = {"primary": with_regime[with_regime["session"] >= BREAK_DATE],
               "before_break": with_regime[with_regime["session"] < BREAK_DATE],
               "full": with_regime}
    out = {k: describe(v, rets, n_perm) for k, v in samples.items()}
    extras = primary_extras(samples["primary"], rets, out["primary"], n_perm)
    out["primary"].update(extras)
    hv = G["h"].to_numpy(float) if len(G) else np.array([])
    hv = hv[np.isfinite(hv)]
    unusable = T.loc[~T["usable"], ["session", "bars"]]
    usable_T = T[T["usable"]]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "protocol": "docs/SCALP_RESEARCH.md Part AA (5a895e6) — Stage A, description only; no signal, no trade",
        "version": VERSION,
        "inputs": {**meta, "sessions_with_h": int(hv.size),
                   "sessions_with_regime": int(T["regime"].notna().sum()),
                   "usable_sessions": int(T["usable"].sum()),
                   "unusable_sessions": unusable.to_dict("records"),
                   "blocks_without_own_bar": {f"{w}m": int(usable_T[f"empty_blocks{w}"].sum()) if len(usable_T) else 0
                                              for w in HORIZONS}},
        "gamma": {"h_min": float(hv.min()) if hv.size else np.nan,
                  "h_median": float(np.median(hv)) if hv.size else np.nan,
                  "h_max": float(hv.max()) if hv.size else np.nan,
                  "h_share_below_0": float((hv < 0).mean()) if hv.size else np.nan,
                  "expiries_used": int(G["expiries_used"].sum()) if len(G) else 0,
                  "expiries_no_iv": int(G["expiries_no_iv"].sum()) if len(G) else 0,
                  "expiries_past": int(G["expiries_past"].sum()) if len(G) else 0,
                  "iv_strike_not_nearest": int(G["iv_strike_not_nearest"].sum()) if len(G) else 0},
        "samples": out,
        "decision": decide(out["primary"], extras),
        "assumptions": ["each group holds the market's strike and expiry mix",
                        "a group's share of all index options applies to NIFTY options",
                        "one implied volatility per expiry (flat smile), forward = spot, r = 0"],
        "rules": ["description only: nothing here becomes a signal, a filter or a trade",
                  "a Stage B would be a direction rule judged on the Part Z ledger with sessions recorded after its "
                  "commit; it needs its own pre-registration and the owner's yes",
                  "ATC, Part X, Part Z, the order-flow test and the UI are unchanged"],
        "per_date_gamma": G.to_dict("records"),
        "per_session": T.to_dict("records"),
    }


# ─── run / report ───────────────────────────────────────────────────────────────────────────────────────────────
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return round(float(o), 6) if np.isfinite(o) else None
    if o is None or (not isinstance(o, str) and pd.isna(o)):
        return None
    return o


def run(report: Path = REPORT, db: Path = DB_PATH, n_perm: int = N_PERM) -> Dict:
    if report.exists():
        raise FileExistsError(f"{report} exists: Part AA Stage A runs once")
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rep = analyse(con, n_perm)
    finally:
        con.close()
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(_clean(rep), indent=1), encoding="utf-8")
    return rep


def _f(v, fmt="{:+.3f}") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else fmt.format(v)


def print_summary(rep: Dict) -> None:
    rep = _clean(rep)
    i, g = rep["inputs"], rep["gamma"]
    print(f"Regime map (Part AA, Stage A), {rep['generated_at']} — {i['candle_sessions']} sessions "
          f"{i['first_session']} .. {i['last_session']}; usable {i['usable_sessions']}; with a regime "
          f"{i['sessions_with_regime']}")
    print(f"h (FII + Pro share of near-spot gamma): min {_f(g['h_min'])}  median {_f(g['h_median'])}  "
          f"max {_f(g['h_max'])}  share below 0 {_f(g['h_share_below_0'], '{:.3f}')}; expiries used "
          f"{g['expiries_used']}, no IV {g['expiries_no_iv']}")
    for name, smp in rep["samples"].items():
        print(f"\n{name}: {smp['sessions']} sessions {smp['first']} .. {smp['last']}  "
              f"(LESS_LONG {smp['less_long']}, MORE_LONG {smp['more_long']}; "
              f"TREND {smp['trend']}, RANGE {smp['range']})")
        for w in HORIZONS:
            k = f"{w}m"
            ga, nv = smp[k]["gamma"], smp[k]["naive"]
            holm_p = smp.get("p_holm", {}).get(k)
            print(f"  {k}: continuation LESS {_f(ga['mean_a'])}  MORE {_f(ga['mean_b'])}  delta {_f(ga['delta'])}  "
                  f"p {_f(ga['p'], '{:.4f}')}" + (f"  Holm p {_f(holm_p, '{:.4f}')}" if holm_p is not None else "") +
                  f"  | naive TREND-RANGE delta {_f(nv['delta'])}  p {_f(nv['p'], '{:.4f}')}")
        if "halves" in smp:
            for w in HORIZONS:
                k = f"{w}m"
                print(f"  {k} halves: older delta {_f(smp['halves'][k]['older']['delta'])}  "
                      f"newer delta {_f(smp['halves'][k]['newer']['delta'])}")
    d = rep["decision"]
    print("\nDecision: " + "; ".join(f"{w}m {d[f'{w}m']}" for w in HORIZONS))
    print(f"Verdict: {d['verdict']}")


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()):
            print("Refused: run Part AA after 15:45 on weekdays.")
            return 2
        if REPORT.exists():
            print(f"Refused: {REPORT} exists — Part AA Stage A runs once.")
            return 2
        print_summary(run(REPORT))
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("No Part AA report yet. Run after 15:45: python -m ml_pipeline.regime_map run")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
