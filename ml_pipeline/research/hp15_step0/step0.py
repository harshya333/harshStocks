"""HP-15 "Step 0" (descriptive, single run): same-slot intraday periodicity on the allowed bench.

Frozen by Agent 4, docs/agent_reports/2026-12-16_A4_cycle4_hp15_review.md section 7.1 (gate G1-G4), for Agent 1's
rule in docs/agent_reports/2026-12-16_A1_cycle3_research.md section 5. Where the two differ, A4's text is used.
BUY side only. Nothing here is a signal or a trade for the app. No other N, threshold, slot length, hold or cap is
computed, and no per-slot table is written.

Rule (fixed before any data is seen):
  * 22 clock slots, starts 09:30, 09:45, ..., 14:45; r_k(d) = F(start + 900 s) - F(start) on the synthetic forward F
    of data/history_bench/<day>.pkl (history_bench.synthetic_forward, unchanged), using the last finite F at or
    before each time; a slot is complete only if both values are found within 30 s of their times.
  * Signal for day d, from the previous 20 bench days on which slot k is complete (all weekdays, expiry days
    included, past only): m_k = mean, s_k = SD (ddof 1), t_k = m_k / (s_k / sqrt 20); M(d) = mean of the m_k.
  * Trades only on non-expiry days from 2026-06-12: slots with |t_k| >= 2.0, ranked by |t_k| (ties: earlier slot),
    top 3. CE if m_k > 0, else PE. Strike 50 * round(F(start) / 50) of the nearest weekly expiry after d (the nearest
    strike on disk if K has no price; counted). Entry = bar close at start + 1 s + 0.20; exit = price at
    start + 900 s - 0.20 (last print before it if missing). Never dropped after entry. Charges:
    costs.charges_per_unit(entry, exit, "2026-12-16", 65).
  * Drift benchmark: same strike, entry and exit times, side = sign(M(d)).
  * S1: pooled OLS over (scored day, slot): r = a + b_s (m_k - M) + b_M M + e, day-clustered SE (CR1).
  * GATE (all, else FAIL): G1 b_s > 0 and clustered t >= 1.65; G2 >= 80 trades; G3 mean net >= +1.50 per unit;
    G4 mean net > benchmark mean net (same entries) and mean net > 0 in both date halves.

Data read: data/history_bench/*.pkl (the 132 allowed days 2026-05-14 .. 2026-11-23, one at a time) and, only for the
money rows of scored days with a trade, the CE_/PE_ files of data/breeze_1s/<day>/ via history_bench.read_day (FUT
files are never opened); expiry dates from db/custom.db option_eod opened read-only, united with the bench meta.

CLI (refuses on weekdays 09:00-15:45; refuses if report.json, summary.md or the run marker exists):
  PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.hp15_step0.step0
Writes data/research_hp15_step0/run_started.json, report.json and summary.md.
"""
from __future__ import annotations

import gc
import hashlib
import io
import json
import math
import sqlite3
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from ml_pipeline import costs

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
BENCH_DIR = PROJECT_ROOT / "data" / "history_bench"
OUT_DIR = PROJECT_ROOT / "data" / "research_hp15_step0"
DB_PATH = PROJECT_ROOT / "db" / "custom.db"
REPORT_NAME, SUMMARY_NAME, MARKER_NAME = "report.json", "summary.md", "run_started.json"
VERSION = 1
PROTOCOL = "A4 cycle 4 section 7.1 (docs/agent_reports/2026-12-16_A4_cycle4_hp15_review.md)"

# ── frozen by the protocol ──
FIRST_BENCH_DAY, LAST_BENCH_DAY, N_BENCH_DAYS = "2026-05-14", "2026-11-23", 132
SCORE_FROM = "2026-06-12"           # the 21st bench day
N_SEC = 22501                       # 09:15:00 .. 15:30:00, index = seconds after 09:15:00
SLOT0_I, SLOT_S, N_SLOTS = 900, 900, 22         # starts 09:30 .. 14:45
HOLD_S = 900
N_PAST = 20
T_MIN = 2.0
CAP = 3
COMPLETE_TOL_S = 30
ENTRY_DELAY_S = 1
HALF_SPREAD, WORSE_HALF_SPREAD, MIN_SELL = 0.20, 0.35, 0.05
COST_DAY, LOT = "2026-12-16", 65
STRIKE_STEP = 50
G1_T, G2_MIN, G3_MIN = 1.65, 80, 1.50
BUCKETS = (("09:30-10:15", 0, 3), ("10:15-14:15", 3, 19), ("14:15-15:00", 19, 22))   # slot index ranges [a, b)

