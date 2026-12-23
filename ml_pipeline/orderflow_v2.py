"""
Order-flow model v2: direction from the full order book (research only). Pre-registered in docs/SCALP_RESEARCH.md
Part Y and "Part Y amendment A" (7 Dec 2026), both committed BEFORE this code. Every number below is fixed by that text;
do not change them after results.

Reads data/flow_1s/<day>.csv.gz only. Writes ONLY data/orderflow_v2/ (per-session tables) and
ml_pipeline/models/orderflow_v2/ (Stage 0 / Stage 1 reports and cache). It is not imported by the ML server, the
recorder or the EOD job, and it never touches the running order-flow test (Parts K/L/O/P/T/U) or Part X.
No live signals and no orders. Futures, stocks and options books are inputs; only ATM NIFTY CE / PE buys are simulated.

Decisions every 30 s, 09:30:00-15:00:00. Label on the NIFTY index: R = index at decision + 1 s, MOVE = the next 300 s
reach R + 20 or R - 20, UP = R + 20 first.
  Part A = P(MOVE): LightGBM on 22 features (mirrored rows), symmetrised A_s = (A(x) + A(mirror x)) / 2.
  Part B = P(UP | MOVE): logistic regression without intercept on the 17 directional features, so B(mirror x) = 1 - B(x).
  D = A_s (2B - 1). Signal if |D| >= t: buy the ATM CE (D > 0) or PE (D < 0) at the ask 1 s later; exit at the bid 1 s
  after the index touches a barrier (stop: -Rs0.50) or at decision + 301 s. t gives 4 signals a training session.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.orderflow_v2 status
  python -m ml_pipeline.orderflow_v2 stage0      # Stage 0 stop rule; runs once
  python -m ml_pipeline.orderflow_v2 update      # Stage 1 forward test (only after a Stage 0 pass)
"""
import hashlib
import json
import logging
import sys
import warnings
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import LOT_SIZE_NIFTY, MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR, charges_per_unit

logger = logging.getLogger("OrderFlowV2")
OUT_DIR = PROJECT_ROOT / "data" / "orderflow_v2"
MODEL_DIR = MODELS_DIR / "orderflow_v2"
STAGE0_REPORT = MODEL_DIR / "stage0_report.json"
STAGE1_REPORT = MODEL_DIR / "stage1_report.json"
STAGE1_CACHE = MODEL_DIR / "stage1_cache.pkl"
TABLE_VERSION = 1

# ── grid, labels, trade rule (Part Y + Y-A1/Y-A2) ──
FFILL_S = 10
DECIDE_EVERY_S = 30
DECIDE_FROM, DECIDE_TO = "09:30:00", "15:00:00"
BARRIER = 20.0
HORIZON_S = 300
ENTRY_DELAY_S = 1
REACT_S = 1                     # Y-A2: exit 1 s after the barrier-hit second
EXIT_SEARCH_S = 10
STOP_SLIP = 0.50
MIN_SELL = 0.05
COOLDOWN_S = 60
MAX_SIGNALS = 5
TARGET_SIGNALS = 4.0
N_T_GRID = 300
# ── features (Part Y definitions + Y-A3) ──
SIG_WIN, SIG_MIN = 900, 300
REL_WIN, REL_MIN = 900, 300
DEPTH_WIN, DEPTH_MIN = 300, 30
AGGR_WIN, AGGR_MIN_SECS = 60, 10
MIN_STOCKS = 5
DIRECTIONAL = ["ix_rz15", "ix_rz60", "ix_rz300", "syn_lead15", "fut_imb5", "fut_mlofi60",
               "stk_imb5", "stk_rz60", "stk_mlofi15", "stk_mlofi60", "stk_aggr60",
               "opt_imb5_diff", "opt_nimb1_diff", "opt_mlofi60_diff", "opt_aggr60_diff", "opt_size1_diff",
               "opt_vol_ratio"]
NONDIRECTIONAL = ["vol_reach", "rv_ratio", "opt_spread_rel", "opt_act_rel", "stk_depth_rel"]
FEATURES = DIRECTIONAL + NONDIRECTIONAL
# ── models (Part Y + Y-A4) ──
LGB_PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=7, min_child_samples=200, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, random_state=7, verbosity=-1, n_jobs=1)
LR_C = 0.1
LR_CLIP = 4.0
# ── sessions and stages ──
ELIGIBLE_L2_SHARE = 0.90
MIN_TRAIN_HOURS = 2.0
FULL_FROM, FULL_TO = "09:35:00", "14:30:00"
STAGE0_LAST_DAY = "2026-12-07"
FIRST_TEST_DAY = "2026-12-08"   # Y-A5: the code was committed on the night of 7 Dec
STAGE0_GATE = 0.52
LOOKS = (10, 20, 30)
FUTILITY_LOOK = 20
BAR = {"signals_per_session": 2.5, "direction": 0.55, "direction_low": 0.50, "pf": 1.2, "futility_direction": 0.52}
N_BOOT = 10_000
SEED = 7

