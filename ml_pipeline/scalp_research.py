"""
Scalping research (stage 2 of the scalping validation) — NIFTY 50 CE/PE buying, research only.
=================================================================================================
Tests the hypotheses PRE-REGISTERED in docs/SCALP_RESEARCH.md (Part A, committed before any test) on REAL 1-minute
option premiums (option_candles) and, for H1–H3, on ~250 days of model-priced premiums. Nothing here registers a
strategy or produces live signals; results are written to models/scalp_research.json and shown on the Scalping page.

CLI: python -m ml_pipeline.scalp_research run
"""
import json
import logging
import sqlite3
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR, LOT_SIZE_NIFTY
from .option_backtest import expiry_table, pick_expiry
from .option_pricing import Pricer, SessionCalendar, ensure_vix_history, load_calibration, b76, tau
from .scalp_engine import charges, clean

logger = logging.getLogger("ScalpResearch")
OUT_PATH = MODELS_DIR / "scalp_research.json"
LOT = LOT_SIZE_NIFTY
STOP = 0.20
COOLDOWN = 15
MAX_PER_DAY = 4
HYP = {
    "H1": {"title": "Opening-range breakout", "hold": 15, "window": ("09:30", "11:00"), "max_day": 1},
    "H2": {"title": "Momentum burst (with move)", "hold": 10, "window": ("09:30", "14:45"), "max_day": MAX_PER_DAY},
    "H3": {"title": "Burst fade (against move)", "hold": 10, "window": ("09:30", "14:45"), "max_day": MAX_PER_DAY},
    "H4": {"title": "Option volume surge", "hold": 10, "window": ("09:30", "14:45"), "max_day": MAX_PER_DAY},
    "H5": {"title": "Opening long straddle 09:20-09:50", "hold": 30, "window": ("09:20", "09:20"), "max_day": 1},
}


def _ro():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)


def cost_pts(p_in: float, p_out: float) -> float:
    return charges(p_in, max(p_out, 0.05), LOT)["total"] / LOT


# ─── data ───────────────────────────────────────────────────────────────────
def load_index() -> Dict[date, pd.DataFrame]:
    c = _ro()
    df = pd.read_sql("SELECT timestamp, open, high, low, close FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE' "
                     "ORDER BY timestamp", c)
    c.close()
    df["ts"] = pd.to_datetime(df["timestamp"])
    df = df[(df.ts.dt.strftime("%H:%M") >= "09:15") & (df.ts.dt.strftime("%H:%M") <= "15:29")].drop_duplicates("ts")
    out = {}
    for d, g in df.groupby(df.ts.dt.date):
        if d.weekday() < 5 and len(g) >= 300:            # regular sessions only (special/short sessions excluded)
            g = g.set_index("ts").sort_index()
            g["atr"] = (g["high"] - g["low"]).rolling(14, min_periods=5).mean()
            g["ema9"] = g["close"].ewm(span=9, adjust=False).mean()
            g["ema21"] = g["close"].ewm(span=21, adjust=False).mean()
            out[d] = g
    return out


EXPIRY_MODE = "skip0"          # pre-registered; "available" = declared deviation D1


def chosen_expiry(d: date, table, avail: Optional[Dict[date, List[str]]] = None) -> Optional[date]:
    if EXPIRY_MODE == "available" and avail is not None:
        ex = sorted(date.fromisoformat(e) for e in avail.get(d, []) if date.fromisoformat(e) > d)
        return ex[0] if ex else None
    return pick_expiry(d, table, "skip0")


_AVAIL: Dict[date, List[str]] = {}


