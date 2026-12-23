"""C1-DEV (development check, descriptive, no alpha, single run): spot-residualised ATM IV change -> 30-min ATM direction.

Frozen spec: docs/agent_reports/2026-12-16_A4_cycle7_c1_review.md section 3 (registered in docs/EXPERIMENT_REGISTRY.md,
commit 89fcdf4) with the binding changes of section 2.2. Research only: no signal, no panel; the owner's 2-20 min
trading rule is unchanged. BUY side only (ATM CE or PE). No other threshold, clock, hold, side or variant is computed;
the 60-min hold is not computed.

Data (only):
  * D1: data/breeze_1s/<day>/CE_* and PE_* files (never FUT) of the engine contract
    option_backtest.pick_expiry(day, table, "skip0"), complete folders 2026-05-14 .. 2026-12-04;
  * spot: db/custom.db `candles` NIFTY ONE_MINUTE, opened read-only (mode=ro), SQL-capped at date <= 2026-12-04
    (label = minute start, so the close of the candle labelled hh:mm is the close of the minute ending hh:mm + 1);
  * expiry calendar: db/custom.db option_eod (dates 2026-05-14 .. 2026-12-04) and option_contracts;
  * D2 (report-only execution check): data/flow_1s/<day>.csv.gz, 2026-11-25 .. 2026-12-04 (IDX / CE / PE rows of the
    engine contract; FUT / EQ / VIX rows dropped while reading).
  Nothing dated >= 2026-12-05 is opened (protected period starts 2026-12-16); no history_bench_ext / breeze_bm, no
  folder before 2026-05-14.

Eligible days: regular sessions (Mon-Fri, complete folder) that are not expiry days (the bhavcopy lists an expiry equal
  to the day; a day with no bhavcopy row is treated as an expiry day). Muhurat (Sunday 2026-11-08) is not a regular
  session. The first 20 eligible days are fit-only.

Signal at t = 10:15, 10:45, ..., 13:15 (session second t; 09:15:00 = 0):
  1. S(t) = DB close of the minute ending at t - 60 s; r = ln S(t) - ln S(t - 30 min).
  2. K(t) = 50 round(S(t) / 50). C~, P~ = medians of the 1-s closes known at the seconds (t - 120 s, t - 60 s] (bar
     labelled s is known at s + 1, last close forward-filled; all 60 must be finite). F_K = K + C~ - P~.
     IV(t) = struct_l1.implied_sigma(C~, F_K, K, struct_l1.tau_years(day, expiry, t - 60), call). Same at t - 30 min
     with its own K. dIV = IV(t) - IV(t - 30 min). Any NaN input -> no decision (counted by reason).
  3. Each scored day: OLS dIV = a_slot + beta r on all valid rows of the previous 20 eligible days (strictly before
     the day); sd_slot = residual SD of that slot's rows (ddof 1); a slot needs >= 15 valid rows, else no decision.
     z = (dIV - a_slot - beta r) / sd_slot.
  4. z >= +1.0 -> buy the K(t) PE; z <= -1.0 -> buy the K(t) CE. FADE = the opposite option (report only).
Labels: S_e = DB close of the minute ending at t, S_x = of the minute ending at t + 30 min; hit = sign(S_x - S_e)
  matches the side (CE up, PE down); a change of exactly 0 is excluded (counted). BA = (acc PE + acc CE) / 2.
Money: entry = 1-s close known at t + 1 s + half-spread (A2 cycle-6 ATM table by side x DTE group 1-2 / 3-4 / 5-8);
  exit = last close at or before t + 30 min + 1 s - half-spread (floor 0.05); net = exit - entry -
  costs.charges_per_unit(entry, exit, "2026-12-16", 65). Trades are sequential (exit second = next clock's entry
  second). Money rows use every fired decision with finite entry and exit prices of both CE and PE.
Run discipline: refuses on weekdays 09:00-15:45; writes data/research_c1_dev/run_started.json (mode 'x', git hash,
  script sha256, start time) before any data is read; Stage A (inputs only) is written to stage_a.json before any
  outcome is read or computed and STOPS the run (suspected bug) if beta < 0 in < 50 % of the fits, the firing rate is
  outside 0.20-0.55 or the IV NaN share is > 10 %. stage_b_started.json is written before Stage B; a rerun after a
  crash is allowed only with --rerun-note and only if Stage B never started (earlier markers are kept).
Gates (all): G0 >= 150 scored trades (else TOO_FEW); G1 BA >= 0.530 and acc PE, acc CE >= 0.50 each;
  G2 mean(trade net - FADE net) >= +1.5 a unit (1x half-spread); G3 BA > 0.50 in each date half (scored days with a
  scored trade, sorted, first len // 2 vs the rest) and plain accuracy > 0.50 in at least ceil(2/3 M) of the M >= 1
  calendar months with >= 15 scored trades. PASS only allows a validation pre-registration; it is not profit evidence.

CLI:
  PYTHONPATH="ml_env/Lib/site-packages;." nice -n 10 python -m ml_pipeline.research.c1_dev.step
Writes data/research_c1_dev/run_started.json, stage_a.json, stage_b_started.json, report.json and summary.md.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ml_pipeline import costs
from ml_pipeline.research.hp15_step0.step0 import atm_strike, halves_of, market_hours
from ml_pipeline.research.struct_l1.step import (b76, bars_to_grid, boot_weights, build_book, guard_path,
                                                 implied_sigma, read_flow, tau_years, _last_le)

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
BREEZE_DIR = PROJECT_ROOT / "data" / "breeze_1s"
FLOW_DIR = PROJECT_ROOT / "data" / "flow_1s"
OUT_DIR = PROJECT_ROOT / "data" / "research_c1_dev"
DB_PATH = PROJECT_ROOT / "db" / "custom.db"
MARKER_NAME, STAGE_A_NAME, STAGE_B_NAME = "run_started.json", "stage_a.json", "stage_b_started.json"
REPORT_NAME, SUMMARY_NAME = "report.json", "summary.md"
VERSION = 1
PROTOCOL = ("A4 cycle 7 section 3 (docs/agent_reports/2026-12-16_A4_cycle7_c1_review.md), registered in "
            "docs/EXPERIMENT_REGISTRY.md commit 89fcdf4")

# ── data ranges ──
D1_FIRST, D1_LAST = "2026-05-14", "2026-12-04"
SPOT_CAP = "2026-12-04"
D2_FIRST, D2_LAST = "2026-11-25", "2026-12-04"
N_D1_FOLDERS = 141

# ── frozen by the protocol ──
N_SEC = 22501
SLOT_CLOCKS = ("10:15", "10:45", "11:15", "11:45", "12:15", "12:45", "13:15")
LOOKBACK_S = 1800
HOLD_S = 1800
INPUT_END_LAG_S = 60            # inputs end at t - 60 s
INPUT_WIN_S = 60                # (t - 120 s, t - 60 s]
ENTRY_DELAY_S = 1
Z_THR = 1.0
N_FIT_DAYS = 20
MIN_SLOT_ROWS = 15
STRIKE_STEP = 50
COST_DAY, LOT = "2026-12-16", 65
MIN_SELL = 0.05
# A2 cycle 6 section 2.2, ATM mean half-spread (Rs per unit) by side x DTE group
HALF_SPREAD = {("CE", "1-2"): 0.125, ("CE", "3-4"): 0.177, ("CE", "5-8"): 0.251,
               ("PE", "1-2"): 0.108, ("PE", "3-4"): 0.164, ("PE", "5-8"): 0.203}
SPREAD_MULTS = (1, 2)
QUOTE_MAX_AGE_S = 10            # D2: quotes at most 10 s old
# Stage A stop rules
BETA_NEG_MIN, FIRE_LO, FIRE_HI, IV_NAN_MAX = 0.50, 0.20, 0.55, 0.10
# Gates
G0_MIN, G1_BA, G1_SIDE, G2_MIN, G3_HALF, G3_MONTH_MIN, G3_MONTH_FRAC = 150, 0.530, 0.50, 1.5, 0.50, 15, 2.0 / 3.0
N_BOOT, BOOT_SEED = 4000, 7


class C1Error(RuntimeError):
    pass


# ─── fixed design (pure) ────────────────────────────────────────────────────────────────────────────────────────
def clock_second(hhmm: str) -> int:
    h, m = (int(x) for x in hhmm.split(":"))
    return (h * 60 + m - (9 * 60 + 15)) * 60


SLOT_I = tuple(clock_second(c) for c in SLOT_CLOCKS)


def is_day(s: str) -> bool:
    try:
        return len(s) == 10 and date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def dte_group(dte: int) -> Optional[str]:
    if 1 <= dte <= 2:
        return "1-2"
    if 3 <= dte <= 4:
        return "3-4"
    if 5 <= dte <= 8:
        return "5-8"
    return None


def side_from_z(z: float) -> Optional[str]:
    """z >= +1 -> PE (IV rose more than the index move explains -> down); z <= -1 -> CE; else no trade."""
    if not np.isfinite(z):
        return None
    if z >= Z_THR:
        return "PE"
    if z <= -Z_THR:
        return "CE"
    return None


def opposite(side: str) -> str:
    return "CE" if side == "PE" else "PE"


def spot_at(closes: np.ndarray, x: int) -> float:
    """DB close of the minute ENDING at session second x (the candle labelled x/60 - 1 minutes after 09:15)."""
    if x % 60 != 0:
        raise C1Error(f"spot_at needs a whole minute, got {x}")
    m = x // 60 - 1
    if closes is None or m < 0 or m >= len(closes):
        return float("nan")
    return float(closes[m])


def window_median(px: Optional[np.ndarray], t: int) -> float:
    """Median of the last closes known at the seconds (t - 120, t - 60] (60 values, all must be finite)."""
    if px is None:
        return float("nan")
    lo, hi = t - INPUT_END_LAG_S - INPUT_WIN_S + 1, t - INPUT_END_LAG_S
    if lo < 0:
        return float("nan")
    seg = np.asarray(px[lo:hi + 1], float)
    if len(seg) != INPUT_WIN_S or not np.isfinite(seg).all():
        return float("nan")
    return float(np.median(seg))


def parity_iv(C: float, P: float, K: float, day: str, expiry: str, i: int) -> Tuple[float, float]:
    """(IV, F_K): single-strike parity forward F_K = K + C - P, Black-76 call IV with trading-time tau at second i."""
    if not (np.isfinite(C) and np.isfinite(P) and np.isfinite(K)):
        return float("nan"), float("nan")
    F = K + C - P
    tau = float(tau_years(day, expiry, i))
    iv = float(implied_sigma(C, F, K, tau, True))
    return iv, F


ContractGetter = Callable[[str, float], Optional[np.ndarray]]


def slot_inputs(day: str, expiry: str, closes: Optional[np.ndarray], get_px: ContractGetter, t: int) -> Dict:
    """All inputs of one (day, clock) decision; nothing at or after t - 60 s is used."""
    out: Dict = {"t": int(t), "reason": None}
    xa, xb = t - INPUT_END_LAG_S, t - LOOKBACK_S - INPUT_END_LAG_S
    S, S0 = spot_at(closes, xa), spot_at(closes, xb)
    out.update({"S": S, "S0": S0})
    if not (np.isfinite(S) and np.isfinite(S0) and S > 0 and S0 > 0):
        out.update({"r": float("nan"), "K": float("nan"), "K0": float("nan"), "iv": float("nan"),
                    "iv0": float("nan"), "div": float("nan"), "reason": "no_spot"})
        out["iv_status"] = ["no_spot", "no_spot"]
        return out
    r = math.log(S) - math.log(S0)
    K, K0 = atm_strike(S), atm_strike(S0)
    ivs, st = [], []
    for k, tt in ((K, t), (K0, t - LOOKBACK_S)):
        C = window_median(get_px("CE", k), tt)
        P = window_median(get_px("PE", k), tt)
        if not (np.isfinite(C) and np.isfinite(P)):
            ivs.append(float("nan"))
            st.append("no_option_price")
            continue
        iv, _ = parity_iv(C, P, k, day, expiry, tt - INPUT_END_LAG_S)
        ivs.append(iv)
        st.append("ok" if np.isfinite(iv) else "iv_solver_nan")
    out.update({"r": r, "K": K, "K0": K0, "iv": ivs[0], "iv0": ivs[1], "div": ivs[0] - ivs[1], "iv_status": st})
    if not np.isfinite(out["div"]):
        out["reason"] = "iv_nan"
    return out


def fit_days_for(eligible: Sequence[str], day: str, n: int = N_FIT_DAYS) -> Optional[List[str]]:
    """The previous n eligible days strictly before `day`; None if fewer exist (warm-up)."""
    prev = [d for d in sorted(eligible) if d < day]
    if len(prev) < n:
        return None
    return prev[-n:]


def fit_day(rows: Sequence[Tuple[int, float, float]], n_slots: int = len(SLOT_I)) -> Dict:
    """OLS dIV = a_slot + beta r on (slot, dIV, r) rows; sd per slot (ddof 1); slot usable iff >= 15 rows."""
    rows = [(int(s), float(y), float(x)) for s, y, x in rows if np.isfinite(y) and np.isfinite(x)]
    n_by = np.bincount([s for s, _, _ in rows], minlength=n_slots) if rows else np.zeros(n_slots, int)
    out = {"n_rows": len(rows), "n_slot": n_by.tolist(), "a": [float("nan")] * n_slots, "beta": float("nan"),
           "sd": [float("nan")] * n_slots, "slot_ok": [False] * n_slots, "ok": False}
    if len(rows) < n_slots + 2:
        return out
    s = np.array([r[0] for r in rows])
    y = np.array([r[1] for r in rows])
    x = np.array([r[2] for r in rows])
    X = np.zeros((len(rows), n_slots + 1))
    X[np.arange(len(rows)), s] = 1.0
    X[:, -1] = x
    present = n_by > 0
    cols = np.concatenate([np.flatnonzero(present), [n_slots]])
    coef, *_ = np.linalg.lstsq(X[:, cols], y, rcond=None)
    full = np.full(n_slots + 1, np.nan)
    full[cols] = coef
    e = y - X[:, cols] @ coef
    sd = [float(np.std(e[s == k], ddof=1)) if n_by[k] >= 2 else float("nan") for k in range(n_slots)]
    out.update({"a": full[:n_slots].tolist(), "beta": float(full[-1]), "sd": sd,
                "slot_ok": [bool(n_by[k] >= MIN_SLOT_ROWS and np.isfinite(sd[k]) and sd[k] > 0)
                            for k in range(n_slots)], "ok": bool(np.isfinite(full[-1]))})
    return out


def zscore(fit: Dict, slot: int, div: float, r: float) -> float:
    if not fit.get("ok") or not fit["slot_ok"][slot] or not (np.isfinite(div) and np.isfinite(r)):
        return float("nan")
    return float((div - fit["a"][slot] - fit["beta"] * r) / fit["sd"][slot])


def direction_hit(side: str, S_e: float, S_x: float) -> Optional[int]:
    """1 / 0, or None if the change is exactly 0 or not finite."""
    if not (np.isfinite(S_e) and np.isfinite(S_x)):
        return None
    d = S_x - S_e
    if d == 0:
        return None
    return int((d > 0) == (side == "CE"))


def balanced_accuracy(hits_pe: Sequence[int], hits_ce: Sequence[int]) -> float:
    if not len(hits_pe) or not len(hits_ce):
        return float("nan")
    return 0.5 * (float(np.mean(hits_pe)) + float(np.mean(hits_ce)))


def net_per_unit(px_e, px_x, hs, q: int = LOT):
    px_e, px_x, hs = (np.asarray(v, float) for v in (px_e, px_x, hs))
    buy = px_e + hs
    sell = np.maximum(px_x - hs, MIN_SELL)
    return sell - buy - costs.charges_per_unit(buy, sell, COST_DAY, q), buy, sell


def stage_a_stop(beta_neg_share: float, fire_rate: float, iv_nan_share: float) -> List[str]:
    why = []
    if not (np.isfinite(beta_neg_share) and beta_neg_share >= BETA_NEG_MIN):
        why.append(f"beta < 0 in {beta_neg_share} of fits (< {BETA_NEG_MIN})")
    if not (np.isfinite(fire_rate) and FIRE_LO <= fire_rate <= FIRE_HI):
        why.append(f"firing rate {fire_rate} outside {FIRE_LO}-{FIRE_HI}")
    if not (np.isfinite(iv_nan_share) and iv_nan_share <= IV_NAN_MAX):
        why.append(f"IV NaN share {iv_nan_share} > {IV_NAN_MAX}")
    return why


def gates(n_scored: int, ba: float, acc_pe: float, acc_ce: float, g2_mean: float, ba_halves: Sequence[float],
          month_acc: Dict[str, Tuple[int, float]]) -> Dict:
    """G0-G3 and the verdict (TOO_FEW / PASS / FAIL). month_acc: month -> (n scored trades, plain accuracy)."""
    fin = lambda v: v is not None and np.isfinite(v)
    g0 = n_scored >= G0_MIN
    g1 = fin(ba) and ba >= G1_BA and fin(acc_pe) and acc_pe >= G1_SIDE and fin(acc_ce) and acc_ce >= G1_SIDE
    g2 = fin(g2_mean) and g2_mean >= G2_MIN
    halves_ok = len(ba_halves) == 2 and all(fin(b) and b > G3_HALF for b in ba_halves)
    big = {m: a for m, (n, a) in month_acc.items() if n >= G3_MONTH_MIN}
    need = math.ceil(G3_MONTH_FRAC * len(big) - 1e-12)
    won = sum(1 for a in big.values() if fin(a) and a > 0.50)
    months_ok = len(big) >= 1 and won >= need
    g3 = halves_ok and months_ok
    verdict = "TOO_FEW" if not g0 else ("PASS" if (g1 and g2 and g3) else "FAIL")
    return {"G0": bool(g0), "G1": bool(g1), "G2": bool(g2), "G3": bool(g3), "G3_halves": bool(halves_ok),
            "G3_months": bool(months_ok), "G3_months_counted": len(big), "G3_months_needed": int(need),
            "G3_months_won": int(won), "verdict": verdict}


# ─── Black-76 split (report only) ───────────────────────────────────────────────────────────────────────────────
def b76_greeks(F, K, sig, tau, is_call) -> Tuple[float, float]:
    """(delta, vega per unit sigma), undiscounted Black-76."""
    if not all(np.isfinite(v) for v in (F, K, sig, tau)) or sig <= 0 or tau <= 0:
        return float("nan"), float("nan")
    s = sig * math.sqrt(tau)
    d1 = (math.log(F / K) + 0.5 * s * s) / s
    nd1 = float(ndtr(d1))
    delta = nd1 if is_call else nd1 - 1.0
    vega = F * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(tau)
    return delta, vega


def pnl_split(C_e, P_e, C_x, P_x, K, day, expiry, e, x, side) -> Dict[str, float]:
    """Mid (Breeze close) premium change of the traded option split into delta x dF, vega x dIV, theta (time at
    fixed F and IV) and the rest, at the single-strike parity F and IV of entry and exit."""
    iv_e, F_e = parity_iv(C_e, P_e, K, day, expiry, e)
    iv_x, F_x = parity_iv(C_x, P_x, K, day, expiry, x)
    is_call = side == "CE"
    gross = (C_x - C_e) if is_call else (P_x - P_e)
    tau_e, tau_x = float(tau_years(day, expiry, e)), float(tau_years(day, expiry, x))
    delta, vega = b76_greeks(F_e, K, iv_e, tau_e, is_call)
    if not all(np.isfinite(v) for v in (delta, vega, iv_x, F_x)):
        return {"gross": float(gross), "delta": float("nan"), "vega": float("nan"), "theta": float("nan"),
                "rest": float("nan"), "iv_e": iv_e, "iv_x": iv_x}
    theta = float(b76(F_e, K, iv_e * math.sqrt(tau_x), is_call) - b76(F_e, K, iv_e * math.sqrt(tau_e), is_call))
    dpart, vpart = delta * (F_x - F_e), vega * (iv_x - iv_e)
    return {"gross": float(gross), "delta": float(dpart), "vega": float(vpart), "theta": theta,
            "rest": float(gross - dpart - vpart - theta), "iv_e": iv_e, "iv_x": iv_x}


# ─── data access ────────────────────────────────────────────────────────────────────────────────────────────────
def _ro(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect("file:" + Path(db_path).as_posix() + "?mode=ro", uri=True)


def load_spot(db_path: Path = DB_PATH, first: str = D1_FIRST, cap: str = SPOT_CAP) -> Dict[str, np.ndarray]:
    """{day: 375 minute closes (index = minutes after 09:15, NaN where missing)}; the date cap is in the SQL."""
    if cap > SPOT_CAP:
        raise C1Error(f"spot cap {cap} beyond {SPOT_CAP} refused")
    con = _ro(db_path)
    try:
        rows = con.execute("SELECT timestamp, close FROM candles WHERE symbol = 'NIFTY' AND timeframe = 'ONE_MINUTE' "
                           "AND date(timestamp) >= ? AND date(timestamp) <= ? ORDER BY timestamp",
                           (first, cap)).fetchall()
    finally:
        con.close()
    out: Dict[str, np.ndarray] = {}
    for ts, c in rows:
        ts = str(ts)
        d = ts[:10]
        if d > cap:
            raise C1Error(f"row beyond the cap returned: {ts}")
        m = (int(ts[11:13]) * 60 + int(ts[14:16])) - (9 * 60 + 15)
        if 0 <= m < 375 and c is not None:
            out.setdefault(d, np.full(375, np.nan))[m] = float(c)
    return out


def expiry_table_ro(db_path: Path = DB_PATH, first: str = D1_FIRST, cap: str = SPOT_CAP) -> Dict:
    """option_backtest.expiry_table's format ({date: sorted expiries, '_registered': [...]}), dates <= cap."""
    con = _ro(db_path)
    try:
        rows = con.execute("SELECT DISTINCT date, expiry FROM option_eod WHERE optionType IN ('CE','PE') "
                           "AND date >= ? AND date <= ?", (first, cap)).fetchall()
        reg = [r[0] for r in con.execute("SELECT DISTINCT expiry FROM option_contracts "
                                         "WHERE instrument='OPTIDX'").fetchall()]
    finally:
        con.close()
    t: Dict = {}
    for d, e in rows:
        t.setdefault(date.fromisoformat(str(d)[:10]), []).append(date.fromisoformat(str(e)[:10]))
    t = {d: sorted(set(v)) for d, v in t.items()}
    t["_registered"] = sorted({date.fromisoformat(str(e)[:10]) for e in reg if e})
    return t


