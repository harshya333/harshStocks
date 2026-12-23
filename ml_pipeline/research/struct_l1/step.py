"""STRUCT-L1 (descriptive, single run): strike x hold cost structure for a NIFTY option BUYER with no direction skill.

Frozen spec: docs/agent_reports/2026-12-16_A4_cycle6_protocol.md section 7.1 (detail in section 4.1), committed in
50773ec before any computation. There is no PASS / FAIL and no cell can be promoted to trading. Nothing here is a
signal. No other strike, hold, entry window or stop is computed, and no cell is highlighted.

Fixed grid (40 cells x CE / PE / random):
  * moneyness ITM2 / ITM1 / ATM / OTM1 / OTM2 around ATM = 50 * round(spot / 50); CE ITM2 = ATM - 100 ... OTM2 =
    ATM + 100, PE mirrored (ITM2 = ATM + 100 ... OTM2 = ATM - 100);
  * hold 2 / 5 / 10 / 20 / 30 / 60 / 120 min and "to 15:20:00";
  * contract option_backtest.pick_expiry(day, table, "skip0") (next weekly on expiry day).
Entries: 400 distinct uniform random seconds a day in 09:20:00-13:15:00, seed 20261216 (per-day generator
  default_rng([20261216, yyyymmdd]), so a calendar day has the same seconds in D1 and D2), shared by every cell.
  The price known at t is the bar close of t - 1; entry at t + 1; exit at entry + hold (15:20:00 for the last hold);
  a missing exit takes the last print before it. No trade is dropped after entry (D2: exits inside a recorder outage
  are dropped and counted, as the protocol says). No stop, no target.
Costs: costs.charges_per_unit(entry, exit, "2026-12-16") for one lot (65 units). Half-spread table by moneyness x side
  x DTE group (1-2 / 3-4 / 5-7 calendar days) measured on D2 (time-weighted mean over every session second 09:15:00-
  15:30:00, quote <= 10 s old, bid > 0, ask > bid). D1: Breeze close = mid -/+ that half-spread (sell floor 0.05);
  worse fill half-spread = max(table p90, table mean + 0.15). D2: real quotes; 1 / 2 / 5 lots filled by walking the
  recorded 5-level book (charges at 65 / 130 / 325 units).
Outputs per cell (day-bootstrap 95 % CI, ratio estimator, 4,000 resamples, seed 7): gross, spread, charges, net 1 lot
  (D2 also 2 and 5 lots), theta intercept a and convexity c of dP = a + b u + c u^2 (u = favourable index move; OLS,
  day-clustered CR1 errors), Black-76 theta x hold at the entry IV (cross-check), hurdle H (smallest u >= 0 with
  a + b u + c u^2 >= mean spread + charges), p* = -W / (R - W) at 1 lot / 5 lots (D2) / zero cost, the share with a
  favourable move >= H, and the stale share (entry or exit with no trade in the previous 30 s).
Coverage guard L1-C: primary D1 rows use entries where all 10 contracts have a price at entry (and so at exit);
  ATM is also computed on all entries with ATM CE and PE; if |ATM(full) - ATM(all)| > 0.10 a unit at any hold (CE, PE
  or random net) or > 25 % of entries are lost, ITM2 / OTM2 D1 rows are BIASED and D2 is primary for them. A stale
  share > 10 % marks a row STALE.
Binding constraint (fixed rule): with A = the measured premium-direction accuracy at the hold, the label is "none" if
  p*(1 lot) < A, else the first of costs (p* zero cost < A), lots (p* 5 lots < A), strike (p* 1 lot at another
  moneyness, same hold, < A), hold (p* 1 lot at another hold, same moneyness, < A); otherwise "direction skill".

Data (only): D1 = data/breeze_1s/<day>/CE_* and PE_* files, 2026-05-14 .. 2026-12-04 (_complete folders), with the
  synthetic forward F of data/history_bench/<day>.pkl on its 132 days (F rebuilt with history_bench.synthetic_forward
  on the other 9 days); D2 = data/flow_1s/<day>.csv.gz, 2026-11-25 .. 2026-12-15 (IDX / CE / PE rows of the engine
  contract; FUT, EQ and VIX rows are dropped while reading). FUT files are never opened. Expiries from db/custom.db
  option_eod / option_contracts, opened read-only. Every file open passes a date / path guard.
On D1 the index is not observable (no index file; futures are forbidden), so "spot" is the synthetic forward F, as in
  every Breeze Part and A4's R9; D2 uses the recorded index.

CLI (refuses on weekdays 09:00-15:45; refuses if report.json, summary.md or the run marker exists):
  PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.struct_l1.step
Writes data/research_struct_l1/run_started.json (before any data is read), report.json and summary.md.
"""
from __future__ import annotations

import gc
import hashlib
import json
import math
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ml_pipeline import costs
from ml_pipeline.research.hp15_step0.step0 import atm_strike, cluster_ols, load_bench_day, market_hours, value_at

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
BENCH_DIR = PROJECT_ROOT / "data" / "history_bench"
BREEZE_DIR = PROJECT_ROOT / "data" / "breeze_1s"
FLOW_DIR = PROJECT_ROOT / "data" / "flow_1s"
OUT_DIR = PROJECT_ROOT / "data" / "research_struct_l1"
DB_PATH = PROJECT_ROOT / "db" / "custom.db"
REPORT_NAME, SUMMARY_NAME, MARKER_NAME = "report.json", "summary.md", "run_started.json"
REPORT = OUT_DIR / REPORT_NAME
VERSION = 1
PROTOCOL = "A4 cycle 6 section 7.1 / 4.1 (docs/agent_reports/2026-12-16_A4_cycle6_protocol.md, commit 50773ec)"

# ── data ranges (DATA_ACCESS_RULES.md + the protocol) ──
D1_FIRST, D1_LAST, N_D1 = "2026-05-14", "2026-12-04", 141
BENCH_FIRST, BENCH_LAST, N_BENCH = "2026-05-14", "2026-11-23", 132
D2_FIRST, D2_LAST, N_D2 = "2026-11-25", "2026-12-15", 14
FORBIDDEN_DIRS = ("history_bench_ext", "breeze_bm")

# ── frozen by the protocol ──
N_SEC = 22501                                   # 09:15:00 .. 15:30:00, index = seconds after 09:15:00
ENTRY_SEED, N_ENTRIES = 20261216, 400
WIN_FROM_I, WIN_TO_I = 300, 14400               # 09:20:00 .. 13:15:00 inclusive
ENTRY_DELAY_S = 1
EOD_I = 21900                                   # 15:20:00
HOLDS: Tuple[Tuple[str, Optional[int]], ...] = (("2m", 120), ("5m", 300), ("10m", 600), ("20m", 1200),
                                                ("30m", 1800), ("60m", 3600), ("120m", 7200), ("to1520", None))
HOLD_NAMES = tuple(h for h, _ in HOLDS)
MONEYNESS = ("ITM2", "ITM1", "ATM", "OTM1", "OTM2")
CE_OFFSET = {"ITM2": -100, "ITM1": -50, "ATM": 0, "OTM1": 50, "OTM2": 100}
SIDES = ("CE", "PE")
N_CONTRACTS = 10                                # contract index c = 2 * moneyness index + side index
STRIKE_STEP = 50
COST_DAY, LOT = "2026-12-16", 65
LOTS = (1, 2, 5)
MIN_SELL = 0.05
WORSE_ADD = 0.15
DTE_GROUPS = ("1-2", "3-4", "5-7")
TIME_BUCKETS = (("09:20-10:15", 300, 3600), ("10:15-11:15", 3600, 7200), ("11:15-12:15", 7200, 10800),
                ("12:15-13:15", 10800, WIN_TO_I + 1))           # report-only, by entry second t
QUOTE_FFILL_S = 10                              # recorder quotes / index: at most 10 s old (A2's method)
F_TOL_S = 30                                    # D1 forward at entry / exit: last finite F at most 30 s old
STALE_S, STALE_MAX = 30, 0.10
BIAS_MAX, LOST_MAX = 0.10, 0.25
N_BOOT, BOOT_SEED = 4000, 7
TRADING_SECONDS_PER_YEAR = 252 * 22500
# measured premium-direction accuracy per hold (A4 cycle 1: 0.52 at <= 20 min). Part AZ's long_hold_dev.json holds no
# direction-accuracy figure for 30-120 min (only the share of trades with net > 0), so 0.52 is applied there as a
# fallback and the report marks it UNVERIFIED.
ACC_REF = {h: 0.52 for h in HOLD_NAMES}
ACC_SOURCE = {h: ("A4 cycle 1 (0.52, <= 20 min)" if h in ("2m", "5m", "10m", "20m")
                  else "fallback 0.52: AZ accuracy not recorded (UNVERIFIED)") for h in HOLD_NAMES}
