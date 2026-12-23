"""
Part AH — Day memory: today's own pushes decide follow or fade. Forward-only shadow test (research only).
Pre-registered in docs/SCALP_RESEARCH.md "Part AH" (8 Dec 2026, 9b99f3c), committed BEFORE this code; every number
below is fixed by that text.

Mechanism: the sign of "what happens after a push" changes from day to day (Part Y: within-day fits flipped sign
between days) but holds within a day (option hedgers' gamma; one-sided institutional orders). So at a new push the
rule looks at today's earlier pushes in the same direction: mostly went on -> follow; mostly came back -> fade.

Judged only on recorder sessions from 9 Dec 2026. Nothing earlier judges it; `counts` on the old sessions prints counts
only (no net, accuracy or follow/fade split).

Reads:  data/flow_1s/<day>.csv.gz through Part Z's own reader (IDX, CE, PE rows; every other kind dropped on load).
        Only the index is an input; the option books are used only for Part Z's labels and nets, built in memory.
Writes: data/day_memory/{index,labels}/<day>.pkl, data/day_memory/running.json and
        ml_pipeline/models/day_memory/look<N>_report.json (each written once). Nothing imports this module.

CLI (score and counts refuse 09:00-15:45 on weekdays):
  python -m ml_pipeline.day_memory score     # every recorded session from 9 Dec; writes each look report once
  python -m ml_pipeline.day_memory status
  python -m ml_pipeline.day_memory counts    # counts-only dry run on the ten old sessions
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

from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
FLOW_DIR = ol.FLOW_DIR                          # data/flow_1s, through Part Z

logger = logging.getLogger("DayMemory")

OUT_DIR = PROJECT_ROOT / "data" / "day_memory"
REPORT_DIR = MODELS_DIR / "day_memory"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AH (9b99f3c)"
TABLE_VERSION = 1

# ── sessions (Part AH "Data and labels" / "The old sessions") ──
FIRST_TEST_DAY = "2026-12-09"
OLD_DAYS = ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
            "2026-12-04", "2026-12-07", "2026-12-08")
COUNT_MIN_SHARE = 0.75                          # Part AE amendment A's rule
# ── the rule (Part AH "The rule") ──
STEP_S, PUSH_LAG_S, PUSH_PTS = 5, 60, 15.0
FIRST_PUSH_S, LAST_S = 60, 20700                # 09:16:00 .. 15:00:00
SPACING_S = 300
OUT_PTS, OUT_H_S = 15.0, 300
MEM_K, MEM_MIN, PRIOR = 8, 3, 2.0
FOLLOW_Q, FADE_Q = 0.60, 0.40
FIRST_CALL_S = ol.FIRST_S                       # calls only on Part Z decision rows (09:20 .. 15:00)
# ── looks (Part AH "Primary measure and looks") ──
LOOKS = (10, 20)
MIN_TRADES = 60
GATE_Q = 0.025 / 4                              # two forward tests (AE, AH) x two looks
N_BOOT, SEED = 2000, 7

STATES = ("follow", "fade", "undecided", "too_little")
EVENT_COLS = ["i", "dir", "d", "outcome", "out_t", "n", "f", "q", "state", "call"]

assert OUT_DIR.name == REPORT_DIR.name == "day_memory"   # its own folders only (no other part uses this name)
for _p in (OUT_DIR, REPORT_DIR):               # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ol.REPORT_DIR.resolve(),
                                (PROJECT_ROOT / "data" / "flow_features").resolve(),
                                (PROJECT_ROOT / "data" / "moment_start").resolve(),
                                (MODELS_DIR / "moment_start").resolve(), (MODELS_DIR / "orderflow_live").resolve()}


# ─── the rule (pure functions) ──────────────────────────────────────────────────────────────────────────────────
def push_events(x: np.ndarray) -> List[Dict]:
    """Push events: every 5 s from 09:16 to 15:00, |x(s) - x(s-60)| >= 15, at least 300 s after the previous event."""
    out: List[Dict] = []
    last = None
    for s in range(FIRST_PUSH_S, min(len(x) - 1, LAST_S) + 1, STEP_S):
        a, b = x[s], x[s - PUSH_LAG_S]
        if not (np.isfinite(a) and np.isfinite(b)):
            continue
        d = float(a - b)
        if abs(d) < PUSH_PTS or (last is not None and s - last < SPACING_S):
            continue
        out.append({"i": s, "dir": 1 if d > 0 else -1, "d": d})
        last = s
    return out


def outcome(x: np.ndarray, e: int, direction: int) -> Tuple[int, Optional[int]]:
    """(+1 went on, -1 came back, 0 neither) within 300 s of e, and the second it became known."""
    if not np.isfinite(x[e]):
        return 0, None
    for t in range(e + 1, min(len(x), e + OUT_H_S + 1)):
        v = x[t]
        if not np.isfinite(v):
            continue
        m = direction * (v - x[e])
        if m >= OUT_PTS:
            return 1, t
        if m <= -OUT_PTS:
            return -1, t
    return 0, None


def memory_state(n: int, f: int) -> Tuple[float, str]:
    if n < MEM_MIN:
        return np.nan, "too_little"
    q = (f + PRIOR) / (n + 2 * PRIOR)
    return q, ("follow" if q >= FOLLOW_Q else "fade" if q <= FADE_Q else "undecided")


def day_events(x: np.ndarray) -> pd.DataFrame:
    """Every push event of a session with its outcome, the memory it saw (earlier same-direction events whose outcome
    was known by its own second, last 8) and the call. Uses x[0 .. event second] for the call."""
    ev = push_events(x)
    for e in ev:
        e["outcome"], e["out_t"] = outcome(x, e["i"], e["dir"])
    rows = []
    for k, e in enumerate(ev):
        mem = [p for p in ev[:k] if p["dir"] == e["dir"] and p["outcome"] != 0 and p["out_t"] <= e["i"]][-MEM_K:]
        n, f = len(mem), sum(1 for p in mem if p["outcome"] == 1)
        q, state = memory_state(n, f)
        call = e["dir"] if state == "follow" else -e["dir"] if state == "fade" else 0
        if e["i"] < FIRST_CALL_S:
            call = 0
        rows.append({"i": e["i"], "dir": e["dir"], "d": e["d"], "outcome": e["outcome"],
                     "out_t": np.nan if e["out_t"] is None else e["out_t"], "n": n, "f": f, "q": q,
                     "state": state, "call": call})
    return pd.DataFrame(rows, columns=EVENT_COLS)


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _fresh(cache: Path, src: Path) -> bool:
    return cache.exists() and src.exists() and cache.stat().st_mtime >= src.stat().st_mtime


def session_index(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> Optional[np.ndarray]:
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "index" / f"{day}.pkl"
    if not src.exists():
        return None
    if _fresh(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["ix"]
    ix, _, expiry = ol.read_session(src, day)
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "day": day, "ix": ix, "expiry": expiry}, cache)
    return ix


def session_data(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR
                 ) -> Tuple[Optional[np.ndarray], Optional[pd.DataFrame], Dict]:
    """(index, Part Z table, meta) of a test session. Labels are built in memory with Part Z's own code and cached in
    this part's folder only."""
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "labels" / f"{day}.pkl"
    if not src.exists():
        return None, None, {"day": day, "counted": False, "labelled_share": 0.0}
    if _fresh(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["ix"], obj["table"], obj["meta"]
    ix, book, expiry = ol.read_session(src, day)
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day, "labelled_share": 0.0, "counted": False}
    T = None
    if np.isfinite(ix).any() and book:
        T = ol.build_session(day, ix, book)
        dec = T[T["decision"]]
        meta["labelled_share"] = float(dec["cls_index"].notna().mean()) if len(dec) else 0.0
        meta["counted"] = meta["labelled_share"] >= COUNT_MIN_SHARE
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "meta": meta, "table": T, "ix": ix}, cache)
    return ix, T, meta


