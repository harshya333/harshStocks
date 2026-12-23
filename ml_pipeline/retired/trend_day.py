"""
Part AJ — Trend day: institutions' slow execution leaves a straight 45-minute path (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AJ" (9 Dec 2026, 5c85fd2), committed BEFORE this code; every number
below is fixed by it. One run on the Breeze bench.

Mechanism: big orders run through VWAP / TWAP algorithms for hours. While one runs, the index drifts one way and its
dips get absorbed, so the last 45 minutes look unusually straight (net move / sum of 1-minute moves). The order is
usually not finished when the trace shows, so the rule buys the drift side's ATM option.

Reads:  Part AI's cache data/history_bench/<day>.pkl (read-only); a day without a cache is built in memory by Part AI's
        functions from the Breeze CE / PE files (FUT files are never read) and is not saved.
Writes: ml_pipeline/models/trend_day/history_report.json only. Nothing imports this module. No signal, no order.

CLI (run refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.trend_day run       # once; refuses if the report exists
  python -m ml_pipeline.trend_day status
"""
import hashlib
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import history_bench as hb
from . import outcome_ledger as ol
from .config import MODELS_DIR

logger = logging.getLogger("TrendDay")

REPORT_DIR = MODELS_DIR / "trend_day"
REPORT = REPORT_DIR / "history_report.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AJ (5c85fd2)"

# ── fixed by the pre-registration ──
WIN_S, POINT_S = 2700, 60                       # 45 minutes, one point a minute
N_STEPS = WIN_S // POINT_S                      # 45 one-minute moves, 46 points
FIRST_CALL_S, LAST_CALL_S = 2700, 20700         # 10:00:00 .. 15:00:00 (seconds after 09:15)
ER_MIN, NET_MIN = 0.40, 40.0
SPACING_S = 300
MIN_TRADES = 60
GATE_Q = 0.025 / 5                              # fifth direction test on the Breeze days (Q, V, AB, AI, AJ)
N_BOOT, SEED = 2000, 7
COUNT_MIN_SHARE = hb.COUNT_MIN_SHARE

ROW_COLS = ["i", "er", "net", "dir", "call"]

assert REPORT_DIR.name == "trend_day"


# ─── scoring helpers (same arithmetic as Part AH's; kept here so Part AH's files stay untouched) ─────────────────
def boot_quantiles(days: np.ndarray, vals: np.ndarray, qs: Sequence[float], n_boot: int = N_BOOT,
                   seed: int = SEED) -> List[Optional[float]]:
    """Quantiles of the row-weighted mean, resampling whole sessions with replacement."""
    vals = np.asarray(vals, float)
    ok = np.isfinite(vals)
    days, vals = np.asarray(days)[ok], vals[ok]
    if not len(vals):
        return [None] * len(qs)
    _, inv = np.unique(days, return_inverse=True)
    sums, cnts = np.bincount(inv, weights=vals), np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(sums), size=(n_boot, len(sums)))
    means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    return [float(v) for v in np.quantile(means, list(qs))]


def net_summary(days: np.ndarray, v: np.ndarray, n_boot: int = N_BOOT) -> Dict:
    v = np.asarray(v, float)
    ok = np.isfinite(v)
    if not ok.any():
        return {"n": 0, "mean_net": None, "ci95": [None, None]}
    lo, hi = boot_quantiles(np.asarray(days)[ok], v[ok], (0.025, 0.975), n_boot)
    return {"n": int(ok.sum()), "mean_net": float(v[ok].mean()), "ci95": [lo, hi]}


def side_net(ce: np.ndarray, pe: np.ndarray, side: np.ndarray) -> np.ndarray:
    side = np.asarray(side, float)
    return np.where(side > 0, ce, np.where(side < 0, pe, np.nan))