# A2 cycle 6 recorder time-weighted mean half-spread, engine contract, all DTE (coordinator note; cross-check only)
A2_HALF_SPREAD = {("ITM2", "CE"): .287, ("ITM2", "PE"): .232, ("ITM1", "CE"): .249, ("ITM1", "PE"): .200,
                  ("ATM", "CE"): .215, ("ATM", "PE"): .178, ("OTM1", "CE"): .184, ("OTM1", "PE"): .158,
                  ("OTM2", "CE"): .162, ("OTM2", "PE"): .140}

FLOW_COLS = (["ts", "token", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "bid_qty1", "ask_qty1",
              "volume"] + [f"{s}_{k}{i}" for i in range(2, 6) for s, k in (("bid", "px"), ("bid", "q"),
                                                                          ("ask", "px"), ("ask", "q"))])
CHUNK_ROWS = 400_000


class StructError(RuntimeError):
    pass


# ─── guards ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _is_day(s: str) -> bool:
    try:
        return len(s) == 10 and date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def guard_path(path, kind: str) -> Path:
    """Refuse any file outside the allowed data. kind: 'bench' | 'breeze' | 'flow'."""
    p = Path(path)
    low = [x.lower() for x in p.parts]
    if any(f in low for f in FORBIDDEN_DIRS):
        raise StructError(f"protected folder refused: {p}")
    if kind == "bench":
        day = p.stem
        if p.parent.name != "history_bench" or not _is_day(day) or not (BENCH_FIRST <= day <= BENCH_LAST):
            raise StructError(f"bench file outside {BENCH_FIRST}..{BENCH_LAST} refused: {p}")
    elif kind == "breeze":
        day = p.parent.name
        if p.parent.parent.name != "breeze_1s" or not _is_day(day) or not (D1_FIRST <= day <= D1_LAST):
            raise StructError(f"breeze folder outside {D1_FIRST}..{D1_LAST} refused: {p}")
        if not p.name.startswith(("CE_", "PE_")):
            raise StructError(f"only CE_ / PE_ option files may be read (FUT never): {p}")
    elif kind == "flow":
        day = p.name[:10]
        if p.parent.name != "flow_1s" or not _is_day(day) or not (D2_FIRST <= day <= D2_LAST):
            raise StructError(f"recorder file outside {D2_FIRST}..{D2_LAST} refused: {p}")
    else:
        raise StructError(f"unknown kind {kind}")
    return p


def list_d1_days(breeze_dir: Path = BREEZE_DIR) -> List[str]:
    """Folder NAMES only (nothing opened): complete folders within D1's range. No weekday filter: the protocol's 141
    days are A4's R9 set, which includes the Sunday 2026-11-08 Muhurat session (14:20-15:30); that session lies
    outside the 09:20-13:15 entry window, so it gives no entries (no forward at any entry second)."""
    out = []
    for p in sorted(Path(breeze_dir).glob("20??-??-??")):
        d = p.name
        if _is_day(d) and D1_FIRST <= d <= D1_LAST and (p / "_complete").exists():
            out.append(d)
    return out


def list_bench_days(bench_dir: Path = BENCH_DIR) -> List[str]:
    return [p.stem for p in sorted(Path(bench_dir).glob("*.pkl"))
            if _is_day(p.stem) and BENCH_FIRST <= p.stem <= BENCH_LAST]


def list_d2_days(flow_dir: Path = FLOW_DIR) -> List[str]:
    return [p.name[:10] for p in sorted(Path(flow_dir).glob("*.csv.gz"))
            if _is_day(p.name[:10]) and D2_FIRST <= p.name[:10] <= D2_LAST]


# ─── fixed design (pure) ────────────────────────────────────────────────────────────────────────────────────────
def entry_seconds(day: str) -> np.ndarray:
    """400 distinct uniform seconds in [09:20:00, 13:15:00] for `day`, sorted (same in every cell and dataset)."""
    rng = np.random.default_rng([ENTRY_SEED, int(day.replace("-", ""))])
    return np.sort(rng.choice(np.arange(WIN_FROM_I, WIN_TO_I + 1), size=N_ENTRIES, replace=False))


def contract_index(m: str, side: str) -> int:
    return 2 * MONEYNESS.index(m) + SIDES.index(side)


def contract_grid(atm: float) -> List[Tuple[str, str, float]]:
    """The 10 contracts (moneyness, side, strike) in contract-index order."""
    out = []
    for m in MONEYNESS:
        out.append((m, "CE", float(atm + CE_OFFSET[m])))
        out.append((m, "PE", float(atm - CE_OFFSET[m])))
    return out


def exit_index(e: int, hold_s: Optional[int]) -> int:
    return EOD_I if hold_s is None else int(e + hold_s)


def dte_group(dte: int) -> str:
    return "1-2" if dte <= 2 else ("3-4" if dte <= 4 else "5-7")


def time_bucket(t: int) -> str:
    for name, a, b in TIME_BUCKETS:
        if a <= t < b:
            return name
    return "outside"


def p_star(R: float, W: float) -> Optional[float]:
    """Break-even accuracy p with p R + (1 - p) W = 0, i.e. -W / (R - W); None if R - W <= 0 (no accuracy helps)."""
    if not (np.isfinite(R) and np.isfinite(W)) or R - W <= 0:
        return None
    return float(-W / (R - W))


def hurdle(a: float, b: float, c: float, cost: float) -> Optional[float]:
    """Smallest u >= 0 with a + b u + c u^2 >= cost; None if never reached."""
    if not all(np.isfinite(x) for x in (a, b, c, cost)):
        return None
    k = a - cost
    if k >= 0:
        return 0.0
    if abs(c) < 1e-15:
        return float(-k / b) if b > 0 else None
    disc = b * b - 4 * c * k
    if disc < 0:
        return None
    r = sorted([(-b - math.sqrt(disc)) / (2 * c), (-b + math.sqrt(disc)) / (2 * c)])
    for u in r:
        if u >= 0:
            return float(u)
    return None


def binding_label(acc: float, p1: Optional[float], p0: Optional[float], p5: Optional[float],
                  p1_other_strikes: Sequence[Optional[float]], p1_other_holds: Sequence[Optional[float]]) -> str:
    def below(p):
        return p is not None and np.isfinite(p) and p < acc
    if below(p1):
        return "none (p* 1 lot already below accuracy)"
    if below(p0):
        return "costs"
    if below(p5):
        return "lots"
    if any(below(p) for p in p1_other_strikes):
        return "strike"
    if any(below(p) for p in p1_other_holds):
        return "hold"
    return "direction skill"


def walk_book(prices: Sequence[float], qtys: Sequence[float], q: int) -> Tuple[float, bool]:
    """Average price per unit of q units taken through the levels in order; units beyond the visible depth are taken
    at the last valid level's price (short = True)."""
    left, paid, last = float(q), 0.0, None
    for p, n in zip(prices, qtys):
        if not (p is not None and np.isfinite(p) and p > 0):
            break
        last = float(p)
        n = float(n) if (n is not None and np.isfinite(n) and n > 0) else 0.0
        take = min(left, n)
        paid += take * last
        left -= take
        if left <= 0:
            break
    if last is None:
        return float("nan"), True
    short = left > 0
    if short:
        paid += left * last
    return paid / q, short


# ─── Black-76 (cross-check only) ────────────────────────────────────────────────────────────────────────────────
def b76(F, K, s, is_call):
    """Undiscounted Black-76 price with total volatility s = sigma * sqrt(tau)."""
    F, K, s = (np.asarray(x, float) for x in (F, K, s))
    with np.errstate(all="ignore"):
        d1 = (np.log(F / K) + 0.5 * s * s) / s
        d2 = d1 - s
        call = F * ndtr(d1) - K * ndtr(d2)
        put = K * ndtr(-d2) - F * ndtr(-d1)
    return np.where(is_call, call, put)


def implied_sigma(price, F, K, tau, is_call, iters: int = 60) -> np.ndarray:
    price, F, K, tau = np.broadcast_arrays(*(np.asarray(x, float) for x in (price, F, K, tau)))
    is_call = np.broadcast_to(np.asarray(is_call, bool), price.shape)
    intr = np.where(is_call, np.maximum(F - K, 0), np.maximum(K - F, 0))
    lo, hi = np.full(price.shape, 1e-4), np.full(price.shape, 3.0)
    with np.errstate(all="ignore"):
        sq = np.sqrt(np.maximum(tau, 0))
        ok = (np.isfinite(price) & np.isfinite(F) & np.isfinite(K) & (tau > 0) & (F > 0) & (K > 0)
              & (price > intr + 1e-6) & (price < b76(F, K, hi * sq, is_call)))
        for _ in range(iters):
            m = 0.5 * (lo + hi)
            up = b76(F, K, m * sq, is_call) < price
            lo, hi = np.where(up, m, lo), np.where(up, hi, m)
    return np.where(ok, 0.5 * (lo + hi), np.nan)