PriceLoader = Callable[[str], Tuple[Dict[float, np.ndarray], Dict[float, np.ndarray], Optional[str]]]


class Step0Error(RuntimeError):
    pass


# ─── path statistics (pure) ─────────────────────────────────────────────────────────────────────────────────────
def slot_start(k: int) -> int:
    """Grid index of the start of slot k (k = -1 is the 09:15-09:30 slot, used only by the momentum control)."""
    return SLOT0_I + SLOT_S * k


def value_at(F: np.ndarray, t: int, tol: int = COMPLETE_TOL_S) -> float:
    """Last finite F at or before index t, if it is at most `tol` seconds old; else NaN."""
    lo = max(0, t - tol)
    seg = np.asarray(F[lo:t + 1], float)
    fin = np.flatnonzero(np.isfinite(seg))
    return float(seg[fin[-1]]) if len(fin) else float("nan")


def slot_returns(F: np.ndarray) -> np.ndarray:
    """23 returns: element 0 is the 09:15-09:30 slot (momentum control only), elements 1..22 the 22 rule slots.
    NaN marks an incomplete slot."""
    out = np.full(N_SLOTS + 1, np.nan)
    for j, k in enumerate(range(-1, N_SLOTS)):
        a, b = value_at(F, slot_start(k)), value_at(F, slot_start(k) + SLOT_S)
        if np.isfinite(a) and np.isfinite(b):
            out[j] = b - a
    return out


def signal(history: Sequence[np.ndarray], n_past: int = N_PAST) -> Dict[str, np.ndarray]:
    """m_k, s_k, t_k from the last `n_past` complete values of slot k in `history` (past days, oldest first;
    each an array of the 22 rule-slot returns). Slots with fewer than n_past complete days get NaN. M = mean m_k."""
    m, s, t, n = (np.full(N_SLOTS, np.nan) for _ in range(4))
    H = np.vstack(history) if len(history) else np.empty((0, N_SLOTS))
    for k in range(N_SLOTS):
        col = H[:, k] if len(H) else np.empty(0)
        col = col[np.isfinite(col)][-n_past:]
        n[k] = len(col)
        if len(col) < n_past:
            continue
        m[k] = col.mean()
        s[k] = col.std(ddof=1)
        if s[k] > 0:
            t[k] = m[k] / (s[k] / math.sqrt(n_past))
    M = float(np.nanmean(m)) if np.isfinite(m).any() else float("nan")
    return {"m": m, "s": s, "t": t, "n": n, "M": M}


def select_slots(m: np.ndarray, t: np.ndarray, t_min: float = T_MIN, cap: int = CAP) -> List[Tuple[int, str]]:
    """Slots with |t| >= t_min, ranked by |t| (ties: earlier slot), top `cap`; side CE if m > 0 else PE.
    Returned in time order."""
    cand = [k for k in range(len(t)) if np.isfinite(t[k]) and abs(t[k]) >= t_min]
    cand.sort(key=lambda k: (-abs(float(t[k])), k))
    keep = sorted(cand[:cap])
    return [(k, "CE" if m[k] > 0 else "PE") for k in keep]


def drift_side(M: float) -> str:
    return "CE" if np.isfinite(M) and M > 0 else "PE"


def atm_strike(f: float, step: int = STRIKE_STEP) -> float:
    return float(step * round(f / step))