def session_events(day: str, ix: np.ndarray, table: pd.DataFrame, meta: Dict) -> pd.DataFrame:
    """The session's events joined with Part Z's row at the event second (label, nets, bucket)."""
    E = day_events(ix)
    E.insert(0, "day", day)
    cols = ["i", "t", "bucket", "decision", "cls_index", "ce_net", "pe_net"]
    T = table[[c for c in cols if c in table.columns]]
    E = E.merge(T, on="i", how="left")
    E["decision"] = E["decision"].eq(True)
    E["expiry_day"] = bool(meta.get("expiry_day"))
    return E


def test_days(flow_dir: Path = FLOW_DIR) -> List[str]:
    return sorted(p.name[:10] for p in Path(flow_dir).glob("*.csv.gz") if p.name[:10] >= FIRST_TEST_DAY)


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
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


def correct(side: np.ndarray, cls: np.ndarray) -> np.ndarray:
    side, cls = np.asarray(side, float), np.asarray(cls, object)
    return ((side > 0) & (cls == "clean_up")) | ((side < 0) & (cls == "clean_down"))


def accuracy(days: np.ndarray, side: np.ndarray, cls: np.ndarray, mask: Optional[np.ndarray] = None,
             n_boot: int = N_BOOT) -> Dict:
    """Accuracy on rows whose Part Z label is clean (optionally within mask)."""
    clean = np.isin(np.asarray(cls, object), list(ol.CLEAN))
    m = clean if mask is None else clean & np.asarray(mask, bool)
    if not m.any():
        return {"n": 0, "accuracy": None, "ci95": [None, None]}
    ok = correct(np.asarray(side)[m], np.asarray(cls, object)[m]).astype(float)
    lo, hi = boot_quantiles(np.asarray(days)[m], ok, (0.025, 0.975), n_boot)
    return {"n": int(m.sum()), "accuracy": float(ok.mean()), "ci95": [lo, hi]}