def tau_years(day: str, expiry: str, i) -> np.ndarray:
    """Trading time to expiry 15:30 from session second i (weekdays only; holidays ignored)."""
    full = int(np.busday_count(date.fromisoformat(day) + timedelta(days=1), date.fromisoformat(expiry))) + 1
    i = np.asarray(i, float)
    return ((22500 - i) + 22500 * full) / TRADING_SECONDS_PER_YEAR


def bs_theta_h(price, F, K, tau, h_years, is_call) -> np.ndarray:
    sig = implied_sigma(price, F, K, tau, is_call)
    t2 = np.maximum(tau - h_years, 1e-12)
    return b76(F, K, sig * np.sqrt(t2), is_call) - b76(F, K, sig * np.sqrt(tau), is_call)


# ─── D1: Breeze ─────────────────────────────────────────────────────────────────────────────────────────────────
def bars_to_grid(df: pd.DataFrame, day: str) -> Dict[str, np.ndarray]:
    """1-s bars on the session grid: the bar labelled s is known at s + 1 (as history_bench.bar_series). Returns the
    last close known at each second (unlimited forward fill), its age, the age of the last bar with volume > 0, and
    the 10-s-limited series history_bench uses for the synthetic forward."""
    t0 = pd.Timestamp(f"{day} 09:15:00")
    lab = (pd.to_datetime(df["datetime"]) - t0).dt.total_seconds().round().to_numpy(float)
    close = pd.to_numeric(df["close"], errors="coerce").to_numpy(float)
    vol = pd.to_numeric(df["volume"], errors="coerce").to_numpy(float) if "volume" in df else np.ones(len(df))
    known = lab + 1
    ok = np.isfinite(known) & np.isfinite(close) & (known >= 0) & (known < N_SEC)
    s = pd.DataFrame({"k": known[ok].astype(np.int64), "c": close[ok], "v": vol[ok]})
    s = s[~s["k"].duplicated(keep="last")]
    ar = np.arange(N_SEC)
    raw = np.full(N_SEC, np.nan)
    raw[s["k"].to_numpy()] = s["c"].to_numpy()
    idx = np.maximum.accumulate(np.where(np.isfinite(raw), ar, -1))
    px = np.where(idx >= 0, raw[np.maximum(idx, 0)], np.nan)
    age = np.where(idx >= 0, ar - idx, np.inf).astype(float)
    tr = np.zeros(N_SEC, bool)
    tr[s.loc[s["v"] > 0, "k"].to_numpy()] = True
    tidx = np.maximum.accumulate(np.where(tr, ar, -1))
    tage = np.where(tidx >= 0, ar - tidx, np.inf).astype(float)
    x10 = np.where(age <= 10, px, np.nan)
    return {"px": px, "age": age, "tage": tage, "x10": x10}


def load_breeze_day(day: str, breeze_dir: Path = BREEZE_DIR) -> Tuple[Dict[Tuple[str, float], Dict], Optional[str]]:
    """CE / PE files of the folder's expiry (nearest expiry >= day, as history_bench.read_day). FUT never opened."""
    ddir = Path(breeze_dir) / day
    files = [p for p in ddir.glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
    exps = sorted({p.name[:-7].split("_")[2] for p in files if p.name[:-7].split("_")[2] >= day})
    expiry = exps[0] if exps else None
    out = {}
    for p in files:
        side, k, e = p.name[:-7].split("_")
        if e != expiry:
            continue
        guard_path(p, "breeze")
        out[(side, float(k))] = bars_to_grid(pd.read_csv(p, usecols=["datetime", "close", "volume"]), day)
    return out, expiry


def forward_from_contracts(contracts: Dict[Tuple[str, float], Dict]) -> np.ndarray:
    from ml_pipeline import history_bench as hb                 # lazy: same function that built the bench
    calls = {k: v["x10"] for (s, k), v in contracts.items() if s == "CE"}
    puts = {k: v["x10"] for (s, k), v in contracts.items() if s == "PE"}
    return hb.synthetic_forward(calls, puts, N_SEC)


def d1_day(day: str, contracts: Dict[Tuple[str, float], Dict], F: np.ndarray) -> Dict:
    """Entry rows of one Breeze day (prices only; costs are applied later)."""
    ts = entry_seconds(day)
    H = len(HOLDS)
    Ff = np.where(np.isfinite(F), F, np.nan)
    run_lo = np.fmin.accumulate(np.where(np.isfinite(Ff), Ff, np.inf))
    run_hi = np.fmax.accumulate(np.where(np.isfinite(Ff), Ff, -np.inf))
    rows = {k: [] for k in ("t", "e", "atm", "F_e", "dS", "K", "avail", "in_pre", "px_e", "tage_e", "px_x", "tage_x")}
    n_noF = 0
    for t in ts:
        t = int(t)
        ft = F[t]
        if not np.isfinite(ft):
            n_noF += 1
            continue
        atm = atm_strike(ft)
        e = t + ENTRY_DELAY_S
        lo = STRIKE_STEP * round(run_lo[t] / STRIKE_STEP)
        hi = STRIKE_STEP * round(run_hi[t] / STRIKE_STEP)
        fe = value_at(F, e, F_TOL_S)
        xs = [exit_index(e, hs) for _, hs in HOLDS]
        K = np.full(N_CONTRACTS, np.nan)
        avail = np.zeros(N_CONTRACTS, bool)
        inpre = np.zeros(N_CONTRACTS, bool)
        pe_, te_ = np.full(N_CONTRACTS, np.nan), np.full(N_CONTRACTS, np.nan)
        px_, tx_ = np.full((N_CONTRACTS, H), np.nan), np.full((N_CONTRACTS, H), np.nan)
        for c, (m, side, k) in enumerate(contract_grid(atm)):
            K[c] = k
            inpre[c] = lo <= k <= hi
            a = contracts.get((side, k))
            if a is None or not np.isfinite(a["px"][e]):
                continue
            avail[c] = True
            pe_[c], te_[c] = a["px"][e], a["tage"][e]
            for j, xi in enumerate(xs):
                px_[c, j], tx_[c, j] = a["px"][xi], a["tage"][xi]      # last print at or before the exit
        dS = np.array([value_at(F, xi, F_TOL_S) - fe for xi in xs])
        for k_, v in (("t", t), ("e", e), ("atm", atm), ("F_e", fe), ("dS", dS), ("K", K), ("avail", avail),
                      ("in_pre", inpre), ("px_e", pe_), ("tage_e", te_), ("px_x", px_), ("tage_x", tx_)):
            rows[k_].append(v)
    out = {k: np.array(v) for k, v in rows.items()}
    if not len(out["t"]):
        out = empty_d1()
    out["n_drawn"], out["n_noF"] = len(ts), n_noF
    return out


def empty_d1() -> Dict:
    H = len(HOLDS)
    z = lambda *s: np.zeros((0,) + s)
    return {"t": z(), "e": z(), "atm": z(), "F_e": z(), "dS": z(H), "K": z(N_CONTRACTS),
            "avail": z(N_CONTRACTS).astype(bool), "in_pre": z(N_CONTRACTS).astype(bool), "px_e": z(N_CONTRACTS),
            "tage_e": z(N_CONTRACTS), "px_x": z(N_CONTRACTS, H), "tage_x": z(N_CONTRACTS, H)}


# ─── D2: recorder ───────────────────────────────────────────────────────────────────────────────────────────────
def read_flow(path: Path, day: str, expiry: str, chunk_rows: int = CHUNK_ROWS) -> pd.DataFrame:
    """IDX rows and CE / PE rows of `expiry`, 09:15:00-15:30:00; FUT / EQ / VIX rows are dropped while reading."""
    guard_path(path, "flow")
    t0 = pd.Timestamp(f"{day} 09:15:00")
    keep = []
    for ch in pd.read_csv(path, usecols=lambda c: c in FLOW_COLS, chunksize=chunk_rows,
                          dtype={"token": str, "kind": str, "expiry": str, "ts": str}):
        ch = ch[ch["kind"].isin(("IDX", "CE", "PE"))]
        ch = ch[(ch["kind"] == "IDX") | (ch["expiry"].astype(str) == expiry)]
        sec = (pd.to_datetime(ch["ts"], errors="coerce") - t0).dt.total_seconds().round()
        ch = ch.assign(sec=sec)
        ch = ch[sec.notna() & (sec >= 0) & (sec < N_SEC)]
        if len(ch):
            keep.append(ch.drop(columns=["ts"]))
    if not keep:
        return pd.DataFrame(columns=[c for c in FLOW_COLS if c != "ts"] + ["sec"])
    raw = pd.concat(keep, ignore_index=True)
    raw["sec"] = raw["sec"].astype(np.int64)
    for c in raw.columns:
        if c not in ("token", "kind", "expiry", "sec"):
            raw[c] = pd.to_numeric(raw[c], errors="coerce")
    return raw


def build_book(raw: pd.DataFrame) -> Tuple[Dict[Tuple[str, float], Dict], Dict]:
    """Per contract: rows sorted by second (last row of a second kept), valid two-sided rows, trade seconds (cumulative
    volume rose). Index: seconds and ltp."""
    has_depth = all(f"{a}_{b}{i}" in raw.columns for i in range(2, 6) for a, b in (("ask", "px"), ("ask", "q"),
                                                                                  ("bid", "px"), ("bid", "q")))
    raw = raw.sort_values(["token", "sec"], kind="stable").drop_duplicates(["token", "sec"], keep="last")
    book, idx = {}, {"sec": np.zeros(0, np.int64), "ltp": np.zeros(0)}
    for _, g in raw.groupby("token", sort=False):
        kind = str(g["kind"].iloc[-1])
        sec = g["sec"].to_numpy(np.int64)
        if kind == "IDX":
            ltp = g["ltp"].to_numpy(float)
            ok = np.isfinite(ltp) & (ltp > 0)
            idx = {"sec": sec[ok], "ltp": ltp[ok]}
            continue
        bid, ask = g["best_bid"].to_numpy(float), g["best_ask"].to_numpy(float)
        with np.errstate(invalid="ignore"):
            valid = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask > bid)
        vol = g["volume"].to_numpy(float)
        prev = np.concatenate([[np.nan], vol[:-1]])
        with np.errstate(invalid="ignore"):
            trade = np.isfinite(vol) & (vol > 0) & (~np.isfinite(prev) | (vol > prev))
        def col(name):                                   # recorder files before 30 Nov have no levels 2-5
            return g[name].to_numpy(float) if name in g.columns else np.full(len(g), np.nan)
        ap = np.column_stack([ask] + [col(f"ask_px{i}") for i in range(2, 6)])
        aq = np.column_stack([col("ask_qty1")] + [col(f"ask_q{i}") for i in range(2, 6)])
        bp = np.column_stack([bid] + [col(f"bid_px{i}") for i in range(2, 6)])
        bq = np.column_stack([col("bid_qty1")] + [col(f"bid_q{i}") for i in range(2, 6)])
        book[(kind, float(g["strike"].iloc[-1]))] = {
            "vsec": sec[valid], "bid": bid[valid], "ask": ask[valid], "ap": ap[valid], "aq": aq[valid],
            "bp": bp[valid], "bq": bq[valid], "tsec": sec[trade], "has_depth": has_depth}
    return book, idx


