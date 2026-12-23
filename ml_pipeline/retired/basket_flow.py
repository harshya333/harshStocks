"""
Part AD — Basket Flow, Stage 0 (research only). Pre-registered in docs/SCALP_RESEARCH.md "Part AD"
(8 Dec 2026, a11ac56), committed BEFORE this code and before the Part AC result existed, and its amendment A
(e507732: the primary is scored on ALL clean decision rows, not first rows); every number below is fixed by that text.

Mechanism: NIFTY can rise 40 points in 5 minutes only if its heavy stocks are bought aggressively in size, and big
orders are worked over minutes by execution algorithms. So the executed trades of the heavy stocks should lean the way
the next clean move goes: broadly (many stocks), persistently (minute after minute) and in rupees.

Reads:  data/flow_1s/<day>.csv.gz -- EQ rows (the inputs) and IDX rows (report-only baselines and earliness); every
        other kind is dropped on load, before anything is computed (owner's rule, 7 Dec 2026).
        data/outcome_ledger/<day>.pkl -- the Part Z tables (labels, executable CE/PE nets), read-only.
Writes: data/basket_flow/<day>.pkl (per-session input tables) and ml_pipeline/models/basket_flow/stage0_report.json.
Nothing imports this module (ML server, recorder, EOD job, UI, order-flow test, Part X, Part Z, Part AC). No signal,
no order.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.basket_flow stage0     # runs once; refuses if the report exists
  python -m ml_pipeline.basket_flow status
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

from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR
from .orderflow_v2 import sigma, zchg

logger = logging.getLogger("BasketFlow")

OUT_DIR = PROJECT_ROOT / "data" / "basket_flow"
REPORT_DIR = MODELS_DIR / "basket_flow"
REPORT = REPORT_DIR / "stage0_report.json"
TABLE_VERSION = 1
PROTOCOL = "docs/SCALP_RESEARCH.md Part AD (a11ac56) + amendment A (e507732)"

# ── sessions, grid, raw columns (Part AD "Data and labels") ──
STAGE0_DAYS = ("2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07")
KINDS = ("EQ", "IDX")                          # EQ = inputs; IDX = report-only baselines and earliness
META_COLS = ["ts", "token", "kind", "symbol"]
NUM_COLS = ["ltp", "best_bid", "best_ask", "volume"]
FFILL_S = 10
# ── inputs (Part AD "The five inputs") ──
FLOW_WINDOWS = (60, 300, 900)
FLOW_MIN_SECS = 10                             # stock-seconds with volume in the window
COH_WIN, COH_THR, MIN_STOCKS = 300, 0.10, 5
PERSIST_BLOCK, PERSIST_BLOCKS = 60, 15
INPUTS = ["bflow60", "bflow300", "bflow900", "coherence300", "persist900"]
REPORT_ONLY = ["mom60", "early_up", "early_dn"]   # never inputs (mom60 is a baseline; earliness uses the future)
# ── rule and gate (Part AD "The rule" / "Stage 0 gate") ──
CLIP = 4.0
LR_C = 1.0
GATE_ACC, GATE_Q, GATE_LOW = 0.56, 0.0125, 0.50
RV_HIGH_BREAKEVEN = 0.587
MARGINS = (0.10, 0.25, 0.50, 1.00)
PIPE_MARGIN, PIPE_SPACING_S = 0.25, 300
N_BOOT, SEED = 2000, 7
RELIABILITY_EDGES = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
EXISTING_AUDIT_7DEC = {"source": "7 Dec 2026 audit of the old order-flow model (cached walk-forward predictions, "
                                 "2/4/7 Dec): right side when exactly one side hit its target",
                       "y10": 0.470, "y15": 0.479, "y20": 0.506, "part_y_stage0": 0.469}
PART_AC_PROTOCOL = "docs/SCALP_RESEARCH.md Part AC"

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


# ─── raw data on the 1-s grid ───────────────────────────────────────────────────────────────────────────────────
def second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


def read_flow(path) -> pd.DataFrame:
    """Recorder rows of the allowed kinds only. Rows of any other kind are dropped before any value is parsed."""
    head = pd.read_csv(path, nrows=0).columns
    raw = pd.read_csv(path, usecols=[c for c in head if c in META_COLS + NUM_COLS],
                      dtype={"ts": str, "token": str, "kind": str, "symbol": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()
    for c in NUM_COLS:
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
    for tok, g in raw.groupby("token", sort=False):
        meta = g.iloc[-1]
        f = g.set_index("ts")[cols].reindex(grid).ffill(limit=FFILL_S)
        for c in NUM_COLS:
            if c not in f.columns:
                f[c] = np.nan
        sym = meta["symbol"] if "symbol" in meta and isinstance(meta["symbol"], str) else str(tok)
        out.append({"kind": str(meta["kind"]), "symbol": sym, "f": f})
    return out


# ─── building blocks (pure functions) ───────────────────────────────────────────────────────────────────────────
def _a(f: pd.DataFrame, c: str) -> np.ndarray:
    return f[c].to_numpy(float)


def lag(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[:len(x) - k]
    return out


def roll_sum(x: np.ndarray, w: int) -> np.ndarray:
    """Sum over the last w seconds up to and including each second; cut at the start of the grid (09:15:00)."""
    return pd.Series(np.asarray(x, float)).rolling(w, min_periods=1).sum().to_numpy()


def stock_flow(f: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(signed rupees S, rupees R, volume increase dv) per second of one stock.
    dv = volume increase over the previous grid second (0 if not positive; 0 at the first second);
    sgn = +1 if LTP >= the previous second's best ask, -1 if <= its best bid, else 0 (Part Y's aggressor rule);
    R = dv x LTP; S = sgn x R."""
    ltp, vol = _a(f, "ltp"), _a(f, "volume")
    b0, a0 = lag(_a(f, "best_bid"), 1), lag(_a(f, "best_ask"), 1)
    dv = np.r_[np.nan, np.diff(vol)]
    dv = np.where(np.isfinite(dv) & (dv > 0), dv, 0.0)
    with np.errstate(invalid="ignore"):
        sgn = np.where(ltp >= a0, 1.0, np.where(ltp <= b0, -1.0, 0.0))
        R = np.where(np.isfinite(ltp) & (ltp > 0), dv * ltp, 0.0)
    return sgn * R, R, dv