# ─── fills and costs ────────────────────────────────────────────────────────────────────────────────────────────
def pick_strike(prices: Dict[float, np.ndarray], K: float, f0: float, e: int) -> Optional[Tuple[float, bool]]:
    """K if it has a finite price at the entry index e, else the nearest strike on disk that does
    (ties: closer to F, then the lower strike). Returns (strike, substituted) or None (cannot be entered)."""
    ks = sorted(prices, key=lambda k: (abs(k - K), abs(k - f0), k))
    for k in ks:
        x = prices[k]
        if e < len(x) and np.isfinite(x[e]):
            return float(k), float(k) != float(K)
    return None


def fill(x: np.ndarray, e: int, xi: int, half: float = HALF_SPREAD, cost_day: str = COST_DAY,
         q: int = LOT) -> Dict:
    """Buy at x[e] + half; sell at the last finite x at or before xi (never before e) - half, floor MIN_SELL.
    Never dropped once entered."""
    x = np.asarray(x, float)
    entry = float(x[e]) + half
    seg = x[e:xi + 1]
    j = e + int(np.flatnonzero(np.isfinite(seg))[-1])       # x[e] is finite, so j exists
    ex = max(float(x[j]) - half, MIN_SELL)
    cpu = float(costs.charges_per_unit(entry, ex, cost_day, q))
    return {"entry": entry, "exit": ex, "charges": cpu, "net": ex - entry - cpu, "stale_exit_s": int(xi - j)}


def price_leg(calls: Dict[float, np.ndarray], puts: Dict[float, np.ndarray], side: str, K: float, f0: float,
              k: int) -> Optional[Dict]:
    prices = calls if side == "CE" else puts
    e, xi = slot_start(k) + ENTRY_DELAY_S, slot_start(k) + HOLD_S
    pk = pick_strike(prices, K, f0, e)
    if pk is None:
        return None
    ku, sub = pk
    x = prices[ku]
    base = fill(x, e, xi, HALF_SPREAD)
    worse = fill(x, e, xi, WORSE_HALF_SPREAD)
    return {"side": side, "strike": ku, "substituted": sub, "net": base["net"], "net_worse": worse["net"],
            "entry": base["entry"], "exit": base["exit"], "stale_exit_s": base["stale_exit_s"]}


# ─── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────
def cluster_ols(y: np.ndarray, X: np.ndarray, groups: Sequence) -> Dict:
    """OLS with cluster-robust (CR1: G/(G-1) * (n-1)/(n-p)) standard errors, clusters = `groups`."""
    y, X = np.asarray(y, float), np.asarray(X, float)
    n, p = X.shape
    g = np.asarray(groups)
    labels = list(dict.fromkeys(g.tolist()))
    G = len(labels)
    if n <= p or G < 2:
        return {"n": int(n), "clusters": int(G), "beta": [float("nan")] * p, "se": [float("nan")] * p,
                "t": [float("nan")] * p}
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    meat = np.zeros((p, p))
    for lab in labels:
        sel = g == lab
        u = X[sel].T @ e[sel]
        meat += np.outer(u, u)
    c = G / (G - 1) * (n - 1) / (n - p)
    V = c * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.diag(V))
    with np.errstate(divide="ignore", invalid="ignore"):
        t = b / se
    return {"n": int(n), "clusters": int(G), "beta": b.tolist(), "se": se.tolist(), "t": t.tolist()}


def mean_or_none(x) -> Optional[float]:
    x = np.asarray(x, float)
    return float(x.mean()) if len(x) else None