def _last_le(secs: np.ndarray, s) -> np.ndarray:
    return np.searchsorted(secs, s, side="right") - 1


def index_grid(idx: Dict, n: int = N_SEC) -> np.ndarray:
    ar = np.arange(n)
    j = _last_le(idx["sec"], ar)
    ok = (j >= 0) & (ar - idx["sec"][np.maximum(j, 0)] <= QUOTE_FFILL_S) if len(idx["sec"]) else np.zeros(n, bool)
    return np.where(ok, idx["ltp"][np.maximum(j, 0)] if len(idx["sec"]) else np.nan, np.nan)


def half_spread_grid(b: Dict, n: int = N_SEC) -> np.ndarray:
    ar = np.arange(n)
    if not len(b["vsec"]):
        return np.full(n, np.nan)
    j = _last_le(b["vsec"], ar)
    ok = (j >= 0) & (ar - b["vsec"][np.maximum(j, 0)] <= QUOTE_FFILL_S)
    jj = np.maximum(j, 0)
    return np.where(ok, (b["ask"][jj] - b["bid"][jj]) / 2.0, np.nan)


def spread_hist_day(book: Dict, S: np.ndarray, group: str, acc: Dict) -> None:
    """Add every session second's half-spread (ATM from the index that second) to histograms keyed
    (moneyness, side, DTE group); seconds with an index but no valid quote are counted as missing."""
    atm = np.where(np.isfinite(S), STRIKE_STEP * np.round(S / STRIKE_STEP), np.nan)
    hs_cache: Dict = {}
    for a in np.unique(atm[np.isfinite(atm)]):
        mask = atm == a
        for m, side, k in contract_grid(float(a)):
            key = (m, side, group)
            b = book.get((side, k))
            if b is None:
                acc.setdefault(("missing",) + key, 0)
                acc[("missing",) + key] += int(mask.sum())
                continue
            if (side, k) not in hs_cache:
                hs_cache[(side, k)] = half_spread_grid(b)
            v = hs_cache[(side, k)][mask]
            fin = v[np.isfinite(v)]
            acc.setdefault(("missing",) + key, 0)
            acc[("missing",) + key] += int(len(v) - len(fin))
            h = acc.setdefault(key, Counter())
            h.update(np.round(fin * 1000).astype(np.int64).tolist())


def hist_stats(h: Counter) -> Dict:
    if not h:
        return {"n": 0, "mean": None, "p90": None}
    v = np.array(sorted(h), dtype=float)
    w = np.array([h[int(x)] for x in v], dtype=float)
    n = w.sum()
    cum = np.cumsum(w) / n
    p90 = v[np.searchsorted(cum, 0.9 - 1e-12)] / 1000.0                         # nearest rank
    return {"n": int(n), "mean": float((v * w).sum() / n / 1000.0), "p90": float(p90)}


def spread_table(acc: Dict) -> Dict[Tuple[str, str, str], Dict]:
    tab = {}
    for m in MONEYNESS:
        for side in SIDES:
            for g in DTE_GROUPS:
                st = hist_stats(acc.get((m, side, g), Counter()))
                st["missing_seconds"] = int(acc.get(("missing", m, side, g), 0))
                tab[(m, side, g)] = st
            pooled = Counter()
            for g in DTE_GROUPS:
                pooled.update(acc.get((m, side, g), Counter()))
            tab[(m, side, "all")] = hist_stats(pooled)
    return tab


def table_value(tab: Dict, m: str, side: str, g: str) -> Tuple[float, float, bool]:
    """(half-spread, worse-fill half-spread, fallback used). A DTE group without recorder data falls back to the
    pooled moneyness x side value (counted)."""
    st = tab.get((m, side, g))
    fb = False
    if not st or not st.get("n"):
        st, fb = tab[(m, side, "all")], True
    hs = st["mean"]
    return hs, max(st["p90"], hs + WORSE_ADD), fb