def load_options(days: List[date]) -> Dict[tuple, Dict[tuple, pd.DataFrame]]:
    """(day, expiry) -> {(strike, type): minute frame}, for the expiry each day trades."""
    table = expiry_table()
    c = _ro()
    q = pd.read_sql("SELECT timestamp, expiry, strike, optionType, open, close, volume FROM option_candles", c)
    c.close()
    q["ts"] = pd.to_datetime(q["timestamp"])
    q["day"] = q.ts.dt.date
    cnt = q.groupby(["day", "expiry"]).size()
    _AVAIL.clear()
    for (d, e), n in cnt.items():
        if n >= 2000:
            _AVAIL.setdefault(d, []).append(e)
    want = {d: chosen_expiry(d, table, _AVAIL) for d in days}
    out = {}
    for d in days:
        e = want[d]
        if e is None:
            continue
        g = q[(q.day == d) & (q.expiry == str(e))]
        if g.empty:
            continue
        out[(d, e)] = {(float(k), t): x.set_index("ts").sort_index()[["open", "close", "volume"]]
                       for (k, t), x in g.groupby(["strike", "optionType"])}
    return out


# ─── signals (index minute i closes -> entry at minute i+1 open) ────────────
def signals_index(name: str, g: pd.DataFrame) -> List[tuple]:
    """Return candidate (minute_ts, side) in time order for H1–H3 (position rules applied later)."""
    hm = g.index.strftime("%H:%M")
    c, atr = g["close"].to_numpy(float), g["atr"].to_numpy(float)
    e9, e21 = g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    w0, w1 = HYP[name]["window"]
    out = []
    if name == "H1":
        orng = g[(hm >= "09:15") & (hm <= "09:29")]
        if len(orng) < 10:
            return []
        hi, lo = orng["high"].max(), orng["low"].min()
        for i in range(len(g)):
            if w0 <= hm[i] <= w1:
                if c[i] > hi:
                    return [(g.index[i], "CE")]
                if c[i] < lo:
                    return [(g.index[i], "PE")]
        return []
    for i in range(3, len(g)):
        if not (w0 <= hm[i] <= w1) or not np.isfinite(atr[i]) or atr[i] <= 0:
            continue
        r3 = c[i] - c[i - 3]
        if abs(r3) < 2.0 * atr[i]:
            continue
        up = r3 > 0
        if name == "H2":
            if (e9[i] > e21[i]) != up:
                continue
            out.append((g.index[i], "CE" if up else "PE"))
        elif name == "H3":
            out.append((g.index[i], "PE" if up else "CE"))
    return out


def signals_h4(g: pd.DataFrame, opts: Dict[tuple, pd.DataFrame]) -> List[tuple]:
    hm = g.index.strftime("%H:%M")
    out = []
    for i in range(21, len(g)):
        if not ("09:30" <= hm[i] <= "14:45"):
            continue
        t = g.index[i]
        K = round(g["close"].iloc[i] / 50.0) * 50.0
        hits = []
        for side in ("CE", "PE"):
            s = opts.get((K, side))
            if s is None or t not in s.index:
                continue
            j = s.index.get_loc(t)
            if j < 21:
                continue
            v, med = s["volume"].iloc[j], s["volume"].iloc[j - 20:j].median()
            c0, c1 = s["close"].iloc[j - 1], s["close"].iloc[j]
            if med > 0 and v >= 3 * med and c0 > 0 and c1 / c0 - 1 >= 0.03:
                hits.append(side)
        if len(hits) == 1:                      # both surging at once = ambiguous -> skip
            out.append((t, hits[0]))
    return out


