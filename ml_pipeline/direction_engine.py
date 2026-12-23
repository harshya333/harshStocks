"""
Part AC — Direction Engine, Stage 0 (research only). Pre-registered in docs/SCALP_RESEARCH.md "Part AC" (8 Dec 2026,
2a4107e), committed BEFORE this code; every number below is fixed by that text. Do not change them after results.

Question: when a clean Changli move (+40 before -15 within 300 s, or the mirror) is about to start, does information
available at that second -- the option chain beyond ATM in particular -- tell UP from DOWN on unseen sessions?

Reads:  data/flow_1s/<day>.csv.gz -- IDX, CE, PE and EQ rows only; every other kind is dropped on load, before anything
        is computed (owner's rule, 7 Dec 2026). EQ rows are inputs only.
        data/outcome_ledger/<day>.pkl -- the Part Z tables (labels, executable CE/PE nets), read-only.
Writes: data/direction_engine/<day>.pkl (per-session input tables) and
        ml_pipeline/models/direction_engine/stage0_report.json. Nothing else.
Nothing imports this module (ML server, recorder, EOD job, UI, order-flow test, Part X, Part Z). No signal, no order.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.direction_engine stage0     # runs once; refuses if the report exists
  python -m ml_pipeline.direction_engine status
"""
import hashlib
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.special import ndtr

from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR
from .orderflow_v2 import aggr, mean_min, sigma, zchg
from .orderflow_v2 import mid as frame_mid

logger = logging.getLogger("DirectionEngine")

OUT_DIR = PROJECT_ROOT / "data" / "direction_engine"
REPORT_DIR = MODELS_DIR / "direction_engine"
REPORT = REPORT_DIR / "stage0_report.json"
TABLE_VERSION = 1

# ── sessions, grid, raw columns (Part AC "Data and labels") ──
STAGE0_DAYS = ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
               "2026-12-04", "2026-12-07")
KINDS = ("IDX", "CE", "PE", "EQ")
META_COLS = ["ts", "token", "kind", "strike", "expiry"]
NUM_COLS = ["ltp", "best_bid", "best_ask", "volume", "oi"]
FFILL_S = 10
STRIKE_STEP = 50
# ── inputs (Part AC "The ten engine inputs") ──
T_FLOOR_S = 1800
YEAR_S = 365 * 86400
IV_LO, IV_HI, IV_STEPS = 0.01, 3.0, 60
FLOW_MIN_SECS = 10
SKEW_OFF = 100.0
SKEW_SD_WIN, SKEW_SD_MIN = 900, 300
OI_WIN = 900
OI_OFFSETS = (-100.0, -50.0, 0.0, 50.0, 100.0)
LEAD_S = 15
MIN_STOCKS = 5
INPUTS = ["chain_flow60", "chain_flow300", "skew_chg60", "skew_chg300", "oi_build900", "atm_flow60", "syn_lead15",
          "mom60", "mom300", "breadth60"]
DESCRIPTIVE = ["oi_level"]
REPORT_ONLY = ["early_up", "early_dn"]          # use the future; never inputs
# ── engine and gate (Part AC "The engine" / "Stage 0 gate") ──
CLIP = 4.0
LR_C = 1.0
GATE_ACC, GATE_LOW = 0.56, 0.50
RV_HIGH_BREAKEVEN = 0.587
MARGINS = (0.02, 0.05, 0.10, 0.15)
PIPE_MARGIN, PIPE_SPACING_S = 0.05, 300
N_BOOT, SEED = 2000, 7
LGB_PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=7, min_child_samples=200, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, random_state=7, verbosity=-1, n_jobs=1)
RELIABILITY_EDGES = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
EXISTING_AUDIT_7DEC = {"source": "7 Dec 2026 audit of the old order-flow model (cached walk-forward predictions, "
                                 "2/4/7 Dec): right side when exactly one side hit its target",
                       "y10": 0.470, "y15": 0.479, "y20": 0.506, "part_y_stage0": 0.469}

FINGERPRINT_FILES = [MODELS_DIR / "orderflow_live" / f"{k}.pkl" for k in ("y10", "y15", "y20")] + [
    MODELS_DIR / "orderflow_model_report.json", MODELS_DIR / "orderflow_live_parity.json",
    MODELS_DIR / "moment_start" / "moment_start_report.json", PROJECT_ROOT / "data" / "moment_start" / "wf_cache.pkl",
    MODELS_DIR / "outcome_ledger" / "outcome_ledger_report.json", MODELS_DIR / "atc_evidence.json"] + [
    ol.OUT_DIR / f"{d}.pkl" for d in STAGE0_DAYS]

for _p in (OUT_DIR, REPORT_DIR):               # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ol.REPORT_DIR.resolve(),
                                (PROJECT_ROOT / "data" / "flow_features").resolve(),
                                (PROJECT_ROOT / "data" / "moment_start").resolve(),
                                (PROJECT_ROOT / "data" / "orderflow_v2").resolve(),
                                (MODELS_DIR / "moment_start").resolve(), (MODELS_DIR / "orderflow_live").resolve()}


