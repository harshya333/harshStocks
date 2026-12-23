"""
Part AI — history check of Part AH's Day memory on six months of ICICI Breeze 1-second option data (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AI" (8 Dec 2026, 06b1d76), committed BEFORE this code; every number
below is fixed by it. One run.

Breeze has no index, and futures are not used: the price path is the synthetic forward from put-call parity,
F = median over near strikes of K + C - P (bar closes of the previous second, forward-filled at most 10 s). Part Z's own
`build_session` runs on F with a book of bar close -/+ Rs 0.15, so labels, strikes, exits and charges are Part Z's.
The rule is Part AH's DAY_MEMORY, imported unchanged.

Reads:  data/breeze_1s/<day>/CE_*.csv.gz and PE_*.csv.gz only (FUT_* files are never read).
Writes: data/history_bench/<day>.pkl and ml_pipeline/models/history_bench/day_memory_history_report.json.
Nothing imports this module. No signal, no order.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.history_bench run       # once; refuses if the report exists
  python -m ml_pipeline.history_bench status
"""
import hashlib
import json
import logging
import sys
import warnings
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import day_memory as dm
from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger("HistoryBench")

BREEZE_DIR = PROJECT_ROOT / "data" / "breeze_1s"
OUT_DIR = PROJECT_ROOT / "data" / "history_bench"
REPORT_DIR = MODELS_DIR / "history_bench"
REPORT = REPORT_DIR / "day_memory_history_report.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AI (06b1d76)"
TABLE_VERSION = 1

# ── fixed by the pre-registration ──
LAST_DAY = "2026-11-24"                         # before the recorder: no overlap with recorder sessions
HALF_SPREAD = 0.15                              # Rs; half of the recorder's 0.20-0.25 median ATM spread, rounded up
NEAR_PTS = 100.0                                # strikes within 100 points of F0 make F
FFILL_S = 10
COUNT_MIN_SHARE = 0.75
N_BOOT, SEED = dm.N_BOOT, dm.SEED

assert OUT_DIR.name == REPORT_DIR.name == "history_bench"


# ─── the path and the book (pure functions) ─────────────────────────────────────────────────────────────────────
def grid_len(day: str) -> int:
    return len(ol.second_grid(day))


def bar_series(df: pd.DataFrame, day: str) -> np.ndarray:
    """Close of each 1-s bar placed one second later (the bar of second s - 1 is complete by s), on Part Z's grid,
    forward-filled at most 10 s."""
    grid = ol.second_grid(day)
    ts = pd.to_datetime(df["datetime"]) + pd.Timedelta(seconds=1)
    s = pd.Series(pd.to_numeric(df["close"], errors="coerce").to_numpy(float), index=ts)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s = s[(s.index >= grid[0]) & (s.index <= grid[-1])]
    return s.reindex(grid).ffill(limit=FFILL_S).to_numpy(float)


def synthetic_forward(calls: Dict[float, np.ndarray], puts: Dict[float, np.ndarray], n: int) -> np.ndarray:
    """F(s) = median of K + C - P over strikes within 100 points of F0(s), F0 = median over all strikes."""
    ks = sorted(k for k in calls if k in puts)
    if not ks:
        return np.full(n, np.nan)
    M = np.vstack([k + calls[k] - puts[k] for k in ks])          # strikes x seconds
    K = np.asarray(ks, float)[:, None]
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)          # all-NaN seconds give NaN, as intended
        F0 = np.nanmedian(M, axis=0)
        near = np.where(np.abs(K - F0[None, :]) <= NEAR_PTS, M, np.nan)
        return np.nanmedian(near, axis=0)


def book_from_bars(calls: Dict[float, np.ndarray], puts: Dict[float, np.ndarray]) -> Dict[Tuple[float, str], Dict]:
    book = {}
    for side, d in (("CE", calls), ("PE", puts)):
        for k, c in d.items():
            book[(float(k), side)] = {"bid": c - HALF_SPREAD, "ask": c + HALF_SPREAD, "mid": c.copy()}
    return book


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def breeze_days(root: Path = BREEZE_DIR, last_day: str = LAST_DAY) -> List[str]:
    out = []
    for p in sorted(Path(root).glob("20??-??-??")):
        d = p.name
        if d > last_day or not (p / "_complete").exists():
            continue
        if date.fromisoformat(d).weekday() >= 5:
            continue
        out.append(d)
    return out