def accuracy(days: np.ndarray, side: np.ndarray, cls: np.ndarray, mask: Optional[np.ndarray] = None,
             n_boot: int = N_BOOT) -> Dict:
    """Accuracy on rows whose Part Z label is clean (optionally within mask)."""
    cls = np.asarray(cls, object)
    clean = np.isin(cls, list(ol.CLEAN))
    m = clean if mask is None else clean & np.asarray(mask, bool)
    if not m.any():
        return {"n": 0, "accuracy": None, "ci95": [None, None]}
    s = np.asarray(side, float)[m]
    ok = (((s > 0) & (cls[m] == "clean_up")) | ((s < 0) & (cls[m] == "clean_down"))).astype(float)
    lo, hi = boot_quantiles(np.asarray(days)[m], ok, (0.025, 0.975), n_boot)
    return {"n": int(m.sum()), "accuracy": float(ok.mean()), "ci95": [lo, hi]}


def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    return {str(p): (hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None) for p in paths}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


# ─── the rule (pure functions) ──────────────────────────────────────────────────────────────────────────────────
def trend_state(x: np.ndarray, i: int) -> Tuple[float, float, int]:
    """(ER, net, direction) at second i. Direction is +1 / -1 when ER >= 0.40 and |net| >= 40, else 0.
    ER is NaN when any of the 46 one-minute points is missing or the path is 0."""
    if i - WIN_S < 0 or i >= len(x):
        return float("nan"), float("nan"), 0
    pts = np.asarray(x, float)[i - POINT_S * np.arange(N_STEPS + 1)]
    if not np.isfinite(pts).all():
        return float("nan"), float("nan"), 0
    net = float(pts[0] - pts[-1])
    path = float(np.abs(np.diff(pts)).sum())
    if path <= 0:
        return float("nan"), net, 0
    er = abs(net) / path
    on = er >= ER_MIN and abs(net) >= NET_MIN
    return er, net, (int(np.sign(net)) if on else 0)


def day_rows(x: np.ndarray, decision_i: Sequence[int]) -> pd.DataFrame:
    """Every decision row from 10:00 to 15:00 with its state; a call at the first ON row, the next >= 300 s later."""
    rows = []
    last: Optional[int] = None
    for i in sorted(int(v) for v in decision_i):
        if i < FIRST_CALL_S or i > LAST_CALL_S:
            continue
        er, net, d = trend_state(x, i)
        call = 0
        if d != 0 and (last is None or i - last >= SPACING_S):
            call, last = d, i
        rows.append((i, er, net, d, call))
    return pd.DataFrame(rows, columns=ROW_COLS)


# ─── data (read-only) ───────────────────────────────────────────────────────────────────────────────────────────
def load_session(day: str, root: Path = hb.BREEZE_DIR, cache_dir: Path = hb.OUT_DIR
                 ) -> Tuple[Optional[np.ndarray], Optional[pd.DataFrame], Dict]:
    """Part AI's cached session if present; otherwise built in memory with Part AI's functions and not saved."""
    cache = Path(cache_dir) / f"{day}.pkl"
    if cache.exists():
        obj = pd.read_pickle(cache)
        if obj.get("version") == hb.TABLE_VERSION:
            return obj["F"], obj["table"], obj["meta"]
    calls, puts, expiry = hb.read_day(day, root)
    n = hb.grid_len(day)
    F = hb.synthetic_forward(calls, puts, n)
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day, "strikes": len(set(calls) & set(puts)),
            "path_seconds": int(np.isfinite(F).sum()), "labelled_share": 0.0, "counted": False}
    T = None
    if np.isfinite(F).any():
        T = ol.build_session(day, F, hb.book_from_bars(calls, puts))
        dec = T[T["decision"]]
        meta["labelled_share"] = float(dec["cls_index"].notna().mean()) if len(dec) else 0.0
        meta["counted"] = meta["labelled_share"] >= COUNT_MIN_SHARE
    return F, T, meta


