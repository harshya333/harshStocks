"""
Order-flow features + labels + walk-forward model for ATM NIFTY scalping (research; protocol pre-registered in
docs/SCALP_RESEARCH.md Parts I + K — do not change features, labels, hyper-parameters or the threshold after seeing results).
====================================================================================================================
Input : data/flow_1s/YYYY-MM-DD.csv.gz  (per-second tick snapshots written by flow_recorder.record_second)
Output: data/flow_features/YYYY-MM-DD.pkl  (labels y10/y15/y20 + y8/y5 — Part L; one row per decision: CE / PE at ATM and ATM ±1, ±2 every 5 s, 09:20–15:00;
        training uses all five strikes, testing / trading ATM only — Part K2)
        ml_pipeline/models/orderflow_model_report.json  (walk-forward result, or the data-sufficiency status)
Nothing here produces live signals or orders. Futures data is an input only.

CLI: python -m ml_pipeline.orderflow_features build [YYYY-MM-DD] | train | status
"""
import json
import logging
import warnings
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT, MODELS_DIR, LOT_SIZE_NIFTY

logger = logging.getLogger("OrderFlow")
FLOW_DIR = PROJECT_ROOT / "data" / "flow_1s"
FEAT_DIR = PROJECT_ROOT / "data" / "flow_features"
REPORT = MODELS_DIR / "orderflow_model_report.json"

DECISION_EVERY_S = 5
DECISION_WINDOW = ("09:20:00", "15:00:00")
FILL_DELAY_S = 1
FFILL_LIMIT_S = 10
STOP_SLIP = 0.5
LABELS = {"y10": (10.0, 10.0, 300), "y15": (15.0, 15.0, 600), "y20": (20.0, 20.0, 900),
          "y8": (8.0, 8.0, 300), "y5": (5.0, 5.0, 120)}
PRIMARY = "y10"
THRESHOLD = 0.62
# Part L: three candidate exits, one model each. tf = target-first bar per look (n test sessions -> %)
CANDIDATES = {
    "y10": {"threshold": 0.62, "tf": {10: 62.0, 20: 61.0, 30: 59.0}},
    "y15": {"threshold": 0.59, "tf": {10: 59.0, 20: 58.0, 30: 56.0}},
    "y20": {"threshold": 0.575, "tf": {10: 57.5, 20: 56.5, 30: 54.5}},
}
COOLDOWN_S = 60
MAX_TRADES_SESSION = 10
MIN_TRAIN_SESSIONS = 5          # Part O1 (was 10)
MIN_TRAIN_HOURS = 2.0           # Part O2: partial sessions with >= 2 h of decisions may be used for TRAINING only
MIN_TEST_SESSIONS = 30
# Part K2: strikes (offset from ATM) used for TRAINING; testing / trading is ATM only (offset 0)
TRAIN_OFFSETS = (-2, -1, 0, 1, 2)
FEATURE_VERSION = 5             # Part P: + OFI / aggressor features; Part T: + stocks, VIX, vol demand, IV drift, 5-level OFI
# Part K1: fixed looks, each on the FIRST n walk-forward test sessions
LOOKS = {
    # exp_low_pct: percentile of the day-bootstrap expectancy that must be > 0 (Part L: Bonferroni over 3 candidates)
    10: {"name": "early-1 (10 test sessions)", "min_trades": 60, "pf": 1.5, "auc": 0.57, "auc_low": 0.52, "exp_low_pct": 0.5},
    20: {"name": "early-2 (20 test sessions)", "min_trades": 130, "pf": 1.35, "auc": 0.56, "auc_low": 0.51, "exp_low_pct": 0.5},
    30: {"name": "final (30 test sessions)", "min_trades": 200, "pf": 1.2, "auc": 0.55, "auc_low": 0.50, "exp_low_pct": 1.5},
}
FUTILITY_LOOK = 20
LGB_PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=200, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0, verbosity=-1, n_jobs=-1)
COLS = ["ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1", "bid_qty5", "ask_qty5", "tot_buy_qty", "tot_sell_qty",
        "volume", "oi"]
FEATURES = [
    "o_r5", "o_r15", "o_r30", "o_r60", "o_spread", "o_spread_pct", "o_imb1", "o_imb5", "o_imb1_avg30", "o_tbs",
    "o_tbs_d30", "o_tbs_d60", "o_vol10", "o_vol30", "o_vol60", "o_vol60_rel", "o_doi60", "o_doi300", "o_micro_dev",
    "f_r5", "f_r15", "f_r30", "f_r60", "f_imb1", "f_imb5", "f_tbs", "f_vol10", "f_vol30", "f_vol60", "f_doi300",
    "i_r5", "i_r15", "i_r60", "lead5", "lead15", "lag_res15", "lag_res60", "x_imb1", "x_r15",
    "secs_open", "dte", "prem", "side", "day_move", "day_range", "mny",
    # Part P: order-flow imbalance (Cont-Kukanov-Stoikov) + aggressor share
    "o_ofi5", "o_ofi15", "o_ofi60", "f_ofi5", "f_ofi15", "f_ofi60", "s_fofi15", "s_fofi60",
    "o_aggr30", "f_aggr30", "s_faggr30",
    # Part T: heavy stocks (equal weight), India VIX, CE+PE volatility demand, ATM IV drift, 5-level OFI (approximation)
    "s_hr5", "s_hr15", "s_hr60", "s_hlead15", "s_hofi15", "v_d60", "v_d300", "vd_aggr30", "vd_ofi15",
    "iv_atm", "iv_d900", "iv_dopen", "o_ofi5l15", "s_fofi5l15"]