def engine_expiry(day: str, table: Dict) -> Optional[str]:
    from ml_pipeline.option_backtest import pick_expiry               # the engine's rule, unchanged
    e = pick_expiry(date.fromisoformat(day), table, "skip0")
    return e.isoformat() if e else None


def day_status(day: str, table: Dict) -> str:
    """'eligible', 'expiry_day', 'not_regular' (weekend, e.g. Muhurat) or 'no_bhavcopy' (treated as excluded)."""
    d = date.fromisoformat(day)
    if d.weekday() >= 5:
        return "not_regular"
    if d not in table:
        return "no_bhavcopy"
    if d in table[d]:
        return "expiry_day"
    return "eligible"


def list_d1_folders(breeze_dir: Path = BREEZE_DIR) -> List[str]:
    """Folder NAMES only: complete folders within 2026-05-14 .. 2026-12-04."""
    out = []
    for p in sorted(Path(breeze_dir).glob("20??-??-??")):
        d = p.name
        if is_day(d) and D1_FIRST <= d <= D1_LAST and (p / "_complete").exists():
            out.append(d)
    return out


class DayContracts:
    """Lazy loader of one day's engine-contract CE / PE files (names listed; a file is read only when asked)."""

    def __init__(self, day: str, expiry: str, breeze_dir: Path = BREEZE_DIR):
        self.day, self.expiry = day, expiry
        self.files: Dict[Tuple[str, float], Path] = {}
        self.cache: Dict[Tuple[str, float], Optional[Dict]] = {}
        self.files_expiry = None
        ddir = Path(breeze_dir) / day
        exps = set()
        for p in ddir.glob("*.csv.gz"):
            if not p.name.startswith(("CE_", "PE_")):
                continue
            parts = p.name[:-7].split("_")
            if len(parts) != 3:
                continue
            side, k, e = parts
            if e >= day:
                exps.add(e)
            if e == expiry:
                self.files[(side, float(k))] = p
        self.files_expiry = min(exps) if exps else None
        self.n_read = 0

    def grid(self, side: str, k: float) -> Optional[Dict]:
        key = (side, float(k))
        if key not in self.cache:
            p = self.files.get(key)
            if p is None:
                self.cache[key] = None
            else:
                guard_path(p, "breeze")
                self.cache[key] = bars_to_grid(pd.read_csv(p, usecols=["datetime", "close", "volume"]), self.day)
                self.n_read += 1
        return self.cache[key]

    def px(self, side: str, k: float) -> Optional[np.ndarray]:
        g = self.grid(side, k)
        return None if g is None else g["px"]