# ─── pricing a trade on REAL premiums ───────────────────────────────────────
def real_trade(g: pd.DataFrame, opts: Dict[tuple, pd.DataFrame], t_sig, side: str, hold: int, hs: float,
               stop: Optional[float] = STOP, K: Optional[float] = None, target: Optional[float] = None) -> Optional[dict]:
    K = K if K is not None else round(float(g.loc[t_sig, "close"]) / 50.0) * 50.0
    s = opts.get((K, side))
    if s is None:
        return None
    t0 = t_sig + timedelta(minutes=1)
    grid = pd.date_range(t0, t0 + timedelta(minutes=hold - 1), freq="1min")
    last_ok = min(grid[-1], pd.Timestamp(t0.date()) + pd.Timedelta(hours=15, minutes=14))
    grid = grid[grid <= last_ok]
    if not len(grid) or t0 not in s.index or not np.isfinite(s.loc[t0, "open"]):
        return None
    path = s["close"].reindex(grid).ffill(limit=2)
    if path.isna().any():
        return None
    p0 = float(s.loc[t0, "open"])
    pc = path.to_numpy(float)
    ex, why = _exit_index(pc, p0, stop, target)
    p1 = float(pc[ex])
    buy, sell = p0 + hs, max(p1 - hs, 0.05)
    return {"t": t_sig, "side": side, "K": K, "p0": p0, "p1": p1, "why": why, "exit_t": grid[ex],
            "net": sell - buy - cost_pts(buy, sell), "mfe": float(pc[:ex + 1].max() - p0)}


def _exit_index(pc: np.ndarray, p0: float, stop: Optional[float], target: Optional[float]):
    """First of stop / target on 1-min closes, else the last bar (time exit)."""
    ex, why = len(pc) - 1, "time"
    if stop is not None:
        h = np.flatnonzero(pc <= p0 * (1 - stop))
        if len(h) and h[0] < ex:
            ex, why = int(h[0]), "stop"
    if target is not None:
        h = np.flatnonzero(pc >= p0 * (1 + target))
        if len(h) and h[0] < ex:
            ex, why = int(h[0]), "target"
    return ex, why


def run_rules(cands: List[tuple], price_fn, max_day: int) -> List[dict]:
    """One position at a time, 15-min cooldown after exit, max trades/day; price both sides for the permutation test."""
    out, busy_until, n = [], None, 0
    for t, side in cands:
        if n >= max_day or (busy_until is not None and t < busy_until):
            continue
        tr = price_fn(t, side)
        if tr is None:
            continue
        other = price_fn(t, "PE" if side == "CE" else "CE", K=tr["K"])
        tr["net_other"] = other["net"] if other else np.nan
        out.append(tr)
        busy_until = tr["exit_t"] + timedelta(minutes=COOLDOWN)
        n += 1
    return out


# ─── statistics ─────────────────────────────────────────────────────────────
def metrics(x, days, all_days) -> Dict:
    x = np.asarray(x, float)
    if len(x) == 0:
        return {"n": 0}
    days = np.asarray(days)
    half = sorted(all_days)[len(all_days) // 2]
    w, l = x[x > 0], x[x <= 0]
    eq = np.cumsum(x) * LOT
    h1, h2 = x[days < half], x[days >= half]
    return {"n": int(len(x)), "win_pct": round(100 * len(w) / len(x), 1), "exp_pts": round(float(x.mean()), 2),
            "rs_per_lot": round(float(x.mean()) * LOT), "pf": round(float(w.sum() / -l.sum()), 2) if l.sum() < 0 else None,
            "median_pts": round(float(np.median(x)), 2), "total_rs_lot": round(float(x.sum()) * LOT),
            "maxdd_rs_lot": round(float(np.max(np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]))),
            "H1_exp": round(float(h1.mean()), 2) if len(h1) else None, "H1_n": int(len(h1)),
            "H2_exp": round(float(h2.mean()), 2) if len(h2) else None, "H2_n": int(len(h2))}


def perm_side(trades: List[dict], n=5000, seed=11) -> Optional[float]:
    a = np.array([t["net"] for t in trades]); b = np.array([t["net_other"] for t in trades])
    ok = np.isfinite(b)
    if ok.sum() < 5:
        return None
    a, b = a[ok], b[ok]
    rng = np.random.default_rng(seed)
    pick = rng.random((n, len(a))) < 0.5
    sims = np.where(pick, a, b).mean(axis=1)
    return round(float(np.mean(sims >= a.mean())), 4)