def halves_of(days: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Same split as day_memory.evaluate: sorted days, first len // 2 vs the rest."""
    s = sorted(days)
    h = len(s) // 2
    return s[:h], s[h:]


def evaluate(obs: pd.DataFrame, trades: pd.DataFrame, scored_days: Sequence[str]) -> Dict:
    """S1, S2, S3, the gate G1-G4 and the reported-only extras."""
    out: Dict = {}
    # S1
    if len(obs):
        X = np.column_stack([np.ones(len(obs)), obs["m"] - obs["M"], obs["M"]])
        s1 = cluster_ols(obs["r"].to_numpy(float), X, obs["day"].to_numpy())
        mo = obs[np.isfinite(obs["r_prev"].to_numpy(float))]
        Xm = np.column_stack([np.ones(len(mo)), mo["m"] - mo["M"], mo["M"], mo["r_prev"]])
        s1m = cluster_ols(mo["r"].to_numpy(float), Xm, mo["day"].to_numpy()) if len(mo) > 4 else None
    else:
        s1, s1m = cluster_ols(np.empty(0), np.empty((0, 3)), []), None
    b_s, t_s = s1["beta"][1], s1["t"][1]
    out["S1"] = {"obs": s1["n"], "days": s1["clusters"], "beta_s": b_s, "t_s": t_s,
                 "beta_M": s1["beta"][2], "t_M": s1["t"][2], "alpha": s1["beta"][0]}

    # S2 / S3
    T = trades
    n = int(len(T))
    hp = T["net"].to_numpy(float) if n else np.empty(0)
    mean_net = mean_or_none(hp)
    paired = T[np.isfinite(T["bench_net"].to_numpy(float))] if n else T
    mean_hp_p = mean_or_none(paired["net"]) if n else None
    mean_bm_p = mean_or_none(paired["bench_net"]) if n else None
    h1, h2 = halves_of(scored_days)
    half_means = [mean_or_none(T.loc[T["day"].isin(h), "net"]) if n else None for h in (h1, h2)]
    out["S2"] = {"trades": n, "mean_net": mean_net, "halves": {"first": [h1[0], h1[-1]] if h1 else None,
                                                             "second": [h2[0], h2[-1]] if h2 else None,
                                                             "mean_net": half_means,
                                                             "trades": [int(T["day"].isin(h).sum()) if n else 0
                                                                        for h in (h1, h2)]}}
    out["S3"] = {"paired_trades": int(len(paired)), "unpaired": n - int(len(paired)),
                 "hp15_mean_net_paired": mean_hp_p, "bench_mean_net_paired": mean_bm_p,
                 "same_side_share": float((T["side"] == T["bench_side"]).mean()) if n else None}

    g1 = bool(np.isfinite(b_s) and np.isfinite(t_s) and b_s > 0 and t_s >= G1_T)
    g2 = n >= G2_MIN
    g3 = mean_net is not None and mean_net >= G3_MIN
    g4 = (mean_hp_p is not None and mean_bm_p is not None and mean_hp_p > mean_bm_p
          and all(h is not None and h > 0 for h in half_means))
    out["gate"] = {"G1_slot_slope": g1, "G2_trades": g2, "G3_mean_net": g3, "G4_beats_drift_and_halves": g4}
    out["verdict"] = "PASS" if (g1 and g2 and g3 and g4) else "FAIL"
    if not g2:
        out["note"] = "TOO_FEW (counts as FAIL)"

    # reported only, never a gate
    rep: Dict = {"S1_momentum_control": None, "buckets": {}, "worse_fill_0_35": {}, "sides": {}}
    if s1m is not None:
        rep["S1_momentum_control"] = {"obs": s1m["n"], "beta_s": s1m["beta"][1], "t_s": s1m["t"][1],
                                      "beta_M": s1m["beta"][2], "beta_prev_slot": s1m["beta"][3],
                                      "t_prev_slot": s1m["t"][3]}
    for name, a, b in BUCKETS:
        sel = T[(T["k"] >= a) & (T["k"] < b)] if n else T
        rep["buckets"][name] = {"trades": int(len(sel)), "mean_net": mean_or_none(sel["net"]) if n else None}
    rep["worse_fill_0_35"] = {"hp15_mean_net": mean_or_none(T["net_worse"]) if n else None,
                              "bench_mean_net_paired": mean_or_none(paired["bench_net_worse"]) if n else None}
    rep["sides"] = {"CE": int((T["side"] == "CE").sum()) if n else 0, "PE": int((T["side"] == "PE").sum()) if n else 0}
    rep["bench_halves_mean_net"] = [mean_or_none(paired.loc[paired["day"].isin(h), "bench_net"]) if n else None
                                    for h in (h1, h2)]
    rep["substituted_strikes"] = int(T["substituted"].sum()) if n else 0
    rep["stale_exits_over_10s"] = int((T["stale_exit_s"] > 10).sum()) if n else 0
    out["reported_only"] = rep
    return out


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def bench_days(bench_dir: Path, expected: Optional[int] = N_BENCH_DAYS) -> List[str]:
    days = sorted(p.stem for p in Path(bench_dir).glob("*.pkl"))
    days = [d for d in days if len(d) == 10 and d[4] == "-" and d[7] == "-"]
    bad = [d for d in days if not (FIRST_BENCH_DAY <= d <= LAST_BENCH_DAY)]
    if bad:
        raise Step0Error(f"bench files outside {FIRST_BENCH_DAY}..{LAST_BENCH_DAY} refused (protected range?): {bad}")
    if expected is not None and len(days) != expected:
        raise Step0Error(f"expected {expected} bench days, found {len(days)}")
    return days


def load_bench_day(path: Path) -> Tuple[np.ndarray, Dict, str]:
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    obj = pd.read_pickle(io.BytesIO(raw))
    del raw
    F = np.asarray(obj["F"], float)
    meta = dict(obj.get("meta") or {})
    del obj
    if len(F) != N_SEC:
        raise Step0Error(f"{path.name}: F has {len(F)} seconds, expected {N_SEC}")
    return F, meta, sha


def expiry_table_ro(db_path: Path = DB_PATH) -> Dict[str, set]:
    """{trade date: set of listed NIFTY option expiries} from option_eod (bhavcopy), opened read-only."""
    uri = "file:" + Path(db_path).as_posix() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        rows = con.execute("SELECT DISTINCT date, expiry FROM option_eod WHERE optionType IN ('CE','PE') "
                           "AND date >= ? AND date <= ?", (FIRST_BENCH_DAY, LAST_BENCH_DAY)).fetchall()
    finally:
        con.close()
    t: Dict[str, set] = {}
    for d, e in rows:
        t.setdefault(str(d)[:10], set()).add(str(e)[:10])
    return t


def is_expiry_day(day: str, meta: Dict, table: Dict[str, set]) -> Tuple[bool, str]:
    """Conservative union: an expiry day if the bhavcopy table lists an expiry on `day` OR the bench meta (contract
    files on disk) says so; a day with neither source is treated as an expiry day (no trades)."""
    in_table = day in table
    tab = in_table and day in table[day]
    met = meta.get("expiry") == day or bool(meta.get("expiry_day"))
    if not in_table and meta.get("expiry") is None:
        return True, "unknown"
    return bool(tab or met), ("table" if in_table else "meta_only")


def default_price_loader(day: str):
    from ml_pipeline import history_bench as hb          # lazy: only for the real run
    return hb.read_day(day)


def _git_head() -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:
        return None


# ─── run (once) ─────────────────────────────────────────────────────────────────────────────────────────────────
def run(bench_dir: Path = BENCH_DIR, out_dir: Path = OUT_DIR, now: Optional[datetime] = None,
        price_loader: PriceLoader = default_price_loader, expiry_table: Optional[Dict[str, set]] = None,
        expected_days: Optional[int] = N_BENCH_DAYS, score_from: str = SCORE_FROM, progress: bool = False) -> Dict:
    now = now or datetime.now()
    out_dir = Path(out_dir)
    report_path, summary_path, marker = out_dir / REPORT_NAME, out_dir / SUMMARY_NAME, out_dir / MARKER_NAME
    if report_path.exists() or summary_path.exists():
        raise Step0Error(f"single run: {report_path} already exists; refusing to run again")
    if marker.exists():
        raise Step0Error(f"single run: {marker} exists (an earlier run started and did not finish); only the "
                         "Project Owner may remove it deliberately")
    if market_hours(now):
        raise Step0Error("refused on weekdays 09:00-15:45 (market hours)")
    days = bench_days(bench_dir, expected_days)
    if len(days) <= N_PAST:
        raise Step0Error("not enough bench days")
    if expected_days == N_BENCH_DAYS and days[N_PAST] != SCORE_FROM:
        raise Step0Error(f"21st bench day is {days[N_PAST]}, protocol says {SCORE_FROM}")
    table = expiry_table_ro() if expiry_table is None else expiry_table

    out_dir.mkdir(parents=True, exist_ok=True)
    with open(marker, "x", encoding="utf-8") as f:
        json.dump({"started_at": now.isoformat(timespec="seconds"), "script_sha256":
                   hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, f)

    history: List[np.ndarray] = []
    obs_rows, trade_rows, scored, files = [], [], [], {}
    counts = {"expiry_days": 0, "expiry_unknown": 0, "meta_only_expiry_check": 0, "scored_days": 0,
              "days_with_signal": 0, "slots_triggered": 0, "not_entered_no_strike": 0, "not_entered_no_F": 0,
              "price_expiry_mismatch_days": 0, "bench_leg_missing": 0}
    for i, day in enumerate(days):                                   # one day in memory at a time
        F, meta, sha = load_bench_day(Path(bench_dir) / f"{day}.pkl")
        files[day] = sha
        r_all = slot_returns(F)
        exp, src = is_expiry_day(day, meta, table)
        counts["expiry_days"] += int(exp)
        counts["expiry_unknown"] += int(src == "unknown")
        counts["meta_only_expiry_check"] += int(src == "meta_only")
        if i >= N_PAST and day >= score_from and not exp:
            scored.append(day)
            sig = signal(history)                                    # past days only
            m, t, M = sig["m"], sig["t"], sig["M"]
            for k in range(N_SLOTS):
                if np.isfinite(r_all[k + 1]) and np.isfinite(m[k]) and np.isfinite(M):
                    obs_rows.append({"day": day, "k": k, "r": r_all[k + 1], "m": m[k], "M": M, "r_prev": r_all[k]})
            picks = select_slots(m, t)
            counts["days_with_signal"] += int(bool(picks))
            counts["slots_triggered"] += len(picks)
            if picks:
                calls, puts, expiry = price_loader(day)
                if expiry is not None and expiry <= day:
                    counts["price_expiry_mismatch_days"] += 1
                    calls, puts = {}, {}
                bside = drift_side(M)
                for k, side in picks:
                    f0 = value_at(F, slot_start(k))
                    if not np.isfinite(f0):
                        counts["not_entered_no_F"] += 1
                        continue
                    K = atm_strike(f0)
                    leg = price_leg(calls, puts, side, K, f0, k)
                    if leg is None:
                        counts["not_entered_no_strike"] += 1
                        continue
                    bleg = leg if bside == side else price_leg(calls, puts, bside, K, f0, k)
                    if bleg is None:
                        counts["bench_leg_missing"] += 1
                    trade_rows.append({"day": day, "k": k, "side": side, "t": float(t[k]), "net": leg["net"],
                                       "net_worse": leg["net_worse"], "substituted": leg["substituted"],
                                       "stale_exit_s": leg["stale_exit_s"], "bench_side": bside,
                                       "bench_net": bleg["net"] if bleg else np.nan,
                                       "bench_net_worse": bleg["net_worse"] if bleg else np.nan})
                del calls, puts
        history.append(r_all[1:].copy())
        del F
        gc.collect()
        if progress:
            print(day, flush=True)                                   # day names only, no results
    counts["scored_days"] = len(scored)

    obs = pd.DataFrame(obs_rows, columns=["day", "k", "r", "m", "M", "r_prev"])
    trades = pd.DataFrame(trade_rows, columns=["day", "k", "side", "t", "net", "net_worse", "substituted",
                                               "stale_exit_s", "bench_side", "bench_net", "bench_net_worse"])
    ev = evaluate(obs, trades, scored)
    report = {
        "what": "HP-15 Step 0: DESCRIPTIVE, single run, development bench (already seen by other Parts)",
        "protocol": PROTOCOL, "version": VERSION, "created_at": now.isoformat(timespec="seconds"),
        "git_head": _git_head(), "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "verdict": ev["verdict"], "gate": ev["gate"],
        "gate_values": {"G1": {"beta_s": ev["S1"]["beta_s"], "t_s": ev["S1"]["t_s"], "need": f"beta_s > 0, t >= {G1_T}"},
                        "G2": {"trades": ev["S2"]["trades"], "need": f">= {G2_MIN}"},
                        "G3": {"mean_net": ev["S2"]["mean_net"], "need": f">= {G3_MIN}"},
                        "G4": {"hp15_paired": ev["S3"]["hp15_mean_net_paired"],
                               "bench_paired": ev["S3"]["bench_mean_net_paired"],
                               "halves": ev["S2"]["halves"]["mean_net"], "need": "hp15 > bench; both halves > 0"}},
        "S1": ev["S1"], "S2": ev["S2"], "S3": ev["S3"], "reported_only": ev["reported_only"],
        "note": ev.get("note"), "counts": counts,
        "fixed": {"slots": "09:30..14:45 x 15 min", "N": N_PAST, "t_min": T_MIN, "cap": CAP, "hold_s": HOLD_S,
                  "half_spread": HALF_SPREAD, "worse_half_spread": WORSE_HALF_SPREAD, "cost_day": COST_DAY,
                  "stt_rate": costs.stt_rate(COST_DAY), "lot": LOT, "score_from": score_from},
        "data": {"bench_days": len(days), "first": days[0], "last": days[-1], "scored_days": len(scored),
                 "expiry_days_used_as_past_inputs_only": True, "futures_files_read": False,
                 "bench_sha256": files},
    }
    with open(report_path, "x", encoding="utf-8") as f:              # 'x': never overwrite
        json.dump(_clean(report), f, indent=1, allow_nan=False)
    with open(summary_path, "x", encoding="utf-8") as f:
        f.write(render_summary(report))
    return report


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
        return float(o) if np.isfinite(o) else None
    return o


def _f(x, nd=3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{nd}f}"


def render_summary(rep: Dict) -> str:
    g, gv, c = rep["gate"], rep["gate_values"], rep["counts"]
    ro = rep["reported_only"]
    L = [f"# HP-15 Step 0 (descriptive, single run) — verdict: **{rep['verdict']}**", "",
         f"Protocol: {rep['protocol']}. Created {rep['created_at']}, git {rep['git_head']}.",
         f"Bench days {rep['data']['bench_days']} ({rep['data']['first']} .. {rep['data']['last']}), scored "
         f"non-expiry days {rep['data']['scored_days']}; expiry days used only as past inputs.", "",
         "| Gate | Value | Need | Pass |", "|---|---|---|---|",
         f"| G1 slot-specific slope | beta_s {_f(gv['G1']['beta_s'])}, t {_f(gv['G1']['t_s'], 2)} | {gv['G1']['need']} "
         f"| {g['G1_slot_slope']} |",
         f"| G2 trades | {gv['G2']['trades']} | {gv['G2']['need']} | {g['G2_trades']} |",
         f"| G3 mean net / unit | {_f(gv['G3']['mean_net'], 2)} | {gv['G3']['need']} | {g['G3_mean_net']} |",
         f"| G4 vs drift, halves | HP-15 {_f(gv['G4']['hp15_paired'], 2)} vs drift {_f(gv['G4']['bench_paired'], 2)}; "
         f"halves {[_f(h, 2) for h in gv['G4']['halves']]} | {gv['G4']['need']} | {g['G4_beats_drift_and_halves']} |",
         "", "Reported only (never a gate):",
         f"- beta_M {_f(rep['S1']['beta_M'])} (t {_f(rep['S1']['t_M'], 2)}); S1 obs {rep['S1']['obs']} on "
         f"{rep['S1']['days']} days",
         f"- momentum control: {json.dumps(ro['S1_momentum_control'])}",
         f"- buckets: {json.dumps(ro['buckets'])}",
         f"- at +/-0.35: {json.dumps(ro['worse_fill_0_35'])}",
         f"- sides: {json.dumps(ro['sides'])}; substituted strikes {ro['substituted_strikes']}; stale exits >10 s "
         f"{ro['stale_exits_over_10s']}",
         f"- counts: {json.dumps(c)}"]
    if rep.get("note"):
        L.append(f"- {rep['note']}")
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    try:
        rep = run(progress=True)
    except Step0Error as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(render_summary(rep))
    print(f"written: {OUT_DIR / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