BID_PX = ["best_bid"] + [f"bid_px{k}" for k in range(2, 6)]
BID_Q = ["bid_qty1"] + [f"bid_q{k}" for k in range(2, 6)]
ASK_PX = ["best_ask"] + [f"ask_px{k}" for k in range(2, 6)]
ASK_Q = ["ask_qty1"] + [f"ask_q{k}" for k in range(2, 6)]
BOOK_COLS = ["ltp", "volume", "bid_orders1", "ask_orders1", "bid_qty5", "ask_qty5"] + BID_PX + BID_Q + ASK_PX + ASK_Q
META_COLS = ["ts", "token", "kind", "symbol", "strike", "expiry"]
FINGERPRINT_FILES = [MODELS_DIR / "orderflow_live" / f"{k}.pkl" for k in ("y10", "y15", "y20")] + [
    MODELS_DIR / "orderflow_model_report.json", MODELS_DIR / "orderflow_live_parity.json",
    PROJECT_ROOT / "data" / "flow_features" / "wf_cache.cache", MODELS_DIR / "moment_start" / "moment_start_report.json"]


# ─── raw data on the 1-s grid ────────────────────────────────────────────────
def second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


def read_raw(path) -> pd.DataFrame:
    head = pd.read_csv(path, nrows=0).columns
    raw = pd.read_csv(path, usecols=[c for c in head if c in META_COLS + BOOK_COLS],
                      dtype={"token": str, "kind": str, "symbol": str, "expiry": str})
    raw["ts"] = pd.to_datetime(raw["ts"])
    return raw