def verdict(m_base: Dict, m_pess: Dict, p: Optional[float], model: Optional[Dict]) -> Dict:
    chk = {
        "exp>0 (hs 0.5)": m_base.get("n", 0) > 0 and m_base["exp_pts"] > 0,
        "exp>=0 (hs 1.0)": m_pess.get("n", 0) > 0 and m_pess["exp_pts"] >= 0,
        "PF>=1.2": (m_base.get("pf") or 0) >= 1.2,
        "both halves >0": (m_base.get("H1_exp") or -1) > 0 and (m_base.get("H2_exp") or -1) > 0,
        "beats random p<0.01": p is not None and p < 0.01,
    }
    n = m_base.get("n", 0)
    if n >= 200:
        chk["n>=200 real"] = True
    else:
        chk["n>=50 real + model n>=200, PF>=1.2"] = bool(n >= 50 and model and model.get("n", 0) >= 200
                                                         and model.get("exp_pts", -1) > 0 and (model.get("pf") or 0) >= 1.2)
    return {"checks": chk, "pass": all(chk.values())}


# ─── model-priced secondary test (H1–H3) ────────────────────────────────────
def model_trade_fn(g: pd.DataFrame, d: date, pr: Pricer, table, hold: int, hs: float,
                   stop: Optional[float] = STOP, target: Optional[float] = None):
    e = pick_expiry(d, table, "skip0")
    if e is None:
        return None
    dte = pr.cal.sessions_between(d, e)
    carry = pr.c.get("carry_annual", 0.067)
    fwd = np.exp(carry * max((e - d).days, 0) / 365.0)

    def f(t_sig, side, K=None):
        K = K if K is not None else round(float(g.loc[t_sig, "close"]) / 50.0) * 50.0
        t0 = t_sig + timedelta(minutes=1)
        if t0 not in g.index:
            return None
        cp = 1 if side == "CE" else -1
        iv = pr.iv(d, max(dte, 1), 0, side)
        grid = g.loc[t0: t0 + timedelta(minutes=hold - 1)]
        grid = grid[grid.index.strftime("%H:%M") <= "15:14"]
        if not len(grid):
            return None
        p0 = float(b76(float(g.loc[t0, "open"]) * fwd, K, tau(t0.to_pydatetime(), e, pr.cal, pr.s), iv, cp))
        T = np.array([tau((x + timedelta(minutes=1)).to_pydatetime(), e, pr.cal, pr.s) for x in grid.index])
        pc = b76(grid["close"].to_numpy(float) * fwd, K, np.maximum(T, 1e-8), iv, cp)
        ex, why = _exit_index(pc, p0, stop, target)
        buy, sell = p0 + hs, max(float(pc[ex]) - hs, 0.05)
        return {"t": t_sig, "side": side, "K": K, "net": sell - buy - cost_pts(buy, sell), "exit_t": grid.index[ex],
                "why": why, "p0": p0, "p1": float(pc[ex])}
    return f