def guard_flow_day(day: str) -> None:
    if not (is_day(day) and D2_FIRST <= day <= D2_LAST):
        raise C1Error(f"recorder day outside {D2_FIRST}..{D2_LAST} refused: {day}")


def _git_head() -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:
        return None


def _git_dirty_self() -> Optional[bool]:
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--", str(Path(__file__).resolve())], cwd=PROJECT_ROOT,
                           capture_output=True, text=True, timeout=10)
        return bool(r.stdout.strip())
    except Exception:
        return None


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


def _write_x(path: Path, obj) -> None:
    with open(path, "x", encoding="utf-8") as f:
        json.dump(_clean(obj), f, indent=1)


# ─── statistics helpers ─────────────────────────────────────────────────────────────────────────────────────────
def _pct(b: np.ndarray) -> List[Optional[float]]:
    b = b[np.isfinite(b)]
    if not len(b):
        return [None, None]
    lo, hi = np.percentile(b, [2.5, 97.5])
    return [float(lo), float(hi)]


def mean_ci(day_idx: np.ndarray, v: np.ndarray, D: int, Wb: np.ndarray) -> Dict:
    ok = np.isfinite(v)
    if not ok.any():
        return {"n": 0, "mean": None, "ci": [None, None]}
    S = np.bincount(day_idx[ok], v[ok], D)
    N = np.bincount(day_idx[ok], None, D).astype(float)
    with np.errstate(all="ignore"):
        b = (Wb @ S) / (Wb @ N)
    return {"n": int(ok.sum()), "mean": float(S.sum() / N.sum()), "ci": _pct(b)}