def d2_day(day: str, book: Dict, idx: Dict) -> Dict:
    """Entry rows of one recorder day. Spot known at t = index row at or before t - 1 (<= 10 s old); entry at the
    quote of t + 1 (<= 10 s old); exit at the last valid quote at or before the exit second (never before the entry
    quote). An exit second inside a recorder outage (no index row for > 10 s) is dropped and counted."""
    S = index_grid(idx)
    ts = entry_seconds(day)
    H, L = len(HOLDS), len(LOTS)
    rows = {k: [] for k in ("t", "e", "atm", "F_e", "dS", "valid", "K", "avail", "mid_e", "buy", "tage_e", "mid_x",
                            "sell", "tage_x", "short_buy", "short_sell", "qage_x")}
    n_nospot = 0
    for t in ts:
        t = int(t)
        e = t + ENTRY_DELAY_S
        if not (np.isfinite(S[t - 1]) and np.isfinite(S[e])):
            n_nospot += 1
            continue
        atm = atm_strike(S[t - 1])
        xs = [exit_index(e, hs) for _, hs in HOLDS]
        valid = np.array([np.isfinite(S[xi]) for xi in xs])
        dS = np.array([S[xi] - S[e] if v else np.nan for xi, v in zip(xs, valid)])
        K = np.full(N_CONTRACTS, np.nan)
        avail = np.zeros(N_CONTRACTS, bool)
        mid_e, tage_e = np.full(N_CONTRACTS, np.nan), np.full(N_CONTRACTS, np.nan)
        buy, sb = np.full((N_CONTRACTS, L), np.nan), np.zeros((N_CONTRACTS, L), bool)
        mid_x, tage_x, qage = (np.full((N_CONTRACTS, H), np.nan) for _ in range(3))
        sell, ss = np.full((N_CONTRACTS, H, L), np.nan), np.zeros((N_CONTRACTS, H, L), bool)
        for c, (m, side, k) in enumerate(contract_grid(atm)):
            K[c] = k
            b = book.get((side, k))
            if b is None or not len(b["vsec"]):
                continue
            je = int(_last_le(b["vsec"], e))
            if je < 0 or e - b["vsec"][je] > QUOTE_FFILL_S:
                continue
            avail[c] = True
            mid_e[c] = (b["bid"][je] + b["ask"][je]) / 2
            jt = int(_last_le(b["tsec"], e))
            tage_e[c] = e - b["tsec"][jt] if jt >= 0 else np.inf
            for li, lots in enumerate(LOTS):
                if lots > 1 and not b["has_depth"]:          # no recorded depth: 2 / 5-lot fills not computed
                    continue
                buy[c, li], sb[c, li] = walk_book(b["ap"][je], b["aq"][je], LOT * lots)
            for j, xi in enumerate(xs):
                if not valid[j]:
                    continue
                jx = max(int(_last_le(b["vsec"], xi)), je)
                mid_x[c, j] = (b["bid"][jx] + b["ask"][jx]) / 2
                qage[c, j] = xi - b["vsec"][jx]
                jt = int(_last_le(b["tsec"], xi))
                tage_x[c, j] = xi - b["tsec"][jt] if jt >= 0 else np.inf
                for li, lots in enumerate(LOTS):
                    if lots > 1 and not b["has_depth"]:
                        continue
                    sell[c, j, li], ss[c, j, li] = walk_book(b["bp"][jx], b["bq"][jx], LOT * lots)
        ca, pa = contract_index("ATM", "CE"), contract_index("ATM", "PE")
        fe = atm + mid_e[ca] - mid_e[pa]                             # parity forward (Black-76 cross-check only)
        for k_, v in (("t", t), ("e", e), ("atm", atm), ("F_e", fe), ("dS", dS), ("valid", valid), ("K", K),
                      ("avail", avail), ("mid_e", mid_e), ("buy", buy), ("tage_e", tage_e), ("mid_x", mid_x),
                      ("sell", sell), ("tage_x", tage_x), ("short_buy", sb), ("short_sell", ss), ("qage_x", qage)):
            rows[k_].append(v)
    out = {k: np.array(v) for k, v in rows.items()}
    out["n_drawn"], out["n_nospot"] = len(ts), n_nospot
    out["S"] = S
    return out