def session_rows(day: str, x: np.ndarray, table: pd.DataFrame, meta: Dict) -> pd.DataFrame:
    """The day's 10:00-15:00 decision rows with state and call, joined with Part Z's label, nets and bucket."""
    dec = table.loc[table["decision"].eq(True), "i"].to_numpy()
    R = day_rows(x, dec)
    R.insert(0, "day", day)
    cols = ["i", "bucket", "cls_index", "ce_net", "pe_net"]
    R = R.merge(table[[c for c in cols if c in table.columns]], on="i", how="left")
    R["expiry_day"] = bool(meta.get("expiry_day"))
    return R


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
def _mean(v: np.ndarray) -> Optional[float]:
    return float(np.mean(v)) if len(v) else None


def evaluate(R: pd.DataFrame, sessions: Sequence[str], n_boot: int = N_BOOT) -> Dict:
    """R = the rows of the counted days; sessions = the counted days (the halves split them by date)."""
    sessions = sorted(sessions)
    C = R[R["call"].to_numpy() != 0].reset_index(drop=True)
    ce, pe = C["ce_net"].to_numpy(float), C["pe_net"].to_numpy(float)
    has = np.isfinite(ce) & np.isfinite(pe)
    T = C[has].reset_index(drop=True)
    days = T["day"].to_numpy()
    tce, tpe, call = T["ce_net"].to_numpy(float), T["pe_net"].to_numpy(float), T["call"].to_numpy(float)
    net = side_net(tce, tpe, call)
    rnd = (tce + tpe) / 2.0
    edge = net - rnd
    half = len(sessions) // 2
    halves = [sessions[:half], sessions[half:]]
    half_edge = [_mean(edge[np.isin(days, h)]) for h in halves]
    low = boot_quantiles(days, edge, (GATE_Q,), n_boot)[0]
    cdays, ccall, ccls = C["day"].to_numpy(), C["call"].to_numpy(float), C["cls_index"].to_numpy(object)
    calls_per_day = {d: int((cdays == d).sum()) for d in sessions}
    month = T["day"].str[:7].to_numpy()
    on_rows = R["dir"].to_numpy() != 0
    return {
        "sessions": len(sessions), "decision_rows": int(len(R)), "calls": int(len(C)), "trades": int(len(T)),
        "calls_without_nets": int((~has).sum()),
        "primary": {"trades": int(len(T)), "mean_net": _mean(net), "mean_edge": _mean(edge), "edge_low_q": GATE_Q,
                    "edge_low": low, "halves": {"sessions": [[h[0], h[-1]] if h else [] for h in halves],
                                                "mean_edge": half_edge},
                    "net": net_summary(days, net, n_boot), "edge": net_summary(days, edge, n_boot)},
        "accuracy_clean_called": accuracy(cdays, ccall, ccls, None, n_boot),
        "up_vs_down": {"UP": accuracy(cdays, ccall, ccls, ccall > 0, n_boot),
                       "DOWN": accuracy(cdays, ccall, ccls, ccall < 0, n_boot),
                       "UP_trades": int((call > 0).sum()), "DOWN_trades": int((call < 0).sum())},
        "same_calls": {
            "TREND_DAY": {"net": net_summary(days, net, n_boot)},
            "FADE": {"net": net_summary(days, side_net(tce, tpe, -call), n_boot),
                     "accuracy": accuracy(cdays, -ccall, ccls, None, n_boot)},
            "RANDOM": {"net": net_summary(days, rnd, n_boot)},
            "PERFECT": {"net": net_summary(days, np.fmax(tce, tpe), n_boot)}},
        "state_on_share_of_rows": float(on_rows.mean()) if len(R) else None,
        "days_with_a_call": int(sum(1 for v in calls_per_day.values() if v > 0)),
        "calls_per_day_max": int(max(calls_per_day.values())) if calls_per_day else 0,
        "by_month": {m: {"trades": int((month == m).sum()), "mean_net": _mean(net[month == m]),
                         "mean_edge": _mean(edge[month == m])} for m in sorted(set(month))},
        "by_bucket": {b: {"trades": int((T["bucket"] == b).sum()),
                          "mean_edge": _mean(edge[T["bucket"].to_numpy() == b])} for b in [x[0] for x in ol.BUCKETS]},
        "expiry_vs_other": {k: {"trades": int(m.sum()), "mean_edge": _mean(edge[m])}
                            for k, m in (("expiry", T["expiry_day"].to_numpy(bool)),
                                         ("other", ~T["expiry_day"].to_numpy(bool)))},
    }