def evaluate(E: pd.DataFrame, n_boot: int = N_BOOT) -> Dict:
    """E = all events of the sessions being judged. Primary: the money of the calls. The rest is description."""
    on_row = E["decision"].to_numpy(bool) & (E["i"].to_numpy() >= FIRST_CALL_S)
    C = E[on_row & (E["call"].to_numpy() != 0)].reset_index(drop=True)
    ce, pe = C["ce_net"].to_numpy(float), C["pe_net"].to_numpy(float)
    has = np.isfinite(ce) & np.isfinite(pe)
    T = C[has].reset_index(drop=True)
    days = T["day"].to_numpy()
    tce, tpe = T["ce_net"].to_numpy(float), T["pe_net"].to_numpy(float)
    call, dirn = T["call"].to_numpy(float), T["dir"].to_numpy(float)
    net = side_net(tce, tpe, call)
    rnd = (tce + tpe) / 2.0
    edge = net - rnd
    sessions = sorted(E["day"].unique())
    half = len(sessions) // 2
    halves = [sessions[:half], sessions[half:]]
    half_edge = [float(edge[np.isin(days, h)].mean()) if np.isin(days, h).any() else None for h in halves]
    low = boot_quantiles(days, edge, (GATE_Q,), n_boot)[0]
    follow, fade = C["state"].to_numpy() == "follow", C["state"].to_numpy() == "fade"
    tf, td = T["state"].to_numpy() == "follow", T["state"].to_numpy() == "fade"
    cdays, ccall, ccls = C["day"].to_numpy(), C["call"].to_numpy(float), C["cls_index"].to_numpy(object)
    cdir = C["dir"].to_numpy(float)
    E_row = E[on_row]
    state_share = {s: float((E_row["state"] == s).mean()) if len(E_row) else None for s in STATES}
    return {
        "sessions": sessions, "events": int(len(E)), "events_on_decision_rows": int(on_row.sum()),
        "calls": int(len(C)), "trades": int(len(T)), "calls_without_nets": int((~has).sum()),
        "primary": {"trades": int(len(T)), "mean_net": float(net.mean()) if len(T) else None,
                    "mean_edge": float(edge.mean()) if len(T) else None, "edge_low_q": GATE_Q, "edge_low": low,
                    "halves": {"sessions": halves, "mean_edge": half_edge},
                    "net": net_summary(days, net, n_boot), "edge": net_summary(days, edge, n_boot)},
        "accuracy_clean_called": accuracy(cdays, ccall, ccls, None, n_boot),
        "follow_vs_fade": {
            "follow": {"calls": int(follow.sum()), "accuracy": accuracy(cdays, ccall, ccls, follow, n_boot),
                       "net": net_summary(days[tf], net[tf], n_boot), "edge": net_summary(days[tf], edge[tf], n_boot)},
            "fade": {"calls": int(fade.sum()), "accuracy": accuracy(cdays, ccall, ccls, fade, n_boot),
                     "net": net_summary(days[td], net[td], n_boot), "edge": net_summary(days[td], edge[td], n_boot)}},
        "up_vs_down": {"UP": accuracy(cdays, ccall, ccls, ccall > 0, n_boot),
                       "DOWN": accuracy(cdays, ccall, ccls, ccall < 0, n_boot)},
        "same_events": {
            "DAY_MEMORY": {"net": net_summary(days, net, n_boot), "accuracy": accuracy(cdays, ccall, ccls, None, n_boot)},
            "ALWAYS_FOLLOW": {"net": net_summary(days, side_net(tce, tpe, dirn), n_boot),
                              "accuracy": accuracy(cdays, cdir, ccls, None, n_boot)},
            "ALWAYS_FADE": {"net": net_summary(days, side_net(tce, tpe, -dirn), n_boot),
                            "accuracy": accuracy(cdays, -cdir, ccls, None, n_boot)},
            "RANDOM": {"net": net_summary(days, rnd, n_boot)},
            "PERFECT": {"net": net_summary(days, np.fmax(tce, tpe), n_boot)}},
        "calls_per_session": {d: int((cdays == d).sum()) for d in sessions},
        "memory_state_share_on_decision_rows": state_share,
        "by_bucket": {b: {"trades": int((T["bucket"] == b).sum()),
                          "mean_edge": float(edge[T["bucket"].to_numpy() == b].mean())
                          if (T["bucket"] == b).any() else None} for b in [x[0] for x in ol.BUCKETS]},
        "expiry_vs_other": {k: {"trades": int(m.sum()), "mean_edge": float(edge[m].mean()) if m.any() else None}
                            for k, m in (("expiry", T["expiry_day"].to_numpy(bool)),
                                         ("other", ~T["expiry_day"].to_numpy(bool)))},
        "by_session": {d: {"trades": int((days == d).sum()),
                           "mean_net": float(net[days == d].mean()) if (days == d).any() else None,
                           "mean_edge": float(edge[days == d].mean()) if (days == d).any() else None}
                       for d in sessions},
    }


