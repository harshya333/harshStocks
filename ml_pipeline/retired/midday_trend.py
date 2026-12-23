"""
Part AK — Midday Trend: the day's trend carries into the afternoon (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AK" (9 Dec 2026, d67693d), committed BEFORE this code; every number
below is fixed by it. The validation runs once.

Rule: at the first 5-minute close from 11:45 to 13:45 where the day's move from the 09:15 open is at least 0.75 of the
VIX-implied sigma for the elapsed time, buy the option in that direction: the strike nearest the open (already in the
money by the day's move), the nearest weekly expiry after today; exit at 15:20. One trade a day at most.

Mechanism: option sellers' gamma hedging, institutions' slow execution and late-informed traders all push the day's
trend further in the afternoon. The in-the-money strike pays less time decay per point than an ATM option.

Reads (read-only): db/custom.db (mode=ro; NIFTY 5-minute candles, India VIX daily closes), the Breeze CE/PE files via
Part AI's functions (FUT files never read), data/flow_1s/<day>.csv.gz (IDX, CE, PE rows only).
Writes: ml_pipeline/models/midday_trend/validation_report.json only. Nothing imports this module. No signal, no order.

CLI (validate refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.midday_trend validate    # once; refuses if the report exists
  python -m ml_pipeline.midday_trend status
"""
import hashlib
import json
import logging
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import history_bench as hb
from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger("MiddayTrend")

DB_PATH = PROJECT_ROOT / "db" / "custom.db"
FLOW_DIR = ol.FLOW_DIR
REPORT_DIR = MODELS_DIR / "midday_trend"
REPORT = REPORT_DIR / "validation_report.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AK (d67693d)"

# ── fixed by the pre-registration ──
N_BARS, MIN_BARS = 75, 70                       # 5-minute bars 09:15 .. 15:25; days with fewer bars are dropped
FIRST_S, LAST_S = 29, 53                        # decision closes 11:45 .. 13:45 (the text's "13:50" label is a slip)
EXIT_SEC = 21900                                # 15:20:00, seconds after 09:15:00
Z_MIN = 0.75
STRIKE_STEP = 50
HALF_SPREAD = 0.40                              # Rs, V2 (Breeze bar closes)
V1_FROM = "2026-05-01"
V3_FROM, V3_TO = "2026-11-25", "2026-12-09"
HIT_MIN, MIN_TRADES_V2 = 0.55, 30
GATE_Q = 0.025 / 6                              # sixth direction test on the Breeze days
N_BOOT, SEED = 2000, 7
FFILL_S = 10
KINDS = ("IDX", "CE", "PE")

assert REPORT_DIR.name == "midday_trend"


# ─── the rule (pure functions) ──────────────────────────────────────────────────────────────────────────────────
def bar_close_sec(s: int) -> int:
    """Seconds after 09:15:00 at which 5-minute bar s has closed (bar 0 = 09:15-09:20 closes at 300)."""
    return 300 * (s + 1)


def nearest_strike(x: float) -> float:
    return float(math.floor(x / STRIKE_STEP + 0.5) * STRIKE_STEP)


def z_score(close_s: float, open_: float, vix_prev: float, s: int) -> float:
    sigma = vix_prev / 100.0 * close_s / math.sqrt(252.0) * math.sqrt((s + 1) / N_BARS)
    return (close_s - open_) / sigma if sigma > 0 else float("nan")


def signal(c: np.ndarray, open_: float, vix_prev: float) -> Optional[Dict]:
    """The day's one trade: the first close s = 29..53 with |z| >= 0.75. None if no such close."""
    if not (np.isfinite(open_) and np.isfinite(vix_prev) and vix_prev > 0):
        return None
    for s in range(FIRST_S, LAST_S + 1):
        if s >= len(c) or not np.isfinite(c[s]):
            continue
        z = z_score(float(c[s]), float(open_), float(vix_prev), s)
        if np.isfinite(z) and abs(z) >= Z_MIN:
            d = 1 if z > 0 else -1
            return {"s": s, "z": float(z), "dir": d, "side": "CE" if d > 0 else "PE", "strike": nearest_strike(open_),
                    "atm": nearest_strike(float(c[s])), "entry_index": float(c[s])}
    return None