def charges_per_unit(buy, sell, q: int = LOT_SIZE_NIFTY):
    buy, sell = np.asarray(buy, float), np.asarray(sell, float)
    exch = 0.0003503 * (buy + sell) * q
    sebi = 1e-6 * (buy + sell) * q
    return (40.0 + 0.001 * sell * q + exch + sebi + 0.18 * (40.0 + exch + sebi) + 0.00003 * buy * q) / q


# ─── loading ─────────────────────────────────────────────────────────────────
def sessions() -> List[str]:
    return sorted(p.name[:10] for p in FLOW_DIR.glob("*.csv.gz"))


def _second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


RAW_DTYPES = {"token": str, "expiry": str, "symbol": str}


def read_raw(src) -> pd.DataFrame:
    """Per-second rows from a file path or text buffer. The live engine (Part U) uses this same parser."""
    raw = pd.read_csv(src, dtype=RAW_DTYPES)
    raw["ts"] = pd.to_datetime(raw["ts"])
    return raw


def frames(raw: pd.DataFrame, grid: pd.DatetimeIndex) -> Dict:
    """Instrument frames on a 1-s grid (forward-filled at most FFILL_LIMIT_S)."""
    raw = raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    inst = {}
    for tok, g in raw.groupby("token"):
        meta = g.iloc[-1]
        frame = g.set_index("ts")[COLS].reindex(grid).ffill(limit=FFILL_LIMIT_S)
        inst[tok] = {"kind": meta["kind"], "strike": meta["strike"], "expiry": meta["expiry"], "f": frame}
    return inst


def load_day(day: str):
    grid = _second_grid(day)
    return grid, frames(read_raw(FLOW_DIR / f"{day}.csv.gz"), grid)