# ─── main ───────────────────────────────────────────────────────────────────
def run(mode: str = "skip0") -> Dict:
    global EXPIRY_MODE
    EXPIRY_MODE = mode
    idx = load_index()
    c = _ro()
    real_days = sorted(date.fromisoformat(r[0]) for r in c.execute(
        "SELECT DISTINCT substr(timestamp,1,10) FROM option_candles").fetchall())
    c.close()
    real_days = [d for d in real_days if d in idx]
    opts_all = load_options(real_days)
    table = expiry_table()
    days_ok = [d for d in real_days if (d, chosen_expiry(d, table, _AVAIL)) in opts_all]
    res = {"generated_at": datetime.now().isoformat(timespec="seconds"), "preregistration": "docs/SCALP_RESEARCH.md Part A", "expiry_mode": mode,
           "real_days": [str(days_ok[0]), str(days_ok[-1])] if days_ok else None, "n_real_days": len(days_ok),
           "days_without_contract_data": [str(d) for d in real_days if d not in days_ok], "hypotheses": {}}

    def collect(name, hs, hold=None, stop=STOP):
        hold = hold or HYP[name]["hold"]
        trades, dropped = [], 0
        for d in days_ok:
            g = idx[d]
            opts = opts_all[(d, chosen_expiry(d, table, _AVAIL))]
            cands = signals_h4(g, opts) if name == "H4" else signals_index(name, g)
            fn = lambda t, s, K=None: real_trade(g, opts, t, s, hold, hs, stop, K)
            tr = run_rules(cands, fn, HYP[name]["max_day"])
            dropped += max(0, min(len(cands), HYP[name]["max_day"]) - len(tr)) if name == "H1" else 0
            for x in tr:
                x["day"] = d
            trades += tr
        return trades, dropped

    for name in ("H1", "H2", "H3", "H4"):
        tb, dropped = collect(name, 0.5)
        tp, _ = collect(name, 1.0)
        mb = metrics([t["net"] for t in tb], [t["day"] for t in tb], days_ok)
        mp = metrics([t["net"] for t in tp], [t["day"] for t in tp], days_ok)
        p = perm_side(tb)
        sens = {}
        for h in (5, 10, 15, 20, 30):
            ts_, _ = collect(name, 0.5, hold=h)
            sens[f"{h}min"] = metrics([t["net"] for t in ts_], [t["day"] for t in ts_], days_ok).get("exp_pts")
        ns, _ = collect(name, 0.5, stop=None)
        model = None
        if name in ("H1", "H2", "H3") and mode == "skip0":
            pr = Pricer(load_calibration(), SessionCalendar(), ensure_vix_history())
            mt = []
            for d, g in idx.items():
                fn = model_trade_fn(g, d, pr, table, HYP[name]["hold"], 0.5)
                if fn is None:
                    continue
                for x in run_rules(signals_index(name, g), fn, HYP[name]["max_day"]):
                    x["day"] = d
                    mt.append(x)
            model = metrics([t["net"] for t in mt], [t["day"] for t in mt], sorted(idx))
            model["days"] = len(idx)
            model["perm_p"] = perm_side(mt)
        res["hypotheses"][name] = {
            **HYP[name], "real": mb, "real_pessimistic_hs1": mp, "perm_p_side": p, "stops_hit_pct":
                round(100 * np.mean([t["why"] == "stop" for t in tb]), 1) if tb else None,
            "no_stop_exp_pts": metrics([t["net"] for t in ns], [t["day"] for t in ns], days_ok).get("exp_pts"),
            "hold_sensitivity_exp_pts (info only)": sens, "model_250d": model,
            "verdict": verdict(mb, mp, p, model),
            "trades": [{"day": str(t["day"]), "time": t["t"].strftime("%H:%M"), "side": t["side"], "K": t["K"],
                        "in": round(t["p0"], 2), "out": round(t["p1"], 2), "why": t["why"], "net": round(t["net"], 2)}
                       for t in tb]}
        logger.info("%s: %s", name, mb)

    # H5 — opening straddle (both legs), permutation = random entry time
    def straddle(d, t_sig, hs, hold=30):
        g = idx[d]; opts = opts_all[(d, chosen_expiry(d, table, _AVAIL))]
        if t_sig not in g.index:
            return None
        K = round(float(g.loc[t_sig, "close"]) / 50.0) * 50.0
        a = real_trade(g, opts, t_sig, "CE", hold, hs, None, K)
        b = real_trade(g, opts, t_sig, "PE", hold, hs, None, K)
        return a["net"] + b["net"] if a and b else None

    for_hs = {}
    for hs in (0.5, 1.0):
        xs, ds = [], []
        for d in days_ok:
            t_sig = pd.Timestamp(datetime.combine(d, datetime.min.time())) + pd.Timedelta(hours=9, minutes=19)
            v = straddle(d, t_sig, hs)
            if v is not None:
                xs.append(v); ds.append(d)
        for_hs[hs] = (xs, ds)
    rng = np.random.default_rng(5)
    rand_means = []
    for _ in range(300):
        vals = []
        for d in days_ok:
            m = int(rng.integers(15, 315))                  # 09:30 .. 14:30 start
            t_sig = pd.Timestamp(datetime.combine(d, datetime.min.time())) + pd.Timedelta(hours=9, minutes=15 + m)
            v = straddle(d, t_sig, 0.5)
            if v is not None:
                vals.append(v)
        if vals:
            rand_means.append(np.mean(vals))
    mb = metrics(*for_hs[0.5], days_ok); mp = metrics(*for_hs[1.0], days_ok)
    p5 = round(float(np.mean(np.array(rand_means) >= mb["exp_pts"])), 4) if rand_means and mb.get("n") else None
    res["hypotheses"]["H5"] = {**HYP["H5"], "real": mb, "real_pessimistic_hs1": mp, "perm_p_time": p5,
                               "random_time_straddle_exp_pts": round(float(np.mean(rand_means)), 2) if rand_means else None,
                               "verdict": verdict(mb, mp, p5, None), "note": "per straddle (CE + PE), points per unit"}

    # R — random baseline (same mechanics), 200 repetitions of up to 4 random trades/day
    rnd = []
    for rep in range(200):
        r = np.random.default_rng(1000 + rep)
        vals = []
        for d in days_ok:
            g = idx[d]; opts = opts_all[(d, chosen_expiry(d, table, _AVAIL))]
            mins = sorted(r.choice(np.arange(15, 331), 4, replace=False))
            for m in mins:
                t = pd.Timestamp(datetime.combine(d, datetime.min.time())) + pd.Timedelta(hours=9, minutes=15 + int(m))
                if t in g.index:
                    tr = real_trade(g, opts, t, "CE" if r.random() < 0.5 else "PE", 10, 0.5)
                    if tr:
                        vals.append(tr["net"])
        rnd.append(np.mean(vals) if vals else np.nan)
    res["random_baseline"] = {"exp_pts_mean": round(float(np.nanmean(rnd)), 2),
                              "exp_pts_5_95": [round(float(np.nanpercentile(rnd, 5)), 2), round(float(np.nanpercentile(rnd, 95)), 2)],
                              "note": "random minute 09:30-14:45, random side, 10-min hold, -20% stop, half-spread 0.5"}
    res["passed"] = [k for k, v in res["hypotheses"].items() if v["verdict"]["pass"]]
    res = json.loads(json.dumps(clean(res), default=str))
    (OUT_PATH if mode == "skip0" else OUT_PATH.with_name("scalp_research_D1.json")).write_text(json.dumps(res, indent=1))
    return res


