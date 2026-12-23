"""
Part Z — outcome ledger (reporting only). Pre-registered in docs/SCALP_RESEARCH.md Part Z (7 Dec 2026, 34ac279),
committed BEFORE this code; every number below is fixed by that text.

For every second 09:20:00-15:00:00 of each recorded session it records what happened next and what a buyer would have
netted:
  * four outcome classes on the NIFTY index (the owner's "Changli moment": +40 before -15 within 300 s, or the mirror)
    and the same classes on the ATM synthetic forward F = K + CE mid - PE mid (what a CE/PE buyer actually trades);
  * the executable net of an ATM CE buy and an ATM PE buy (ask in, bid out, stop slippage, full charges).
Baselines, break-even tables and the scoring of Part X signals and paper trades use the 5-s decision rows.

Reads:  data/flow_1s/<day>.csv.gz — index and CE/PE rows only; futures, stock and VIX rows are dropped on load
        (owner's rule, 7 Dec 2026: no futures data in new work);
        ml_pipeline/models/moment_start/moment_start_report.json (read-only); db/custom.db scalp_paper_trades (read-only)
Writes: data/outcome_ledger/<day>.pkl, ml_pipeline/models/outcome_ledger/outcome_ledger_report.json
No model, no signal, no order. Nothing imports this module (ML server, recorder, EOD job, UI, order-flow test, Part X).

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.outcome_ledger run [--force]     # --force rebuilds every session table
  python -m ml_pipeline.outcome_ledger status
"""
import json
import logging
import sqlite3
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import LOT_SIZE_NIFTY, MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR, charges_per_unit

logger = logging.getLogger("OutcomeLedger")

OUT_DIR = PROJECT_ROOT / "data" / "outcome_ledger"
REPORT_DIR = MODELS_DIR / "outcome_ledger"
REPORT = REPORT_DIR / "outcome_ledger_report.json"
PARTX_REPORT = MODELS_DIR / "moment_start" / "moment_start_report.json"
DB_PATH = PROJECT_ROOT / "db" / "custom.db"
VERSION = 1                                     # Part Z as committed in 34ac279

KINDS = ("IDX", "CE", "PE")                     # every other kind (FUT, EQ, VIX) is dropped on load
RAW_COLS = ["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask"]
FFILL_S = 10
FIRST_S, LAST_S = 300, 20700                    # 09:20:00 and 15:00:00, seconds after 09:15:00
DECIDE_EVERY_S = 5
OPEN_END_S = 1800                               # 09:45:00
BUCKETS = (("09:20-09:45", 300, 1800), ("09:45-11:30", 1800, 8100),
           ("11:30-13:30", 8100, 15300), ("13:30-15:00", 15300, 20701))
UP_PTS, STOP_PTS, HORIZON_S = 40.0, 15.0, 300
ENTRY_DELAY_S, REACT_S = 1, 1
EXIT_WINDOW_S = 11                              # first bid > 0 in seconds x .. x + 10
STOP_SLIP, MIN_SELL = 0.50, 0.05
STRIKE_STEP = 50
RV_WIN, RV_MIN, RV_PCT = 300, 150, 0.90
MOM_S = 30
N_BOOT, SEED = 2000, 7
ACCURACIES = (0.50, 0.55, 0.60, 0.70, 0.80, 1.00)
CLASSES = ("clean_up", "clean_down", "two_sided", "none")
CLEAN = ("clean_up", "clean_down")
SIDES = ("RANDOM", "CE", "PE", "MOM30", "REV30", "MAJORITY", "PERFECT")
SELECTIONS = ("ALL", "OPEN", "AFTER_OPEN", "RV_HIGH", "RV_HIGH_AFTER_OPEN")
NEVER = 10 ** 9

for _p in (OUT_DIR, REPORT_DIR):               # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), (PROJECT_ROOT / "data" / "flow_features").resolve(),
                                (PROJECT_ROOT / "data" / "moment_start").resolve(),
                                (MODELS_DIR / "moment_start").resolve()}