def ba_ci(day_idx: np.ndarray, side: np.ndarray, hit: np.ndarray, D: int, Wb: np.ndarray) -> Dict:
    out = {}
    parts = {}
    for s in ("PE", "CE"):
        sel = side == s
        H = np.bincount(day_idx[sel], hit[sel].astype(float), D)
        N = np.bincount(day_idx[sel], None, D).astype(float)
        with np.errstate(all="ignore"):
            parts[s] = (Wb @ H) / (Wb @ N)
        out[f"acc_{s}"] = {"n": int(sel.sum()), "mean": float(H.sum() / N.sum()) if N.sum() else None,
                           "ci": _pct(parts[s])}
    ba = 0.5 * (parts["PE"] + parts["CE"])
    pe, ce = out["acc_PE"]["mean"], out["acc_CE"]["mean"]
    out["BA"] = {"mean": 0.5 * (pe + ce) if pe is not None and ce is not None else None, "ci": _pct(ba)}
    allh = hit.astype(float)
    H = np.bincount(day_idx, allh, D)
    N = np.bincount(day_idx, None, D).astype(float)
    with np.errstate(all="ignore"):
        pb = (Wb @ H) / (Wb @ N)
    out["plain_acc"] = {"n": int(len(hit)), "mean": float(allh.mean()) if len(hit) else None, "ci": _pct(pb)}
    return out


def _m(v) -> Optional[float]:
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return float(v.mean()) if len(v) else None


def _share_pos(v) -> Optional[float]:
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return float((v > 0).mean()) if len(v) else None