def read_day(day: str, root: Path = BREEZE_DIR) -> Tuple[Dict[float, np.ndarray], Dict[float, np.ndarray], Optional[str]]:
    """CE and PE bar series of the folder's weekly expiry (the nearest expiry >= day). FUT files are never opened."""
    ddir = Path(root) / day
    files = [p for p in ddir.glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
    exps = sorted({p.name[:-7].split("_")[2] for p in files if p.name[:-7].split("_")[2] >= day})
    expiry = exps[0] if exps else None
    n = grid_len(day)
    calls: Dict[float, np.ndarray] = {}
    puts: Dict[float, np.ndarray] = {}
    for p in files:
        side, k, e = p.name[:-7].split("_")
        if e != expiry:
            continue
        x = bar_series(pd.read_csv(p, usecols=["datetime", "close"]), day)
        if len(x) != n:
            continue
        (calls if side == "CE" else puts)[float(k)] = x
    return calls, puts, expiry


def session(day: str, root: Path = BREEZE_DIR, out_dir: Path = OUT_DIR
            ) -> Tuple[Optional[np.ndarray], Optional[pd.DataFrame], Dict]:
    cache = Path(out_dir) / f"{day}.pkl"
    if cache.exists():
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["F"], obj["table"], obj["meta"]
    calls, puts, expiry = read_day(day, root)
    n = grid_len(day)
    F = synthetic_forward(calls, puts, n)
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day, "strikes": len(set(calls) & set(puts)),
            "path_seconds": int(np.isfinite(F).sum()), "labelled_share": 0.0, "counted": False}
    T = None
    if np.isfinite(F).any():
        T = ol.build_session(day, F, book_from_bars(calls, puts))
        dec = T[T["decision"]]
        meta["labelled_share"] = float(dec["cls_index"].notna().mean()) if len(dec) else 0.0
        meta["counted"] = meta["labelled_share"] >= COUNT_MIN_SHARE
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "F": F, "table": T, "meta": meta}, cache)
    return F, T, meta


# ─── run (once) ─────────────────────────────────────────────────────────────────────────────────────────────────
def by_month(E: pd.DataFrame) -> Dict[str, Dict]:
    on = E["decision"].to_numpy(bool) & (E["i"].to_numpy() >= dm.FIRST_CALL_S) & (E["call"].to_numpy() != 0)
    T = E[on & np.isfinite(E["ce_net"].to_numpy(float)) & np.isfinite(E["pe_net"].to_numpy(float))]
    ce, pe, c = T["ce_net"].to_numpy(float), T["pe_net"].to_numpy(float), T["call"].to_numpy(float)
    net = dm.side_net(ce, pe, c)
    edge = net - (ce + pe) / 2.0
    month = T["day"].str[:7].to_numpy()
    return {m: {"trades": int((month == m).sum()), "mean_net": float(net[month == m].mean()),
                "mean_edge": float(edge[month == m].mean())} for m in sorted(set(month))}


def fingerprint_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    m = Path(models_dir)
    own = (m / REPORT_DIR.name).resolve()
    return [p for p in sorted(m.glob("*")) + sorted(m.glob("*/*")) if p.is_file() and p.parent.resolve() != own]


def run(report: Path = REPORT, root: Path = BREEZE_DIR, out_dir: Path = OUT_DIR, n_boot: int = N_BOOT,
        files: Optional[Sequence[Path]] = None, days: Optional[Sequence[str]] = None) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Part AI runs once")
    files = fingerprint_files() if files is None else list(files)
    before = dm.fingerprints(files)
    started = datetime.now()
    days = breeze_days(root) if days is None else list(days)
    events, metas, skipped = [], {}, {}
    for d in days:
        F, T, meta = session(d, root, out_dir)
        metas[d] = meta
        if T is None:
            skipped[d] = "no path"
            continue
        if not meta["counted"]:
            skipped[d] = f"labelled share {meta['labelled_share']:.2f} < {COUNT_MIN_SHARE}"
            continue
        events.append(dm.session_events(d, F, T, meta))
    counted = [d for d in days if d not in skipped]
    rep: Dict = {"protocol": PROTOCOL, "rule": "Part AH DAY_MEMORY (imported unchanged)",
                 "generated_at": started.isoformat(timespec="seconds"), "days_read": len(days),
                 "first_day": days[0] if days else None, "last_day": days[-1] if days else None,
                 "counted_days": len(counted), "skipped": skipped,
                 "strikes_per_day_median": float(np.median([m["strikes"] for m in metas.values()])) if metas else None}
    if events:
        E = pd.concat(events, ignore_index=True)
        ev = dm.evaluate(E, n_boot)
        verdict, checks = dm.look_verdict(dm.LOOKS[-1], ev)
        rep.update({"verdict": verdict, "checks": checks, **ev, "by_month": by_month(E)})
    else:
        rep["verdict"] = "NO_DATA"
    after = dm.fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    print(f"Part AI verdict: {rep['verdict']}  checks {rep.get('checks')}")
    print(f"Days read {rep['days_read']} ({rep['first_day']} .. {rep['last_day']}), counted {rep['counted_days']}, "
          f"skipped {len(rep['skipped'])}")
    if "primary" in rep:
        pr = rep["primary"]
        print(f"Trades {pr['trades']}, mean net {pr['mean_net']}, mean edge {pr['mean_edge']}, 0.625% point "
              f"{pr['edge_low']}, halves {pr['halves']['mean_edge']}")
        for k in ("accuracy_clean_called", "follow_vs_fade", "up_vs_down", "same_events", "by_month", "by_bucket",
                  "expiry_vs_other", "memory_state_share_on_decision_rows"):
            print(f"{k}:", json.dumps(ol._clean(rep.get(k))))
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        if dm._market_hours(datetime.now()):
            print("Refused: Part AI is a heavy job; run it after 15:45 on weekdays.")
            return 2
        try:
            print_summary(run())
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("Not run yet. After 15:45: python -m ml_pipeline.history_bench run")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