def look_verdict(look: int, ev: Dict) -> Tuple[str, Dict[str, bool]]:
    """PASS needs all four; otherwise CONTINUE before the last look, and FAIL (or TOO_FEW) at it."""
    pr = ev["primary"]

    def pos(v):
        return v is not None and np.isfinite(v) and v > 0

    halves = pr["halves"]["mean_edge"]
    checks = {"trades_at_least_60": pr["trades"] >= MIN_TRADES,
              "mean_net_above_0": pos(pr["mean_net"]),
              "edge_0.625pct_point_above_0": pos(pr["edge_low"]),
              "edge_above_0_in_both_halves": len(halves) == 2 and all(pos(h) for h in halves)}
    if all(checks.values()):
        return "PASS", checks
    if look < LOOKS[-1]:
        return "CONTINUE", checks
    return ("TOO_FEW" if not checks["trades_at_least_60"] else "FAIL"), checks


# ─── guards ─────────────────────────────────────────────────────────────────────────────────────────────────────
def fingerprint_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    """Every file of every other part under ml_pipeline/models (top level and one folder down: ATC evidence, the
    order-flow models and report, Part X, Part Z, Part AE's frozen model, manifest and look reports, every stage 0
    report), plus Part X's walk-forward cache. Part AH's own folder is left out."""
    m = Path(models_dir)
    own = (m / REPORT_DIR.name).resolve()
    files = [p for p in sorted(m.glob("*")) + sorted(m.glob("*/*")) if p.is_file() and p.parent.resolve() != own]
    return files + [PROJECT_ROOT / "data" / "moment_start" / "wf_cache.pkl"]


def fingerprints(paths: Sequence[Path]) -> Dict[str, Optional[str]]:
    return {str(p): (hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None) for p in paths}


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