# ─── run (once) ─────────────────────────────────────────────────────────────────────────────────────────────────
def run(out_dir: Path = OUT_DIR, now: Optional[datetime] = None, breeze_dir: Path = BREEZE_DIR,
        flow_dir: Path = FLOW_DIR, db_path: Path = DB_PATH, expiry_table: Optional[Dict] = None,
        expected_folders: Optional[int] = N_D1_FOLDERS, n_boot: int = N_BOOT, rerun_note: Optional[str] = None,
        progress: bool = False) -> Dict:
    now = now or datetime.now()
    out_dir = Path(out_dir)
    marker, stage_a_path, stage_b_path = out_dir / MARKER_NAME, out_dir / STAGE_A_NAME, out_dir / STAGE_B_NAME
    report_path, summary_path = out_dir / REPORT_NAME, out_dir / SUMMARY_NAME
    if market_hours(now):
        raise C1Error("refused on weekdays 09:00-15:45 (market hours)")
    if stage_b_path.exists():
        raise C1Error("single run: Stage B already started (outcomes may have been computed); no rerun")
    if report_path.exists() or summary_path.exists():
        stopped = False
        if report_path.exists() and not stage_b_path.exists():
            try:
                stopped = json.loads(report_path.read_text(encoding="utf-8")).get("verdict") == "STOPPED"
            except Exception:
                stopped = False
        if not (stopped and rerun_note):
            raise C1Error(f"single run: {report_path} / {summary_path} exists; refusing to run again (only a Stage-A "
                          "STOPPED run may be rerun after a logged code fix, with --rerun-note)")
    if stage_b_path.exists():
        raise C1Error("single run: Stage B already started (outcomes may have been computed); no rerun")
    history: List[Dict] = []
    if marker.exists():
        if not rerun_note:
            raise C1Error(f"single run: {marker} exists (an earlier run started); a rerun after a crash before any "
                          "outcome needs --rerun-note")
        k = 1
        while (out_dir / f"run_started.attempt{k}.json").exists():
            k += 1
        prev = json.loads(marker.read_text(encoding="utf-8"))
        history = list(prev.get("previous_attempts", [])) + [{k_: v for k_, v in prev.items()
                                                              if k_ != "previous_attempts"}]
        marker.rename(out_dir / f"run_started.attempt{k}.json")
        for pth, stem in ((stage_a_path, "stage_a"), (report_path, "report"), (summary_path, "summary")):
            if pth.exists():
                pth.rename(out_dir / f"{stem}.attempt{k}{pth.suffix}")
    folders = list_d1_folders(breeze_dir)
    if expected_folders is not None and len(folders) != expected_folders:
        raise C1Error(f"expected {expected_folders} complete D1 folders, found {len(folders)}")

    out_dir.mkdir(parents=True, exist_ok=True)
    started = {"started_at": now.isoformat(timespec="seconds"), "git_head": _git_head(),
               "script_dirty_vs_head": _git_dirty_self(),
               "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "protocol": PROTOCOL, "rerun_note": rerun_note, "previous_attempts": history}
    with open(marker, "x", encoding="utf-8") as f:                    # BEFORE any data is read
        json.dump(started, f, indent=1)

    table = expiry_table_ro(db_path) if expiry_table is None else expiry_table
    spot = load_spot(db_path)
    status = {d: day_status(d, table) for d in folders}
    eligible = [d for d in folders if status[d] == "eligible"]
    excluded = Counter(v for v in status.values() if v != "eligible")
    scored_days = eligible[N_FIT_DAYS:]

    # ── Stage A pass: inputs only (no file is read past t - 60 s of any clock) ──
    inputs: Dict[str, List[Dict]] = {}
    day_info: Dict[str, Dict] = {}
    for d in eligible:
        exp = engine_expiry(d, table)
        info = {"engine_expiry": exp}
        if exp is None:
            info["no_data"] = "no engine expiry"
            inputs[d] = [{"t": t, "reason": "no_contract", "div": float("nan"), "r": float("nan"),
                          "iv_status": ["no_contract", "no_contract"]} for t in SLOT_I]
            day_info[d] = info
            continue
        dc = DayContracts(d, exp, breeze_dir)
        info.update({"files_expiry": dc.files_expiry, "dte": (date.fromisoformat(exp) - date.fromisoformat(d)).days})
        if dc.files_expiry != exp:
            info["no_data"] = "engine contract not on disk"
            inputs[d] = [{"t": t, "reason": "no_contract", "div": float("nan"), "r": float("nan"),
                          "iv_status": ["no_contract", "no_contract"]} for t in SLOT_I]
            day_info[d] = info
            continue
        closes = spot.get(d)
        info["spot_minutes"] = int(np.isfinite(closes).sum()) if closes is not None else 0
        inputs[d] = [slot_inputs(d, exp, closes, dc.px, t) for t in SLOT_I]
        info["files_read_stage_a"] = dc.n_read
        day_info[d] = info
        del dc
        if progress:
            print("A", d, flush=True)
    gc.collect()

    iv_status_all = Counter(s for d in eligible for row in inputs[d] for s in row["iv_status"])
    iv_status_scored = Counter(s for d in scored_days for row in inputs[d] for s in row["iv_status"])
    n_iv_all = sum(iv_status_all.values())
    iv_nan_share = 1.0 - iv_status_all.get("ok", 0) / n_iv_all if n_iv_all else float("nan")

    fits: Dict[str, Dict] = {}
    decisions: List[Dict] = []
    reasons = Counter()
    for d in scored_days:
        fd = fit_days_for(eligible, d)
        rows = [(k, inputs[x][k]["div"], inputs[x][k]["r"]) for x in fd for k in range(len(SLOT_I))]
        fit = fit_day(rows)
        fit["fit_days"] = [fd[0], fd[-1]]
        fits[d] = fit
        for k, row in enumerate(inputs[d]):
            dec = {"day": d, "slot": k, "t": row["t"], "K": row.get("K"), "r": row.get("r"), "div": row.get("div"),
                   "z": float("nan"), "side": None, "valid": False}
            if row["reason"] is not None:
                reasons[row["reason"]] += 1
            elif not fit["ok"]:
                reasons["no_fit"] += 1
            elif not fit["slot_ok"][k]:
                reasons["slot_lt_15_rows"] += 1
            else:
                dec["z"] = zscore(fit, k, row["div"], row["r"])
                dec["valid"] = bool(np.isfinite(dec["z"]))
                if not dec["valid"]:
                    reasons["z_nan"] += 1
                dec["side"] = side_from_z(dec["z"])
            decisions.append(dec)
    n_slots_total = len(scored_days) * len(SLOT_I)
    valid = [x for x in decisions if x["valid"]]
    fired = [x for x in valid if x["side"] is not None]
    fire_rate = len(fired) / len(valid) if valid else float("nan")
    betas = [f["beta"] for f in fits.values() if f["ok"]]
    beta_neg_share = float(np.mean(np.array(betas) < 0)) if betas else float("nan")
    by_slot = {}
    for k, c in enumerate(SLOT_CLOCKS):
        v = [x for x in valid if x["slot"] == k]
        by_slot[c] = {"valid": len(v), "fired": sum(1 for x in v if x["side"]),
                      "PE": sum(1 for x in v if x["side"] == "PE"), "CE": sum(1 for x in v if x["side"] == "CE"),
                      "fire_rate": (sum(1 for x in v if x["side"]) / len(v)) if v else None}
    stop = stage_a_stop(beta_neg_share, fire_rate, iv_nan_share)
    stage_a = {
        "created_at": datetime.now().isoformat(timespec="seconds"), "protocol": PROTOCOL,
        "days": {"d1_complete_folders": len(folders), "eligible": len(eligible), "excluded": dict(excluded),
                 "fit_only_warmup": min(N_FIT_DAYS, len(eligible)), "scored_days": len(scored_days),
                 "first_scored": scored_days[0] if scored_days else None,
                 "last_scored": scored_days[-1] if scored_days else None,
                 "eligible_no_data": {d: i["no_data"] for d, i in day_info.items() if "no_data" in i}},
        "valid_decision_share": len(valid) / n_slots_total if n_slots_total else None,
        "decisions": {"slot_days": n_slots_total, "valid": len(valid), "no_decision_reasons": dict(reasons)},
        "firing_rate": {"overall": fire_rate, "PE_share_of_valid": (sum(1 for x in fired if x["side"] == "PE")
                                                                     / len(valid)) if valid else None,
                        "CE_share_of_valid": (sum(1 for x in fired if x["side"] == "CE") / len(valid))
                        if valid else None, "fired": len(fired),
                        "PE": sum(1 for x in fired if x["side"] == "PE"),
                        "CE": sum(1 for x in fired if x["side"] == "CE"), "by_slot": by_slot},
        "beta": {"fits": len(betas), "neg_share": beta_neg_share,
                 "median": float(np.median(betas)) if betas else None,
                 "min": float(np.min(betas)) if betas else None, "max": float(np.max(betas)) if betas else None,
                 "by_day": {d: f["beta"] for d, f in fits.items()},
                 "fits_failed": sum(1 for f in fits.values() if not f["ok"])},
        "iv_nan_share": {"all_eligible_days": iv_nan_share, "evaluations": n_iv_all,
                         "status_all_eligible": dict(iv_status_all),
                         "scored_days": (1.0 - iv_status_scored.get("ok", 0) / sum(iv_status_scored.values()))
                         if iv_status_scored else None, "status_scored": dict(iv_status_scored)},
        "stop_rules": {"beta_neg_min": BETA_NEG_MIN, "fire_range": [FIRE_LO, FIRE_HI], "iv_nan_max": IV_NAN_MAX},
        "stopped": bool(stop), "stop_reasons": stop,
    }
    _write_x(stage_a_path, stage_a)
    if progress:
        print("Stage A written; stop =", stop, flush=True)
    if stop:
        report = {"version": VERSION, "protocol": PROTOCOL, "created_at": datetime.now().isoformat(timespec="seconds"),
                  "run_started": started, "verdict": "STOPPED", "stage_a": stage_a,
                  "note": "Stage A stop (suspected bug): no outcome was read or computed."}
        _write_x(report_path, report)
        with open(summary_path, "x", encoding="utf-8") as f:
            f.write(render_summary(_clean(report)))
        return _clean(report)

    # ── Stage B: outcomes ──
    _write_x(stage_b_path, {"started_at": datetime.now().isoformat(timespec="seconds")})
    trades: List[Dict] = []
    by_day: Dict[str, List[Dict]] = {}
    for x in fired:
        by_day.setdefault(x["day"], []).append(x)
    for d, decs in by_day.items():
        exp = day_info[d]["engine_expiry"]
        dte = day_info[d]["dte"]
        grp = dte_group(dte)
        dc = DayContracts(d, exp, breeze_dir)
        closes = spot.get(d)
        for x in decs:
            t, K, side = x["t"], x["K"], x["side"]
            e, xi = t + ENTRY_DELAY_S, t + ENTRY_DELAY_S + HOLD_S
            gC, gP = dc.grid("CE", K), dc.grid("PE", K)
            C_e = gC["px"][e] if gC else np.nan
            P_e = gP["px"][e] if gP else np.nan
            C_x = gC["px"][xi] if gC else np.nan
            P_x = gP["px"][xi] if gP else np.nan
            g_tr = gC if side == "CE" else gP
            tage_e = g_tr["tage"][e] if g_tr else np.inf
            S_e, S_x = spot_at(closes, t), spot_at(closes, t + HOLD_S)
            hit = direction_hit(side, S_e, S_x)
            row = {"day": d, "month": d[:7], "slot": x["slot"], "t": t, "K": K, "side": side, "z": x["z"],
                   "dte": dte, "dte_group": grp, "S_e": S_e, "S_x": S_x, "hit": hit,
                   "zero_move": bool(np.isfinite(S_e) and np.isfinite(S_x) and S_x == S_e),
                   "C_e": C_e, "P_e": P_e, "C_x": C_x, "P_x": P_x,
                   "carried_entry": bool(np.isfinite(tage_e) and tage_e >= (e - (t - INPUT_END_LAG_S))),
                   "entry_s": e, "exit_s": xi}
            for mult in SPREAD_MULTS:
                for s_, pe_, px_ in (("CE", C_e, C_x), ("PE", P_e, P_x)):
                    hs = HALF_SPREAD.get((s_, grp), np.nan) * mult if grp else np.nan
                    n_, b_, s2 = net_per_unit(pe_, px_, hs)
                    row[f"net_{s_}_{mult}x"] = float(n_)
                    if mult == 1:
                        row[f"buy_{s_}"], row[f"sell_{s_}"], row[f"hs_{s_}"] = float(b_), float(s2), float(hs)
                row[f"net_trade_{mult}x"] = row[f"net_{side}_{mult}x"]
                row[f"net_fade_{mult}x"] = row[f"net_{opposite(side)}_{mult}x"]
                row[f"net_random_{mult}x"] = 0.5 * (row[f"net_CE_{mult}x"] + row[f"net_PE_{mult}x"])
                row[f"pos_random_{mult}x"] = (0.5 * ((row[f"net_CE_{mult}x"] > 0) + (row[f"net_PE_{mult}x"] > 0))
                                              if np.isfinite(row[f"net_random_{mult}x"]) else np.nan)
            row["split"] = pnl_split(C_e, P_e, C_x, P_x, K, d, exp, e, xi, side)
            trades.append(row)
        del dc
        gc.collect()
        if progress:
            print("B", d, flush=True)

    rep = stage_b_stats(trades, scored_days, n_boot)
    rep["d2_execution_check"] = d2_check(trades, day_info, flow_dir)
    report = {"version": VERSION, "protocol": PROTOCOL, "created_at": datetime.now().isoformat(timespec="seconds"),
              "run_started": started, "verdict": rep["gates"]["verdict"], "stage_a": stage_a, **rep,
              "definitions": {
                  "scored_trade": "fired decision on a scored day with finite S_e, S_x and S_x != S_e",
                  "money_rows": "fired decisions with finite entry and exit closes of both the K CE and K PE",
                  "carried_entry": "last traded bar of the bought option known at t+1 is at or before t-60 s "
                                   "(the fill is the same print the signal window saw)",
                  "random_side": "mean of CE and PE (net, and share net > 0) on the same decisions",
                  "halves": "scored days with >= 1 scored trade, sorted; first len // 2 vs the rest",
                  "ci": "day-cluster bootstrap, 4,000 resamples, seed 7, percentile 95 % (report only)",
                  "split": "mid (Breeze close) premium change = delta_e x dF + vega_e x dIV + theta (time at fixed F, "
                           "IV) + rest; single-strike parity F and IV at entry and exit"}}
    with open(report_path, "x", encoding="utf-8") as f:
        json.dump(_clean(report), f, indent=1)
    with open(summary_path, "x", encoding="utf-8") as f:
        f.write(render_summary(_clean(report)))
    return _clean(report)


def stage_b_stats(trades: List[Dict], scored_days: Sequence[str], n_boot: int = N_BOOT) -> Dict:
    days = sorted({t["day"] for t in trades})
    D = len(days)
    di = {d: i for i, d in enumerate(days)}
    Wb = boot_weights(D, n_boot, BOOT_SEED)
    sc = [t for t in trades if t["hit"] is not None]
    excl = {"zero_move": sum(1 for t in trades if t["zero_move"]),
            "spot_nan": sum(1 for t in trades if t["hit"] is None and not t["zero_move"])}
    n_scored = len(sc)
    day_idx = np.array([di[t["day"]] for t in sc], int)
    side = np.array([t["side"] for t in sc])
    hit = np.array([t["hit"] for t in sc], int)
    acc = ba_ci(day_idx, side, hit, D, Wb) if n_scored else {"BA": {"mean": None}, "acc_PE": {"mean": None},
                                                               "acc_CE": {"mean": None}, "plain_acc": {"mean": None}}
    # halves
    sdays = sorted({t["day"] for t in sc})
    h1, h2 = halves_of(sdays)
    ba_halves, halves = [], {}
    for name, hd in (("first", h1), ("second", h2)):
        hs = set(hd)
        rows = [t for t in sc if t["day"] in hs]
        b = balanced_accuracy([t["hit"] for t in rows if t["side"] == "PE"],
                              [t["hit"] for t in rows if t["side"] == "CE"])
        ba_halves.append(b)
        halves[name] = {"days": [hd[0], hd[-1]] if hd else None, "n_days": len(hd), "n": len(rows), "BA": b}
    months: Dict[str, Tuple[int, float]] = {}
    for m in sorted({t["month"] for t in sc}):
        hm = [t["hit"] for t in sc if t["month"] == m]
        months[m] = (len(hm), float(np.mean(hm)))
    # money (all fired decisions with finite prices of both legs)
    mon = [t for t in trades if np.isfinite(t["net_trade_1x"]) and np.isfinite(t["net_fade_1x"])]
    mdi = np.array([di[t["day"]] for t in mon], int)
    diff = np.array([t["net_trade_1x"] - t["net_fade_1x"] for t in mon], float)
    g2 = mean_ci(mdi, diff, D, Wb) if len(mon) else {"n": 0, "mean": None, "ci": [None, None]}
    g = gates(n_scored, acc["BA"]["mean"] if acc["BA"]["mean"] is not None else float("nan"),
              acc["acc_PE"]["mean"] if acc["acc_PE"]["mean"] is not None else float("nan"),
              acc["acc_CE"]["mean"] if acc["acc_CE"]["mean"] is not None else float("nan"),
              g2["mean"] if g2["mean"] is not None else float("nan"), ba_halves, months)

    def money_block(rows: List[Dict]) -> Dict:
        o: Dict = {"n": len(rows)}
        if not rows:
            return o
        ri = np.array([di[t["day"]] for t in rows], int)
        for mult in SPREAD_MULTS:
            tr = np.array([t[f"net_trade_{mult}x"] for t in rows], float)
            o[f"{mult}x"] = {"trade_mean": mean_ci(ri, tr, D, Wb), "trade_pos_share": _share_pos(tr),
                             "fade_mean": _m([t[f"net_fade_{mult}x"] for t in rows]),
                             "random_mean": _m([t[f"net_random_{mult}x"] for t in rows]),
                             "random_pos_share": _m([t[f"pos_random_{mult}x"] for t in rows])}
        return o

    by_side = {}
    for s in ("PE", "CE"):
        rows = [t for t in mon if t["side"] == s]
        b = money_block(rows)
        sp = [t["split"] for t in rows]
        b["split_mid_mean"] = {k: _m([x[k] for x in sp]) for k in ("gross", "delta", "vega", "theta", "rest")}
        b["split_n_finite"] = int(sum(1 for x in sp if x["vega"] is not None and np.isfinite(x["vega"])))
        b["dIV_mean_vol_points"] = _m([(x["iv_x"] - x["iv_e"]) * 100 for x in sp])
        b["spread_cost_mean_1x"] = _m([(t[f"buy_{s}"] - t[f"{s[0]}_e"]) + (t[f"{s[0]}_x"] - t[f"sell_{s}"])
                                       for t in rows])
        by_side[s] = b
    by_dte = {}
    for grp in ("1-2", "3-4", "5-8"):
        rows = [t for t in mon if t["dte_group"] == grp]
        srows = [t for t in sc if t["dte_group"] == grp]
        by_dte[grp] = {"n_money": len(rows), "n_scored": len(srows),
                       "days": len({t["day"] for t in rows})}
        for s in ("PE", "CE"):
            hs = [t["hit"] for t in srows if t["side"] == s]
            by_dte[grp][s] = {"n_scored": len(hs), "acc": float(np.mean(hs)) if hs else None,
                              "net_1x": _m([t["net_trade_1x"] for t in rows if t["side"] == s]),
                              "net_2x": _m([t["net_trade_2x"] for t in rows if t["side"] == s]),
                              "n_money": sum(1 for t in rows if t["side"] == s)}
    carried = [t["carried_entry"] for t in trades]
    return {
        "trades": {"fired": len(trades), "scored": n_scored, "excluded_from_direction": excl,
                   "money_rows": len(mon), "PE_scored": int((side == "PE").sum()) if n_scored else 0,
                   "CE_scored": int((side == "CE").sum()) if n_scored else 0, "days_with_trades": D},
        "direction": acc, "halves": halves,
        "months": {m: {"n": n, "plain_acc": a} for m, (n, a) in months.items()},
        "G2_trade_minus_fade_1x": g2,
        "gates": g,
        "gate_thresholds": {"G0_min": G0_MIN, "G1_BA": G1_BA, "G1_side": G1_SIDE, "G2_min": G2_MIN,
                            "G3_half": G3_HALF, "G3_month_min_trades": G3_MONTH_MIN, "G3_month_frac": "2/3"},
        "money_all": money_block(mon), "money_by_side": by_side, "by_dte_group": by_dte,
        "carried_print_entry_share": {"all": _m(carried),
                                      "PE": _m([t["carried_entry"] for t in trades if t["side"] == "PE"]),
                                      "CE": _m([t["carried_entry"] for t in trades if t["side"] == "CE"]),
                                      "n": len(carried)},
        "trade_rows": list(trades),
    }


def d2_check(trades: List[Dict], day_info: Dict[str, Dict], flow_dir: Path = FLOW_DIR) -> Dict:
    """Report only: C1 trades on 2026-11-25 .. 2026-12-04 re-priced with real quotes (ask in at t + 1, bid out at
    t + 1 + 1800, both <= 10 s old), against the modelled Breeze fills."""
    rows_out, skipped = [], Counter()
    days = sorted({t["day"] for t in trades if D2_FIRST <= t["day"] <= D2_LAST})
    for d in days:
        guard_flow_day(d)
        path = Path(flow_dir) / f"{d}.csv.gz"
        if not path.exists():
            skipped["no_recorder_file"] += sum(1 for t in trades if t["day"] == d)
            continue
        exp = day_info[d]["engine_expiry"]
        book, _idx = build_book(read_flow(path, d, exp))
        for t in (x for x in trades if x["day"] == d):
            b = book.get((t["side"], float(t["K"])))
            if b is None or not len(b["vsec"]):
                skipped["no_quotes_for_contract"] += 1
                continue
            je = int(_last_le(b["vsec"], t["entry_s"]))
            if je < 0 or t["entry_s"] - b["vsec"][je] > QUOTE_MAX_AGE_S:
                skipped["entry_quote_stale_or_missing"] += 1
                continue
            jx = int(_last_le(b["vsec"], t["exit_s"]))
            if jx < je or t["exit_s"] - b["vsec"][jx] > QUOTE_MAX_AGE_S:
                skipped["exit_quote_stale_or_missing"] += 1
                continue
            ask, bid = float(b["ask"][je]), float(b["bid"][jx])
            real = bid - ask - float(costs.charges_per_unit(ask, bid, COST_DAY, LOT))
            s = t["side"]
            rows_out.append({"day": d, "t": t["t"], "side": s, "K": t["K"], "real_ask_in": ask, "real_bid_out": bid,
                             "model_buy": t[f"buy_{s}"], "model_sell": t[f"sell_{s}"], "real_net": real,
                             "model_net_1x": t["net_trade_1x"], "model_net_2x": t["net_trade_2x"]})
        del book
        gc.collect()
    out = {"days": days, "n_trades_in_window": sum(1 for t in trades if D2_FIRST <= t["day"] <= D2_LAST),
           "n_compared": len(rows_out), "skipped": dict(skipped), "rows": rows_out}
    if rows_out:
        out.update({"mean_real_ask_minus_model_buy": _m([r["real_ask_in"] - r["model_buy"] for r in rows_out]),
                    "mean_real_bid_minus_model_sell": _m([r["real_bid_out"] - r["model_sell"] for r in rows_out]),
                    "mean_real_net": _m([r["real_net"] for r in rows_out]),
                    "mean_model_net_1x": _m([r["model_net_1x"] for r in rows_out]),
                    "mean_model_net_2x": _m([r["model_net_2x"] for r in rows_out])})
    return out


# ─── summary ────────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x, nd=3) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def _ci(d, nd=3) -> str:
    if not d or d.get("mean") is None:
        return "n/a"
    lo, hi = d.get("ci", [None, None])
    return f"{d['mean']:.{nd}f} [{_f(lo, nd)}, {_f(hi, nd)}]"


def render_summary(rep: Dict) -> str:
    a = rep["stage_a"]
    L = [f"# C1-DEV (development check, single run) - {rep['created_at']}", "",
         f"Protocol: {rep['protocol']}. git {rep['run_started'].get('git_head')}; script sha256 "
         f"{rep['run_started'].get('script_sha256')}.", "",
         f"**VERDICT: {rep['verdict']}**", "",
         "## Stage A (inputs only)",
         f"- Days: {json.dumps(a['days']['excluded'])} excluded; eligible {a['days']['eligible']}, scored "
         f"{a['days']['scored_days']} ({a['days']['first_scored']} .. {a['days']['last_scored']})",
         f"- Valid-decision share {_f(a['valid_decision_share'])} ({a['decisions']['valid']} of "
         f"{a['decisions']['slot_days']}); no-decision reasons {json.dumps(a['decisions']['no_decision_reasons'])}",
         f"- Firing rate {_f(a['firing_rate']['overall'])} (PE {a['firing_rate']['PE']}, CE {a['firing_rate']['CE']})",
         f"- beta < 0 in {_f(a['beta']['neg_share'])} of {a['beta']['fits']} fits (median {_f(a['beta']['median'], 4)})",
         f"- IV NaN share {_f(a['iv_nan_share']['all_eligible_days'], 4)} "
         f"({json.dumps(a['iv_nan_share']['status_all_eligible'])})",
         f"- Stop: {a['stopped']} {a['stop_reasons']}", ""]
    if rep["verdict"] == "STOPPED":
        L.append("Stage A stopped the run; no outcome was read or computed.")
        return "\n".join(L) + "\n"
    d, g, tr = rep["direction"], rep["gates"], rep["trades"]
    L += ["## Stage B", f"- Trades fired {tr['fired']}, scored {tr['scored']} (PE {tr['PE_scored']}, CE "
                         f"{tr['CE_scored']}); excluded {json.dumps(tr['excluded_from_direction'])}",
          f"- BA {_ci(d['BA'])}; acc PE {_ci(d['acc_PE'])}; acc CE {_ci(d['acc_CE'])}; plain {_ci(d['plain_acc'])}",
          f"- G2 mean(trade - FADE) net 1x {_ci(rep['G2_trade_minus_fade_1x'], 2)}",
          f"- Halves: {json.dumps(rep['halves'])}",
          f"- Months: {json.dumps(rep['months'])}",
          f"- Gates: {json.dumps(g)}", "",
          "## Money (report only, Rs per unit net, 1 lot)", "",
          "| Set | n | 1x trade [CI] | 1x >0 | 1x FADE | 1x random | 1x random >0 | 2x trade [CI] | 2x >0 | 2x random |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for name, b in [("all", rep["money_all"])] + [(s, rep["money_by_side"][s]) for s in ("PE", "CE")]:
        if b.get("n"):
            o1, o2 = b["1x"], b["2x"]
            L.append(f"| {name} | {b['n']} | {_ci(o1['trade_mean'], 2)} | {_f(o1['trade_pos_share'])} | "
                     f"{_f(o1['fade_mean'], 2)} | {_f(o1['random_mean'], 2)} | {_f(o1['random_pos_share'])} | "
                     f"{_ci(o2['trade_mean'], 2)} | {_f(o2['trade_pos_share'])} | {_f(o2['random_mean'], 2)} |")
    L += ["", "Split of the mid premium change (mean Rs per unit): " + json.dumps(
        {s: rep["money_by_side"][s].get("split_mid_mean") for s in ("PE", "CE")}),
          "", "By DTE group: " + json.dumps(rep["by_dte_group"]),
          "", "Carried-print entries: " + json.dumps(rep["carried_print_entry_share"]),
          "", "D2 execution check: " + json.dumps({k: v for k, v in rep["d2_execution_check"].items() if k != "rows"}),
          "", "PASS only allows a validation pre-registration with this exact code; it is not evidence of profit."]
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="C1-DEV single run")
    ap.add_argument("--rerun-note", default=None, help="only after a crash before Stage B; logged in the marker")
    a = ap.parse_args(argv)
    try:
        rep = run(rerun_note=a.rerun_note, progress=True)
    except C1Error as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"verdict: {rep['verdict']}; written: {OUT_DIR / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