def verdict(ev: Dict) -> Tuple[str, Dict[str, bool]]:
    """PASS needs all four checks; otherwise TOO_FEW below 60 trades, else FAIL."""
    pr = ev["primary"]

    def pos(v):
        return v is not None and np.isfinite(v) and v > 0

    halves = pr["halves"]["mean_edge"]
    checks = {"trades_at_least_60": pr["trades"] >= MIN_TRADES,
              "mean_net_above_0": pos(pr["mean_net"]),
              "edge_0.5pct_point_above_0": pos(pr["edge_low"]),
              "edge_above_0_in_both_halves": len(halves) == 2 and all(pos(h) for h in halves)}
    if all(checks.values()):
        return "PASS", checks
    return ("TOO_FEW" if not checks["trades_at_least_60"] else "FAIL"), checks


# ─── run (once) ─────────────────────────────────────────────────────────────────────────────────────────────────
def fingerprint_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    m = Path(models_dir)
    own = (m / REPORT_DIR.name).resolve()
    return [p for p in sorted(m.glob("*")) + sorted(m.glob("*/*")) if p.is_file() and p.parent.resolve() != own]


def run(report: Path = REPORT, root: Path = hb.BREEZE_DIR, cache_dir: Path = hb.OUT_DIR, n_boot: int = N_BOOT,
        files: Optional[Sequence[Path]] = None, days: Optional[Sequence[str]] = None) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Part AJ runs once")
    files = fingerprint_files() if files is None else list(files)
    before = fingerprints(files)
    started = datetime.now()
    days = hb.breeze_days(root) if days is None else list(days)
    parts, skipped = [], {}
    for d in days:
        x, T, meta = load_session(d, root, cache_dir)
        if T is None:
            skipped[d] = "no path"
            continue
        if not meta["counted"]:
            skipped[d] = f"labelled share {meta['labelled_share']:.2f} < {COUNT_MIN_SHARE}"
            continue
        parts.append(session_rows(d, x, T, meta))
    counted = [d for d in days if d not in skipped]
    rep: Dict = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
                 "rule": {"window_s": WIN_S, "point_s": POINT_S, "er_min": ER_MIN, "net_min_pts": NET_MIN,
                          "calls_from_s": FIRST_CALL_S, "calls_to_s": LAST_CALL_S, "spacing_s": SPACING_S},
                 "days_read": len(days), "first_day": days[0] if days else None,
                 "last_day": days[-1] if days else None, "counted_days": len(counted), "skipped": skipped}
    if parts:
        ev = evaluate(pd.concat(parts, ignore_index=True), counted, n_boot)
        v, checks = verdict(ev)
        rep.update({"verdict": v, "checks": checks, **ev})
    else:
        rep["verdict"] = "NO_DATA"
    after = fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    print(f"Part AJ verdict: {rep['verdict']}  checks {rep.get('checks')}")
    print(f"Days read {rep['days_read']} ({rep['first_day']} .. {rep['last_day']}), counted {rep['counted_days']}, "
          f"skipped {len(rep['skipped'])}")
    if "primary" in rep:
        pr = rep["primary"]
        print(f"Trades {pr['trades']}, mean net {pr['mean_net']}, mean edge {pr['mean_edge']}, 0.5% point "
              f"{pr['edge_low']}, halves {pr['halves']['mean_edge']}")
        for k in ("accuracy_clean_called", "up_vs_down", "same_calls", "state_on_share_of_rows", "days_with_a_call",
                  "by_month", "by_bucket", "expiry_vs_other"):
            print(f"{k}:", json.dumps(ol._clean(rep.get(k))))
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        if _market_hours(datetime.now()):
            print("Refused: Part AJ reads six months of data; run it after 15:45 on weekdays.")
            return 2
        try:
            print_summary(run())
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("Not run yet. After 15:45: python -m ml_pipeline.trend_day run")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