# ─── per-leg metrics ────────────────────────────────────────────────────────────────────────────────────────────
class Dataset:
    """Entry rows of one dataset with day labels; leg(c, h) gives the per-entry metric vectors of contract c, hold h."""

    def __init__(self, name: str, rows: Dict, days: List[str], day_of_row: np.ndarray, dte_of_row: np.ndarray,
                 expiry_of_row: List[str], spread_tab: Optional[Dict] = None):
        self.name, self.r, self.days = name, rows, days
        self.day = np.asarray(day_of_row, int)
        self.D = len(days)
        self.dte = np.asarray(dte_of_row, int)
        self.group = np.array([dte_group(int(x)) for x in self.dte]) if len(self.dte) else np.zeros(0, str)
        self.bucket = np.array([time_bucket(int(t)) for t in rows["t"]]) if len(rows["t"]) else np.zeros(0, str)
        self.expiry = list(expiry_of_row)
        self.tab = spread_tab
        self._theta: Dict = {}
        self.fallback_rows = 0
        if name == "D1":
            self._hs = np.full((len(self.day), N_CONTRACTS), np.nan)
            self._hw = np.full((len(self.day), N_CONTRACTS), np.nan)
            fb = np.zeros(len(self.day), bool)
            for c in range(N_CONTRACTS):
                m, side = MONEYNESS[c // 2], SIDES[c % 2]
                for g in DTE_GROUPS:
                    sel = self.group == g
                    if not sel.any():
                        continue
                    hs, hw, f = table_value(spread_tab, m, side, g)
                    self._hs[sel, c], self._hw[sel, c] = hs, hw
                    fb |= sel & f
            self.fallback_rows = int(fb.sum())

    def n(self) -> int:
        return len(self.day)

    def valid(self, h: int) -> np.ndarray:
        return self.r["valid"][:, h] if "valid" in self.r else np.ones(self.n(), bool)

    def leg(self, c: int, h: int) -> Dict[str, np.ndarray]:
        r = self.r
        if self.name == "D1":
            pe, px = r["px_e"][:, c], r["px_x"][:, c, h]
            hs, hw = self._hs[:, c], self._hw[:, c]
            buy, sell = pe + hs, np.maximum(px - hs, MIN_SELL)
            ch = costs.charges_per_unit(buy, sell, COST_DAY, LOT)
            bw, sw = pe + hw, np.maximum(px - hw, MIN_SELL)
            out = {"gross": px - pe, "spread": (buy - pe) + (px - sell), "charges": ch, "net1": sell - buy - ch,
                   "netw": sw - bw - costs.charges_per_unit(bw, sw, COST_DAY, LOT),
                   "stale": (r["tage_e"][:, c] > STALE_S) | (r["tage_x"][:, c, h] > STALE_S)}
            mid_e = pe
        else:
            me, mx = r["mid_e"][:, c], r["mid_x"][:, c, h]
            out = {"gross": mx - me,
                   "stale": (r["tage_e"][:, c] > STALE_S) | (r["tage_x"][:, c, h] > STALE_S)}
            for li, lots in enumerate(LOTS):
                b, s = r["buy"][:, c, li], r["sell"][:, c, h, li]
                ch = costs.charges_per_unit(b, s, COST_DAY, LOT * lots)
                out[f"net{lots}"] = s - b - ch
                if lots == 1:
                    out["spread"], out["charges"] = (b - me) + (mx - s), ch
            mid_e = me
        out["theta_bs"] = self.theta(c, h, mid_e)
        return out

    def tau(self) -> np.ndarray:
        if "_tau" not in self._theta:
            e = self.r["e"].astype(float)
            full = np.zeros(len(e))
            for d in np.unique(self.day):
                sel = self.day == d
                x = self.expiry[int(np.flatnonzero(sel)[0])]
                full[sel] = tau_years(self.days[d], x, 22500.0) * TRADING_SECONDS_PER_YEAR / 22500.0
            self._theta["_tau"] = ((22500.0 - e) + 22500.0 * full) / TRADING_SECONDS_PER_YEAR
        return self._theta["_tau"]

    def theta(self, c: int, h: int, mid_e: np.ndarray) -> np.ndarray:
        """Black-76 premium change over the hold at the entry IV, same forward (cross-check of a)."""
        if (c, h) in self._theta:
            return self._theta[(c, h)]
        r = self.r
        e = r["e"].astype(float)
        tau = self.tau()
        if ("sig", c) not in self._theta:
            self._theta[("sig", c)] = implied_sigma(mid_e, r["F_e"], r["K"][:, c], tau, c % 2 == 0)
        sig = self._theta[("sig", c)]
        hold_s = HOLDS[h][1]
        hy = ((EOD_I - e) if hold_s is None else np.full(len(e), float(hold_s))) / TRADING_SECONDS_PER_YEAR
        is_call = c % 2 == 0
        K = r["K"][:, c]
        th = b76(r["F_e"], K, sig * np.sqrt(np.maximum(tau - hy, 1e-12)), is_call) \
            - b76(r["F_e"], K, sig * np.sqrt(tau), is_call)
        self._theta[(c, h)] = th
        return th


# ─── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────
def boot_weights(D: int, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.multinomial(D, np.full(D, 1.0 / D), size=n_boot).astype(float) if D else np.zeros((n_boot, 0))


def ratio_mean_ci(day: np.ndarray, v: np.ndarray, D: int, Wb: np.ndarray) -> Dict:
    ok = np.isfinite(v)
    if not ok.any():
        return {"n": 0, "mean": None, "ci": [None, None]}
    S = np.bincount(day[ok], v[ok], D)
    N = np.bincount(day[ok], None, D).astype(float)
    with np.errstate(all="ignore"):
        b = (Wb @ S) / (Wb @ N)
    lo, hi = np.nanpercentile(b, [2.5, 97.5])
    return {"n": int(ok.sum()), "mean": float(S.sum() / N.sum()), "ci": [float(lo), float(hi)]}


def pstar_ci(day: np.ndarray, r: np.ndarray, w: np.ndarray, D: int, Wb: np.ndarray, with_ci: bool = True) -> Dict:
    ok = np.isfinite(r) & np.isfinite(w)
    if not ok.any():
        return {"n": 0, "R": None, "W": None, "p_star": None, "ci": [None, None]}
    Sr, Sw = np.bincount(day[ok], r[ok], D), np.bincount(day[ok], w[ok], D)
    n = int(ok.sum())
    out = {"n": n, "R": float(Sr.sum() / n), "W": float(Sw.sum() / n), "p_star": p_star(Sr.sum(), Sw.sum()),
           "ci": [None, None]}
    if with_ci:
        br, bw = Wb @ Sr, Wb @ Sw
        with np.errstate(all="ignore"):
            ps = np.where(br - bw > 0, -bw / (br - bw), np.nan)
        if np.isfinite(ps).any():
            out["ci"] = [float(x) for x in np.nanpercentile(ps, [2.5, 97.5])]
        out["boot_undefined_share"] = float((~np.isfinite(ps)).mean())
    return out


def fit_quadratic(y: np.ndarray, u: np.ndarray, groups: np.ndarray) -> Dict:
    ok = np.isfinite(y) & np.isfinite(u)
    X = np.column_stack([np.ones(ok.sum()), u[ok], u[ok] ** 2])
    f = cluster_ols(y[ok], X, groups[ok])
    a, b, c = f["beta"]
    sa = f["se"][0]
    return {"n": f["n"], "days": f["clusters"], "a": a, "b": b, "c": c, "se_a": sa, "se_c": f["se"][2],
            "a_ci": [a - 1.96 * sa, a + 1.96 * sa] if np.isfinite(sa) else [None, None]}


def _mean(v: np.ndarray) -> Optional[float]:
    v = v[np.isfinite(v)]
    return float(v.mean()) if len(v) else None


def row_stats(ds: Dataset, legs: List[Dict], us: List[np.ndarray], mask: np.ndarray, Wb: np.ndarray) -> Dict:
    """One row (CE, PE or random): `legs` is [leg] or [CE leg, PE leg] (random = per-entry average); `us` the
    favourable index move of each leg."""
    day = ds.day[mask]

    def avg(key):
        if key not in legs[0]:
            return None
        return np.mean([lg[key][mask] for lg in legs], axis=0)
    out = {}
    for key in ("gross", "net1", "netw", "net2", "net5"):
        v = avg(key)
        if v is not None:
            out[key] = ratio_mean_ci(day, v, ds.D, Wb)
    out["n"] = out["net1"]["n"]
    out["days"] = int(len(np.unique(day[np.isfinite(avg("net1"))]))) if out["n"] else 0
    out["spread"] = _mean(avg("spread"))
    out["charges"] = _mean(avg("charges"))
    out["theta_bs"] = _mean(avg("theta_bs"))
    out["theta_bs_missing_share"] = float(np.mean(~np.isfinite(avg("theta_bs")))) if mask.any() else None
    out["stale_share"] = _mean(np.mean([lg["stale"][mask].astype(float) for lg in legs], axis=0))
    y = np.concatenate([lg["gross"][mask] for lg in legs])
    u = np.concatenate([x[mask] for x in us])
    g = np.concatenate([day for _ in legs])
    fit = fit_quadratic(y, u, g) if np.isfinite(y).sum() > 3 else {"a": float("nan"), "b": float("nan"),
                                                                    "c": float("nan"), "a_ci": [None, None]}
    out["fit"] = fit
    cost = (out["spread"] or 0.0) + (out["charges"] or 0.0) if out["spread"] is not None else float("nan")
    out["cost_1lot"] = cost
    H = hurdle(fit["a"], fit["b"], fit["c"], cost)
    out["H_points"] = H
    if H is not None:
        fav = np.abs(us[0][mask]) if len(legs) == 2 else us[0][mask]
        fin = np.isfinite(fav)
        out["share_move_ge_H"] = float((fav[fin] >= H).mean()) if fin.any() else None
    else:
        out["share_move_ge_H"] = None
    out["flags"] = ["STALE"] if (out["stale_share"] is not None and out["stale_share"] > STALE_MAX) else []
    return out


def cell_stats(ds: Dataset, mi: int, h: int, mask: np.ndarray, Wb: np.ndarray) -> Dict:
    cc, cp = 2 * mi, 2 * mi + 1
    m = mask & ds.valid(h) & ds.r["avail"][:, cc] & ds.r["avail"][:, cp] if ds.n() else mask
    lc, lp = ds.leg(cc, h), ds.leg(cp, h)
    dS = ds.r["dS"][:, h]
    m = m & np.isfinite(dS)
    res = {"CE": row_stats(ds, [lc], [dS], m, Wb), "PE": row_stats(ds, [lp], [-dS], m, Wb),
           "random": row_stats(ds, [lc, lp], [dS, -dS], m, Wb)}
    # R / W split by realised index direction; p* at 1 lot, 5 lots (D2), zero cost (gross)
    up, dn = m & (dS > 0), m & (dS < 0)
    sel = up | dn
    ps = {}
    for lab, key in (("1lot", "net1"), ("5lots", "net5"), ("zero_cost", "gross")):
        if key not in lc:
            ps[lab] = None
            continue
        R = np.where(up, lc[key], np.where(dn, lp[key], np.nan))[sel]
        W = np.where(up, lp[key], np.where(dn, lc[key], np.nan))[sel]
        ps[lab] = pstar_ci(ds.day[sel], R, W, ds.D, Wb, with_ci=True)
    res["p_star"] = ps
    res["zero_move_entries"] = int((m & (dS == 0)).sum())
    return res


def report_only_groups(ds: Dataset, mi: int, h: int, mask: np.ndarray) -> Dict:
    """Random net 1 lot by DTE group and time bucket (report-only rows: means and n, no CI)."""
    cc, cp = 2 * mi, 2 * mi + 1
    m = mask & ds.valid(h) & ds.r["avail"][:, cc] & ds.r["avail"][:, cp] & np.isfinite(ds.r["dS"][:, h])
    v = (ds.leg(cc, h)["net1"] + ds.leg(cp, h)["net1"]) / 2
    out = {"dte_group": {}, "time_bucket": {}}
    for g in DTE_GROUPS:
        s = m & (ds.group == g) & np.isfinite(v)
        out["dte_group"][g] = {"n": int(s.sum()), "mean": _mean(v[s])}
    for name, _, _ in TIME_BUCKETS:
        s = m & (ds.bucket == name) & np.isfinite(v)
        out["time_bucket"][name] = {"n": int(s.sum()), "mean": _mean(v[s])}
    return out


def coverage_guard(atm_full: Dict[str, Dict[str, Optional[float]]], atm_all: Dict[str, Dict[str, Optional[float]]],
                   lost_share: float) -> Dict:
    """bias = ATM(full support) - ATM(all) net 1 lot per hold and row; BIASED if any |bias| > 0.10 or lost > 25 %."""
    bias = {}
    fired = []
    for h in HOLD_NAMES:
        bias[h] = {}
        for row in ("CE", "PE", "random"):
            a, b = atm_full[h].get(row), atm_all[h].get(row)
            x = None if a is None or b is None else a - b
            bias[h][row] = x
            if x is not None and abs(x) > BIAS_MAX:
                fired.append(f"|bias| {x:+.3f} > {BIAS_MAX} at {h} ({row})")
    if lost_share > LOST_MAX:
        fired.append(f"entries lost {lost_share:.3f} > {LOST_MAX}")
    return {"bias": bias, "lost_share": lost_share, "fired": fired, "biased": bool(fired),
            "biased_rows": ["ITM2", "OTM2"] if fired else []}


# ─── expiry ─────────────────────────────────────────────────────────────────────────────────────────────────────
def expiry_table_ro(db_path: Path = DB_PATH) -> Dict:
    """option_backtest.expiry_table's format, built read-only, dates 2026-05-14 .. 2026-12-15 only."""
    uri = "file:" + Path(db_path).as_posix() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        rows = con.execute("SELECT DISTINCT date, expiry FROM option_eod WHERE optionType IN ('CE','PE') "
                           "AND date >= ? AND date <= ?", (D1_FIRST, D2_LAST)).fetchall()
        reg = [r[0] for r in con.execute("SELECT DISTINCT expiry FROM option_contracts "
                                         "WHERE instrument='OPTIDX'").fetchall()]
    finally:
        con.close()
    t: Dict = {}
    for d, e in rows:
        t.setdefault(date.fromisoformat(str(d)[:10]), []).append(date.fromisoformat(str(e)[:10]))
    t = {d: sorted(v) for d, v in t.items()}
    t["_registered"] = sorted(date.fromisoformat(str(e)[:10]) for e in reg)
    return t


def engine_expiry(day: str, table: Dict) -> Optional[str]:
    from ml_pipeline.option_backtest import pick_expiry               # the engine's rule, unchanged
    e = pick_expiry(date.fromisoformat(day), table, "skip0")
    return e.isoformat() if e else None


def _git_head() -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:
        return None


# ─── run (once) ─────────────────────────────────────────────────────────────────────────────────────────────────
def _stack(parts: List[Dict], keys: Sequence[str]) -> Dict:
    return {k: np.concatenate([p[k] for p in parts if len(p["t"])], axis=0) if any(len(p["t"]) for p in parts)
            else None for k in keys}


def run(out_dir: Path = OUT_DIR, now: Optional[datetime] = None, bench_dir: Path = BENCH_DIR,
        breeze_dir: Path = BREEZE_DIR, flow_dir: Path = FLOW_DIR, expiry_table: Optional[Dict] = None,
        expected: Tuple[Optional[int], Optional[int], Optional[int]] = (N_D1, N_BENCH, N_D2),
        n_boot: int = N_BOOT, progress: bool = False) -> Dict:
    now = now or datetime.now()
    out_dir = Path(out_dir)
    report_path, summary_path, marker = out_dir / REPORT_NAME, out_dir / SUMMARY_NAME, out_dir / MARKER_NAME
    assert not report_path.exists(), f"single run: {report_path} exists"
    if report_path.exists() or summary_path.exists():
        raise StructError(f"single run: {report_path} already exists; refusing to run again")
    if marker.exists():
        raise StructError(f"single run: {marker} exists (an earlier run started); only the Project Owner may remove "
                          "it deliberately")
    if market_hours(now):
        raise StructError("refused on weekdays 09:00-15:45 (market hours)")
    d1_days, bench_days, d2_days = list_d1_days(breeze_dir), list_bench_days(bench_dir), list_d2_days(flow_dir)
    for name, got, exp in (("D1", d1_days, expected[0]), ("bench", bench_days, expected[1]),
                           ("D2", d2_days, expected[2])):
        if exp is not None and len(got) != exp:
            raise StructError(f"expected {exp} {name} days, found {len(got)}")
    if not set(bench_days) <= set(d1_days):
        raise StructError("bench days missing from the breeze folders")

    out_dir.mkdir(parents=True, exist_ok=True)
    with open(marker, "x", encoding="utf-8") as f:                    # BEFORE any data is read
        json.dump({"started_at": now.isoformat(timespec="seconds"), "git_head": _git_head(),
                   "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, f)

    table = expiry_table_ro() if expiry_table is None else expiry_table

    # ── D2 first: it gives the half-spread table ──
    acc: Dict = {}
    d2_parts, d2_info = [], {}
    d2_day_idx, d2_dte, d2_exp = [], [], []
    for di, day in enumerate(d2_days):
        exp = engine_expiry(day, table)
        info = {"engine_expiry": exp}
        if exp is None:
            info["skipped"] = "no engine expiry"
            d2_info[day] = info
            continue
        dte = (date.fromisoformat(exp) - date.fromisoformat(day)).days
        raw = read_flow(Path(flow_dir) / f"{day}.csv.gz", day, exp)
        book, idx = build_book(raw)
        del raw
        S = index_grid(idx)
        spread_hist_day(book, S, dte_group(dte), acc)
        rows = d2_day(day, book, idx)
        info.update({"dte": dte, "dte_group": dte_group(dte), "contracts": len(book),
                     "book_depth_levels_2_5": bool(book and next(iter(book.values()))["has_depth"]),
                     "index_seconds": int(np.isfinite(S).sum()), "entries_drawn": rows["n_drawn"],
                     "no_spot_at_t_minus_1_or_entry": rows["n_nospot"], "entries": int(len(rows["t"]))})
        if len(rows["t"]):
            d2_parts.append(rows)
            d2_day_idx += [di] * len(rows["t"])
            d2_dte += [dte] * len(rows["t"])
            d2_exp += [exp] * len(rows["t"])
        d2_info[day] = info
        del book, idx
        gc.collect()
        if progress:
            print("D2", day, flush=True)
    tab = spread_table(acc)
    d2_keys = ("t", "e", "atm", "F_e", "dS", "valid", "K", "avail", "mid_e", "buy", "tage_e", "mid_x", "sell",
               "tage_x", "short_buy", "short_sell", "qage_x")
    D2rows = _stack(d2_parts, d2_keys)
    del d2_parts

    # ── D1 ──
    d1_parts, d1_info = [], {}
    d1_day_idx, d1_dte, d1_exp = [], [], []
    bench_set = set(bench_days)
    for di, day in enumerate(d1_days):
        exp_eng = engine_expiry(day, table)
        contracts, exp_files = load_breeze_day(day, breeze_dir)
        info = {"engine_expiry": exp_eng, "files_expiry": exp_files, "contracts": len(contracts)}
        if exp_eng is None or exp_files != exp_eng:
            info["skipped"] = "engine contract not on disk"
            d1_info[day] = info
            continue
        Fown = forward_from_contracts(contracts)
        if day in bench_set:
            F, meta, sha = load_bench_day(guard_path(Path(bench_dir) / f"{day}.pkl", "bench"))
            both = np.isfinite(F) & np.isfinite(Fown)
            info.update({"F_source": "bench", "bench_sha256": sha,
                         "F_rebuilt_max_abs_diff": float(np.max(np.abs(F[both] - Fown[both]))) if both.any() else None,
                         "F_finite_mismatch_seconds": int((np.isfinite(F) != np.isfinite(Fown)).sum())})
        else:
            F = Fown
            info["F_source"] = "rebuilt (history_bench.synthetic_forward)"
        dte = (date.fromisoformat(exp_eng) - date.fromisoformat(day)).days
        rows = d1_day(day, contracts, F)
        info.update({"dte": dte, "dte_group": dte_group(dte), "entries_drawn": rows["n_drawn"],
                     "no_F": rows["n_noF"], "entries": int(len(rows["t"])),
                     "full_support": int(rows["avail"].all(axis=1).sum()) if len(rows["t"]) else 0})
        if len(rows["t"]):
            d1_parts.append(rows)
            d1_day_idx += [di] * len(rows["t"])
            d1_dte += [dte] * len(rows["t"])
            d1_exp += [exp_eng] * len(rows["t"])
        d1_info[day] = info
        del contracts
        gc.collect()
        if progress:
            print("D1", day, flush=True)
    d1_keys = ("t", "e", "atm", "F_e", "dS", "K", "avail", "in_pre", "px_e", "tage_e", "px_x", "tage_x")
    D1rows = _stack(d1_parts, d1_keys)
    del d1_parts

    ds1 = Dataset("D1", D1rows, d1_days, np.array(d1_day_idx), np.array(d1_dte), d1_exp, tab)
    ds2 = Dataset("D2", D2rows, d2_days, np.array(d2_day_idx), np.array(d2_dte), d2_exp, tab) \
        if D2rows["t"] is not None else None
    W1 = boot_weights(ds1.D, n_boot)
    W2 = boot_weights(ds2.D, n_boot) if ds2 else None

    full1 = D1rows["avail"].all(axis=1)
    ca, pa = contract_index("ATM", "CE"), contract_index("ATM", "PE")
    atm_ok1 = D1rows["avail"][:, ca] & D1rows["avail"][:, pa]
    drawn1 = sum(v.get("entries_drawn", 0) for v in d1_info.values())
    withF1 = sum(v.get("entries", 0) for v in d1_info.values())
    lost = 1.0 - float(full1.sum()) / withF1 if withF1 else 1.0
    full2 = D2rows["avail"].all(axis=1) if ds2 else None

    cells: Dict = {"D1": {}, "D2": {}}
    groups: Dict = {"D1": {}, "D2": {}}
    pre_range: Dict = {}
    atm_full, atm_all = {}, {}
    for mi, m in enumerate(MONEYNESS):
        for h, hn in enumerate(HOLD_NAMES):
            key = f"{m}|{hn}"
            cells["D1"][key] = cell_stats(ds1, mi, h, full1, W1)
            groups["D1"][key] = report_only_groups(ds1, mi, h, full1)
            if ds2:
                cells["D2"][key] = cell_stats(ds2, mi, h, full2, W2)
                groups["D2"][key] = report_only_groups(ds2, mi, h, full2)
            # coordinator's report-only diagnostic: both strikes of the cell inside the pre-entry traded range
            cc, cp = 2 * mi, 2 * mi + 1
            pm = D1rows["avail"][:, cc] & D1rows["avail"][:, cp] & D1rows["in_pre"][:, cc] & D1rows["in_pre"][:, cp] \
                & np.isfinite(D1rows["dS"][:, h])
            v = (ds1.leg(cc, h)["net1"] + ds1.leg(cp, h)["net1"]) / 2
            pre_range[key] = ratio_mean_ci(ds1.day[pm], v[pm], ds1.D, W1)
            if m == "ATM":
                atm_full[hn] = {r: cells["D1"][key][r]["net1"]["mean"] for r in ("CE", "PE", "random")}
                alls = cell_stats(ds1, mi, h, atm_ok1, W1)
                atm_all[hn] = {r: alls[r]["net1"]["mean"] for r in ("CE", "PE", "random")}
        if progress:
            print("cells", m, flush=True)
    guard = coverage_guard(atm_full, atm_all, lost)

    # ── primary source per cell and binding constraint ──
    def primary(m: str) -> str:
        return "D2" if (m in guard["biased_rows"] and ds2) else "D1"

    def p1(m, hn):
        x = cells[primary(m)][f"{m}|{hn}"]["p_star"]["1lot"]
        return x["p_star"] if x else None

    binding = {}
    for m in MONEYNESS:
        for hn in HOLD_NAMES:
            key = f"{m}|{hn}"
            src = primary(m)
            ps = cells[src][key]["p_star"]
            p5 = cells["D2"][key]["p_star"]["5lots"]["p_star"] if ds2 and cells["D2"][key]["p_star"]["5lots"] else None
            label = binding_label(ACC_REF[hn], ps["1lot"]["p_star"], ps["zero_cost"]["p_star"], p5,
                                  [p1(m2, hn) for m2 in MONEYNESS if m2 != m],
                                  [p1(m, h2) for h2 in HOLD_NAMES if h2 != hn])
            binding[key] = {"source": src, "accuracy_ref": ACC_REF[hn], "accuracy_source": ACC_SOURCE[hn],
                            "p_star_1lot": ps["1lot"]["p_star"], "p_star_zero_cost": ps["zero_cost"]["p_star"],
                            "p_star_5lots_D2": p5, "label": label}

    # ── spread table, cross-check with A2 ──
    tab_out = {f"{m}|{s}|{g}": tab[(m, s, g)] for m in MONEYNESS for s in SIDES for g in DTE_GROUPS + ("all",)}
    xcheck = {}
    for (m, s), a2 in A2_HALF_SPREAD.items():
        mine = tab[(m, s, "all")]["mean"]
        xcheck[f"{m}|{s}"] = {"A2": a2, "struct_l1": mine,
                              "diff": None if mine is None else mine - a2,
                              "flag_gt_0.03": bool(mine is not None and abs(mine - a2) > 0.03)}

    d2_drops = {}
    if ds2:
        for h, hn in enumerate(HOLD_NAMES):
            d2_drops[hn] = {"entries": int(ds2.n()), "full_support": int(full2.sum()),
                            "exit_in_outage_dropped": int((~D2rows["valid"][:, h]).sum()),
                            "exit_in_outage_dropped_full_support": int((full2 & ~D2rows["valid"][:, h]).sum()),
                            "exit_quote_older_than_10s": int(np.nansum(D2rows["qage_x"][:, :, h] > QUOTE_FFILL_S)),
                            "book_short_5lots_entry": int(D2rows["short_buy"][:, :, 2].sum()),
                            "book_short_5lots_exit": int(D2rows["short_sell"][:, :, h, 2].sum())}

    report = {
        "what": "STRUCT-L1: DESCRIPTIVE only, single run, development data; no PASS / FAIL; nothing promotable",
        "protocol": PROTOCOL, "version": VERSION, "created_at": now.isoformat(timespec="seconds"),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "git_head": _git_head(), "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "fixed": {"moneyness": MONEYNESS, "ce_offsets": CE_OFFSET, "holds": HOLD_NAMES, "entries_per_day": N_ENTRIES,
                  "entry_window": "09:20:00-13:15:00", "seed": ENTRY_SEED, "cost_day": COST_DAY,
                  "stt_rate": costs.stt_rate(COST_DAY), "lot": LOT, "lots_D2": LOTS, "boot": [n_boot, BOOT_SEED],
                  "accuracy_ref": ACC_REF, "accuracy_source": ACC_SOURCE},
        "data": {"D1_days": len(d1_days), "D1_first_last": [d1_days[0], d1_days[-1]] if d1_days else None,
                 "D1_days_used": sum(1 for v in d1_info.values() if "skipped" not in v),
                 "D1_days_with_entries": sum(1 for v in d1_info.values() if v.get("entries", 0) > 0),
                 "D2_days_with_entries": sum(1 for v in d2_info.values() if v.get("entries", 0) > 0),
                 "bench_days": len(bench_days), "D2_days": len(d2_days),
                 "D2_first_last": [d2_days[0], d2_days[-1]] if d2_days else None,
                 "D2_days_used": sum(1 for v in d2_info.values() if "skipped" not in v),
                 "futures_files_read": False, "D1_per_day": d1_info, "D2_per_day": d2_info,
                 "D1_dte_fallback_rows": ds1.fallback_rows},
        "D1_entries": {"drawn": drawn1, "with_F": withF1, "atm_ce_pe_available": int(atm_ok1.sum()),
                       "full_support": int(full1.sum()), "lost_share": lost},
        "coverage_guard": guard, "half_spread_table": tab_out, "half_spread_A2_crosscheck": xcheck,
        "D2_exit_drops": d2_drops, "cells": cells, "binding": binding,
        "report_only": {"by_dte_group_and_time_bucket": groups,
                        "D1_pre_entry_range_random_net1": pre_range,
                        "note": "never a gate, never promotable"},
    }
    with open(report_path, "x", encoding="utf-8") as f:              # 'x': never overwrite
        json.dump(_clean(report), f, indent=1, allow_nan=False)
    with open(summary_path, "x", encoding="utf-8") as f:
        f.write(render_summary(_clean(report)))
    return report


def _clean(o):
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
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


def _f(x, nd=2) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def _ci(d, nd=2) -> str:
    if not d or d.get("mean") is None:
        return "n/a"
    lo, hi = d["ci"]
    return f"{d['mean']:.{nd}f} [{_f(lo, nd)}, {_f(hi, nd)}]"


def render_summary(rep: Dict) -> str:
    g = rep["coverage_guard"]
    L = [f"# STRUCT-L1 (descriptive, single run) — {rep['created_at']}", "",
         f"Protocol: {rep['protocol']}. git {rep['git_head']}. No PASS / FAIL; nothing promotable; fixed grid order.",
         f"D1 days used {rep['data']['D1_days_used']} of {rep['data']['D1_days']}; D2 days used "
         f"{rep['data']['D2_days_used']} of {rep['data']['D2_days']}.",
         f"D1 entries: {json.dumps(rep['D1_entries'])}",
         f"Coverage guard: biased={g['biased']}; fired: {g['fired']}", "",
         "## Random direction = (CE + PE) / 2, net Rs per unit, primary source per row", "",
         "| Moneyness | Hold | Src | n | Gross [CI] | Spread | Charges | Net 1 lot [CI] | Net 5 lots D2 [CI] | "
         "a [CI] | c | H pts | p* 1 lot | p* 5 lots D2 | p* zero | share >= H | stale | flags | binding |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in MONEYNESS:
        for hn in HOLD_NAMES:
            key = f"{m}|{hn}"
            b = rep["binding"][key]
            src = b["source"]
            c = rep["cells"][src][key]
            r = c["random"]
            d2 = rep["cells"].get("D2", {}).get(key)
            n5 = d2["random"].get("net5") if d2 else None
            flags = list(r["flags"])
            if src == "D2":
                flags.append("D1 BIASED -> D2 primary")
            L.append(f"| {m} | {hn} | {src} | {r['n']} | {_ci(r['gross'])} | {_f(r['spread'])} | {_f(r['charges'])} | "
                     f"{_ci(r['net1'])} | {_ci(n5)} | {_f(r['fit']['a'])} [{_f(r['fit']['a_ci'][0])}, "
                     f"{_f(r['fit']['a_ci'][1])}] | {_f(r['fit']['c'], 5)} | {_f(r['H_points'], 1)} | "
                     f"{_f(c['p_star']['1lot']['p_star'], 3)} | {_f(b['p_star_5lots_D2'], 3)} | "
                     f"{_f(c['p_star']['zero_cost']['p_star'], 3)} | {_f(r['share_move_ge_H'], 3)} | "
                     f"{_f(r['stale_share'], 3)} | {' '.join(flags)} | {b['label']} |")
    L.append("")
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    try:
        rep = run(progress=True)
    except StructError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"written: {OUT_DIR / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