def frames(raw: pd.DataFrame, grid: pd.DatetimeIndex) -> Dict[str, Dict]:
    """One frame per instrument on the 1-s grid, forward-filled at most FFILL_S (as orderflow_features.frames)."""
    raw = raw[(raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    raw = raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    cols = [c for c in BOOK_COLS if c in raw.columns]
    inst = {}
    for tok, g in raw.groupby("token", sort=False):
        meta = g.iloc[-1]
        f = g.set_index("ts")[cols].apply(pd.to_numeric, errors="coerce").reindex(grid).ffill(limit=FFILL_S)
        for c in BOOK_COLS:
            if c not in f.columns:
                f[c] = np.nan              # files before 30 Nov have no levels 2-5
        inst[tok] = {"kind": meta["kind"], "strike": meta.get("strike"), "expiry": meta.get("expiry"), "f": f}
    return inst


# ─── book measures (Part Y definitions) ──────────────────────────────────────
def _a(f: pd.DataFrame, c: str) -> np.ndarray:
    return f[c].to_numpy(float)


def _lag1(x: np.ndarray) -> np.ndarray:
    return np.r_[np.nan, x[:-1]]


def imb(x, y):
    with np.errstate(invalid="ignore", divide="ignore"):
        return (x - y) / (x + y)


def mid(f: pd.DataFrame) -> np.ndarray:
    b, a = _a(f, "best_bid"), _a(f, "best_ask")
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(b) & np.isfinite(a) & (b > 0) & (a >= b)
    return np.where(ok, (b + a) / 2, np.nan)


def mlofi_e(f: pd.DataFrame) -> np.ndarray:
    """Per-second multi-level order-flow imbalance, summed over the 5 book levels:
    e_k = q_k*[b_k >= b_k(-1)] - q_k(-1)*[b_k <= b_k(-1)] - aq_k*[a_k <= a_k(-1)] + aq_k(-1)*[a_k >= a_k(-1)].
    A level whose values are missing adds nothing; NaN when level 1 of either side is missing now or a second ago."""
    e = np.zeros(len(f))
    valid = np.ones(len(f), bool)
    for k in range(5):
        b, q, a, aq = _a(f, BID_PX[k]), _a(f, BID_Q[k]), _a(f, ASK_PX[k]), _a(f, ASK_Q[k])
        b0, q0, a0, aq0 = _lag1(b), _lag1(q), _lag1(a), _lag1(aq)
        okb = np.isfinite(b) & np.isfinite(b0) & np.isfinite(q) & np.isfinite(q0)
        oka = np.isfinite(a) & np.isfinite(a0) & np.isfinite(aq) & np.isfinite(aq0)
        with np.errstate(invalid="ignore"):
            eb = np.where(b >= b0, q, 0.0) - np.where(b <= b0, q0, 0.0)
            ea = np.where(a >= a0, aq0, 0.0) - np.where(a <= a0, aq, 0.0)
        e += np.where(okb, eb, 0.0) + np.where(oka, ea, 0.0)
        if k == 0:
            valid &= okb & oka
    e[~valid] = np.nan
    return e


def mlofi(f: pd.DataFrame, windows=(15, 60)) -> Dict[int, np.ndarray]:
    """MLOFI summed over w seconds / the 300-s mean of (5-level bid depth + 5-level ask depth) / 2."""
    e = pd.Series(mlofi_e(f))
    depth = pd.Series((_a(f, "bid_qty5") + _a(f, "ask_qty5")) / 2).rolling(DEPTH_WIN, min_periods=DEPTH_MIN).mean()
    depth = np.where(depth.to_numpy() > 0, depth.to_numpy(), np.nan)
    return {w: e.rolling(w, min_periods=max(2, w // 2)).sum().to_numpy() / depth for w in windows}


def aggr(f: pd.DataFrame, w: int = AGGR_WIN) -> np.ndarray:
    """Aggressor share: volume increase signed +1 if LTP >= the previous second's ask, -1 if <= its bid, else 0;
    signed sum / total over w s, needing at least AGGR_MIN_SECS seconds with volume."""
    ltp, vol = _a(f, "ltp"), _a(f, "volume")
    b0, a0 = _lag1(_a(f, "best_bid")), _lag1(_a(f, "best_ask"))
    dv = np.r_[np.nan, np.diff(vol)]
    dv = np.where(np.isfinite(dv) & (dv > 0), dv, 0.0)
    with np.errstate(invalid="ignore"):
        sign = np.where(ltp >= a0, 1.0, np.where(ltp <= b0, -1.0, 0.0))
    sv = pd.Series(sign * dv).rolling(w, min_periods=1).sum().to_numpy()
    tv = pd.Series(dv).rolling(w, min_periods=1).sum().to_numpy()
    ns = pd.Series((dv > 0).astype(float)).rolling(w, min_periods=1).sum().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((ns >= AGGR_MIN_SECS) & (tv > 0), sv / tv, np.nan)


def size1(f: pd.DataFrame) -> np.ndarray:
    q1, n1, aq1, an1 = _a(f, "bid_qty1"), _a(f, "bid_orders1"), _a(f, "ask_qty1"), _a(f, "ask_orders1")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.log(((q1 + 1) / (n1 + 1)) / ((aq1 + 1) / (an1 + 1)))


def sigma(p: np.ndarray) -> np.ndarray:
    """Std of 1-s changes over the last SIG_WIN s (at least SIG_MIN), using data up to and including each second."""
    return pd.Series(np.r_[np.nan, np.diff(p)]).rolling(SIG_WIN, min_periods=SIG_MIN).std().to_numpy()


def zchg(p: np.ndarray, sig: np.ndarray, w: int) -> np.ndarray:
    out = np.full(len(p), np.nan)
    out[w:] = p[w:] - p[:-w]
    with np.errstate(invalid="ignore", divide="ignore"):
        return out / (np.where(sig > 0, sig, np.nan) * np.sqrt(w))


def rel(x: np.ndarray, how: str = "median") -> np.ndarray:
    """x / its rolling 900-s median (or mean), at least 300 s."""
    r = pd.Series(x).rolling(REL_WIN, min_periods=REL_MIN)
    base = (r.median() if how == "median" else r.mean()).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        return x / np.where(base > 0, base, np.nan)


def mean_min(arrs: List[np.ndarray], k: int = MIN_STOCKS) -> np.ndarray:
    M = np.vstack(arrs)
    cnt = np.isfinite(M).sum(0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        m = np.nanmean(M, axis=0)
    return np.where(cnt >= k, m, np.nan)


def option_series(f: pd.DataFrame) -> Dict[str, np.ndarray]:
    b, a = _a(f, "best_bid"), _a(f, "best_ask")
    m = mid(f)
    vol = _a(f, "volume")
    v60 = np.full(len(f), np.nan)
    v60[60:] = vol[60:] - vol[:-60]
    v60[v60 < 0] = np.nan
    spread = np.where(np.isfinite(m), a - b, np.nan)
    v60m = pd.Series(v60).rolling(REL_WIN, min_periods=REL_MIN).mean().to_numpy()
    return {"bid": b, "ask": a, "mid": m, "imb5": imb(_a(f, "bid_qty5"), _a(f, "ask_qty5")),
            "nimb1": imb(_a(f, "bid_orders1"), _a(f, "ask_orders1")), "mlofi60": mlofi(f, (60,))[60],
            "aggr60": aggr(f), "size1": size1(f), "v60": v60, "v60m": v60m, "srel": rel(spread, "median")}


# ─── labels and the trade on one decision row ────────────────────────────────
def label_at(ix: np.ndarray, i: int) -> Optional[Dict]:
    """R = index at i + 1 s; path = the next 300 s. None if any value is missing (unlabelled)."""
    e = i + ENTRY_DELAY_S
    end = e + HORIZON_S
    if end >= len(ix) or not np.isfinite(ix[e]):
        return None
    R, path = ix[e], ix[e + 1:end + 1]
    if np.isnan(path).any():
        return None
    up, dn = np.flatnonzero(path >= R + BARRIER), np.flatnonzero(path <= R - BARRIER)
    tu = int(up[0]) if len(up) else None
    td = int(dn[0]) if len(dn) else None
    if tu is None and td is None:
        return {"move": 0, "up": np.nan, "hit": -1, "x": end}
    first = min(v for v in (tu, td) if v is not None)
    hit = e + 1 + first
    return {"move": 1, "up": int(tu is not None and (td is None or tu < td)), "hit": hit, "x": hit + REACT_S}


def trade_at(o: Optional[Dict], e: int, x: int, stop: bool) -> Tuple[str, float, float, float]:
    """Buy at the ask of second e; sell at the bid of second x (or the first bid within EXIT_SEARCH_S after it)."""
    if o is None:
        return "no_contract", np.nan, np.nan, np.nan
    ask = o["ask"][e] if e < len(o["ask"]) else np.nan
    if not (np.isfinite(ask) and ask > 0):
        return "no_entry", np.nan, np.nan, np.nan
    bid = o["bid"]
    j = next((k for k in range(x, min(x + EXIT_SEARCH_S, len(bid) - 1) + 1) if np.isfinite(bid[k]) and bid[k] > 0), None)
    if j is None:
        return "unresolved", float(ask), np.nan, np.nan
    px = max(float(bid[j]) - (STOP_SLIP if stop else 0.0), MIN_SELL)
    return "ok", float(ask), px, float(px - ask - float(charges_per_unit(ask, px)))


# ─── per-session table ───────────────────────────────────────────────────────
def build_table(day: str, raw: pd.DataFrame) -> Tuple[pd.DataFrame, Dict]:
    """Decision rows (features at the decision second, labels, both sides' trades) and session flags."""
    grid = second_grid(day)
    n = len(grid)
    fut_raw = raw[raw["kind"] == "FUT"]
    l2 = float((fut_raw["bid_px2"].notna() & fut_raw["ask_px2"].notna()).mean()) \
        if len(fut_raw) and {"bid_px2", "ask_px2"} <= set(raw.columns) else 0.0
    opts = raw[raw["kind"].isin(["CE", "PE"])]
    exps = sorted(e for e in opts["expiry"].dropna().unique() if str(e) >= day)
    expiry = exps[0] if exps else None
    keep = raw["kind"].isin(["IDX", "FUT", "EQ"]) | (raw["kind"].isin(["CE", "PE"]) & (raw["expiry"] == expiry))
    inst = frames(raw[keep], grid)
    meta = {"day": day, "version": TABLE_VERSION, "fut_level2_share": round(l2, 4),
            "eligible": bool(l2 >= ELIGIBLE_L2_SHARE), "expiry": expiry, "trainable": False, "full": False,
            "decisions": 0, "labelled": 0, "move": 0}
    idx = next((v["f"] for v in inst.values() if v["kind"] == "IDX"), None)
    fut = next((v["f"] for v in inst.values() if v["kind"] == "FUT"), None)
    eqs = [v["f"] for v in inst.values() if v["kind"] == "EQ"]
    if idx is None:
        return pd.DataFrame(), meta
    nan = np.full(n, np.nan)
    ix = _a(idx, "ltp")
    sig = sigma(ix)
    rv60 = pd.Series(np.r_[np.nan, np.diff(ix)]).rolling(60, min_periods=30).std().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        G = {"ix_rz15": zchg(ix, sig, 15), "ix_rz60": zchg(ix, sig, 60), "ix_rz300": zchg(ix, sig, 300),
             "vol_reach": sig * np.sqrt(HORIZON_S) / BARRIER, "rv_ratio": rv60 / np.where(sig > 0, sig, np.nan)}
    if fut is not None:
        G["fut_imb5"], G["fut_mlofi60"] = imb(_a(fut, "bid_qty5"), _a(fut, "ask_qty5")), mlofi(fut, (60,))[60]
    else:
        G["fut_imb5"] = G["fut_mlofi60"] = nan
    if eqs:
        S = {k: [] for k in ("imb5", "rz60", "mlofi15", "mlofi60", "aggr60", "depth_rel")}
        for f in eqs:
            m = mid(f)
            ml = mlofi(f, (15, 60))
            S["imb5"].append(imb(_a(f, "bid_qty5"), _a(f, "ask_qty5")))
            S["rz60"].append(zchg(m, sigma(m), 60))
            S["mlofi15"].append(ml[15])
            S["mlofi60"].append(ml[60])
            S["aggr60"].append(aggr(f))
            S["depth_rel"].append(rel(_a(f, "bid_qty5") + _a(f, "ask_qty5"), "median"))
        for k, v in S.items():
            G[f"stk_{k}"] = mean_min(v)
    else:
        for k in ("imb5", "rz60", "mlofi15", "mlofi60", "aggr60", "depth_rel"):
            G[f"stk_{k}"] = nan
    book = {}
    for v in inst.values():
        if v["kind"] in ("CE", "PE"):
            try:
                book[(float(v["strike"]), v["kind"])] = v["f"]
            except (TypeError, ValueError):
                continue
    cache: Dict = {}

    def opt(key):
        if key not in cache:
            cache[key] = option_series(book[key]) if key in book else None
        return cache[key]

    hms = grid.strftime("%H:%M:%S")
    rows = []
    for i in range(0, n, DECIDE_EVERY_S):
        if not (DECIDE_FROM <= hms[i] <= DECIDE_TO) or not np.isfinite(ix[i]):
            continue
        K = round(ix[i] / 50.0) * 50.0
        c, p = opt((K, "CE")), opt((K, "PE"))
        r = {"day": day, "i": i, "t": hms[i], "K": K, **{k: float(G[k][i]) for k in G}}
        if c is not None and p is not None:
            with np.errstate(invalid="ignore", divide="ignore"):
                r.update(opt_imb5_diff=c["imb5"][i] - p["imb5"][i], opt_nimb1_diff=c["nimb1"][i] - p["nimb1"][i],
                         opt_mlofi60_diff=c["mlofi60"][i] - p["mlofi60"][i],
                         opt_aggr60_diff=c["aggr60"][i] - p["aggr60"][i], opt_size1_diff=c["size1"][i] - p["size1"][i],
                         opt_vol_ratio=np.log((c["v60"][i] + 1) / (p["v60"][i] + 1)))
                f_now, f_old = c["mid"][i] - p["mid"][i], c["mid"][i - 15] - p["mid"][i - 15]
                r["syn_lead15"] = ((f_now - f_old) - (ix[i] - ix[i - 15])) / (sig[i] * np.sqrt(15)) \
                    if sig[i] > 0 else np.nan
                sr = [s for s in (c["srel"][i], p["srel"][i]) if np.isfinite(s)]
                r["opt_spread_rel"] = float(np.mean(sr)) if sr else np.nan
                den = c["v60m"][i] + p["v60m"][i]
                r["opt_act_rel"] = (c["v60"][i] + p["v60"][i]) / den if np.isfinite(den) and den > 0 else np.nan
        lab = label_at(ix, i)
        r["labelled"] = lab is not None
        r["move"] = lab["move"] if lab else np.nan
        r["up"] = lab["up"] if lab else np.nan
        r["hit"] = lab["hit"] if lab else -1
        r["x"] = lab["x"] if lab else -1
        for side, o in (("CE", c), ("PE", p)):
            if lab is None:
                st, ent, ex, net = "gap", np.nan, np.nan, np.nan
            else:
                stop = bool(lab["move"]) and ((lab["up"] == 1) == (side == "PE"))
                st, ent, ex, net = trade_at(o, i + ENTRY_DELAY_S, lab["x"], stop)
            r.update({f"st_{side}": st, f"entry_{side}": ent, f"exit_{side}": ex, f"net_{side}": net})
        rows.append(r)
    T = pd.DataFrame(rows)
    for k in FEATURES:
        if k not in T.columns:
            T[k] = np.nan
    if len(T):
        t = pd.to_timedelta(T["t"])
        meta.update(decisions=int(len(T)), labelled=int(T["labelled"].sum()), move=int((T["move"] == 1).sum()),
                    first=T["t"].iloc[0], last=T["t"].iloc[-1],
                    trainable=bool((t.max() - t.min()).total_seconds() >= MIN_TRAIN_HOURS * 3600),
                    full=bool(T["t"].iloc[0] <= FULL_FROM and T["t"].iloc[-1] >= FULL_TO))
    return T, meta


def sessions() -> List[str]:
    return sorted(p.name[:10] for p in FLOW_DIR.glob("*.csv.gz"))


def load_table(day: str, save: bool = True) -> Tuple[pd.DataFrame, Dict]:
    out = OUT_DIR / f"{day}.pkl"
    src = FLOW_DIR / f"{day}.csv.gz"
    if out.exists() and (not src.exists() or out.stat().st_mtime >= src.stat().st_mtime):
        try:
            obj = pd.read_pickle(out)
            if obj.get("meta", {}).get("version") == TABLE_VERSION:
                return obj["rows"], obj["meta"]
        except Exception:
            pass
    T, meta = build_table(day, read_raw(src))
    if save:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        pd.to_pickle({"rows": T, "meta": meta}, out)
    logger.info("%s: %d decisions, %d labelled, %d MOVE, eligible=%s trainable=%s full=%s", day, meta["decisions"],
                meta["labelled"], meta["move"], meta["eligible"], meta["trainable"], meta["full"])
    return T, meta


# ─── model: A (LightGBM, symmetrised) and B (logistic, no intercept) ─────────
def mirror(X: pd.DataFrame) -> pd.DataFrame:
    M = X.copy()
    cols = [c for c in DIRECTIONAL if c in M.columns]
    M[cols] = -M[cols]
    return M


class V2Model:
    def __init__(self, A, scale: pd.Series, B):
        self.A, self.scale, self.B = A, scale, B

    @classmethod
    def fit(cls, tr: pd.DataFrame) -> Optional["V2Model"]:
        import lightgbm as lgb
        from sklearn.linear_model import LogisticRegression
        lab = tr[tr["labelled"].astype(bool)]
        mv = lab[lab["move"] == 1]
        if lab["move"].nunique() < 2 or mv["up"].nunique() < 2:
            return None
        XA = pd.concat([lab[FEATURES], mirror(lab[FEATURES])], ignore_index=True).astype(float)
        yA = np.r_[lab["move"].to_numpy(int), lab["move"].to_numpy(int)]
        A = lgb.LGBMClassifier(**LGB_PARAMS).fit(XA, yA)
        XB = pd.concat([mv[DIRECTIONAL], mirror(mv[DIRECTIONAL])], ignore_index=True).astype(float)
        yB = np.r_[mv["up"].to_numpy(int), 1 - mv["up"].to_numpy(int)]
        scale = XB.std(ddof=0)
        scale = scale.where(np.isfinite(scale) & (scale > 0), 1.0)
        B = LogisticRegression(C=LR_C, fit_intercept=False, max_iter=5000).fit(cls._z(XB, scale), yB)
        return cls(A, scale, B)

    @staticmethod
    def _z(X: pd.DataFrame, scale: pd.Series) -> np.ndarray:
        return (X[DIRECTIONAL].astype(float) / scale).clip(-LR_CLIP, LR_CLIP).fillna(0.0).to_numpy()

    def predict(self, X: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        Xf = X[FEATURES].astype(float)
        a = self.A.predict_proba(Xf)[:, 1]
        am = self.A.predict_proba(mirror(Xf))[:, 1]
        a_s = (a + am) / 2
        b = self.B.predict_proba(self._z(Xf, self.scale))[:, 1]
        return a_s, b, a_s * (2 * b - 1)


# ─── signal rule ─────────────────────────────────────────────────────────────
def simulate(T: pd.DataFrame, D: np.ndarray, t: float) -> Tuple[List[Dict], Dict[str, int]]:
    """Signals |D| >= t in time order; one trade at a time, next signal >= exit + 60 s, at most 5 trades.
    Gap / no-contract / no-entry signals open nothing and are counted."""
    i_, lab_, x_ = T["i"].to_numpy(int), T["labelled"].to_numpy(bool), T["x"].to_numpy(int)
    skipped = {"gap": 0, "no_contract": 0, "no_entry": 0}
    trades: List[Dict] = []
    busy = -1
    for k in np.argsort(i_, kind="stable"):
        if len(trades) >= MAX_SIGNALS:
            break
        d = D[k]
        if not np.isfinite(d) or d == 0 or abs(d) < t or i_[k] < busy:
            continue
        if not lab_[k]:
            skipped["gap"] += 1
            continue
        side = "CE" if d > 0 else "PE"
        r = T.iloc[k]
        st = r[f"st_{side}"]
        if st in ("no_contract", "no_entry"):
            skipped[st] += 1
            continue
        move = int(r["move"])
        own = int(move == 1 and (int(r["up"]) == 1) == (side == "CE")) if move == 1 else None
        trades.append({"day": r["day"], "t": r["t"], "side": side, "K": float(r["K"]), "D": float(d), "move": move,
                       "own_first": own, "status": st, "entry": float(r[f"entry_{side}"]),
                       "exit": float(r[f"exit_{side}"]) if st == "ok" else None,
                       "net": float(r[f"net_{side}"]) if st == "ok" else None,
                       "hold_s": int(x_[k] - i_[k])})
        busy = x_[k] + COOLDOWN_S
    return trades, skipped


def _count(arr: Dict[str, np.ndarray], t: float) -> int:
    """Number of trades simulate() would open at threshold t (fast path for the threshold search)."""
    sel = np.flatnonzero(arr["absD"] >= t)
    n, busy = 0, -1
    for k in sel:                       # arr is sorted by decision second
        if arr["i"][k] < busy or not arr["lab"][k] or not arr["ok"][k]:
            continue
        n += 1
        busy = arr["x"][k] + COOLDOWN_S
        if n >= MAX_SIGNALS:
            break
    return n


def _arrays(T: pd.DataFrame, D: np.ndarray) -> Dict[str, np.ndarray]:
    o = np.argsort(T["i"].to_numpy(int), kind="stable")
    T, D = T.iloc[o], np.asarray(D, float)[o]
    okce = T["st_CE"].isin(["ok", "unresolved"]).to_numpy()
    okpe = T["st_PE"].isin(["ok", "unresolved"]).to_numpy()
    with np.errstate(invalid="ignore"):
        ok = np.where(D > 0, okce, okpe) & np.isfinite(D) & (D != 0)
    return {"i": T["i"].to_numpy(int), "absD": np.where(np.isfinite(D), np.abs(D), -1.0),
            "lab": T["labelled"].to_numpy(bool), "ok": ok, "x": T["x"].to_numpy(int)}


def choose_t(tables: Dict[str, pd.DataFrame], Ds: Dict[str, np.ndarray]) -> Optional[float]:
    """The t whose average trades per training session is closest to 4 (ties -> the higher t), searched over 300
    quantiles of the training |D| values: q = 1 - 10^x, x evenly spaced from log10(0.5) to log10(0.0005)."""
    arrs = [_arrays(tables[d], Ds[d]) for d in tables]
    allD = np.concatenate([a["absD"][a["absD"] >= 0] for a in arrs]) if arrs else np.array([])
    if not len(allD):
        return None
    qs = 1 - 10 ** np.linspace(np.log10(0.5), np.log10(0.0005), N_T_GRID)
    best, best_key = None, None
    for t in np.unique(np.quantile(allD, qs)):
        avg = float(np.mean([_count(a, t) for a in arrs]))
        key = (round(abs(avg - TARGET_SIGNALS), 9), -t)
        if best_key is None or key < best_key:
            best, best_key = float(t), key
    return best


def loso_D(tables: Dict[str, pd.DataFrame]) -> Dict[str, np.ndarray]:
    """Leave-one-session-out D for each session (model trained on the others)."""
    out = {}
    for d in tables:
        m = V2Model.fit(pd.concat([tables[x] for x in tables if x != d], ignore_index=True))
        out[d] = m.predict(tables[d])[2] if m is not None else np.full(len(tables[d]), np.nan)
    return out


# ─── statistics ──────────────────────────────────────────────────────────────
def _boot(per_day_num: np.ndarray, per_day_den: np.ndarray, pct: float, seed: int = SEED) -> Optional[float]:
    if len(per_day_num) == 0:
        return None
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(per_day_num), size=(N_BOOT, len(per_day_num)))
    with np.errstate(invalid="ignore", divide="ignore"):
        v = per_day_num[pick].sum(1) / per_day_den[pick].sum(1)
    v = v[np.isfinite(v)]
    return float(np.percentile(v, pct)) if len(v) else None


def trade_metrics(trades: List[Dict], days: List[str]) -> Dict:
    T = pd.DataFrame(trades, columns=["day", "t", "side", "K", "D", "move", "own_first", "status", "entry", "exit",
                                      "net", "hold_s"])
    res = T[T["status"] == "ok"]
    net = res["net"].astype(float)
    mv = T[T["move"] == 1]
    w, l_ = net[net > 0].sum(), net[net <= 0].sum()
    half = days[:len(days) // 2], days[len(days) // 2:]
    dn = np.array([float(mv.loc[mv["day"] == d, "own_first"].sum()) for d in days])
    dd = np.array([float((mv["day"] == d).sum()) for d in days])
    en = np.array([float(res.loc[res["day"] == d, "net"].sum()) for d in days])
    ed = np.array([float((res["day"] == d).sum()) for d in days])

    def exp_of(ds):
        v = res[res["day"].isin(ds)]["net"].astype(float)
        return float(v.mean()) if len(v) else None
    return {"sessions": len(days), "signals": int(len(T)), "signals_per_session": round(len(T) / max(len(days), 1), 3),
            "unresolved": int((T["status"] == "unresolved").sum()), "resolved": int(len(res)),
            "barrier_trades": int(len(mv)),
            "direction": round(float(mv["own_first"].mean()), 4) if len(mv) else None,
            "direction_boot_low": _boot(dn, dd, 2.5), "expectancy_pts": round(float(net.mean()), 4) if len(net) else None,
            "expectancy_boot_low": _boot(en, ed, 2.5), "pf": float(w / -l_) if l_ < 0 else (float("inf") if w > 0 else None),
            "rs_per_lot": round(float(net.mean()) * LOT_SIZE_NIFTY, 1) if len(net) else None,
            "exp_older_half": exp_of(half[0]), "exp_newer_half": exp_of(half[1]),
            "win_rate": round(float((net > 0).mean()), 4) if len(net) else None}


def look_checks(m: Dict) -> Dict[str, bool]:
    def pos(v):
        return v is not None and np.isfinite(v) and v > 0
    return {"1 >= 2.5 signals per session": m["signals_per_session"] >= BAR["signals_per_session"],
            "2 direction >= 55% and boot 2.5% > 50%": (m["direction"] or 0) >= BAR["direction"]
            and (m["direction_boot_low"] or 0) > BAR["direction_low"],
            "3 expectancy > 0 and boot 2.5% > 0": pos(m["expectancy_pts"]) and pos(m["expectancy_boot_low"]),
            "4 PF >= 1.2": m["pf"] is not None and m["pf"] >= BAR["pf"],
            "5 both halves > 0": pos(m["exp_older_half"]) and pos(m["exp_newer_half"])}


def futile(m: Dict) -> bool:
    return (m["expectancy_pts"] is None or m["expectancy_pts"] <= 0) and \
        (m["direction"] is None or m["direction"] <= BAR["futility_direction"])


def direction_accuracy(up: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Per-row correctness of B on MOVE rows: 1 right, 0 wrong, 0.5 when B is exactly 0.5 (Y-A5)."""
    return np.where(b == 0.5, 0.5, ((b > 0.5) == (up == 1)).astype(float))


def stage0_verdict(acc: float) -> str:
    return "PASS_TO_STAGE1" if acc > STAGE0_GATE else "FAIL"


def _auc(y, p) -> Optional[float]:
    from sklearn.metrics import roc_auc_score
    y, p = np.asarray(y), np.asarray(p)
    return round(float(roc_auc_score(y, p)), 4) if len(y) and len(np.unique(y)) > 1 else None


# ─── guards and fingerprints ─────────────────────────────────────────────────
def market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def fingerprints() -> Dict[str, Optional[str]]:
    out = {}
    for p in FINGERPRINT_FILES:
        try:
            out[str(p.relative_to(PROJECT_ROOT)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()
        except FileNotFoundError:
            out[str(p.relative_to(PROJECT_ROOT)).replace("\\", "/")] = None
    return out


def _tables(days: List[str]) -> Tuple[Dict[str, pd.DataFrame], Dict[str, Dict]]:
    T, M = {}, {}
    for d in days:
        T[d], M[d] = load_table(d)
    return T, M


# ─── Stage 0 (once) ──────────────────────────────────────────────────────────
def stage0() -> Dict:
    if STAGE0_REPORT.exists():
        return {"status": "REFUSED", "message": f"Stage 0 already ran ({STAGE0_REPORT.name}); it runs once."}
    fp_before = fingerprints()
    cand = [d for d in sessions() if d <= STAGE0_LAST_DAY]
    tables, metas = _tables(cand)
    days = [d for d in cand if metas[d]["eligible"] and metas[d]["trainable"] and len(tables[d])]
    tables = {d: tables[d] for d in days}
    rep: Dict = {"run_at": datetime.now().isoformat(timespec="seconds"),
                 "protocol": "docs/SCALP_RESEARCH.md Part Y + amendment A, Stage 0",
                 "sessions": days, "session_flags": {d: metas[d] for d in cand}}
    if len(days) < 3:
        rep.update(status="NOT_ENOUGH_SESSIONS", message=f"{len(days)} eligible trainable sessions")
        return rep
    preds = {}
    for h in days:
        m = V2Model.fit(pd.concat([tables[d] for d in days if d != h], ignore_index=True))
        nan = np.full(len(tables[h]), np.nan)
        preds[h] = m.predict(tables[h]) if m is not None else (nan, nan, nan)
    per, accs, A_y, A_p, B_y, B_p = {}, [], [], [], [], []
    num, den = [], []
    for h in days:
        T = tables[h]
        a_s, b, _ = preds[h]
        lab = T["labelled"].to_numpy(bool)
        mv = lab & (T["move"].to_numpy(float) == 1)
        up = T["up"].to_numpy(float)
        c = direction_accuracy(up[mv], b[mv])
        accs.append(c)
        num.append(c.sum())
        den.append(len(c))
        A_y.append(T["move"].to_numpy(float)[lab]); A_p.append(a_s[lab])
        B_y.append(up[mv]); B_p.append(b[mv])
        per[h] = {"move_rows": int(mv.sum()), "direction_accuracy": round(float(c.mean()), 4) if len(c) else None,
                  "A_auc": _auc(T["move"].to_numpy(float)[lab], a_s[lab]), "B_auc": _auc(up[mv], b[mv])}
    pooled = float(np.concatenate(accs).mean())
    num, den = np.array(num, float), np.array(den, float)
    rep.update(pooled_direction_accuracy=round(pooled, 4), gate=STAGE0_GATE, verdict=stage0_verdict(pooled),
               move_rows=int(den.sum()),
               accuracy_boot_95=[_boot(num, den, 2.5), _boot(num, den, 97.5)],
               A_auc=_auc(np.concatenate(A_y), np.concatenate(A_p)), B_auc=_auc(np.concatenate(B_y), np.concatenate(B_p)),
               per_session=per)
    # information only: the signals the rule would have given (t from leave-one-out over the other five sessions)
    trades, skipped, thresholds = [], {"gap": 0, "no_contract": 0, "no_entry": 0}, {}
    for h in days:
        others = {d: tables[d] for d in days if d != h}
        t = choose_t(others, loso_D(others))
        thresholds[h] = t
        if t is None:
            continue
        tr, sk = simulate(tables[h], preds[h][2], t)
        trades += tr
        for k in skipped:
            skipped[k] += sk[k]
    rep["info_signals"] = {"thresholds": thresholds, "metrics": trade_metrics(trades, days), "skipped": skipped,
                           "trades": trades}
    fp_after = fingerprints()
    rep["fingerprints_unchanged"] = fp_before == fp_after
    rep["fingerprints"] = fp_after
    rep["status"] = rep["verdict"]
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    STAGE0_REPORT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


# ─── Stage 1 (forward test on new sessions) ──────────────────────────────────
def update() -> Dict:
    if not STAGE0_REPORT.exists():
        return {"status": "REFUSED", "message": "Stage 0 has not run."}
    s0 = json.loads(STAGE0_REPORT.read_text())
    if s0.get("verdict") != "PASS_TO_STAGE1":
        return {"status": "STOPPED", "message": f"Stage 0 verdict {s0.get('verdict')}: Part Y stopped at Stage 0."}
    tables, metas = _tables(sessions())
    ok = [d for d in tables if metas[d]["eligible"] and len(tables[d])]
    trainable = [d for d in ok if metas[d]["trainable"]]
    tests = [d for d in ok if d >= FIRST_TEST_DAY and metas[d]["full"]]
    cache = pd.read_pickle(STAGE1_CACHE) if STAGE1_CACHE.exists() else {}
    for d in tests:
        train = tuple(x for x in trainable if x < d)
        hit = cache.get(d)
        if hit is not None and hit.get("train") == train and hit.get("version") == TABLE_VERSION:
            continue
        tr = {x: tables[x] for x in train}
        t = choose_t(tr, loso_D(tr)) if len(tr) >= 2 else None
        m = V2Model.fit(pd.concat(list(tr.values()), ignore_index=True)) if tr else None
        if m is None or t is None:
            continue
        a_s, b, D = m.predict(tables[d])
        T = tables[d]
        lab = T["labelled"].to_numpy(bool)
        mv = lab & (T["move"].to_numpy(float) == 1)
        trades, sk = simulate(T, D, t)
        cache[d] = {"train": train, "version": TABLE_VERSION, "t": t, "trades": trades, "skipped": sk,
                    "A_auc": _auc(T["move"].to_numpy(float)[lab], a_s[lab]),
                    "B_acc": float(direction_accuracy(T["up"].to_numpy(float)[mv], b[mv]).mean()) if mv.any() else None}
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(cache, STAGE1_CACHE)
    done = [d for d in tests if d in cache]
    rep: Dict = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                 "protocol": "docs/SCALP_RESEARCH.md Part Y + amendment A, Stage 1", "test_sessions": done,
                 "per_session": {d: {k: cache[d][k] for k in ("t", "skipped", "A_auc", "B_acc")} | {
                     "signals": len(cache[d]["trades"])} for d in done},
                 "trades": [tr for d in done for tr in cache[d]["trades"]]}
    rep["all"] = trade_metrics(rep["trades"], done)
    looks, status = {}, "NOT_YET"
    for n in LOOKS:
        if len(done) < n:
            break
        ds = done[:n]
        m = trade_metrics([tr for tr in rep["trades"] if tr["day"] in ds], ds)
        c = look_checks(m)
        looks[str(n)] = {"metrics": m, "checks": c, "pass": all(c.values())}
        if all(c.values()):
            status = "PASS"
            break
        if n == FUTILITY_LOOK and futile(m):
            status = "FAIL (futility at 20)"
            break
        if n == max(LOOKS):
            status = "FAIL"
    rep["looks"], rep["status"] = looks, status
    STAGE1_REPORT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


def status() -> Dict:
    out: Dict = {"sessions_recorded": sessions(), "first_test_day": FIRST_TEST_DAY}
    flags = {}
    for p in sorted(OUT_DIR.glob("*.pkl")):
        try:
            flags[p.stem] = pd.read_pickle(p)["meta"]
        except Exception:
            continue
    out["tables"] = {d: {k: m.get(k) for k in ("eligible", "trainable", "full", "decisions", "labelled", "move")}
                     for d, m in flags.items()}
    for name, path in (("stage0", STAGE0_REPORT), ("stage1", STAGE1_REPORT)):
        if path.exists():
            r = json.loads(path.read_text())
            out[name] = {k: r.get(k) for k in ("status", "verdict", "pooled_direction_accuracy", "test_sessions", "all")
                         if k in r}
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd in ("stage0", "update"):
        if market_hours(datetime.now()):
            sys.exit("orderflow_v2 runs only after market hours (not 09:00-15:45 on weekdays).")
        res = stage0() if cmd == "stage0" else update()
        print(json.dumps({k: v for k, v in res.items() if k not in ("trades", "session_flags")}, indent=1,
                         default=str))
    else:
        print(json.dumps(status(), indent=1, default=str))