def pick_strike(want: float, atm: float, available: Sequence[float]) -> Optional[float]:
    """The wanted strike if available; else the available strike nearest to it on the ATM side (between it and the
    ATM strike, inclusive); else None."""
    av = sorted(float(k) for k in available)
    if want in av:
        return want
    lo, hi = min(want, atm), max(want, atm)
    between = [k for k in av if lo <= k <= hi]
    return min(between, key=lambda k: abs(k - want)) if between else None


def option_net(buy: float, sell: float) -> float:
    return float(sell - buy - float(ol.charges_per_unit(buy, sell)))


# ─── V1: index candles from the app DB (read-only) ──────────────────────────────────────────────────────────────
def load_index(db: Path = DB_PATH) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
    """(closes day x bar, forward-filled along the day; 09:15 opens; previous session's VIX close) for days with at
    least 70 bars and an opening bar."""
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        df = pd.read_sql("SELECT timestamp, open, close FROM candles WHERE symbol='NIFTY' AND timeframe='FIVE_MINUTE'",
                         con)
        vx = pd.read_sql("SELECT timestamp, close FROM candles WHERE symbol='INDIAVIX' AND timeframe='ONE_DAY'", con)
    finally:
        con.close()
    ts = pd.to_datetime(df["timestamp"])
    df["day"] = ts.dt.strftime("%Y-%m-%d")
    df["slot"] = (ts.dt.hour * 60 + ts.dt.minute - (9 * 60 + 15)) // 5
    df = df[(df["slot"] >= 0) & (df["slot"] < N_BARS)]
    C = df.pivot_table(index="day", columns="slot", values="close", aggfunc="last").reindex(columns=range(N_BARS))
    O = df.pivot_table(index="day", columns="slot", values="open", aggfunc="first").reindex(columns=range(N_BARS))
    keep = (C.notna().sum(axis=1) >= MIN_BARS) & O[0].notna()
    C, opens = C[keep].ffill(axis=1), O.loc[keep, 0]
    v = vx.assign(day=pd.to_datetime(vx["timestamp"]).dt.strftime("%Y-%m-%d")).groupby("day")["close"].last().sort_index()
    prev = {}
    for d in C.index:
        earlier = v[v.index < d]
        prev[d] = float(earlier.iloc[-1]) if len(earlier) else float("nan")
    return C, opens, pd.Series(prev)


def index_trades(C: pd.DataFrame, opens: pd.Series, vix_prev: pd.Series, days: Sequence[str]) -> pd.DataFrame:
    rows = []
    for d in days:
        if d not in C.index:
            continue
        c = C.loc[d].to_numpy(float)
        sig = signal(c, float(opens.loc[d]), float(vix_prev.get(d, np.nan)))
        if sig is None:
            continue
        pts = sig["dir"] * (c[N_BARS - 3] - c[sig["s"]])          # bar 72 closes at 15:20
        rows.append({"day": d, **sig, "pts": float(pts)})
    return pd.DataFrame(rows)


# ─── V2: Breeze option bars ─────────────────────────────────────────────────────────────────────────────────────
def breeze_files(day: str, root: Path = hb.BREEZE_DIR) -> Tuple[Optional[str], Dict[Tuple[float, str], Path]]:
    """The folder's expiry (nearest >= day) and its CE/PE files by (strike, side). FUT files are never listed."""
    files = [p for p in (Path(root) / day).glob("*.csv.gz") if p.name.startswith(("CE_", "PE_"))]
    exps = sorted({p.name[:-7].split("_")[2] for p in files if p.name[:-7].split("_")[2] >= day})
    if not exps:
        return None, {}
    out = {}
    for p in files:
        side, k, e = p.name[:-7].split("_")
        if e == exps[0]:
            out[(float(k), side)] = p
    return exps[0], out