# ─── features ────────────────────────────────────────────────────────────────
def _diff(a: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(a, np.nan, dtype=float)
    out[k:] = a[k:] - a[:-k]
    return out


def _imb(b, a):
    with np.errstate(invalid="ignore", divide="ignore"):
        return (b - a) / (b + a)


def _ofi_aggr(f: pd.DataFrame, prefix: str) -> Dict[str, np.ndarray]:
    """Part P1. OFI (Cont, Kukanov & Stoikov) summed over 5/15/60 s, normalised by mean best-level depth over 300 s,
    and the 30-s aggressor share (volume signed by LTP vs the previous second's best bid/ask)."""
    b, a = f["best_bid"].to_numpy(float), f["best_ask"].to_numpy(float)
    qb, qa = f["bid_qty1"].to_numpy(float), f["ask_qty1"].to_numpy(float)
    b0, a0, qb0, qa0 = (np.r_[np.nan, x[:-1]] for x in (b, a, qb, qa))
    with np.errstate(invalid="ignore"):
        e = (np.where(b >= b0, qb, 0.0) - np.where(b <= b0, qb0, 0.0)
             - np.where(a <= a0, qa, 0.0) + np.where(a >= a0, qa0, 0.0))
    e[~(np.isfinite(b) & np.isfinite(a) & np.isfinite(b0) & np.isfinite(a0) & np.isfinite(qb) & np.isfinite(qa)
        & np.isfinite(qb0) & np.isfinite(qa0))] = np.nan
    depth = pd.Series((qb + qa) / 2).rolling(300, min_periods=30).mean().to_numpy()
    depth = np.where(depth > 0, depth, np.nan)
    es = pd.Series(e)
    out = {f"{prefix}_ofi{w}": es.rolling(w, min_periods=max(2, w // 2)).sum().to_numpy() / depth for w in (5, 15, 60)}
    ltp, vol = f["ltp"].to_numpy(float), f["volume"].to_numpy(float)
    dv = np.r_[np.nan, np.diff(vol)]
    dv = np.where(np.isfinite(dv) & (dv > 0), dv, 0.0)        # day-cumulative volume: ignore resets / gaps
    with np.errstate(invalid="ignore"):
        sign = np.where(ltp >= a0, 1.0, np.where(ltp <= b0, -1.0, 0.0))
    sv = pd.Series(sign * dv).rolling(30, min_periods=10).sum().to_numpy()
    tv = pd.Series(dv).rolling(30, min_periods=10).sum().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        out[f"{prefix}_aggr30"] = np.where(tv > 0, sv / tv, np.nan)
    return out


def _ofi5l15(f: pd.DataFrame) -> np.ndarray:
    """Part T5. Part P OFI with best prices but 5-level total quantities, 15-s sum / 300-s mean 5-level depth."""
    g = f.rename(columns={"bid_qty1": "_b1", "ask_qty1": "_a1"}).rename(columns={"bid_qty5": "bid_qty1",
                                                                                "ask_qty5": "ask_qty1"})
    return _ofi_aggr(g, "_")["__ofi15"]


def _mid(f: pd.DataFrame) -> np.ndarray:
    b, a = f["best_bid"].to_numpy(float), f["best_ask"].to_numpy(float)
    return np.where(np.isfinite(b) & np.isfinite(a) & (b > 0) & (a > 0), (b + a) / 2, f["ltp"].to_numpy(float))


def _nanmean(arrs: List[np.ndarray]) -> np.ndarray:
    if not arrs:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(np.vstack(arrs), axis=0)


def _stock_feats(inst: Dict, n: int) -> Dict[str, np.ndarray]:
    """Part T1: equal-weight heavy-stock returns (bps) over 5/15/60 s and mean per-stock 15-s OFI. NaN if no stocks."""
    eq = [v["f"] for v in inst.values() if v["kind"] == "EQ"]
    nan = np.full(n, np.nan)
    if not eq:
        return {"h_r5": nan, "h_r15": nan, "h_r60": nan, "h_ofi15": nan}
    mids = [_mid(f) for f in eq]
    out = {}
    for k in (5, 15, 60):
        rk = []
        for m in mids:
            r = np.full(n, np.nan)
            with np.errstate(invalid="ignore", divide="ignore"):
                r[k:] = 1e4 * (m[k:] / m[:-k] - 1)
            rk.append(r)
        out[f"h_r{k}"] = _nanmean(rk)
    out["h_ofi15"] = _nanmean([_ofi_aggr(f, "x")["x_ofi15"] for f in eq])
    return out


def _atm_iv(grid, ix, feats, expiry, decisions) -> Dict[int, float]:
    """Part T4: ATM IV (vol points) at each decision second; F from put-call parity, T to expiry 15:30 / 365 days."""
    from .option_pricing import implied_vol
    exp_close = pd.Timestamp(f"{expiry} 15:30:00")
    I, K, C, P, T = [], [], [], [], []
    for i in decisions:
        k = round(ix[i] / 50.0) * 50.0
        c, p = feats.get((k, "CE")), feats.get((k, "PE"))
        if c is None or p is None or not (np.isfinite(c["mid"][i]) and np.isfinite(p["mid"][i])):
            continue
        t = (exp_close - grid[i]).total_seconds() / (365 * 86400)
        if t <= 0:
            continue
        I.append(i); K.append(k); C.append(c["mid"][i]); P.append(p["mid"][i]); T.append(t)
    if not I:
        return {}
    K, C, P, T = map(np.asarray, (K, C, P, T))
    F = K + C - P
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        iv = 100 * np.nanmean(np.vstack([implied_vol(C, F, K, T, 1.0), implied_vol(P, F, K, T, -1.0)]), axis=0)
    return {i: float(v) for i, v in zip(I, iv)}


def _opt_feats(f: pd.DataFrame) -> Dict[str, np.ndarray]:
    bid, ask = f["best_bid"].to_numpy(float), f["best_ask"].to_numpy(float)
    mid = (bid + ask) / 2
    bq1, aq1 = f["bid_qty1"].to_numpy(float), f["ask_qty1"].to_numpy(float)
    imb1 = _imb(bq1, aq1)
    tbs = _imb(f["tot_buy_qty"].to_numpy(float), f["tot_sell_qty"].to_numpy(float))
    vol = f["volume"].to_numpy(float)
    vol60 = _diff(vol, 60)
    vol60_avg = pd.Series(vol60).rolling(900, min_periods=120).mean().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        micro = (ask * bq1 + bid * aq1) / (bq1 + aq1)
    return {"mid": mid, "bid": bid, "ask": ask, "o_r5": _diff(mid, 5), "o_r15": _diff(mid, 15), "o_r30": _diff(mid, 30),
            "o_r60": _diff(mid, 60), "o_spread": ask - bid, "o_spread_pct": (ask - bid) / mid * 100, "o_imb1": imb1,
            "o_imb5": _imb(f["bid_qty5"].to_numpy(float), f["ask_qty5"].to_numpy(float)),
            "o_imb1_avg30": pd.Series(imb1).rolling(30, min_periods=10).mean().to_numpy(), "o_tbs": tbs,
            "o_tbs_d30": _diff(tbs, 30), "o_tbs_d60": _diff(tbs, 60), "o_vol10": _diff(vol, 10), "o_vol30": _diff(vol, 30),
            "o_vol60": vol60, "o_vol60_rel": vol60 / np.where(vol60_avg > 0, vol60_avg, np.nan),
            "o_doi60": _diff(f["oi"].to_numpy(float), 60), "o_doi300": _diff(f["oi"].to_numpy(float), 300),
            "o_micro_dev": micro - mid, **_ofi_aggr(f, "o"), "o_ofi5l15": _ofi5l15(f)}


def _labels(bid: np.ndarray, ask: np.ndarray, i: int) -> Dict[str, float]:
    """Entry at ask[i+1]; target/stop judged on bid. Returns y, net, exit offset for each label set."""
    out = {}
    e = i + FILL_DELAY_S
    if e >= len(ask) or not np.isfinite(ask[e]) or ask[e] <= 0:
        return {f"{k}{s}": np.nan for k in LABELS for s in ("", "_net", "_exit_s")}
    ea = ask[e]
    for name, (T, S, N) in LABELS.items():
        path = bid[e:e + N + 1]
        if len(path) < N + 1 or np.isnan(path).any():
            out.update({name: np.nan, f"{name}_net": np.nan, f"{name}_exit_s": np.nan})
            continue
        ht = np.flatnonzero(path >= ea + T)
        hs = np.flatnonzero(path <= ea - S)
        t_i = ht[0] if len(ht) else 10 ** 9
        s_i = hs[0] if len(hs) else 10 ** 9
        if t_i < s_i:
            y, px, k = 1, path[t_i], t_i
        elif s_i < 10 ** 9:
            y, px, k = 0, path[s_i] - STOP_SLIP, s_i
        else:
            y, px, k = 0, path[-1], N
        px = max(px, 0.05)
        out.update({name: y, f"{name}_net": float(px - ea - charges_per_unit(ea, px)), f"{name}_exit_s": int(k + FILL_DELAY_S)})
    return out


def build_day(day: str, save: bool = True) -> pd.DataFrame:
    grid, inst = load_day(day)
    D = rows_for(day, grid, inst)
    if len(D):
        D["fv"] = FEATURE_VERSION
    if save and len(D):
        FEAT_DIR.mkdir(parents=True, exist_ok=True)
        D.to_pickle(FEAT_DIR / f"{day}.pkl")
    logger.info("%s: %d decision rows (%d labelled)", day, len(D), int(D[PRIMARY].notna().sum()) if len(D) else 0)
    return D


def day_state(grid: pd.DatetimeIndex, inst: Dict, day: str) -> Optional[Dict]:
    """Session values at the last second of `grid` (grid must start at 09:15:00): open, running high/low and the
    first finite ATM IV at or after 09:20. Used by the live engine (Part U); equal to what the full-day build uses."""
    return rows_for(day, grid, inst, labels=False, want_state=True)


def rows_for(day: str, grid: pd.DatetimeIndex, inst: Dict, only_last: bool = False, labels: bool = True,
             offsets=TRAIN_OFFSETS, state: Optional[Dict] = None, want_state: bool = False):
    """Decision rows. Full-day build: grid = 09:15:00-15:30:00 (the reference). Live (Part U): grid = a trailing
    window ending now, only_last=True, state = session values from day_state(); the last second's features are then
    identical to the full-day build's."""
    off_s = int((grid[0] - pd.Timestamp(f"{day} 09:15:00")).total_seconds())
    empty = None if want_state else pd.DataFrame()
    idx = next((v for v in inst.values() if v["kind"] == "IDX"), None)
    fut = next((v for v in inst.values() if v["kind"] == "FUT"), None)
    if idx is None or fut is None:
        if not only_last:
            logger.warning("%s: index or future missing", day)
        return empty
    ix = idx["f"]["ltp"].to_numpy(float)
    fb, fa = fut["f"]["best_bid"].to_numpy(float), fut["f"]["best_ask"].to_numpy(float)
    fm = np.where(np.isfinite(fb) & np.isfinite(fa), (fb + fa) / 2, fut["f"]["ltp"].to_numpy(float))
    fv = fut["f"]["volume"].to_numpy(float)
    F = {"f_r5": _diff(fm, 5), "f_r15": _diff(fm, 15), "f_r30": _diff(fm, 30), "f_r60": _diff(fm, 60),
         "f_imb1": _imb(fut["f"]["bid_qty1"].to_numpy(float), fut["f"]["ask_qty1"].to_numpy(float)),
         "f_imb5": _imb(fut["f"]["bid_qty5"].to_numpy(float), fut["f"]["ask_qty5"].to_numpy(float)),
         "f_tbs": _imb(fut["f"]["tot_buy_qty"].to_numpy(float), fut["f"]["tot_sell_qty"].to_numpy(float)),
         "f_vol10": _diff(fv, 10), "f_vol30": _diff(fv, 30), "f_vol60": _diff(fv, 60),
         "f_doi300": _diff(fut["f"]["oi"].to_numpy(float), 300),
         "i_r5": _diff(ix, 5), "i_r15": _diff(ix, 15), "i_r60": _diff(ix, 60)}
    F.update(_ofi_aggr(fut["f"], "f"))                      # Part P1: f_ofi5/15/60, f_aggr30
    F["lead5"], F["lead15"] = F["f_r5"] - F["i_r5"], F["f_r15"] - F["i_r15"]
    # Part T: stocks, VIX, future 5-level OFI (kept out of F so they are added only in their defined forms)
    n = len(grid)
    H = _stock_feats(inst, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        h_lead15 = H["h_r15"] - 1e4 * F["f_r15"] / fm
    vix = next((v for v in inst.values() if v["kind"] == "VIX"), None)
    vx = vix["f"]["ltp"].to_numpy(float) if vix is not None else np.full(n, np.nan)
    v_d60, v_d300 = _diff(vx, 60), _diff(vx, 300)
    f_ofi5l15 = _ofi5l15(fut["f"])
    if state is None:
        first = np.flatnonzero(np.isfinite(ix))
        if not len(first):
            return empty
        open_px = ix[first[0]]
        run_hi = pd.Series(ix).cummax().to_numpy()
        run_lo = pd.Series(ix).cummin().to_numpy()
    else:
        open_px = state["open_px"]
        run_hi = pd.Series(np.r_[state["hi"], ix]).cummax().to_numpy()[1:]
        run_lo = pd.Series(np.r_[state["lo"], ix]).cummin().to_numpy()[1:]
    # options of the nearest expiry (including expiry day)
    opts = {k: v for k, v in inst.items() if v["kind"] in ("CE", "PE") and isinstance(v["expiry"], str) and v["expiry"] >= day}
    if not opts:
        return empty
    expiry = min(v["expiry"] for v in opts.values())
    book = {(float(v["strike"]), v["kind"]): v for v in opts.values() if v["expiry"] == expiry}
    feats = {key: _opt_feats(v["f"]) for key, v in book.items()}
    dte = (date.fromisoformat(expiry) - date.fromisoformat(day)).days
    hms = grid.strftime("%H:%M:%S")
    decisions = [i for i in range((-off_s) % DECISION_EVERY_S, len(grid), DECISION_EVERY_S)
                 if DECISION_WINDOW[0] <= hms[i] <= DECISION_WINDOW[1] and np.isfinite(ix[i])]
    if want_state:
        iv = _atm_iv(grid, ix, feats, expiry, decisions)
        iv_open = next((iv[i] for i in decisions if hms[i] >= "09:20:00" and np.isfinite(iv.get(i, np.nan))), np.nan)
        fin = ix[np.isfinite(ix)]
        return {"open_px": float(open_px), "hi": float(fin.max()), "lo": float(fin.min()),
                "iv_open": float(iv_open), "until": grid[-1]}
    if only_last:
        last = len(grid) - 1
        decisions = [i for i in decisions if i == last]
        dset = set(range((-off_s) % DECISION_EVERY_S, len(grid), DECISION_EVERY_S))
        need = decisions + [i - 900 for i in decisions if (i - 900) in dset
                            and DECISION_WINDOW[0] <= hms[i - 900] <= DECISION_WINDOW[1] and np.isfinite(ix[i - 900])]
        iv = _atm_iv(grid, ix, feats, expiry, need)
    else:
        iv = _atm_iv(grid, ix, feats, expiry, decisions)
    if state is None:
        iv_open = next((iv[i] for i in decisions if hms[i] >= "09:20:00" and np.isfinite(iv.get(i, np.nan))), np.nan)
    else:
        iv_open = state["iv_open"]
        if not np.isfinite(iv_open):        # the session's first finite IV at/after 09:20 may be this decision
            iv_open = next((iv[i] for i in decisions if hms[i] >= "09:20:00" and np.isfinite(iv.get(i, np.nan))), np.nan)
    rows = []
    for i in decisions:
        atm = round(ix[i] / 50.0) * 50.0
        near = [feats[(atm + 50.0 * o, sd)] for o in TRAIN_OFFSETS for sd in ("CE", "PE") if (atm + 50.0 * o, sd) in feats]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            vd_aggr30 = float(np.nanmean([o["o_aggr30"][i] for o in near])) if near else np.nan
            vd_ofi15 = float(np.nanmean([o["o_ofi15"][i] for o in near])) if near else np.nan
        iv_i = iv.get(i, np.nan)
        j = i - 900
        iv_d900 = iv_i - iv[j] if j in iv else np.nan
        tfeat = {"v_d60": v_d60[i], "v_d300": v_d300[i], "vd_aggr30": vd_aggr30, "vd_ofi15": vd_ofi15,
                 "iv_atm": iv_i, "iv_d900": iv_d900, "iv_dopen": iv_i - iv_open}
        for off in offsets:
            K = atm + 50.0 * off
            for side, other in (("CE", "PE"), ("PE", "CE")):
                o = feats.get((K, side))
                if o is None or not np.isfinite(o["mid"][i]):
                    continue
                x = feats.get((K, other))
                cp = 1.0 if side == "CE" else -1.0
                r = {"day": day, "t": hms[i], "i": i + off_s, "side_name": side, "strike": K, "expiry": expiry, "atm_off": off,
                     "mny": cp * (ix[i] - K),
                     **{k: o[k][i] for k in o if k.startswith("o_")}, **{k: F[k][i] for k in F},
                     "lag_res15": o["o_r15"][i] - 0.5 * cp * F["f_r15"][i],
                     "lag_res60": o["o_r60"][i] - 0.5 * cp * F["f_r60"][i],
                     "s_fofi15": cp * F["f_ofi15"][i], "s_fofi60": cp * F["f_ofi60"][i],
                     "s_faggr30": cp * F["f_aggr30"][i],
                     "s_hr5": cp * H["h_r5"][i], "s_hr15": cp * H["h_r15"][i], "s_hr60": cp * H["h_r60"][i],
                     "s_hlead15": cp * h_lead15[i], "s_hofi15": cp * H["h_ofi15"][i], "s_fofi5l15": cp * f_ofi5l15[i],
                     **tfeat,
                     "x_imb1": x["o_imb1"][i] if x else np.nan, "x_r15": x["o_r15"][i] if x else np.nan,
                     "secs_open": i + off_s, "dte": dte, "prem": o["mid"][i], "side": cp,
                     "day_move": ix[i] - open_px, "day_range": run_hi[i] - run_lo[i]}
                if labels:
                    r.update(_labels(o["bid"], o["ask"], i))
                rows.append(r)
    return pd.DataFrame(rows)


def _current(path) -> bool:
    try:
        D = pd.read_pickle(path)
        return len(D) == 0 or ("fv" in D.columns and int(D["fv"].iloc[0]) == FEATURE_VERSION)
    except Exception:
        return False


def build_all(force: bool = False) -> List[str]:
    done = []
    for d in sessions():
        out = FEAT_DIR / f"{d}.pkl"
        src = FLOW_DIR / f"{d}.csv.gz"
        if force or not out.exists() or out.stat().st_mtime < src.stat().st_mtime or not _current(out):
            build_day(d)
            done.append(d)
    return done


def dataset() -> pd.DataFrame:
    parts = [pd.read_pickle(p) for p in sorted(FEAT_DIR.glob("*.pkl"))]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


# ─── walk-forward model (runs only when enough sessions exist) ───────────────
def _session_trainable(day: str) -> bool:
    """Part O2: usable for training if it has >= MIN_TRAIN_HOURS of decision rows (full or partial)."""
    p = FEAT_DIR / f"{day}.pkl"
    if not p.exists():
        return False
    D = pd.read_pickle(p)
    if len(D) == 0:
        return False
    t = pd.to_timedelta(D["t"].astype(str))
    return (t.max() - t.min()).total_seconds() >= MIN_TRAIN_HOURS * 3600


def _session_partial(day: str) -> bool:
    """A session counts only if recording covered most of the decision window."""
    p = FEAT_DIR / f"{day}.pkl"
    if not p.exists():
        return True
    D = pd.read_pickle(p)
    return len(D) == 0 or D["t"].min() > "09:35:00" or D["t"].max() < "14:30:00"


def _simulate(test: pd.DataFrame, p: np.ndarray, label: str = PRIMARY, threshold: float = THRESHOLD) -> List[dict]:
    trades = []
    test = test.assign(p=p).sort_values("i")
    busy_until, n = -1, 0
    for _, r in test.iterrows():
        if n >= MAX_TRADES_SESSION:
            break
        if r["i"] < busy_until or r["p"] < threshold or not np.isfinite(r[f"{label}_net"]):
            continue
        trades.append({"day": r["day"], "t": r["t"], "side": r["side_name"], "p": float(r["p"]),
                       "y": int(r[label]), "net": float(r[f"{label}_net"])})
        busy_until = r["i"] + int(r[f"{label}_exit_s"]) + COOLDOWN_S
        n += 1
    return trades


def _boot_days(test_days: List[str], fn, n: int = 4000, seed: int = 3) -> np.ndarray:
    """Day-bootstrap: resample whole test sessions with replacement, apply fn(list_of_days)."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        v = fn(list(rng.choice(test_days, len(test_days))))
        if v is not None and np.isfinite(v):
            out.append(v)
    return np.array(out, float)


def _evaluate(P: pd.DataFrame, T: pd.DataFrame, test_days: List[str], bar: Optional[Dict]) -> Dict:
    """Metrics + Part K checks on a fixed set of test sessions."""
    from sklearn.metrics import roc_auc_score
    P = P[P.day.isin(test_days)]
    T = T[T.day.isin(test_days)] if len(T) else T
    r: Dict[str, Any] = {"test_sessions": len(test_days), "first": test_days[0] if test_days else None,
                         "last": test_days[-1] if test_days else None}
    auc = float(roc_auc_score(P.y, P.p)) if len(P) and P.y.nunique() > 1 else None
    gP = {d: P[P.day == d] for d in test_days}

    def auc_of(days):
        s_ = pd.concat([gP[d] for d in days])
        return roc_auc_score(s_.y, s_.p) if s_.y.nunique() > 1 else None
    ab = _boot_days(test_days, auc_of, n=500) if len(test_days) >= 5 and auc is not None else np.array([])
    r["auc"] = round(auc, 4) if auc is not None else None
    r["auc_ci_low"] = round(float(np.percentile(ab, 2.5)), 4) if len(ab) else None
    r["base_rate"] = round(float(P.y.mean()), 4) if len(P) else None
    tm: Dict[str, Any] = {}
    if len(T):
        w, l = T.net[T.net > 0], T.net[T.net <= 0]
        half = test_days[len(test_days) // 2]
        gT = {d: T.net[T.day == d].to_numpy() for d in test_days}

        def exp_of(days):
            v = np.concatenate([gT[d] for d in days])
            return float(v.mean()) if len(v) else None
        eb = _boot_days(test_days, exp_of)
        tm = {"n": int(len(T)), "exp_pts": round(float(T.net.mean()), 3), "rs_per_lot": round(float(T.net.mean()) * LOT_SIZE_NIFTY),
              "pf": round(float(w.sum() / -l.sum()), 3) if l.sum() < 0 else None,
              "target_first_pct": round(100 * float(T.y.mean()), 1),
              "H1_exp": round(float(T[T.day < half].net.mean()), 3) if (T.day < half).any() else None,
              "H2_exp": round(float(T[T.day >= half].net.mean()), 3) if (T.day >= half).any() else None,
              "exp_boot_low": round(float(np.percentile(eb, bar["exp_low_pct"])), 3) if len(eb) and bar else None,
              "exp_boot_p90": round(float(np.percentile(eb, 90)), 3) if len(eb) else None}
        r["trades"] = tm
    if bar:
        c = {f">= {bar['min_trades']} trades": tm.get("n", 0) >= bar["min_trades"],
             "expectancy > 0": (tm.get("exp_pts") or -1) > 0,
             f"PF >= {bar['pf']}": (tm.get("pf") or 0) >= bar["pf"],
             "both halves > 0": (tm.get("H1_exp") or -1) > 0 and (tm.get("H2_exp") or -1) > 0,
             f"target-first >= {bar['tf']:g}%": (tm.get("target_first_pct") or 0) >= bar["tf"],
             f"AUC >= {bar['auc']} and CI low > {bar['auc_low']}": (auc or 0) >= bar["auc"] and (r["auc_ci_low"] or 0) > bar["auc_low"]}
        lo = tm.get("exp_boot_low")
        c[f"{100 - bar['exp_low_pct']:g}% day-bootstrap low of expectancy > 0"] = (lo if lo is not None else -1) > 0
        r["name"], r["checks"], r["pass"] = bar["name"], c, all(c.values())
    return r


def _fold_cache() -> Dict:
    p = FEAT_DIR / "wf_cache.cache"
    try:
        c = pd.read_pickle(p) if p.exists() else {}
        return c if isinstance(c, dict) and c.get("fv") == FEATURE_VERSION else {"fv": FEATURE_VERSION}
    except Exception:
        return {"fv": FEATURE_VERSION}


def train_walkforward() -> Dict:
    full = [d for d in sessions() if not _session_partial(d)]
    trainable = [d for d in sessions() if _session_trainable(d)]
    # Part O: a full session is a test session once >= MIN_TRAIN_SESSIONS earlier trainable sessions exist
    tests = [d for d in full if sum(1 for x in trainable if x < d) >= MIN_TRAIN_SESSIONS]
    rep = {"generated_at": datetime.now().isoformat(timespec="seconds"), "protocol": "docs/SCALP_RESEARCH.md Parts I + K + L + O",
           "sessions_recorded": len(sessions()), "full_sessions": len(full), "trainable_sessions": len(trainable),
           "test_sessions_available": len(tests), "needed_to_train": MIN_TRAIN_SESSIONS,
           "looks_at_test_sessions": list(LOOKS),
           "looks_at_full_sessions": [len(full) - len(tests) + k if tests else MIN_TRAIN_SESSIONS - (len(trainable) - len(full)) + k
                                      for k in LOOKS]}
    if not tests:
        rep["status"] = "COLLECTING_DATA"
        rep["message"] = (f"{len(full)} full / {len(trainable)} trainable sessions; testing starts after {MIN_TRAIN_SESSIONS} "
                          f"trainable sessions; verdict looks after {', '.join(str(k) for k in LOOKS)} test sessions.")
        REPORT.write_text(json.dumps(rep, indent=1))
        return rep
    import lightgbm as lgb
    D = dataset()
    D = D[D["day"].isin(set(full) | set(trainable))].reset_index(drop=True)
    cache = _fold_cache()
    rep["candidates"] = {}
    for lab, cand in CANDIDATES.items():
        trades, preds = [], []
        Dl = D[D[lab].notna()]
        for test_day in tests:
            train_days = tuple(d for d in trainable if d < test_day)
            key = f"{test_day}|{lab}"
            hit = cache.get(key)
            if hit is None or hit["train_days"] != train_days:
                tr = Dl[Dl.day.isin(train_days)]                        # ATM +/-2 strikes (Part K2)
                te = Dl[(Dl.day == test_day) & (Dl.atm_off == 0)]       # ATM only
                if te.empty or tr[lab].nunique() < 2:
                    continue
                m = lgb.LGBMClassifier(**LGB_PARAMS).fit(tr[FEATURES], tr[lab].astype(int))
                p = m.predict_proba(te[FEATURES])[:, 1]
                hit = {"train_days": train_days,
                       "preds": pd.DataFrame({"day": te.day.values, "y": te[lab].astype(int).values, "p": p}),
                       "trades": _simulate(te, p, lab, cand["threshold"])}
                cache[key] = hit
            preds.append(hit["preds"])
            trades += hit["trades"]
        P = pd.concat(preds) if preds else pd.DataFrame(columns=["day", "y", "p"])
        T = pd.DataFrame(trades) if trades else pd.DataFrame(columns=["day", "t", "side", "p", "y", "net"])
        test_days = sorted(P.day.unique()) if len(P) else []
        looks = {n: _evaluate(P, T, test_days[:n], {**bar, "tf": cand["tf"][n]})
                 for n, bar in LOOKS.items() if len(test_days) >= n}
        rep["candidates"][lab] = {"threshold": cand["threshold"], "test_sessions": len(test_days),
                                  "monitor_all_test_sessions": _evaluate(P, T, test_days, None),
                                  "looks": {str(n): v for n, v in looks.items()}}
    try:
        FEAT_DIR.mkdir(parents=True, exist_ok=True)
        pd.to_pickle(cache, FEAT_DIR / "wf_cache.cache")
    except Exception as e:
        logger.warning("walk-forward cache not saved: %s", e)
    C = rep["candidates"]
    rep["test_sessions"] = max((c["test_sessions"] for c in C.values()), default=0)
    avail = [int(n) for c in C.values() for n in c["looks"]]
    if not avail:
        rep["status"] = "NOT_ENOUGH_TEST_SESSIONS"
        rep["pass"] = False
        rep["message"] = f"{rep['test_sessions']} test sessions; first look after {min(LOOKS)} test sessions."
    else:
        n_last = max(avail)
        at = {lab: c["looks"][str(n_last)] for lab, c in C.items() if str(n_last) in c["looks"]}
        passed = {lab: v for lab, v in at.items() if v["pass"]}
        rep["latest_look"] = LOOKS[n_last]["name"]
        rep["pass"] = bool(passed)
        rep["checks"] = {lab: v["checks"] for lab, v in at.items()}
        if passed:
            best = max(passed, key=lambda l: (passed[l].get("trades") or {}).get("exp_boot_low") or -1e9)
            rep["chosen"] = best
            rep["status"] = "PASS" if n_last == max(LOOKS) else "PASS_EARLY"
            rep["message"] = f"{best} (target/stop Rs{LABELS[best][0]:g}) passed {LOOKS[n_last]['name']}."
        elif n_last == max(LOOKS):
            rep["status"] = "FAIL"
            rep["message"] = "No candidate (Rs10 / Rs15 / Rs20) passed the final look."
        else:
            def futile(v):
                tm = v.get("trades") or {}
                return (tm.get("exp_pts") if tm.get("exp_pts") is not None else -1) <= 0 and \
                       (tm.get("exp_boot_p90") if tm.get("exp_boot_p90") is not None else -1) < 0
            if n_last >= FUTILITY_LOOK and len(at) == len(CANDIDATES) and all(futile(v) for v in at.values()):
                rep["status"] = "FAIL"
                rep["message"] = "Futility stop (Parts K1 + L): every candidate has expectancy <= 0 and 90% upper bound < 0."
            else:
                rep["status"] = "NOT_YET"
                rep["message"] = (f"{LOOKS[n_last]['name']}: no candidate passed yet; next look at "
                                  f"{min(n for n in LOOKS if n > n_last)} test sessions.")
    REPORT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


def status() -> Dict:
    out = {"sessions_recorded": sessions(), "feature_days": sorted(p.name[:10] for p in FEAT_DIR.glob("*.pkl"))}
    out["full_sessions"] = [d for d in out["feature_days"] if not _session_partial(d)]
    out["trainable_sessions"] = [d for d in out["feature_days"] if _session_trainable(d)]
    out["needed_to_train"] = MIN_TRAIN_SESSIONS
    out["looks_at_test_sessions"] = list(LOOKS)
    if REPORT.exists():
        try:
            r = json.loads(REPORT.read_text())
            out["model"] = {k: r.get(k) for k in ("generated_at", "status", "message", "test_sessions", "latest_look", "pass", "chosen")}
        except Exception:
            pass
    D = dataset()
    if len(D):
        out["rows_all_strikes"] = int(len(D))
        if "atm_off" in D.columns:
            D = D[D["atm_off"] == 0]
        lab = D[D[PRIMARY].notna()]
        out["rows"] = int(len(D))
        out["labelled"] = int(len(lab))
        out["base_rates_pct"] = {k: round(100 * float(D[k].dropna().mean()), 1) for k in LABELS if D[k].notna().any()}
        out["unconditional_net_pts"] = {k: round(float(D[f"{k}_net"].dropna().mean()), 2) for k in LABELS if D[f"{k}_net"].notna().any()}
    return out


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "build":
        if len(sys.argv) > 2:
            build_day(sys.argv[2])
        else:
            print("built:", build_all())
    elif cmd == "train":
        print(json.dumps(train_walkforward(), indent=1, default=str))
    print(json.dumps(status(), indent=1, default=str))