# ─── Black-76 (r = 0) and implied volatility (vectorised bisection) ─────────────────────────────────────────────
def _arr(*vals) -> List[np.ndarray]:
    return list(np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in vals)))


def black76(F, K, s, T, call: bool) -> np.ndarray:
    F, K, s, T = _arr(F, K, s, T)
    with np.errstate(all="ignore"):
        v = s * np.sqrt(T)
        d1 = (np.log(F / K) + 0.5 * v * v) / v
        d2 = d1 - v
        return F * ndtr(d1) - K * ndtr(d2) if call else K * ndtr(-d2) - F * ndtr(-d1)


def delta76(F, K, s, T, call: bool) -> np.ndarray:
    F, K, s, T = _arr(F, K, s, T)
    with np.errstate(all="ignore"):
        v = s * np.sqrt(T)
        d1 = (np.log(F / K) + 0.5 * v * v) / v
        return ndtr(d1) if call else ndtr(d1) - 1.0


def _bisect(price: np.ndarray, ok: np.ndarray, value: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    lo, hi = np.full(price.shape, IV_LO), np.full(price.shape, IV_HI)
    for _ in range(IV_STEPS):
        m = (lo + hi) / 2.0
        with np.errstate(all="ignore"):
            above = value(m) > price
        hi, lo = np.where(above, m, hi), np.where(above, lo, m)
    return np.where(ok, (lo + hi) / 2.0, np.nan)


def implied_vol(price, F, K, T, call: bool) -> np.ndarray:
    """Black-76 implied volatility by bisection on [0.01, 3.0] (60 steps). NaN if any input is missing or the price is
    not above intrinsic (or not below the no-arbitrage ceiling)."""
    price, F, K, T = _arr(price, F, K, T)
    with np.errstate(invalid="ignore"):
        intrinsic = np.maximum(F - K, 0.0) if call else np.maximum(K - F, 0.0)
        ceiling = F if call else K
        ok = (np.isfinite(price) & np.isfinite(F) & np.isfinite(K) & np.isfinite(T) & (F > 0) & (K > 0) & (T > 0)
              & (price > intrinsic) & (price < ceiling))
    return _bisect(price, ok, lambda s: black76(F, K, s, T, call))


def straddle_vol(straddle, F, K, T) -> np.ndarray:
    """ATM volatility s: Black-76 CE + PE at K equals the straddle mid. NaN if missing or not above intrinsic."""
    straddle, F, K, T = _arr(straddle, F, K, T)
    with np.errstate(invalid="ignore"):
        ok = (np.isfinite(straddle) & np.isfinite(F) & np.isfinite(K) & np.isfinite(T) & (F > 0) & (K > 0) & (T > 0)
              & (straddle > np.abs(F - K)))
    return _bisect(straddle, ok, lambda s: black76(F, K, s, T, True) + black76(F, K, s, T, False))


# ─── raw data on the 1-s grid ───────────────────────────────────────────────────────────────────────────────────
def second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


def read_flow(path) -> pd.DataFrame:
    """Recorder rows of the allowed kinds only. Rows of any other kind are dropped before any value is parsed."""
    head = pd.read_csv(path, nrows=0).columns
    raw = pd.read_csv(path, usecols=[c for c in head if c in META_COLS + NUM_COLS],
                      dtype={"ts": str, "token": str, "kind": str, "expiry": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()
    for c in NUM_COLS + ["strike"]:
        if c in raw.columns:
            raw[c] = pd.to_numeric(raw[c], errors="coerce")
    raw["ts"] = pd.to_datetime(raw["ts"])
    return raw


def frames(raw: pd.DataFrame, grid: pd.DatetimeIndex) -> List[Dict]:
    """One frame per instrument on the grid, forward-filled at most FFILL_S."""
    raw = raw[raw["kind"].isin(KINDS) & (raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    raw = raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    cols = [c for c in NUM_COLS if c in raw.columns]
    out = []
    for _, g in raw.groupby("token", sort=False):
        meta = g.iloc[-1]
        f = g.set_index("ts")[cols].reindex(grid).ffill(limit=FFILL_S)
        for c in NUM_COLS:
            if c not in f.columns:
                f[c] = np.nan
        strike = meta["strike"] if "strike" in meta and pd.notna(meta["strike"]) else np.nan
        out.append({"kind": str(meta["kind"]), "strike": float(strike),
                    "expiry": None if pd.isna(meta.get("expiry")) else str(meta.get("expiry")), "f": f})
    return out


# ─── building blocks (pure functions) ───────────────────────────────────────────────────────────────────────────
def _a(f: pd.DataFrame, c: str) -> np.ndarray:
    return f[c].to_numpy(float)


def lag(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[:len(x) - k]
    return out


def atm_strikes(ix: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(ix, float) / STRIKE_STEP) * STRIKE_STEP


def years_to_expiry(grid: pd.DatetimeIndex, expiry: str) -> np.ndarray:
    secs = (pd.Timestamp(f"{expiry} 15:30:00") - grid).total_seconds().to_numpy(float)
    return np.maximum(secs, T_FLOOR_S) / YEAR_S


def signed_volume(f: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    """(signed volume, volume) per second: volume increase (0 if not positive) x (+1 if LTP >= the previous second's
    ask, -1 if <= its bid, else 0) -- Part Y's aggressor rule."""
    ltp, vol = _a(f, "ltp"), _a(f, "volume")
    b0, a0 = lag(_a(f, "best_bid"), 1), lag(_a(f, "best_ask"), 1)
    dv = np.r_[np.nan, np.diff(vol)]
    dv = np.where(np.isfinite(dv) & (dv > 0), dv, 0.0)
    with np.errstate(invalid="ignore"):
        sign = np.where(ltp >= a0, 1.0, np.where(ltp <= b0, -1.0, 0.0))
    return sign * dv, dv


def roll_sum(x: np.ndarray, w: int) -> np.ndarray:
    return pd.Series(np.asarray(x, float)).rolling(w, min_periods=1).sum().to_numpy()


def flow_ratio(num: np.ndarray, den: np.ndarray, active: np.ndarray, w: int) -> np.ndarray:
    n, d, a = roll_sum(num, w), roll_sum(den, w), roll_sum(active.astype(float), w)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((a >= FLOW_MIN_SECS) & (d > 0), n / d, np.nan)


def skew_change(rr: np.ndarray, w: int) -> np.ndarray:
    """-(RR(i) - RR(i - w)) / std of the w-second changes over the last 900 s (at least 300 valid)."""
    chg = np.asarray(rr, float) - lag(np.asarray(rr, float), w)
    sd = pd.Series(chg).rolling(SKEW_SD_WIN, min_periods=SKEW_SD_MIN).std().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sd > 0, -chg / sd, np.nan)


def earliness(ix: np.ndarray, i: int) -> Tuple[float, float]:
    """Part X's earliness of an UP and of a DOWN move seen from decision i (report only: it uses the future)."""
    r = i + 1
    if r + 1 + ol.HORIZON_S > len(ix) or not np.isfinite(ix[i]):
        return np.nan, np.nan
    prev = ix[max(0, i - ol.HORIZON_S):i + 1]
    prev = prev[np.isfinite(prev)]
    path = ix[r + 1:r + 1 + ol.HORIZON_S]
    path = path[np.isfinite(path)]
    if not len(prev) or not len(path):
        return np.nan, np.nan
    lo, hi, mx, mn = prev.min(), prev.max(), path.max(), path.min()
    eu = (ix[i] - lo) / (mx - lo) if mx > lo else np.nan
    ed = (hi - ix[i]) / (hi - mn) if hi > mn else np.nan
    return float(eu), float(ed)


# ─── the per-session input table ────────────────────────────────────────────────────────────────────────────────
def decision_seconds(n: int) -> np.ndarray:
    return np.arange(ol.FIRST_S, min(ol.LAST_S, n - 1) + 1, ol.DECIDE_EVERY_S)


def build_inputs(day: str, raw: pd.DataFrame, grid: Optional[pd.DatetimeIndex] = None) -> pd.DataFrame:
    """The ten inputs (plus oi_level and the report-only earliness) at every 5-s decision second."""
    grid = second_grid(day) if grid is None else grid
    n = len(grid)
    dec = decision_seconds(n)
    inst = frames(raw, grid)
    idx = next((v["f"] for v in inst if v["kind"] == "IDX"), None)
    cols = ["i"] + INPUTS + DESCRIPTIVE + REPORT_ONLY
    if idx is None or not len(dec):
        return pd.DataFrame(columns=cols)
    nan = np.full(n, np.nan)
    ix = _a(idx, "ltp")
    sig = sigma(ix)
    K = atm_strikes(ix)
    ks = [k for k in np.unique(K[np.isfinite(K)])]
    G: Dict[str, np.ndarray] = {"mom60": zchg(ix, sig, 60), "mom300": zchg(ix, sig, 300)}

    stocks = [v["f"] for v in inst if v["kind"] == "EQ"]
    if stocks:
        zs = []
        for f in stocks:
            m = frame_mid(f)
            zs.append(zchg(m, sigma(m), 60))
        G["breadth60"] = mean_min(zs, MIN_STOCKS)
    else:
        G["breadth60"] = nan.copy()

    books: Dict[str, Dict[Tuple[float, str], pd.DataFrame]] = {}
    for v in inst:
        if v["kind"] in ("CE", "PE") and v["expiry"] and np.isfinite(v["strike"]) and v["expiry"] >= day:
            books.setdefault(v["expiry"], {})[(v["strike"], v["kind"])] = v["f"]
    exps = sorted(books)
    e1 = exps[0] if exps else None
    e2 = exps[1] if len(exps) > 1 else None
    mids: Dict[Tuple[str, float, str], np.ndarray] = {}

    def mid_of(e, k, kind):
        key = (e, k, kind)
        if key not in mids:
            f = books.get(e, {}).get((k, kind))
            mids[key] = frame_mid(f) if f is not None else None
        return mids[key]

    state: Dict[str, Dict[str, np.ndarray]] = {}
    for e in exps:
        T = years_to_expiry(grid, e)
        mc, mp = nan.copy(), nan.copy()
        for k in ks:
            m = K == k
            c, p = mid_of(e, k, "CE"), mid_of(e, k, "PE")
            if c is not None:
                mc[m] = c[m]
            if p is not None:
                mp[m] = p[m]
        F = K + mc - mp
        state[e] = {"T": T, "F": F, "s": straddle_vol(mc + mp, F, K, T), "mc": mc, "mp": mp}

    # 1. chain_flow: delta-weighted aggressor flow of every recorded contract of both expiries
    num, den, active = np.zeros(n), np.zeros(n), np.zeros(n, bool)
    for e in exps:
        st = state[e]
        for (k, kind), f in books[e].items():
            sv, dv = signed_volume(f)
            d = delta76(st["F"], k, st["s"], st["T"], kind == "CE")
            ok = np.isfinite(d)
            num += np.where(ok, sv * d, 0.0)
            den += np.where(ok, dv * np.abs(d), 0.0)
            active |= dv > 0
    G["chain_flow60"], G["chain_flow300"] = flow_ratio(num, den, active, 60), flow_ratio(num, den, active, 300)

    # 2. skew_chg: RR = IV(PE, K - 100) - IV(CE, K + 100) on e1, or e2 on e1's expiry day
    se = (e2 if e1 == day else e1) if e1 else None
    rr = nan.copy()
    if se is not None:
        st = state[se]
        for k in ks:
            m = K == k
            p, c = mid_of(se, k - SKEW_OFF, "PE"), mid_of(se, k + SKEW_OFF, "CE")
            if p is None or c is None:
                continue
            rr[m] = (implied_vol(p[m], st["F"][m], k - SKEW_OFF, st["T"][m], False)
                     - implied_vol(c[m], st["F"][m], k + SKEW_OFF, st["T"][m], True))
    G["skew_chg60"], G["skew_chg300"] = skew_change(rr, 60), skew_change(rr, 300)

    # 3. oi_build900 (and the snapshot oi_level) on e1, strikes K - 100 .. K + 100
    G["oi_build900"], G["oi_level"] = nan.copy(), nan.copy()
    if e1 is not None:
        b = books[e1]
        for k in ks:
            fs = {kind: [b.get((k + o, kind)) for o in OI_OFFSETS] for kind in ("CE", "PE")}
            if any(f is None for lst in fs.values() for f in lst):
                continue
            m = K == k
            now = {kind: np.sum([_a(f, "oi") for f in fs[kind]], axis=0) for kind in fs}
            old = {kind: np.sum([lag(_a(f, "oi"), OI_WIN) for f in fs[kind]], axis=0) for kind in fs}
            tot = now["PE"] + now["CE"]
            with np.errstate(invalid="ignore", divide="ignore"):
                build = ((now["PE"] - old["PE"]) - (now["CE"] - old["CE"])) / np.where(tot > 0, tot, np.nan)
                level = (now["PE"] - now["CE"]) / np.where(tot > 0, tot, np.nan)
            G["oi_build900"][m], G["oi_level"][m] = build[m], level[m]

    # 4. atm_flow60 and 5. syn_lead15 on the e1 ATM pair
    G["atm_flow60"], G["syn_lead15"] = nan.copy(), nan.copy()
    if e1 is not None:
        b = books[e1]
        dix = ix - lag(ix, LEAD_S)
        for k in ks:
            c, p = b.get((k, "CE")), b.get((k, "PE"))
            if c is None or p is None:
                continue
            m = K == k
            G["atm_flow60"][m] = (aggr(c) - aggr(p))[m]
            syn = mid_of(e1, k, "CE") - mid_of(e1, k, "PE")
            with np.errstate(invalid="ignore", divide="ignore"):
                lead = ((syn - lag(syn, LEAD_S)) - dix) / (np.where(sig > 0, sig, np.nan) * np.sqrt(LEAD_S))
            G["syn_lead15"][m] = lead[m]

    out = pd.DataFrame({"i": dec})
    for c in INPUTS + DESCRIPTIVE:
        out[c] = G[c][dec]
    er = [earliness(ix, int(i)) for i in dec]
    out["early_up"], out["early_dn"] = [e[0] for e in er], [e[1] for e in er]
    return out[cols]


def build_day(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> pd.DataFrame:
    src, out = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / f"{day}.pkl"
    if out.exists() and src.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        try:
            obj = pd.read_pickle(out)
            if obj.get("version") == TABLE_VERSION:
                return obj["inputs"]
        except Exception as exc:                # unreadable cache -> rebuild
            logger.warning("cache %s unreadable (%s); rebuilding", out, exc)
    X = build_inputs(day, read_flow(src))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "day": day, "inputs": X}, out)
    return X


# ─── labels from the Part Z tables (read-only) ──────────────────────────────────────────────────────────────────
def load_ledger(day: str, ledger_dir: Path = ol.OUT_DIR) -> Optional[Tuple[pd.DataFrame, Dict]]:
    p = Path(ledger_dir) / f"{day}.pkl"
    if not p.exists():
        return None
    obj = pd.read_pickle(p)
    if obj.get("meta", {}).get("version") != ol.VERSION or obj.get("table") is None:
        return None
    return obj["table"], obj["meta"]


def first_rows(D: pd.DataFrame) -> np.ndarray:
    """True at the first decision row of each clean episode (runs of rows 5 s apart with the same clean class)."""
    flag = np.zeros(len(D), bool)
    prev_day, prev_c, prev_i = None, None, None
    for k, (d, c, i) in enumerate(zip(D["day"], D["cls_index"], D["i"])):
        same_run = d == prev_day and c == prev_c and prev_i is not None and i - prev_i == ol.DECIDE_EVERY_S
        flag[k] = c in ol.CLEAN and not same_run
        prev_day, prev_c, prev_i = d, c, i
    return flag


def assemble(days: Sequence[str], flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
             out_dir: Path = OUT_DIR) -> Tuple[pd.DataFrame, Dict]:
    """Labelled decision rows of every session with a Part Z table, joined with the inputs."""
    parts, tables, info = [], {}, {"used": [], "skipped": [], "expiry_day": {}}
    for d in days:
        L = load_ledger(d, ledger_dir)
        if L is None or not (Path(flow_dir) / f"{d}.csv.gz").exists():
            info["skipped"].append(d)
            continue
        table, meta = L
        tables[d] = table
        info["used"].append(d)
        info["expiry_day"][d] = bool(meta.get("expiry_day"))
        T = table[table["decision"] & table["cls_index"].notna()]
        T = T[["day", "i", "t", "bucket", "rv300", "cls_index", "ce_net", "pe_net"]].copy()
        parts.append(T.merge(build_day(d, flow_dir, out_dir), on="i", how="left"))
    if not parts:
        return pd.DataFrame(), info
    D = pd.concat(parts, ignore_index=True).sort_values(["day", "i"]).reset_index(drop=True)
    D["clean"] = D["cls_index"].isin(ol.CLEAN)
    D["y"] = np.where(D["cls_index"] == "clean_up", 1.0, np.where(D["cls_index"] == "clean_down", 0.0, np.nan))
    D["first"] = first_rows(D)
    D["expiry_day"] = D["day"].map(info["expiry_day"]).astype(bool)
    ctx = ol.causal_context(tables)
    thr = D["day"].map({d: (np.nan if c["rv_thr"] is None else c["rv_thr"]) for d, c in ctx.items()}).to_numpy(float)
    with np.errstate(invalid="ignore"):
        D["rv_high"] = D["rv300"].to_numpy(float) >= thr
    info["rv_thr"] = {d: c["rv_thr"] for d, c in ctx.items()}
    return D, info


# ─── the engine and its LightGBM twin ───────────────────────────────────────────────────────────────────────────
def _prep(X: np.ndarray, scale: np.ndarray) -> np.ndarray:
    Z = np.asarray(X, float) / scale
    return np.clip(np.nan_to_num(Z, nan=0.0, posinf=CLIP, neginf=-CLIP), -CLIP, CLIP)


def fit_engine(X: np.ndarray, y: np.ndarray) -> Dict:
    """Logistic regression without intercept on mirrored rows: p(-x) = 1 - p(x)."""
    from sklearn.linear_model import LogisticRegression
    X = np.asarray(X, float)
    with np.errstate(invalid="ignore"):
        scale = np.nanstd(X, axis=0) if len(X) else np.ones(X.shape[1])
    scale = np.where(np.isfinite(scale) & (scale > 0), scale, 1.0)
    Z = _prep(X, scale)
    lr = LogisticRegression(fit_intercept=False, C=LR_C, solver="lbfgs", max_iter=1000)
    lr.fit(np.vstack([Z, -Z]), np.r_[y, 1.0 - np.asarray(y, float)])
    return {"scale": scale, "coef": lr.coef_[0].astype(float)}


def predict_engine(model: Dict, X: np.ndarray) -> np.ndarray:
    z = _prep(X, model["scale"]) @ model["coef"]
    return 1.0 / (1.0 + np.exp(-z))


def fit_lgb(X: np.ndarray, y: np.ndarray):
    import lightgbm as lgb
    X = np.asarray(X, float)
    m = lgb.LGBMClassifier(**LGB_PARAMS)
    m.fit(np.vstack([X, -X]), np.r_[y, 1.0 - np.asarray(y, float)].astype(int))
    return m


def predict_lgb(model, X: np.ndarray) -> np.ndarray:
    X = np.asarray(X, float)
    return (model.predict_proba(X)[:, 1] + 1.0 - model.predict_proba(-X)[:, 1]) / 2.0


def loso(D: pd.DataFrame, fit: Callable, predict: Callable) -> Tuple[np.ndarray, Dict[str, List[str]]]:
    """Leave one session out: each session is scored by a model fitted on the clean rows of the other sessions."""
    p = np.full(len(D), np.nan)
    folds: Dict[str, List[str]] = {}
    for d in sorted(D["day"].unique()):
        tr = D[(D["day"] != d) & D["clean"]]
        te = (D["day"] == d).to_numpy()
        if tr.empty or tr["y"].nunique() < 1:
            continue
        model = fit(tr[INPUTS].to_numpy(float), tr["y"].to_numpy(float))
        p[te] = predict(model, D.loc[te, INPUTS].to_numpy(float))
        folds[d] = sorted(tr["day"].unique())
    return p, folds


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
def correct(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """A call is right if p > 0.5 and the move went up, or p < 0.5 and it went down; p = 0.5 or NaN is wrong."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    with np.errstate(invalid="ignore"):
        return ((p > 0.5) & (y == 1.0)) | ((p < 0.5) & (y == 0.0))


def sign_rule(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    return np.where(np.isfinite(x), 0.5 + 0.5 * np.sign(x), 0.5)


def boot_acc(days: np.ndarray, ok: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED) -> Tuple[float, float]:
    """95 % interval of the pooled accuracy, resampling whole sessions with replacement."""
    days, ok = np.asarray(days), np.asarray(ok, float)
    if not len(ok):
        return float("nan"), float("nan")
    _, inv = np.unique(days, return_inverse=True)
    num, cnt = np.bincount(inv, weights=ok), np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(num), size=(n_boot, len(num)))
    acc = num[idx].sum(axis=1) / cnt[idx].sum(axis=1)
    lo, hi = np.quantile(acc, [0.025, 0.975])
    return float(lo), float(hi)


def score(F: pd.DataFrame, p: np.ndarray, n_boot: int = N_BOOT) -> Dict:
    ok = correct(p, F["y"].to_numpy())
    lo, hi = boot_acc(F["day"].to_numpy(), ok, n_boot)
    return {"n": int(len(F)), "accuracy": float(ok.mean()) if len(ok) else float("nan"), "ci95": [lo, hi]}


def gate(accuracy: float, low: float) -> str:
    return "STAGE1_OPEN" if (np.isfinite(accuracy) and np.isfinite(low) and accuracy >= GATE_ACC and low > GATE_LOW) \
        else "STOP"


def _acc(mask: np.ndarray, ok: np.ndarray) -> Dict:
    mask = np.asarray(mask, bool)
    return {"n": int(mask.sum()), "accuracy": float(ok[mask].mean()) if mask.any() else None}


def describe(F: pd.DataFrame, p: np.ndarray) -> Dict:
    """ENGINE description on the first rows (never a gate)."""
    y = F["y"].to_numpy(float)
    ok = correct(p, y)
    up_call, dn_call = p > 0.5, p < 0.5
    calls = up_call | dn_call

    def ratio(a, b):
        return float(a.sum() / b.sum()) if b.sum() else None

    rec_up, rec_dn = ratio(up_call & (y == 1), y == 1), ratio(dn_call & (y == 0), y == 0)
    rel = []
    for a, b in zip(RELIABILITY_EDGES[:-1], RELIABILITY_EDGES[1:]):
        m = (p >= a) & ((p < b) if b < 1.0 else (p <= b))
        rel.append({"bin": [a, b], "n": int(m.sum()), "mean_p": float(p[m].mean()) if m.any() else None,
                    "up_share": float(y[m].mean()) if m.any() else None})
    margins = []
    for mg in MARGINS:
        cov = np.abs(p - 0.5) >= mg
        margins.append({"margin": mg, "coverage": float(cov.mean()) if len(cov) else None,
                        "accuracy_covered": float(ok[cov].mean()) if cov.any() else None, "n_covered": int(cov.sum())})
    early = np.where(y == 1, F["early_up"].to_numpy(float), F["early_dn"].to_numpy(float))[ok]
    early = early[np.isfinite(early)]
    return {
        "precision_up": ratio(up_call & (y == 1), up_call), "recall_up": rec_up,
        "precision_down": ratio(dn_call & (y == 0), dn_call), "recall_down": rec_dn,
        "balanced_accuracy": (rec_up + rec_dn) / 2 if rec_up is not None and rec_dn is not None else None,
        "false_direction_share": ratio(calls & ~ok, calls), "no_call": int((~calls).sum()),
        "brier": float(np.mean((p - y) ** 2)) if len(y) else None, "reliability": rel, "uncertain_margins": margins,
        "by_session": {d: _acc(F["day"].to_numpy() == d, ok) for d in sorted(F["day"].unique())},
        "by_bucket": {b: _acc(F["bucket"].to_numpy() == b, ok) for b in [x[0] for x in ol.BUCKETS]},
        "expiry_day": _acc(F["expiry_day"].to_numpy(bool), ok), "other_days": _acc(~F["expiry_day"].to_numpy(bool), ok),
        "rv_high": _acc(F["rv_high"].to_numpy(bool), ok), "rv_not_high": _acc(~F["rv_high"].to_numpy(bool), ok),
        "earliness_right_calls": {"n": int(len(early)), "median": float(np.median(early)) if len(early) else None,
                                  "mean": float(early.mean()) if len(early) else None},
        "up_share": float(np.nanmean(y)) if len(y) else None,
    }


def side_nets(F: pd.DataFrame, p: np.ndarray) -> np.ndarray:
    ce, pe = F["ce_net"].to_numpy(float), F["pe_net"].to_numpy(float)
    return np.where(p > 0.5, ce, np.where(p < 0.5, pe, np.nan))


def net_summary(days: np.ndarray, v: np.ndarray) -> Dict:
    v = np.asarray(v, float)
    ok = np.isfinite(v)
    if not ok.any():
        return {"n": 0, "mean_net": None, "ci95": [None, None]}
    lo, hi = ol.boot_ci(np.asarray(days)[ok], v[ok])
    return {"n": int(ok.sum()), "mean_net": float(v[ok].mean()), "ci95": [lo, hi]}


def pipeline(D: pd.DataFrame, p: np.ndarray, margin: float = PIPE_MARGIN, spacing: int = PIPE_SPACING_S) -> Dict:
    """Detector (RV_HIGH) -> engine (|p - 0.5| >= margin) -> the side's executable net; >= spacing s between trades."""
    rows = []
    hi = D["rv_high"].to_numpy(bool)
    det = D[hi]
    pd_ = np.asarray(p, float)[hi]
    last: Dict[str, int] = {}
    for k, (d, i) in enumerate(zip(det["day"], det["i"])):
        if not (np.isfinite(pd_[k]) and abs(pd_[k] - 0.5) >= margin):
            continue
        if d in last and i - last[d] < spacing:
            continue
        last[d] = int(i)
        rows.append(k)
    T = det.iloc[rows]
    pt = pd_[rows]
    days = T["day"].to_numpy()
    ce, pe = T["ce_net"].to_numpy(float), T["pe_net"].to_numpy(float)
    mom = T["mom60"].to_numpy(float)
    with np.errstate(invalid="ignore"):
        mom_side = np.where(mom > 0, ce, np.where(mom < 0, pe, np.nan))
        fade_side = np.where(mom > 0, pe, np.where(mom < 0, ce, np.nan))
    return {
        "detector_rows": int(hi.sum()),
        "detector_unresolved_share": float(1.0 - det["clean"].mean()) if len(det) else None,
        "trades": int(len(T)), "trades_clean_share": float(T["clean"].mean()) if len(T) else None,
        "ENGINE": net_summary(days, np.where(pt > 0.5, ce, pe)),
        "RANDOM": net_summary(days, (ce + pe) / 2.0), "MOM": net_summary(days, mom_side),
        "FADE": net_summary(days, fade_side), "PERFECT": net_summary(days, np.fmax(ce, pe)),
    }


def data_path(flow_dir: Path, days: Sequence[str]) -> Dict:
    used = {"IDX": ["ltp"], "CE/PE": ["strike", "expiry", "ltp", "best_bid", "best_ask", "volume", "oi"],
            "EQ": ["best_bid", "best_ask"], "row keys": ["ts", "token", "kind"]}
    head: List[str] = []
    for d in days:
        p = Path(flow_dir) / f"{d}.csv.gz"
        if p.exists():
            head = list(pd.read_csv(p, nrows=0).columns)
    flat = {c for v in used.values() for c in v}
    return {"used_by_inputs": used, "recorded_columns": head, "unused_here": [c for c in head if c not in flat],
            "kinds_dropped_on_load": "every kind other than IDX, CE, PE, EQ"}


# ─── fingerprints, run, report ──────────────────────────────────────────────────────────────────────────────────
def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    out = {}
    for p in paths:
        p = Path(p)
        out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    return out


def analyse(D: pd.DataFrame, info: Dict, n_boot: int = N_BOOT) -> Dict:
    p_eng, folds = loso(D, fit_engine, predict_engine)
    try:
        p_lgb, _ = loso(D, fit_lgb, predict_lgb)
    except ImportError:
        p_lgb = None
    Fm = D["first"].to_numpy(bool)
    F = D[Fm].reset_index(drop=True)
    pe = p_eng[Fm]
    primary = score(F, pe, n_boot)
    rules = {"ALWAYS_UP": np.ones(len(F)), "ALWAYS_DOWN": np.zeros(len(F)),
             "MOM": sign_rule(F["mom60"]), "FADE": sign_rule(-F["mom60"].to_numpy(float)),
             "ATM_FLOW": sign_rule(F["atm_flow60"])}
    for c in INPUTS + DESCRIPTIVE:
        rules[f"SIGN_{c}"] = sign_rule(F[c])
    desc_rules = {k: score(F, v, n_boot) for k, v in rules.items()}
    if p_lgb is not None:
        desc_rules["LGB_ENGINE"] = score(F, p_lgb[Fm], n_boot)
    options = {"ENGINE": net_summary(F["day"].to_numpy(), side_nets(F, pe)),
               "PERFECT": net_summary(F["day"].to_numpy(), side_nets(F, F["y"].to_numpy(float)))}
    for k in ("ALWAYS_UP", "ALWAYS_DOWN", "MOM", "FADE", "ATM_FLOW"):
        options[k] = net_summary(F["day"].to_numpy(), side_nets(F, rules[k]))
    full = fit_engine(D.loc[D["clean"], INPUTS].to_numpy(float), D.loc[D["clean"], "y"].to_numpy(float)) \
        if D["clean"].any() else None
    coverage = {c: float(np.isfinite(D[c].to_numpy(float)).mean()) for c in INPUTS + DESCRIPTIVE}
    verdict = gate(primary["accuracy"], primary["ci95"][0])
    return {
        "sessions": info["used"], "skipped_sessions": info["skipped"], "rv_thr": info.get("rv_thr"),
        "decision_rows": int(len(D)), "clean_rows": int(D["clean"].sum()), "episodes": int(len(F)),
        "episodes_up": int((F["y"] == 1).sum()), "episodes_down": int((F["y"] == 0).sum()),
        "input_coverage_all_rows": coverage,
        "primary": {"rule": "ENGINE", **primary, "gate": {"accuracy_min": GATE_ACC, "ci_low_above": GATE_LOW},
                    "verdict": verdict},
        "engine_description": describe(F, pe),
        "descriptive_rules": desc_rules,
        "options_view_first_rows": options,
        "pipeline_view": pipeline(D, p_eng),
        "engine_coefficients_all_sessions": None if full is None else
        {c: {"coef": float(w), "scale": float(s)} for c, w, s in zip(INPUTS, full["coef"], full["scale"])},
        "loso_folds": folds,
        "existing_models": EXISTING_AUDIT_7DEC,
        "rv_high_breakeven_accuracy": RV_HIGH_BREAKEVEN,
    }


def run(report: Path = REPORT, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR, out_dir: Path = OUT_DIR,
        days: Sequence[str] = STAGE0_DAYS, n_boot: int = N_BOOT,
        fingerprint_files: Sequence[Path] = tuple(FINGERPRINT_FILES)) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Stage 0 runs once")
    before = fingerprints(fingerprint_files)
    started = datetime.now()
    D, info = assemble(days, flow_dir, ledger_dir, out_dir)
    if D.empty:
        rep = {"verdict": "NO_DATA", "skipped_sessions": info["skipped"]}
    else:
        rep = analyse(D, info, n_boot)
        rep["data_path"] = data_path(flow_dir, info["used"])
    after = fingerprints(fingerprint_files)
    rep.update({"protocol": "docs/SCALP_RESEARCH.md Part AC (2a4107e)",
                "generated_at": started.isoformat(timespec="seconds"),
                "seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    if "primary" not in rep:
        print(json.dumps(ol._clean(rep), indent=2))
        return
    pr = rep["primary"]
    print(f"Sessions {len(rep['sessions'])}, episodes {rep['episodes']} (up {rep['episodes_up']}, "
          f"down {rep['episodes_down']})")
    print(f"ENGINE accuracy {pr['accuracy']:.3f}  95% {pr['ci95']}  -> {pr['verdict']}")
    for k, v in rep["descriptive_rules"].items():
        print(f"  {k:<22} {v['accuracy']:.3f}  {v['ci95']}")
    print("Options view:", json.dumps(ol._clean(rep["options_view_first_rows"])))
    print("Pipeline view:", json.dumps(ol._clean(rep["pipeline_view"])))
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "stage0":
        if _market_hours(datetime.now()):
            print("Refused: Stage 0 is a heavy job; run it after 15:45 on weekdays.")
            return 2
        try:
            print_summary(run())
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("No Stage 0 report yet. Run after 15:45: python -m ml_pipeline.direction_engine stage0")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