def breeze_trade(day: str, sig: Dict, root: Path = hb.BREEZE_DIR) -> Dict:
    expiry, files = breeze_files(day, root)
    rec = {"day": day, "s": sig["s"], "dir": sig["dir"], "side": sig["side"], "want": sig["strike"], "expiry": expiry}
    k = pick_strike(sig["strike"], sig["atm"], [kk for (kk, sd) in files if sd == sig["side"]])
    if k is None:
        return {**rec, "status": "no_option"}
    x = hb.bar_series(pd.read_csv(files[(k, sig["side"])], usecols=["datetime", "close"]), day)
    i_in = bar_close_sec(sig["s"]) + 1
    if i_in >= len(x) or EXIT_SEC >= len(x) or not (np.isfinite(x[i_in]) and np.isfinite(x[EXIT_SEC])):
        return {**rec, "strike": k, "status": "no_price"}
    buy, sell = float(x[i_in]) + HALF_SPREAD, max(float(x[EXIT_SEC]) - HALF_SPREAD, 0.05)
    return {**rec, "strike": k, "status": "ok", "p_in": float(x[i_in]), "p_out": float(x[EXIT_SEC]),
            "buy": buy, "sell": sell, "net": option_net(buy, sell)}


# ─── V3: recorder sessions, real bid / ask ──────────────────────────────────────────────────────────────────────
def read_recorder(path: Path, day: str) -> Tuple[np.ndarray, Optional[str], Dict[Tuple[float, str], Dict]]:
    """Index LTP and the books of the nearest expiry AFTER the day on the 1-s grid (forward-filled <= 10 s).
    Only IDX, CE and PE rows are kept; everything else is dropped on load."""
    raw = pd.read_csv(path, usecols=["ts", "kind", "strike", "expiry", "ltp", "best_bid", "best_ask", "token"],
                      dtype={"kind": str, "expiry": str, "token": str})
    raw = raw[raw["kind"].isin(KINDS)].copy()
    raw["ts"] = pd.to_datetime(raw["ts"])
    grid = ol.second_grid(day)
    raw = raw[(raw["ts"] >= grid[0]) & (raw["ts"] <= grid[-1])]
    exps = sorted(str(e) for e in raw.loc[raw["kind"].isin(["CE", "PE"]), "expiry"].dropna().unique() if str(e) > day)
    expiry = exps[0] if exps else None
    raw = raw[(raw["kind"] == "IDX") | (raw["expiry"] == expiry)]
    raw = raw.sort_values(["token", "ts"]).drop_duplicates(["token", "ts"], keep="last")
    ix = np.full(len(grid), np.nan)
    book: Dict[Tuple[float, str], Dict] = {}
    for _, g in raw.groupby("token", sort=False):
        m = g.iloc[-1]
        f = g.set_index("ts")[["ltp", "best_bid", "best_ask"]].apply(pd.to_numeric, errors="coerce")
        f = f.reindex(grid).ffill(limit=FFILL_S)
        if m["kind"] == "IDX":
            ix = f["ltp"].to_numpy(float)
        else:
            book[(float(m["strike"]), str(m["kind"]))] = {"bid": f["best_bid"].to_numpy(float),
                                                         "ask": f["best_ask"].to_numpy(float)}
    return ix, expiry, book


def recorder_bars(ix: np.ndarray) -> Tuple[np.ndarray, float]:
    """5-minute closes (last LTP of each bar) and the open (first LTP in the first minute) from the 1-s index."""
    closes = np.array([ix[bar_close_sec(s) - 1] if bar_close_sec(s) - 1 < len(ix) else np.nan for s in range(N_BARS)])
    first = ix[:60][np.isfinite(ix[:60])]
    return closes, (float(first[0]) if len(first) else float("nan"))


def recorder_trade(day: str, ix: np.ndarray, expiry: Optional[str], book: Dict, vix_prev: float) -> Optional[Dict]:
    c, op = recorder_bars(ix)
    sig = signal(c, op, vix_prev)
    if sig is None:
        return None
    rec = {"day": day, "s": sig["s"], "dir": sig["dir"], "side": sig["side"], "want": sig["strike"], "expiry": expiry,
           "index_pts": float(sig["dir"] * (ix[EXIT_SEC] - c[sig["s"]])) if EXIT_SEC < len(ix) else None}
    k = pick_strike(sig["strike"], sig["atm"], [kk for (kk, sd) in book if sd == sig["side"]])
    if k is None:
        return {**rec, "status": "no_option"}
    b = book[(k, sig["side"])]
    i_in = bar_close_sec(sig["s"]) + 1
    ask, bid = b["ask"][i_in], b["bid"][EXIT_SEC]
    if not (np.isfinite(ask) and ask > 0 and np.isfinite(bid) and bid > 0):
        return {**rec, "strike": k, "status": "no_price"}
    return {**rec, "strike": k, "status": "ok", "buy": float(ask), "sell": float(bid),
            "net": option_net(float(ask), float(bid))}