# --- round 2 (pre-registered in docs/SCALP_RESEARCH.md Part C) ---------------
R2_WINDOW = ("09:30", "14:40")
R2_HOLD = 30
R2_EXITS = {"A": {"stop": 0.20, "target": None}, "B": {"stop": 0.20, "target": 0.20}}
R2_EXCLUDE = (date(2026, 10, 9), date(2026, 11, 23))
RV_IV_MIN = 0.6


def realised_vol_path(closes: np.ndarray) -> np.ndarray:
    """Annualised realised vol of today's 1-min log returns up to and including each minute (NaN before 10 returns)."""
    r = np.diff(np.log(np.asarray(closes, float)), prepend=np.nan)
    r2 = np.nan_to_num(r ** 2)
    n = np.arange(len(r))
    with np.errstate(invalid="ignore", divide="ignore"):
        rv = np.sqrt(np.cumsum(r2) / np.maximum(n, 1)) * np.sqrt(375 * 252)
    rv[n < 10] = np.nan
    return rv


def r2_trigger(c: np.ndarray, atr: np.ndarray, e9: np.ndarray, e21: np.ndarray, rv: Optional[np.ndarray],
               iv: Optional[float], i: int) -> Optional[str]:
    """Shared by backtest and live engine. Uses only minutes <= i. Returns 'CE' / 'PE' / None."""
    if i < 3 or not np.isfinite(atr[i]) or atr[i] <= 0:
        return None
    r3 = c[i] - c[i - 3]
    if abs(r3) < 2.0 * atr[i]:
        return None
    up = r3 > 0
    if (e9[i] > e21[i]) != up:
        return None
    if rv is not None and not (iv and np.isfinite(rv[i]) and rv[i] / iv >= RV_IV_MIN):
        return None
    return "CE" if up else "PE"