def basket_flow(S: np.ndarray, R: np.ndarray, active: np.ndarray, w: int) -> np.ndarray:
    """Sum of signed rupees / sum of rupees over the last w s, all stocks pooled. NaN if fewer than FLOW_MIN_SECS
    stock-seconds had volume, or the denominator is 0."""
    n, d, a = roll_sum(S, w), roll_sum(R, w), roll_sum(active, w)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((a >= FLOW_MIN_SECS) & (d > 0), n / d, np.nan)


def coherence(per_stock: List[Tuple[np.ndarray, np.ndarray]], w: int = COH_WIN) -> np.ndarray:
    """(stocks with their own w-s ratio > +COH_THR minus stocks below -COH_THR) / stocks with a ratio; NaN if fewer than
    MIN_STOCKS stocks have a ratio."""
    if not per_stock:
        return np.array([])
    ratios = []
    for S, R in per_stock:
        n, d = roll_sum(S, w), roll_sum(R, w)
        with np.errstate(invalid="ignore", divide="ignore"):
            ratios.append(np.where(d > 0, n / d, np.nan))
    M = np.vstack(ratios)
    have = np.isfinite(M).sum(0)
    with np.errstate(invalid="ignore"):
        up, dn = (M > COH_THR).sum(0), (M < -COH_THR).sum(0)
        return np.where(have >= MIN_STOCKS, (up - dn) / np.maximum(have, 1), np.nan)


def persistence(S: np.ndarray, block: int = PERSIST_BLOCK, blocks: int = PERSIST_BLOCKS) -> np.ndarray:
    """Mean over the last `blocks` one-minute blocks ending at each second of the sign of the block's basket flow.
    A block with no signed rupees, or before 09:15:00, counts 0."""
    s = np.sign(roll_sum(S, block))
    tot = np.zeros(len(S))
    for j in range(blocks):
        tot += np.nan_to_num(lag(s, j * block), nan=0.0)
    return tot / blocks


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