# ─── scoring helpers ────────────────────────────────────────────────────────────────────────────────────────────
def boot_quantiles(days: np.ndarray, vals: np.ndarray, qs: Sequence[float], n_boot: int = N_BOOT,
                   seed: int = SEED) -> List[Optional[float]]:
    """Quantiles of the row-weighted mean, resampling whole days with replacement."""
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


def _mean(v) -> Optional[float]:
    v = np.asarray(v, float)
    return float(v.mean()) if len(v) else None


def v1_summary(T: pd.DataFrame, days: Sequence[str]) -> Dict:
    if not len(T):
        return {"days": len(days), "trades": 0, "hit": None, "mean_pts": None}
    return {"days": len(days), "trades": int(len(T)), "hit": float((T["pts"] > 0).mean()),
            "mean_pts": float(T["pts"].mean()), "median_pts": float(T["pts"].median()),
            "by_month": {m: {"trades": int(len(g)), "hit": float((g["pts"] > 0).mean()), "mean_pts": float(g["pts"].mean())}
                         for m, g in T.groupby(T["day"].str[:7])}}


def v2_summary(T: pd.DataFrame, days: Sequence[str], n_boot: int = N_BOOT) -> Dict:
    days = sorted(days)
    ok = T[T["status"] == "ok"] if len(T) else T
    net = ok["net"].to_numpy(float) if len(ok) else np.array([])
    dd = ok["day"].to_numpy() if len(ok) else np.array([])
    half = len(days) // 2
    halves = [days[:half], days[half:]]
    lo5, q_gate, lo95, hi95 = boot_quantiles(dd, net, (0.05, GATE_Q, 0.025, 0.975), n_boot)
    return {"days": len(days), "signals": int(len(T)),
            "skipped": {s: int((T["status"] == s).sum()) for s in ("no_option", "no_price")} if len(T) else {},
            "trades": int(len(ok)), "mean_net": _mean(net), "median_net": float(np.median(net)) if len(net) else None,
            "hit": float((net > 0).mean()) if len(net) else None, "ci95": [lo95, hi95], "boot_5pct": lo5,
            "boot_gate_q": GATE_Q, "boot_gate_point": q_gate,
            "halves": {"days": [[h[0], h[-1]] if h else [] for h in halves],
                       "trades": [int(np.isin(dd, h).sum()) for h in halves],
                       "mean_net": [_mean(net[np.isin(dd, h)]) for h in halves]},
            "by_month": {m: {"trades": int(len(g)), "mean_net": float(g["net"].mean())}
                         for m, g in ok.groupby(ok["day"].str[:7])} if len(ok) else {},
            "strike_itm_median": float(np.median((ok["entry_index"] - ok["strike"]) * ok["dir"])) if len(ok) else None}


def verdict(v1: Dict, v2: Dict) -> Tuple[str, Dict[str, bool]]:
    def pos(v):
        return v is not None and np.isfinite(v) and v > 0

    hv = v2["halves"]["mean_net"]
    checks = {"v1_hit_at_least_0.55": v1.get("hit") is not None and v1["hit"] >= HIT_MIN,
              "v2_at_least_30_trades": v2["trades"] >= MIN_TRADES_V2,
              "v2_mean_net_above_0": pos(v2["mean_net"]),
              "v2_mean_net_above_0_in_both_halves": len(hv) == 2 and all(pos(h) for h in hv)}
    if not all(checks.values()):
        return "FAIL", checks
    checks["v2_boot_0.42pct_point_above_0"] = pos(v2["boot_gate_point"])
    return ("STRONG_PASS" if checks["v2_boot_0.42pct_point_above_0"] else "PASS"), checks


# ─── guards and run ─────────────────────────────────────────────────────────────────────────────────────────────
def fingerprint_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    m = Path(models_dir)
    own = (m / REPORT_DIR.name).resolve()
    return [p for p in sorted(m.glob("*")) + sorted(m.glob("*/*")) if p.is_file() and p.parent.resolve() != own]