# ─── loading (index and nearest-expiry CE/PE only) ──────────────────────────────────────────────────────────────
def second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


def mid(bid: np.ndarray, ask: np.ndarray) -> np.ndarray:
    bid, ask = np.asarray(bid, float), np.asarray(ask, float)
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask >= bid)
    return np.where(ok, (bid + ask) / 2.0, np.nan)


def read_session(src, day: str) -> Tuple[np.ndarray, Dict[Tuple[float, str], Dict[str, np.ndarray]], Optional[str]]:
    """Index LTP and the CE/PE books of the nearest expiry (including expiry day) on the 1-s grid, forward-filled at
    most FFILL_S. Rows of any other kind are dropped before anything is computed."""
    raw = pd.read_csv(src, usecols=lambda c: c in RAW_COLS, dtype={"token": str, "kind": str, "expiry": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()
    raw["ts"] = pd.to_datetime(raw["ts"])
    grid = second_grid(day)
    raw = raw[(raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    opts = raw[raw["kind"].isin(["CE", "PE"])]
    exps = sorted(str(e) for e in opts["expiry"].dropna().unique() if str(e) >= day)
    expiry = exps[0] if exps else None
    raw = raw[(raw["kind"] == "IDX") | (raw["expiry"] == expiry)]
    raw = raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    ix = np.full(len(grid), np.nan)
    book: Dict[Tuple[float, str], Dict[str, np.ndarray]] = {}
    for _, g in raw.groupby("token", sort=False):
        meta = g.iloc[-1]
        f = (g.set_index("ts")[["ltp", "best_bid", "best_ask"]].apply(pd.to_numeric, errors="coerce")
             .reindex(grid).ffill(limit=FFILL_S))
        if meta["kind"] == "IDX":
            ix = f["ltp"].to_numpy(float)
        else:
            bid, ask = f["best_bid"].to_numpy(float), f["best_ask"].to_numpy(float)
            book[(float(meta["strike"]), str(meta["kind"]))] = {"bid": bid, "ask": ask, "mid": mid(bid, ask)}
    return ix, book, expiry


# ─── outcome classes, exits and fills (pure functions) ──────────────────────────────────────────────────────────
def _first(mask: np.ndarray) -> int:
    k = np.flatnonzero(mask)
    return int(k[0]) if len(k) else NEVER


def outcome(x: np.ndarray, e: int) -> Optional[Dict]:
    """Four-class outcome of series x from the reference second e over the next HORIZON_S seconds, with the first-hit
    offsets (0 = second e + 1) of +40 (tu), -15 (su), -40 (td) and +15 (sd). None if any needed value is missing."""
    end = e + HORIZON_S
    if e < 0 or end >= len(x) or not np.isfinite(x[e]):
        return None
    R, path = x[e], x[e + 1:end + 1]
    if np.isnan(path).any():
        return None
    tu, su = _first(path >= R + UP_PTS), _first(path <= R - STOP_PTS)
    td, sd = _first(path <= R - UP_PTS), _first(path >= R + STOP_PTS)
    if tu < su:
        cls = "clean_up"
    elif td < sd:
        cls = "clean_down"
    elif tu < NEVER or td < NEVER:
        cls = "two_sided"
    else:
        cls = "none"
    return {"cls": cls, "tu": tu, "su": su, "td": td, "sd": sd}


def exit_plan(out: Dict, side: str, e: int) -> Tuple[str, int]:
    """'win' / 'stop' / 'timeout' and the exit second of one side under the Changli exit policy (index-triggered)."""
    tw, ts = (out["tu"], out["su"]) if side == "CE" else (out["td"], out["sd"])
    if tw < ts:
        return "win", e + 1 + tw + REACT_S
    if ts < NEVER:
        return "stop", e + 1 + ts + REACT_S
    return "timeout", e + HORIZON_S + REACT_S


def fill(o: Optional[Dict[str, np.ndarray]], e: int, x: int, stop: bool) -> Tuple[str, float, float, float]:
    """Buy at the ask of second e; sell at the first bid > 0 in seconds x .. x + 10 (stop: Rs 0.50 worse; floor
    Rs 0.05). Net per unit after charges_per_unit."""
    nan = float("nan")
    if o is None:
        return "no_contract", nan, nan, nan
    ask = o["ask"][e] if e < len(o["ask"]) else nan
    if not (np.isfinite(ask) and ask > 0):
        return "no_entry", nan, nan, nan
    bid = o["bid"]
    j = next((k for k in range(x, min(x + EXIT_WINDOW_S, len(bid))) if np.isfinite(bid[k]) and bid[k] > 0), None)
    if j is None:
        return "unresolved", float(ask), nan, nan
    px = max(float(bid[j]) - (STOP_SLIP if stop else 0.0), MIN_SELL)
    return "ok", float(ask), px, float(px - ask - float(charges_per_unit(ask, px)))


def bucket_of(i) -> np.ndarray:
    i = np.asarray(i)
    out = np.full(len(i), None, dtype=object)
    for name, a, b in BUCKETS:
        out[(i >= a) & (i < b)] = name
    return out


# ─── per-session table ──────────────────────────────────────────────────────────────────────────────────────────
def build_session(day: str, ix: np.ndarray, book: Dict, first: int = FIRST_S, last: int = LAST_S) -> pd.DataFrame:
    """One row per second first..last: index and forward classes, both sides' exits and nets, rv300, 30-s move."""
    n = len(ix)
    rv = pd.Series(ix, dtype=float).diff().rolling(RV_WIN, min_periods=RV_MIN).std().to_numpy()
    fwd: Dict[float, np.ndarray] = {}
    rows = []
    for i in range(first, min(last, n - 1) + 1):
        rec = {"i": i, "rv300": rv[i], "m30": ix[i] - ix[i - MOM_S] if i >= MOM_S else np.nan}
        e = i + ENTRY_DELAY_S
        if np.isfinite(ix[i]):
            K = float(round(ix[i] / STRIKE_STEP) * STRIKE_STEP)
            c, p = book.get((K, "CE")), book.get((K, "PE"))
            rec["K"] = K
            out = outcome(ix, e)
            if out is not None:
                rec["cls_index"] = out["cls"]
                for side, o in (("CE", c), ("PE", p)):
                    status, x = exit_plan(out, side, e)
                    st, entry, _, net = fill(o, e, x, status == "stop")
                    s = side.lower()
                    rec[f"{s}_exit"] = status if st == "ok" else st
                    rec[f"{s}_entry"] = entry
                    rec[f"{s}_net"] = net
            if c is not None and p is not None:
                if K not in fwd:
                    fwd[K] = K + c["mid"] - p["mid"]
                fo = outcome(fwd[K], e)
                if fo is not None:
                    rec["cls_fwd"] = fo["cls"]
        rows.append(rec)
    T = pd.DataFrame(rows)
    for col in ("K", "cls_index", "cls_fwd", "ce_exit", "pe_exit", "ce_entry", "pe_entry", "ce_net", "pe_net"):
        if col not in T.columns:
            T[col] = np.nan
    T.insert(0, "day", day)
    T["t"] = (pd.Timestamp(f"{day} 09:15:00") + pd.to_timedelta(T["i"], unit="s")).dt.strftime("%H:%M:%S")
    T["decision"] = ((T["i"] - FIRST_S) % DECIDE_EVERY_S == 0) & (T["i"] >= FIRST_S) & (T["i"] <= LAST_S)
    T["bucket"] = bucket_of(T["i"].to_numpy())
    return T


def episodes(dec: pd.DataFrame) -> Dict[str, int]:
    """Clean episodes = runs of consecutive decision rows (5 s apart) with the same clean index class."""
    out = {c: 0 for c in CLEAN}
    prev_c, prev_i = None, None
    for c, i in zip(dec["cls_index"], dec["i"]):
        if c in out and not (c == prev_c and prev_i is not None and i - prev_i == DECIDE_EVERY_S):
            out[c] += 1
        prev_c, prev_i = c, i
    return out


def sessions() -> List[str]:
    return sorted(p.name[:10] for p in FLOW_DIR.glob("*.csv.gz"))


def load_session(day: str, force: bool = False) -> Tuple[Optional[pd.DataFrame], Dict]:
    src, out = FLOW_DIR / f"{day}.csv.gz", OUT_DIR / f"{day}.pkl"
    if not force and out.exists() and src.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        try:
            obj = pd.read_pickle(out)
            if obj.get("meta", {}).get("version") == VERSION:
                return obj["table"], obj["meta"]
        except Exception as exc:                # unreadable cache → rebuild
            logger.warning("cache %s unreadable (%s); rebuilding", out, exc)
    ix, book, expiry = read_session(src, day)
    meta = {"day": day, "version": VERSION, "expiry": expiry, "expiry_day": expiry == day,
            "index_seconds": int(np.isfinite(ix).sum()), "contracts": len(book)}
    if not np.isfinite(ix).any() or not book:
        meta.update(rows=0, decision_rows=0, labelled_decisions=0, full=False)
        return None, meta
    T = build_session(day, ix, book)
    dec = T[T["decision"]]
    lab = dec[dec["cls_index"].notna()]
    meta.update(rows=int(len(T)), decision_rows=int(len(dec)), labelled_decisions=int(len(lab)),
                both_nets=int((lab["ce_net"].notna() & lab["pe_net"].notna()).sum()),
                full=bool(T.loc[T["i"] == FIRST_S, "cls_index"].notna().any()
                          and T.loc[T["i"] == LAST_S, "cls_index"].notna().any()),
                clean_episodes=episodes(lab))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"meta": meta, "table": T}, out)
    return T, meta


# ─── baselines (5-s decision rows, causal context from earlier sessions only) ───────────────────────────────────
def causal_context(tables: Dict[str, pd.DataFrame]) -> Dict[str, Dict]:
    """Per session: the RV_HIGH threshold and the MAJORITY side, both from earlier sessions only."""
    ctx, rv_hist, counts = {}, [], {c: 0 for c in CLEAN}
    for d in sorted(tables):
        hist = np.concatenate(rv_hist) if rv_hist else np.array([])
        up, dn = counts["clean_up"], counts["clean_down"]
        ctx[d] = {"rv_thr": float(np.quantile(hist, RV_PCT)) if len(hist) else None,
                  "majority": "CE" if up > dn else "PE" if dn > up else None}
        dec = tables[d][tables[d]["decision"]].sort_values("i")
        rv = dec["rv300"].to_numpy(float)
        rv_hist.append(rv[np.isfinite(rv)])
        for c, k in episodes(dec[dec["cls_index"].notna()]).items():
            counts[c] += k
    return ctx


def decision_frame(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Decision rows with an index class and both nets (the rows every baseline uses)."""
    D = pd.concat([tables[d][tables[d]["decision"]] for d in sorted(tables)], ignore_index=True)
    D = D[D["cls_index"].notna() & D["ce_net"].notna() & D["pe_net"].notna()].copy()
    D["clean"] = D["cls_index"].isin(CLEAN)
    D["random"] = (D["ce_net"] + D["pe_net"]) / 2.0
    return D.reset_index(drop=True)


def selection_mask(D: pd.DataFrame, sel: str, ctx: Dict[str, Dict]) -> np.ndarray:
    after = D["i"].to_numpy() >= OPEN_END_S
    if sel == "ALL":
        return np.ones(len(D), bool)
    if sel == "OPEN":
        return ~after
    if sel == "AFTER_OPEN":
        return after
    thr = D["day"].map({d: (np.nan if c["rv_thr"] is None else c["rv_thr"]) for d, c in ctx.items()}).to_numpy(float)
    with np.errstate(invalid="ignore"):
        high = D["rv300"].to_numpy(float) >= thr
    if sel == "RV_HIGH":
        return high
    if sel == "RV_HIGH_AFTER_OPEN":
        return high & after
    raise ValueError(sel)


def side_net(D: pd.DataFrame, side: str, ctx: Dict[str, Dict]) -> np.ndarray:
    """Net per unit of a side rule on each row; NaN where the rule takes no position."""
    ce, pe, rnd = D["ce_net"].to_numpy(float), D["pe_net"].to_numpy(float), D["random"].to_numpy(float)
    if side == "RANDOM":
        return rnd
    if side == "CE":
        return ce
    if side == "PE":
        return pe
    if side in ("MOM30", "REV30"):
        s = np.sign(D["m30"].to_numpy(float)) * (1 if side == "MOM30" else -1)
        with np.errstate(invalid="ignore"):
            return np.where(s > 0, ce, np.where(s < 0, pe, np.nan))
    if side == "MAJORITY":
        maj = D["day"].map({d: c["majority"] for d, c in ctx.items()}).to_numpy(object)
        return np.where(maj == "CE", ce, np.where(maj == "PE", pe, np.nan))
    if side == "PERFECT":
        cls = D["cls_index"].to_numpy(object)
        return np.where(cls == "clean_up", ce, np.where(cls == "clean_down", pe, rnd))
    raise ValueError(side)


def boot_ci(days: np.ndarray, vals: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED) -> Tuple[float, float]:
    """95 % interval of the row-weighted mean, resampling whole sessions with replacement."""
    vals = np.asarray(vals, float)
    ok = np.isfinite(vals)
    days, vals = np.asarray(days)[ok], vals[ok]
    if not len(vals):
        return float("nan"), float("nan")
    _, inv = np.unique(days, return_inverse=True)
    sums = np.bincount(inv, weights=vals)
    cnts = np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(sums), size=(n_boot, len(sums)))
    means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(lo), float(hi)


def baselines(D: pd.DataFrame, ctx: Dict[str, Dict]) -> List[Dict]:
    out = []
    for sel in SELECTIONS:
        S = D[selection_mask(D, sel, ctx)]
        for side in SIDES:
            v = side_net(S, side, ctx)
            ok = np.isfinite(v)
            r = {"selection": sel, "side": side, "rows": int(ok.sum())}
            if ok.any():
                mean = float(v[ok].mean())
                lo, hi = boot_ci(S["day"].to_numpy()[ok], v[ok])
                r.update(sessions=int(S["day"][ok].nunique()), clean_share=float(S["clean"].to_numpy()[ok].mean()),
                         mean_net=mean, rs_per_lot=mean * LOT_SIZE_NIFTY, ci95=[lo, hi])
            out.append(r)
    return out


def breakeven(S: pd.DataFrame) -> Dict:
    """From one selection's own payoffs: clean-move share needed per direction accuracy, and the accuracy needed at
    the selection's actual clean-move share (right side on clean moves, a fair coin elsewhere)."""
    clean = S["clean"].to_numpy()
    r = {"rows": int(len(S)), "clean_share": float(clean.mean()) if len(S) else None}
    if not clean.any() or clean.all():
        return r
    up = (S["cls_index"] == "clean_up").to_numpy()
    ce, pe = S["ce_net"].to_numpy(float), S["pe_net"].to_numpy(float)
    W = float(np.where(up, ce, pe)[clean].mean())
    L = float(np.where(up, pe, ce)[clean].mean())
    N = float(S["random"].to_numpy(float)[~clean].mean())
    need = {}
    for a in ACCURACIES:
        per = a * W + (1 - a) * L
        if per > N:
            sh = max(0.0, -N / (per - N))
            need[f"{a:.2f}"] = sh if sh <= 1.0 else None
        else:
            need[f"{a:.2f}"] = 0.0 if N >= 0 else None
    s = r["clean_share"]
    a_star = (-(1 - s) * N / s - L) / (W - L) if W > L else float("nan")
    r.update(right_side_net=W, wrong_side_net=L, other_random_net=N, share_needed_by_accuracy=need,
             accuracy_needed_at_actual_share=a_star, achievable=bool(np.isfinite(a_star) and a_star <= 1.0))
    return r


# ─── descriptive tables ─────────────────────────────────────────────────────────────────────────────────────────
def class_shares(dec: pd.DataFrame, col: str) -> Dict:
    L = dec[dec[col].notna()]
    out = {}
    for name, _, _ in BUCKETS:
        b = L[L["bucket"] == name]
        out[name] = {"rows": int(len(b)), **{c: float((b[col] == c).mean()) if len(b) else None for c in CLASSES}}
    out["all"] = {"rows": int(len(L)), **{c: float((L[col] == c).mean()) if len(L) else None for c in CLASSES}}
    return out


def payoff_table(D: pd.DataFrame) -> Dict:
    groups = {"open": D["i"] < OPEN_END_S, "after_open": D["i"] >= OPEN_END_S, "all": pd.Series(True, index=D.index)}
    out = {}
    for g, m in groups.items():
        out[g] = {}
        for c in CLASSES:
            sub = D[m & (D["cls_index"] == c)]
            out[g][c] = {side: {"mean": float(sub[f"{side.lower()}_net"].mean()) if len(sub) else None,
                                "median": float(sub[f"{side.lower()}_net"].median()) if len(sub) else None,
                                "n": int(len(sub))} for side in ("CE", "PE")}
    return out


def agreement(dec: pd.DataFrame) -> Dict:
    L = dec[dec["cls_index"].notna() & dec["cls_fwd"].notna()]
    X = pd.crosstab(L["cls_index"], L["cls_fwd"]).reindex(index=list(CLASSES), columns=list(CLASSES), fill_value=0)
    return {"rows": int(len(L)), "index_x_forward": {a: {b: int(X.loc[a, b]) for b in CLASSES} for a in CLASSES}}


def _sec(t: str) -> int:
    h, m, s = (int(v) for v in str(t).split(":"))
    return (h - 9) * 3600 + (m - 15) * 60 + s


def _row(tables: Dict[str, pd.DataFrame], day: str, i: int) -> Optional[pd.Series]:
    T = tables.get(day)
    if T is None or not (FIRST_S <= i <= LAST_S):
        return None
    hit = T[T["i"] == i]
    return None if hit.empty else hit.iloc[0]


def _scored(row: Optional[pd.Series], side: str) -> Dict:
    if row is None:
        return {"in_ledger": False}
    s, o = side.lower(), ("pe" if side == "CE" else "ce")
    direction = {"CE": "clean_up", "PE": "clean_down"}[side]
    opposite = {"CE": "clean_down", "PE": "clean_up"}[side]
    return {"in_ledger": True, "bucket": row["bucket"], "cls_index": row["cls_index"], "cls_fwd": row["cls_fwd"],
            "clean_in_direction": row["cls_index"] == direction, "clean_against": row["cls_index"] == opposite,
            "net_side": row[f"{s}_net"], "net_other": row[f"{o}_net"],
            "net_random": (row["ce_net"] + row["pe_net"]) / 2.0}


def _summ(rows: List[Dict]) -> Dict:
    R = pd.DataFrame([r for r in rows if r.get("in_ledger")])
    if R.empty:
        return {"n": 0}
    R = R[R["net_side"].notna() & R["net_other"].notna()]
    return {"n": int(len(R)), "mean_net_side": float(R["net_side"].mean()) if len(R) else None,
            "mean_net_random_same_rows": float(R["net_random"].mean()) if len(R) else None,
            "share_clean_in_direction": float(R["clean_in_direction"].mean()) if len(R) else None,
            "share_clean_against": float(R["clean_against"].mean()) if len(R) else None}


def score_partx(tables: Dict[str, pd.DataFrame], bucket_random: Dict[str, float]) -> Dict:
    if not PARTX_REPORT.exists():
        return {"available": False}
    r = json.loads(PARTX_REPORT.read_text(encoding="utf-8"))
    rows = []
    for s in r.get("per_session", []):
        for x in s.get("list", []):
            sc = _scored(_row(tables, x["day"], _sec(x["t"])), x["side"])
            rows.append({"day": x["day"], "t": x["t"], "side": x["side"], "partx_y": x.get("y"), **sc,
                         "bucket_random_mean": bucket_random.get(sc.get("bucket"))})
    return {"available": True, "report_generated_at": r.get("generated_at"), "signals": rows, "summary": _summ(rows)}


def score_paper(tables: Dict[str, pd.DataFrame]) -> Dict:
    if not DB_PATH.exists():
        return {"available": False}
    con = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
    try:
        P = pd.read_sql_query("SELECT id, source, strategy, side, strike, expiry, opened_at, net_pts, exit_reason "
                              "FROM scalp_paper_trades ORDER BY id", con)
    finally:
        con.close()
    rows = []
    for _, p in P.iterrows():
        ts = pd.Timestamp(p["opened_at"])
        day = ts.strftime("%Y-%m-%d")
        i = int((ts.floor("s") - pd.Timestamp(f"{day} 09:15:00")).total_seconds())
        side = str(p["side"]).upper()
        sc = _scored(_row(tables, day, i), side) if side in ("CE", "PE") else {"in_ledger": False}
        rows.append({"id": int(p["id"]), "source": p["source"], "strategy": p["strategy"], "side": side,
                     "opened_at": p["opened_at"], "own_net_pts": p["net_pts"], "own_exit": p["exit_reason"], **sc})
    by = {src: _summ([r for r in rows if r["source"] == src]) for src in sorted({r["source"] for r in rows})}
    return {"available": True, "trades": rows, "summary_by_source": by,
            "note": "ATM strike and the ledger's expiry rule at the opening second; the trade's own contract may differ"}


# ─── decision helper (pure; no live code uses it) ───────────────────────────────────────────────────────────────
def payoff_from_report(report: Dict, group: str = "all") -> Dict[str, Dict[str, float]]:
    P = report["payoff"][group]
    nan = float("nan")
    return {side: {c: (nan if P[c][side]["mean"] is None else float(P[c][side]["mean"])) for c in CLASSES}
            for side in ("CE", "PE")}


def expected_net(probs: Dict[str, float], payoff: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """Expected net per unit of a CE buy and a PE buy, given probabilities of the four index classes."""
    if set(probs) - set(CLASSES) or abs(sum(probs.get(c, 0.0) for c in CLASSES) - 1.0) > 1e-6:
        raise ValueError("probabilities must be over the four classes and sum to 1")
    return {side: float(sum(probs.get(c, 0.0) * payoff[side][c] for c in CLASSES)) for side in ("CE", "PE")}


def decide(probs: Dict[str, float], payoff: Dict[str, Dict[str, float]], margin: float = 0.0) -> str:
    """BUY CE / BUY PE only if that side's expected net is the larger one and above the margin; else NO TRADE."""
    ev = expected_net(probs, payoff)
    side = "CE" if ev["CE"] >= ev["PE"] else "PE"
    return f"BUY {side}" if np.isfinite(ev[side]) and ev[side] > margin else "NO TRADE"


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
        return round(float(o), 4) if np.isfinite(o) else None
    if o is None or (not isinstance(o, str) and pd.isna(o)):
        return None
    return o


def run(force: bool = False) -> Dict:
    tables, metas = {}, []
    for d in sessions():
        T, meta = load_session(d, force)
        metas.append(meta)
        if T is not None and not T.empty:
            tables[d] = T
        logger.info("session %s: %s decision rows labelled", d, meta.get("labelled_decisions"))
    if not tables:
        rep = {"generated_at": datetime.now().isoformat(timespec="seconds"), "sessions": metas, "message": "no data"}
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(_clean(rep), indent=1), encoding="utf-8")
        return rep
    ctx = causal_context(tables)
    dec = pd.concat([tables[d][tables[d]["decision"]] for d in sorted(tables)], ignore_index=True)
    D = decision_frame(tables)
    bucket_random = {name: float(D.loc[D["bucket"] == name, "random"].mean()) for name, _, _ in BUCKETS}
    rep = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "protocol": "docs/SCALP_RESEARCH.md Part Z (34ac279) — reporting only; no model, no signal, no order",
        "version": VERSION,
        "label": f"index +{UP_PTS:.0f} before -{STOP_PTS:.0f} within {HORIZON_S} s (and the mirror); same on the "
                 f"ATM synthetic forward",
        "units": f"rupees per unit; 1 lot = {LOT_SIZE_NIFTY} units",
        "sessions": metas,
        "context": ctx,
        "class_shares": {"index": class_shares(dec, "cls_index"), "forward": class_shares(dec, "cls_fwd")},
        "agreement": agreement(dec),
        "payoff": payoff_table(D),
        "baselines": baselines(D, ctx),
        "breakeven": {sel: breakeven(D[selection_mask(D, sel, ctx)]) for sel in SELECTIONS},
        "bucket_random_mean": bucket_random,
        "partx_signals": score_partx(tables, bucket_random),
        "paper_trades": score_paper(tables),
        "rules": ["descriptive only: nothing here becomes a signal, a PRACTICE strategy or a filter",
                  "a good-looking baseline needs its own pre-registered Part judged only on later sessions",
                  "PERFECT is a bound (right side on every clean index move), not an achievable rule"],
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(_clean(rep), indent=1), encoding="utf-8")
    return rep


def _f(v, fmt="{:+.2f}") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else fmt.format(v)


def print_summary(rep: Dict) -> None:
    rep = _clean(rep)
    print(f"Outcome ledger (Part Z), {rep['generated_at']} — {len(rep['sessions'])} sessions; {rep['units']}")
    for m in rep["sessions"]:
        print(f"  {m['day']}  expiry {m.get('expiry')}{' (expiry day)' if m.get('expiry_day') else ''}  "
              f"labelled decisions {m.get('labelled_decisions')}  full {m.get('full')}  "
              f"clean episodes {m.get('clean_episodes')}")
    if "class_shares" not in rep:
        return
    print("\nIndex classes by time (share of labelled decision rows):")
    for k, v in rep["class_shares"]["index"].items():
        print(f"  {k:<12} rows {v['rows']:6d}  " + "  ".join(f"{c} {_f(v[c], '{:.3f}')}" for c in CLASSES))
    print("Forward classes, all rows: " + "  ".join(f"{c} {_f(rep['class_shares']['forward']['all'][c], '{:.3f}')}"
                                                     for c in CLASSES))
    print("\nPayoff per unit, all rows (CE / PE):")
    for c in CLASSES:
        p = rep["payoff"]["all"][c]
        print(f"  {c:<11} CE {_f(p['CE']['mean'])}  PE {_f(p['PE']['mean'])}  (n {p['CE']['n']})")
    print("\nBaselines: mean net per unit [95 % session-bootstrap interval], clean-move share, rows")
    for b in rep["baselines"]:
        if b["rows"]:
            print(f"  {b['selection']:<19} {b['side']:<8} {_f(b['mean_net'])} [{_f(b['ci95'][0])}, {_f(b['ci95'][1])}]"
                  f"  clean {_f(b['clean_share'], '{:.3f}')}  rows {b['rows']}")
    print("\nDirection accuracy needed on clean moves at each selection's own clean-move share:")
    for sel, be in rep["breakeven"].items():
        a = be.get("accuracy_needed_at_actual_share")
        print(f"  {sel:<19} share {_f(be.get('clean_share'), '{:.3f}')}  needed "
              f"{'impossible (> 100 %)' if a is not None and a > 1 else _f(a, '{:.2f}')}")
    px = rep["partx_signals"]
    if px.get("available"):
        print(f"\nPart X signals: {px['summary']}")
    pp = rep["paper_trades"]
    if pp.get("available"):
        for src, s in pp["summary_by_source"].items():
            print(f"Paper trades {src}: {s}")


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()):
            print("Refused: the ledger is a heavy job; run it after 15:45 on weekdays.")
            return 2
        print_summary(run(force="--force" in argv))
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("No ledger report yet. Run: python -m ml_pipeline.outcome_ledger run")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