# ─── score (any evening) ────────────────────────────────────────────────────────────────────────────────────────
def score(flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR, report_dir: Path = REPORT_DIR,
          n_boot: int = N_BOOT, files: Optional[Sequence[Path]] = None) -> Dict:
    files = fingerprint_files() if files is None else list(files)
    before = fingerprints(files)
    started = datetime.now()
    days = test_days(flow_dir)
    events: Dict[str, pd.DataFrame] = {}
    metas: Dict[str, Dict] = {}
    unusable: List[str] = []
    for d in days:
        ix, T, meta = session_data(d, flow_dir, out_dir)
        metas[d] = meta
        if ix is None or T is None:
            unusable.append(d)
            continue
        events[d] = session_events(d, ix, T, meta)
    scored = [d for d in days if d in events]
    counted = [d for d in scored if metas[d]["counted"]]
    rep: Dict = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
                 "test_sessions_scored": scored, "counted_sessions": counted,
                 "partial_sessions": [d for d in scored if d not in counted], "unusable_sessions": unusable,
                 "labelled_share": {d: metas[d].get("labelled_share") for d in scored}}
    if counted:
        rep["running_counted"] = evaluate(pd.concat([events[d] for d in counted], ignore_index=True), n_boot)
    looks: Dict[str, str] = {}
    for look in LOOKS:
        path = Path(report_dir) / f"look{look}_report.json"
        if path.exists():
            looks[str(look)] = json.loads(path.read_text(encoding="utf-8"))["verdict"]
            continue
        if len(counted) >= look:
            ev = evaluate(pd.concat([events[d] for d in counted[:look]], ignore_index=True), n_boot)
            verdict, checks = look_verdict(look, ev)
            out = {"protocol": PROTOCOL, "look": look, "generated_at": started.isoformat(timespec="seconds"),
                   "verdict": verdict, "checks": checks, **ev}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(ol._clean(out), indent=2), encoding="utf-8")
            looks[str(look)] = verdict
    rep["looks"] = looks
    final = [v for v in looks.values() if v != "CONTINUE"]
    rep["status"] = final[0] if final else "RUNNING"
    after = fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "running.json").write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def counts(days: Sequence[str] = OLD_DAYS, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> Dict[str, Dict]:
    """Counts-only dry run (Part AH "The old sessions"): events, events with an outcome, calls. Nothing else."""
    out = {}
    for d in days:
        ix = session_index(d, flow_dir, out_dir)
        if ix is None:
            out[d] = None
            continue
        E = day_events(ix)
        out[d] = {"events": int(len(E)), "events_with_outcome": int((E["outcome"] != 0).sum()),
                  "calls": int((E["call"] != 0).sum())}
    return out


def print_summary(rep: Dict) -> None:
    print(f"Part AH status: {rep['status']}  looks {rep['looks'] or '-'}")
    print(f"Test sessions scored {len(rep['test_sessions_scored'])}, counted {len(rep['counted_sessions'])} of "
          f"{LOOKS[0]} / {LOOKS[-1]}; partial {rep['partial_sessions']}; unusable {rep['unusable_sessions']}")
    run = rep.get("running_counted")
    if run:
        pr = run["primary"]
        print(f"Running (description until a look): {pr['trades']} trades, mean net {pr['mean_net']}, mean edge "
              f"{pr['mean_edge']} (0.625% point {pr['edge_low']}); halves {pr['halves']['mean_edge']}")
        print("Same events:", json.dumps(ol._clean(run["same_events"])))
        print("Calls per session:", run["calls_per_session"])
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd in ("score", "counts") and _market_hours(datetime.now()):
        print("Refused: Part AH runs after 15:45 on weekdays (or at the weekend).")
        return 2
    if cmd == "score":
        print_summary(score())
        return 0
    if cmd == "counts":
        res = counts()
        for d, v in res.items():
            print(d, v)
        ok = [v for v in res.values() if v]
        if ok:
            print("mean per session:", {k: round(float(np.mean([v[k] for v in ok])), 1) for k in ok[0]})
        return 0
    if cmd == "status":
        p = OUT_DIR / "running.json"
        if not p.exists():
            print("Not scored yet. After 15:45: python -m ml_pipeline.day_memory score")
            return 0
        print_summary(json.loads(p.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