def signals_r2(g: pd.DataFrame, iv: Optional[float], use_rv: bool) -> List[tuple]:
    hm = g.index.strftime("%H:%M")
    c, atr = g["close"].to_numpy(float), g["atr"].to_numpy(float)
    e9, e21 = g["ema9"].to_numpy(float), g["ema21"].to_numpy(float)
    rv = realised_vol_path(c) if use_rv else None
    out = []
    for i in range(3, len(g)):
        if not (R2_WINDOW[0] <= hm[i] <= R2_WINDOW[1]):
            continue
        sd = r2_trigger(c, atr, e9, e21, rv, iv, i)
        if sd:
            out.append((g.index[i], sd))
    return out


def run_round2() -> Dict:
    global EXPIRY_MODE
    idx = load_index()
    table = expiry_table()
    pr = Pricer(load_calibration(), SessionCalendar(), ensure_vix_history())
    oos = [d for d in sorted(idx) if not (R2_EXCLUDE[0] <= d <= R2_EXCLUDE[1])]
    res = {"generated_at": datetime.now().isoformat(timespec="seconds"), "preregistration": "docs/SCALP_RESEARCH.md Part C",
           "oos_days": [str(oos[0]), str(oos[-1])], "n_oos_days": len(oos), "variants": {}}
    ivs = {}
    for d in idx:
        e = pick_expiry(d, table, "skip0")
        ivs[d] = pr.iv(d, max(pr.cal.sessions_between(d, e), 1), 0, "CE") if e else None

    real_sets = {}
    for mode in ("skip0", "available"):
        EXPIRY_MODE = mode
        c = _ro()
        rd = sorted(date.fromisoformat(r[0]) for r in c.execute(
            "SELECT DISTINCT substr(timestamp,1,10) FROM option_candles").fetchall())
        c.close()
        rd = [d for d in rd if d in idx]
        oa = load_options(rd)
        real_sets[mode] = ([d for d in rd if (d, chosen_expiry(d, table, _AVAIL)) in oa], oa, dict(_AVAIL))

    for hyp, use_rv in (("H6", False), ("H7", True)):
        for ex, xk in R2_EXITS.items():
            name = hyp + ex
            out = {}
            for hs in (0.5, 1.0):
                trades = []
                for d in oos:
                    g = idx[d]
                    fn = model_trade_fn(g, d, pr, table, R2_HOLD, hs, xk["stop"], xk["target"])
                    if fn is None:
                        continue
                    for x in run_rules(signals_r2(g, ivs[d], use_rv), fn, MAX_PER_DAY):
                        x["day"] = d
                        trades.append(x)
                out[hs] = trades
            tb = out[0.5]
            mb = metrics([t["net"] for t in tb], [t["day"] for t in tb], oos)
            mp = metrics([t["net"] for t in out[1.0]], [t["day"] for t in out[1.0]], oos)
            p = perm_side(tb)
            why = pd.Series([t["why"] for t in tb]).value_counts().to_dict() if tb else {}
            side = {sd: metrics([t["net"] for t in tb if t["side"] == sd], [t["day"] for t in tb if t["side"] == sd], oos)
                    for sd in ("CE", "PE")}
            real = {}
            for mode, (days_ok, oa, avail) in real_sets.items():
                EXPIRY_MODE = mode
                _AVAIL.clear()
                _AVAIL.update(avail)
                rt = []
                for d in days_ok:
                    g = idx[d]
                    opts = oa[(d, chosen_expiry(d, table, _AVAIL))]
                    fn = lambda t, sd, K=None, g=g, opts=opts: real_trade(g, opts, t, sd, R2_HOLD, 0.5, xk["stop"], K, xk["target"])
                    for x in run_rules(signals_r2(g, ivs[d], use_rv), fn, MAX_PER_DAY):
                        x["day"] = d
                        rt.append(x)
                real[mode] = metrics([t["net"] for t in rt], [t["day"] for t in rt], days_ok)
                real[mode]["days"] = len(days_ok)
            chk = {"exp>0 (hs 0.5)": mb.get("n", 0) > 0 and mb["exp_pts"] > 0,
                   "exp>=0 (hs 1.0)": mp.get("n", 0) > 0 and mp["exp_pts"] >= 0,
                   "PF>=1.2": (mb.get("pf") or 0) >= 1.2,
                   "both halves >0": (mb.get("H1_exp") or -1) > 0 and (mb.get("H2_exp") or -1) > 0,
                   "beats random p<0.0125": p is not None and p < 0.0125,
                   "n>=200": mb.get("n", 0) >= 200,
                   "real D1 exp>0": (real["available"].get("exp_pts") or -1) > 0}
            res["variants"][name] = {"hyp": hyp, "exit": ex, "rv_filter": use_rv, "hold": R2_HOLD, **xk,
                                     "model_oos": mb, "model_oos_hs1": mp, "perm_p_side": p, "exit_reasons": why,
                                     "by_side": side, "real_weekly_5d": real["skip0"], "real_D1": real["available"],
                                     "checks": chk, "pass": all(chk.values())}
            logger.info("%s %s pass=%s", name, mb, all(chk.values()))
    passed = [k for k, v in res["variants"].items() if v["pass"]]
    res["passed"] = passed
    res["selected"] = max(passed, key=lambda k: res["variants"][k]["model_oos_hs1"]["exp_pts"]) if passed else None
    EXPIRY_MODE = "skip0"
    OUT_PATH.with_name("scalp_research_round2.json").write_text(json.dumps(clean(res), indent=1, default=str))
    return res


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] == ["round2"]:
        r = run_round2()
        for k, v in r["variants"].items():
            print(k, "OOS:", v["model_oos"], "| hs1:", v["model_oos_hs1"].get("exp_pts"), "| p:", v["perm_p_side"],
                  "| exits:", v["exit_reasons"], "| CE/PE:", v["by_side"]["CE"].get("exp_pts"), v["by_side"]["PE"].get("exp_pts"),
                  "| real5:", v["real_weekly_5d"].get("n"), v["real_weekly_5d"].get("exp_pts"),
                  "| D1:", v["real_D1"].get("n"), v["real_D1"].get("exp_pts"), v["real_D1"].get("pf"),
                  "| PASS" if v["pass"] else "| FAIL", [c for c, ok in v["checks"].items() if not ok])
        print("passed:", r["passed"], "selected:", r["selected"], "oos days:", r["n_oos_days"], r["oos_days"])
    elif (sys.argv[1] if len(sys.argv) > 1 else "run") in ("run", "d1"):
        r = run("available" if sys.argv[1:] == ["d1"] else "skip0")
        print(json.dumps({k: v for k, v in r.items() if k != "hypotheses"}, indent=1))
        for k, v in r["hypotheses"].items():
            print(k, v["title"], "| real:", v["real"], "| pess:", v["real_pessimistic_hs1"].get("exp_pts"),
                  "| p:", v.get("perm_p_side", v.get("perm_p_time")), "| model:", v.get("model_250d"),
                  "| PASS" if v["verdict"]["pass"] else "| FAIL", v["verdict"]["checks"])