def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    return {str(p): (hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None) for p in paths}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def validate(report: Path = REPORT, db: Path = DB_PATH, root: Path = hb.BREEZE_DIR, flow_dir: Path = FLOW_DIR,
             n_boot: int = N_BOOT, files: Optional[Sequence[Path]] = None) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Part AK's validation runs once")
    files = fingerprint_files() if files is None else list(files)
    before = fingerprints(files)
    started = datetime.now()
    C, opens, vix_prev = load_index(db)
    # V1 — direction on index days from 1 May 2026
    v1_days = [d for d in C.index if d >= V1_FROM]
    T1 = index_trades(C, opens, vix_prev, v1_days)
    v1 = v1_summary(T1, v1_days)
    # V2 — money on the Breeze days, signal from the same day's DB candles
    v2_days = [d for d in hb.breeze_days(root) if d in C.index]
    T2 = index_trades(C, opens, vix_prev, v2_days)
    recs = [{**breeze_trade(r["day"], r, root), "entry_index": r["entry_index"], "index_pts": r["pts"]}
            for r in T2.to_dict("records")] if len(T2) else []
    T2o = pd.DataFrame(recs)
    v2 = v2_summary(T2o, v2_days, n_boot)
    if len(T2o):
        ok = T2o[T2o["status"] == "ok"]
        v2["index_hit_on_trades"] = float((ok["index_pts"] > 0).mean()) if len(ok) else None
    # V3 — recorder sessions with real quotes (description only)
    v3 = []
    for p in sorted(Path(flow_dir).glob("*.csv.gz")):
        d = p.name[:10]
        if not (V3_FROM <= d <= V3_TO):
            continue
        ix, expiry, book = read_recorder(p, d)
        t = recorder_trade(d, ix, expiry, book, float(vix_prev.get(d, np.nan)))
        v3.append(t if t is not None else {"day": d, "status": "no_signal"})
    v, checks = verdict(v1, v2)
    rep: Dict = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
                 "rule": {"decision_bars": [FIRST_S, LAST_S], "z_min": Z_MIN, "strike": "nearest 50 to the 09:15 open",
                          "expiry": "nearest after the day", "exit": "15:20:00", "half_spread_v2": HALF_SPREAD},
                 "verdict": v, "checks": checks, "v1": v1, "v2": v2,
                 "v2_trades": T2o.to_dict("records") if len(T2o) else [],
                 "v3": {"sessions": len(v3), "trades": [t for t in v3 if t.get("status") == "ok"],
                        "other": [t for t in v3 if t.get("status") != "ok"],
                        "mean_net": _mean([t["net"] for t in v3 if t.get("status") == "ok"])}}
    after = fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    print(f"Part AK verdict: {rep['verdict']}  checks {rep['checks']}")
    v1, v2, v3 = rep["v1"], rep["v2"], rep["v3"]
    print(f"V1 index ({v1['days']} days): trades {v1['trades']}, hit {v1['hit']}, mean pts {v1.get('mean_pts')}, "
          f"median {v1.get('median_pts')}")
    print(f"V1 by month: {json.dumps(ol._clean(v1.get('by_month')))}")
    print(f"V2 Breeze ({v2['days']} days): signals {v2['signals']}, skipped {v2['skipped']}, trades {v2['trades']}, "
          f"mean net {v2['mean_net']}, median {v2['median_net']}, hit {v2['hit']}, ci95 {v2['ci95']}, "
          f"5% point {v2['boot_5pct']}, 0.42% point {v2['boot_gate_point']}")
    print(f"V2 halves {v2['halves']}; index hit on trades {v2.get('index_hit_on_trades')}; "
          f"ITM median {v2.get('strike_itm_median')}")
    print(f"V2 by month: {json.dumps(ol._clean(v2.get('by_month')))}")
    print(f"V3 recorder: {len(v3['trades'])} trades, mean net {v3['mean_net']}: "
          + "; ".join(f"{t['day']} {t['side']} {t['strike']} net {t['net']:.2f}" for t in v3["trades"]))
    print(f"V3 other: {[(t['day'], t['status']) for t in v3['other']]}")
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "validate":
        if _market_hours(datetime.now()):
            print("Refused: Part AK's validation reads months of data; run it after 15:45 on weekdays.")
            return 2
        try:
            print_summary(validate())
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        return 0
    if cmd == "status":
        if not REPORT.exists():
            print("Not run yet. After 15:45: python -m ml_pipeline.midday_trend validate")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