def build_inputs(day: str, raw: pd.DataFrame, grid: Optional[pd.DatetimeIndex] = None) -> Tuple[pd.DataFrame, Dict]:
    """The five inputs (plus the report-only columns) at every 5-s decision second, and per-stock statistics."""
    grid = second_grid(day) if grid is None else grid
    n = len(grid)
    dec = decision_seconds(n)
    inst = frames(raw, grid)
    cols = ["i"] + INPUTS + REPORT_ONLY
    stats: Dict = {"stocks": [], "unsigned_rupee_share": {}}
    stocks = [v for v in inst if v["kind"] == "EQ"]
    if not len(dec):
        return pd.DataFrame(columns=cols), stats
    nan = np.full(n, np.nan)
    G: Dict[str, np.ndarray] = {}
    if stocks:
        S_all, R_all, act = np.zeros(n), np.zeros(n), np.zeros(n)
        per_stock = []
        for v in stocks:
            S, R, dv = stock_flow(v["f"])
            S_all += S
            R_all += R
            act += (dv > 0).astype(float)
            per_stock.append((S, R))
            tot = R.sum()
            stats["stocks"].append(v["symbol"])
            stats["unsigned_rupee_share"][v["symbol"]] = float(R[S == 0].sum() / tot) if tot > 0 else None
        for w in FLOW_WINDOWS:
            G[f"bflow{w}"] = basket_flow(S_all, R_all, act, w)
        G["coherence300"] = coherence(per_stock)
        G["persist900"] = persistence(S_all)
    else:
        for c in INPUTS:
            G[c] = nan.copy()
    idx = next((v["f"] for v in inst if v["kind"] == "IDX"), None)
    ix = _a(idx, "ltp") if idx is not None else nan.copy()
    G["mom60"] = zchg(ix, sigma(ix), 60)
    out = pd.DataFrame({"i": dec})
    for c in INPUTS + ["mom60"]:
        out[c] = G[c][dec]
    er = [earliness(ix, int(i)) for i in dec]
    out["early_up"], out["early_dn"] = [e[0] for e in er], [e[1] for e in er]
    return out[cols], stats


def build_day(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> Tuple[pd.DataFrame, Dict]:
    src, out = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / f"{day}.pkl"
    if out.exists() and src.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        try:
            obj = pd.read_pickle(out)
            if obj.get("version") == TABLE_VERSION:
                return obj["inputs"], obj["stats"]
        except Exception as exc:                # unreadable cache -> rebuild
            logger.warning("cache %s unreadable (%s); rebuilding", out, exc)
    X, stats = build_inputs(day, read_flow(src))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "day": day, "inputs": X, "stats": stats}, out)
    return X, stats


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
    """Labelled decision rows of every session with a Part Z table, joined with the inputs. info["inputs"] keeps each
    session's full input table (all decision seconds, no labels) for the BASKET scales."""
    parts, tables = [], {}
    info: Dict = {"used": [], "skipped": [], "expiry_day": {}, "inputs": {}, "stats": {}}
    for d in days:
        L = load_ledger(d, ledger_dir)
        if L is None or not (Path(flow_dir) / f"{d}.csv.gz").exists():
            info["skipped"].append(d)
            continue
        table, meta = L
        tables[d] = table
        info["used"].append(d)
        info["expiry_day"][d] = bool(meta.get("expiry_day"))
        X, stats = build_day(d, flow_dir, out_dir)
        info["inputs"][d], info["stats"][d] = X, stats
        T = table[table["decision"] & table["cls_index"].notna()]
        T = T[["day", "i", "t", "bucket", "rv300", "cls_index", "ce_net", "pe_net"]].copy()
        parts.append(T.merge(X, on="i", how="left"))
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


# ─── BASKET (fixed signs, scales only) and FIT (description) ────────────────────────────────────────────────────
def _scale_of(X: np.ndarray) -> np.ndarray:
    X = np.asarray(X, float)
    with np.errstate(invalid="ignore"):
        s = np.nanstd(X, axis=0) if len(X) else np.ones(X.shape[1])
    return np.where(np.isfinite(s) & (s > 0), s, 1.0)


def _prep(X: np.ndarray, scale: np.ndarray) -> np.ndarray:
    Z = np.asarray(X, float) / scale
    return np.clip(np.nan_to_num(Z, nan=0.0, posinf=CLIP, neginf=-CLIP), -CLIP, CLIP)


def basket_score(X: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Mean of the five inputs, each divided by its scale and clipped to +-4; a missing input counts 0."""
    return _prep(X, scale).mean(axis=1)


def loso_basket(D: pd.DataFrame, inputs_by_day: Dict[str, pd.DataFrame]) -> Tuple[np.ndarray, Dict]:
    """Each session's score uses scales from the other sessions' decision rows only (all rows; labels not used)."""
    score = np.full(len(D), np.nan)
    scales: Dict[str, List[float]] = {}
    for d in sorted(D["day"].unique()):
        others = [inputs_by_day[o][INPUTS] for o in inputs_by_day if o != d]
        if not others:
            continue
        sc = _scale_of(pd.concat(others, ignore_index=True).to_numpy(float))
        te = (D["day"] == d).to_numpy()
        score[te] = basket_score(D.loc[te, INPUTS].to_numpy(float), sc)
        scales[d] = [float(v) for v in sc]
    return score, scales


def as_p(score: np.ndarray) -> np.ndarray:
    """UP if score > 0, DOWN if < 0; exactly 0 or missing -> 0.5 (counted wrong)."""
    s = np.asarray(score, float)
    return np.where(np.isfinite(s), 0.5 + 0.5 * np.sign(s), 0.5)


def fit_lr(X: np.ndarray, y: np.ndarray) -> Dict:
    """Part AC's ENGINE recipe: logistic regression without intercept on mirrored rows, p(-x) = 1 - p(x)."""
    from sklearn.linear_model import LogisticRegression
    scale = _scale_of(X)
    Z = _prep(X, scale)
    lr = LogisticRegression(fit_intercept=False, C=LR_C, solver="lbfgs", max_iter=1000)
    lr.fit(np.vstack([Z, -Z]), np.r_[y, 1.0 - np.asarray(y, float)])
    return {"scale": scale, "coef": lr.coef_[0].astype(float)}


def predict_lr(model: Dict, X: np.ndarray) -> np.ndarray:
    z = _prep(X, model["scale"]) @ model["coef"]
    return 1.0 / (1.0 + np.exp(-z))


def loso_fit(D: pd.DataFrame) -> np.ndarray:
    p = np.full(len(D), np.nan)
    for d in sorted(D["day"].unique()):
        tr = D[(D["day"] != d) & D["clean"]]
        if tr.empty:
            continue
        te = (D["day"] == d).to_numpy()
        p[te] = predict_lr(fit_lr(tr[INPUTS].to_numpy(float), tr["y"].to_numpy(float)),
                           D.loc[te, INPUTS].to_numpy(float))
    return p


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
def correct(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p, y = np.asarray(p, float), np.asarray(y, float)
    with np.errstate(invalid="ignore"):
        return ((p > 0.5) & (y == 1.0)) | ((p < 0.5) & (y == 0.0))


def sign_rule(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    return np.where(np.isfinite(x), 0.5 + 0.5 * np.sign(x), 0.5)


def boot_acc(days: np.ndarray, ok: np.ndarray, qs: Sequence[float] = (0.025, 0.975), n_boot: int = N_BOOT,
             seed: int = SEED) -> List[float]:
    """Quantiles of the pooled accuracy, resampling whole sessions with replacement."""
    days, ok = np.asarray(days), np.asarray(ok, float)
    if not len(ok):
        return [float("nan")] * len(qs)
    _, inv = np.unique(days, return_inverse=True)
    num, cnt = np.bincount(inv, weights=ok), np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(num), size=(n_boot, len(num)))
    acc = num[idx].sum(axis=1) / cnt[idx].sum(axis=1)
    return [float(v) for v in np.quantile(acc, list(qs))]


def score(F: pd.DataFrame, p: np.ndarray, n_boot: int = N_BOOT) -> Dict:
    ok = correct(p, F["y"].to_numpy())
    lo, hi = boot_acc(F["day"].to_numpy(), ok, (0.025, 0.975), n_boot)
    return {"n": int(len(F)), "accuracy": float(ok.mean()) if len(ok) else float("nan"), "ci95": [lo, hi]}


def gate(accuracy: float, low: float) -> str:
    """Stage 1 opens only if accuracy >= 0.56 AND the session-bootstrap 1.25 % point > 0.50."""
    return "STAGE1_OPEN" if (np.isfinite(accuracy) and np.isfinite(low) and accuracy >= GATE_ACC and low > GATE_LOW) \
        else "STOP"


def _acc(mask: np.ndarray, ok: np.ndarray) -> Dict:
    mask = np.asarray(mask, bool)
    return {"n": int(mask.sum()), "accuracy": float(ok[mask].mean()) if mask.any() else None}


def describe(F: pd.DataFrame, s: np.ndarray, p_fit: np.ndarray) -> Dict:
    """BASKET description on the first rows (never a gate); calibration from FIT."""
    y = F["y"].to_numpy(float)
    p = as_p(s)
    ok = correct(p, y)
    up_call, dn_call = p > 0.5, p < 0.5
    calls = up_call | dn_call

    def ratio(a, b):
        return float(a.sum() / b.sum()) if b.sum() else None

    rec_up, rec_dn = ratio(up_call & (y == 1), y == 1), ratio(dn_call & (y == 0), y == 0)
    margins = []
    for mg in MARGINS:
        cov = np.abs(np.nan_to_num(s, nan=0.0)) >= mg
        margins.append({"margin": mg, "coverage": float(cov.mean()) if len(cov) else None,
                        "accuracy_covered": float(ok[cov].mean()) if cov.any() else None, "n_covered": int(cov.sum())})
    rel = []
    for a, b in zip(RELIABILITY_EDGES[:-1], RELIABILITY_EDGES[1:]):
        m = (p_fit >= a) & ((p_fit < b) if b < 1.0 else (p_fit <= b))
        rel.append({"bin": [a, b], "n": int(m.sum()), "mean_p": float(p_fit[m].mean()) if m.any() else None,
                    "up_share": float(y[m].mean()) if m.any() else None})
    early = np.where(y == 1, F["early_up"].to_numpy(float), F["early_dn"].to_numpy(float))[ok]
    early = early[np.isfinite(early)]
    return {
        "precision_up": ratio(up_call & (y == 1), up_call), "recall_up": rec_up,
        "precision_down": ratio(dn_call & (y == 0), dn_call), "recall_down": rec_dn,
        "balanced_accuracy": (rec_up + rec_dn) / 2 if rec_up is not None and rec_dn is not None else None,
        "false_direction_share": ratio(calls & ~ok, calls), "no_call": int((~calls).sum()),
        "uncertain_margins": margins,
        "fit_brier": float(np.nanmean((p_fit - y) ** 2)) if len(y) else None, "fit_reliability": rel,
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


def pipeline(D: pd.DataFrame, s: np.ndarray, margin: float = PIPE_MARGIN, spacing: int = PIPE_SPACING_S) -> Dict:
    """Detector (RV_HIGH) -> BASKET (|score| >= margin) -> the side's executable net; >= spacing s between trades."""
    rows = []
    hi = D["rv_high"].to_numpy(bool)
    det = D[hi]
    sd = np.asarray(s, float)[hi]
    last: Dict[str, int] = {}
    for k, (d, i) in enumerate(zip(det["day"], det["i"])):
        if not (np.isfinite(sd[k]) and abs(sd[k]) >= margin):
            continue
        if d in last and i - last[d] < spacing:
            continue
        last[d] = int(i)
        rows.append(k)
    T = det.iloc[rows]
    st = sd[rows]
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
        "BASKET": net_summary(days, np.where(st > 0, ce, pe)),
        "RANDOM": net_summary(days, (ce + pe) / 2.0), "MOM": net_summary(days, mom_side),
        "FADE": net_summary(days, fade_side), "PERFECT": net_summary(days, np.fmax(ce, pe)),
    }


def data_path(flow_dir: Path, days: Sequence[str]) -> Dict:
    used = {"EQ": ["symbol", "ltp", "best_bid", "best_ask", "volume"], "IDX (report only)": ["ltp"],
            "row keys": ["ts", "token", "kind"]}
    head: List[str] = []
    for d in days:
        p = Path(flow_dir) / f"{d}.csv.gz"
        if p.exists():
            head = list(pd.read_csv(p, nrows=0).columns)
    flat = {c for v in used.values() for c in v}
    return {"used_by_inputs": used, "recorded_columns": head, "unused_here": [c for c in head if c not in flat],
            "kinds_dropped_on_load": "every kind other than EQ and IDX"}


# ─── other parts' Stage 0 reports: fingerprinted, Part AC quoted (never recomputed) ─────────────────────────────
def other_reports(models_dir: Path = MODELS_DIR) -> List[Path]:
    own = (Path(models_dir) / REPORT_DIR.name).resolve()
    return sorted(p for p in Path(models_dir).glob("*/stage0_report.json") if p.parent.resolve() != own)


def quote_part_ac(paths: Sequence[Path], days: Sequence[str]) -> Optional[Dict]:
    for p in paths:
        try:
            rep = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            continue
        if not str(rep.get("protocol", "")).startswith(PART_AC_PROTOCOL):
            continue
        by = rep.get("engine_description", {}).get("by_session", {})
        common = {d: by[d] for d in days if d in by}
        n = sum(v.get("n") or 0 for v in common.values())
        right = sum((v.get("n") or 0) * (v.get("accuracy") or 0.0) for v in common.values())
        return {"source": str(p), "protocol": rep.get("protocol"),
                "primary": {k: rep.get("primary", {}).get(k) for k in ("n", "accuracy", "ci95", "verdict")},
                "common_sessions": common, "common_sessions_accuracy": (right / n) if n else None}
    return None


# ─── fingerprints, run, report ──────────────────────────────────────────────────────────────────────────────────
def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    out = {}
    for p in paths:
        p = Path(p)
        out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    return out


def rules_on(R: pd.DataFrame, s: np.ndarray, p_fit: np.ndarray, n_boot: int) -> Dict[str, Dict]:
    """BASKET, FIT, the baselines and each input's sign rule, scored on the rows R (description)."""
    rules = {"BASKET": as_p(s), "FIT": p_fit, "ALWAYS_UP": np.ones(len(R)), "ALWAYS_DOWN": np.zeros(len(R)),
             "MOM": sign_rule(R["mom60"]), "FADE": sign_rule(-R["mom60"].to_numpy(float))}
    for c in INPUTS:
        rules[f"SIGN_{c}"] = sign_rule(R[c])
    return {k: score(R, v, n_boot) for k, v in rules.items()}


def options_view(R: pd.DataFrame, s: np.ndarray) -> Dict:
    days = R["day"].to_numpy()
    mom = R["mom60"].to_numpy(float)
    out = {"BASKET": net_summary(days, side_nets(R, as_p(s))),
           "PERFECT": net_summary(days, side_nets(R, R["y"].to_numpy(float))),
           "ALWAYS_UP": net_summary(days, side_nets(R, np.ones(len(R)))),
           "ALWAYS_DOWN": net_summary(days, side_nets(R, np.zeros(len(R)))),
           "MOM": net_summary(days, side_nets(R, sign_rule(mom))),
           "FADE": net_summary(days, side_nets(R, sign_rule(-mom)))}
    return out


def analyse(D: pd.DataFrame, info: Dict, n_boot: int = N_BOOT) -> Dict:
    """Primary (amendment A): BASKET accuracy on ALL clean decision rows; first rows and clean RV_HIGH rows are
    description only."""
    s_all, scales = loso_basket(D, info["inputs"])
    p_fit_all = loso_fit(D)
    views = {"all_clean": D["clean"].to_numpy(bool), "first_rows": D["first"].to_numpy(bool),
             "clean_rv_high": D["clean"].to_numpy(bool) & D["rv_high"].to_numpy(bool)}
    Cm = views["all_clean"]
    C = D[Cm].reset_index(drop=True)
    s, p_fit = s_all[Cm], p_fit_all[Cm]
    ok = correct(as_p(s), C["y"].to_numpy())
    primary = score(C, as_p(s), n_boot)
    low_gate = boot_acc(C["day"].to_numpy(), ok, (GATE_Q,), n_boot)[0]
    verdict = gate(primary["accuracy"], low_gate)
    by_view = {}
    for name, m in views.items():
        R = D[m].reset_index(drop=True)
        by_view[name] = rules_on(R, s_all[m], p_fit_all[m], n_boot)
    Fm = views["first_rows"]
    F = D[Fm].reset_index(drop=True)
    full = fit_lr(D.loc[D["clean"], INPUTS].to_numpy(float), D.loc[D["clean"], "y"].to_numpy(float)) \
        if D["clean"].any() else None
    return {
        "sessions": info["used"], "skipped_sessions": info["skipped"], "rv_thr": info.get("rv_thr"),
        "decision_rows": int(len(D)), "clean_rows": int(len(C)), "clean_rows_up": int((C["y"] == 1).sum()),
        "clean_rows_down": int((C["y"] == 0).sum()), "episodes": int(len(F)),
        "episodes_up": int((F["y"] == 1).sum()), "episodes_down": int((F["y"] == 0).sum()),
        "input_coverage_all_rows": {c: float(np.isfinite(D[c].to_numpy(float)).mean()) for c in INPUTS},
        "primary": {"rule": "BASKET", "rows": "all clean decision rows (amendment A)", **primary,
                    "gate_low_q": GATE_Q, "gate_low": low_gate,
                    "gate": {"accuracy_min": GATE_ACC, "q": GATE_Q, "low_above": GATE_LOW}, "verdict": verdict},
        "basket_description_all_clean": describe(C, s, p_fit),
        "basket_description_first_rows": describe(F, s_all[Fm], p_fit_all[Fm]),
        "rules_by_view": by_view,
        "options_view_first_rows": options_view(F, s_all[Fm]),
        "options_view_all_clean": options_view(C, s),
        "basket_scales_by_left_out_session": {d: dict(zip(INPUTS, v)) for d, v in scales.items()},
        "pipeline_view": pipeline(D, s_all),
        "fit_coefficients_all_sessions": None if full is None else
        {c: {"coef": float(w), "scale": float(sc)} for c, w, sc in zip(INPUTS, full["coef"], full["scale"])},
        "stocks_by_session": {d: st["stocks"] for d, st in info["stats"].items()},
        "unsigned_rupee_share_by_session": {d: st["unsigned_rupee_share"] for d, st in info["stats"].items()},
        "existing_models": EXISTING_AUDIT_7DEC,
        "rv_high_breakeven_accuracy": RV_HIGH_BREAKEVEN,
    }


def run(report: Path = REPORT, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR, out_dir: Path = OUT_DIR,
        days: Sequence[str] = STAGE0_DAYS, n_boot: int = N_BOOT,
        fingerprint_files: Optional[Sequence[Path]] = None, models_dir: Path = MODELS_DIR) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Stage 0 runs once")
    others = other_reports(models_dir)
    files = list(FINGERPRINT_FILES if fingerprint_files is None else fingerprint_files) + others
    before = fingerprints(files)
    started = datetime.now()
    D, info = assemble(days, flow_dir, ledger_dir, out_dir)
    if D.empty:
        rep = {"verdict": "NO_DATA", "skipped_sessions": info["skipped"]}
    else:
        rep = analyse(D, info, n_boot)
        rep["data_path"] = data_path(flow_dir, info["used"])
        rep["part_ac_quoted"] = quote_part_ac(others, info["used"])
    after = fingerprints(files)
    rep.update({"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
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
    print(f"Sessions {len(rep['sessions'])}, clean rows {rep['clean_rows']} (up {rep['clean_rows_up']}, down "
          f"{rep['clean_rows_down']}), episodes {rep['episodes']} (up {rep['episodes_up']}, "
          f"down {rep['episodes_down']})")
    print(f"BASKET accuracy on all clean rows {pr['accuracy']:.3f}  95% {pr['ci95']}  1.25% point "
          f"{pr['gate_low']:.3f}  -> {pr['verdict']}")
    views = rep["rules_by_view"]
    print(f"  {'rule':<22} " + "  ".join(f"{v:>26}" for v in views))
    for k in views["all_clean"]:
        print(f"  {k:<22} " + "  ".join(f"{views[v][k]['accuracy']:.3f} [{views[v][k]['ci95'][0]:.3f}, "
                                        f"{views[v][k]['ci95'][1]:.3f}]".rjust(26) for v in views))
    print("Options view (first rows):", json.dumps(ol._clean(rep["options_view_first_rows"])))
    print("Options view (all clean):", json.dumps(ol._clean(rep["options_view_all_clean"])))
    print("Pipeline view:", json.dumps(ol._clean(rep["pipeline_view"])))
    print("Part AC quoted:", json.dumps(ol._clean(rep.get("part_ac_quoted"))))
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
            print("No Stage 0 report yet. Run after 15:45: python -m ml_pipeline.basket_flow stage0")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
