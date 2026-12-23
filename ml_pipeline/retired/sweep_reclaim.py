"""
Part AG — Liquidity sweep and reclaim (spring / upthrust), Stage 0 (research only). Pre-registered in
docs/SCALP_RESEARCH.md "Part AG" (8 Dec 2026, 0f25a34), committed BEFORE this code; every number below is fixed by it.

Mechanism: sell-stops sit just under the 30-minute low and buy-stops just above the 30-minute high. A large buyer uses
the stop selling under the low; the price comes back above the low within two minutes; the breakdown sellers are
trapped and the stops are used up, so the next clean move is UP. The mirror at the high gives DOWN.

Reads:  data/flow_1s/<day>.csv.gz through Part Z's own reader (IDX, CE, PE rows; every other kind dropped on load).
        Only the index series is an input; the option books are used only to build labels for a session without a
        Part Z table (8 Dec). data/outcome_ledger/<day>.pkl -- the Part Z tables, read-only.
Writes: data/sweep_reclaim/{index,labels}/<day>.pkl and ml_pipeline/models/sweep_reclaim/stage0_report.json.
Nothing imports this module. No signal, no order.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.sweep_reclaim stage0     # runs once; refuses if the report exists
  python -m ml_pipeline.sweep_reclaim status
"""
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import basket_flow as bf
from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR

logger = logging.getLogger("SweepReclaim")

OUT_DIR = PROJECT_ROOT / "data" / "sweep_reclaim"
REPORT_DIR = MODELS_DIR / "sweep_reclaim"
REPORT = REPORT_DIR / "stage0_report.json"
TABLE_VERSION = 1
PROTOCOL = "docs/SCALP_RESEARCH.md Part AG (0f25a34)"

# ── sessions (Part AG "Data and labels") ──
STAGE0_DAYS = ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
               "2026-12-04", "2026-12-07", "2026-12-08")
UNTOUCHED_DAY = "2026-12-08"
# ── the rule (Part AG "The rule") ──
LOOK_S, RECENT_S, FIRST_CALL_S = 1800, 120, 720
PIERCE, MAX_AWAY = 2.0, 15.0
MOM_S = 60
# ── gate and pipeline (Part AG "Stage 0 gate" / "Pipeline") ──
GATE_ACC, GATE_Q, GATE_LOW = 0.56, 0.025 / 4, 0.50      # fourth primary test on these sessions: 0.625 % point
MIN_EVENTS, MIN_ROWS = 40, 150
PIPE_SPACING_S = 300
N_BOOT, SEED = 2000, 7
TABLE_COLS = ["day", "i", "t", "bucket", "cls_index", "ce_net", "pe_net"]

FINGERPRINT_FILES = list(bf.FINGERPRINT_FILES) + [ol.OUT_DIR / f"{d}.pkl" for d in STAGE0_DAYS]

for _p in (OUT_DIR, REPORT_DIR):               # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ol.REPORT_DIR.resolve(),
                                bf.OUT_DIR.resolve(), bf.REPORT_DIR.resolve(),
                                (PROJECT_ROOT / "data" / "flow_features").resolve(),
                                (PROJECT_ROOT / "data" / "moment_start").resolve(),
                                (PROJECT_ROOT / "data" / "orderflow_v2").resolve(),
                                (MODELS_DIR / "moment_start").resolve(), (MODELS_DIR / "orderflow_live").resolve()}


# ─── the rule (pure functions) ──────────────────────────────────────────────────────────────────────────────────
def _nanext(x: np.ndarray, fn) -> float:
    x = x[np.isfinite(x)]
    return float(fn(x)) if len(x) else np.nan


def sweep_at(x: np.ndarray, i: int) -> Tuple[int, float, float]:
    """(call, L, H) at decision second i: +1 spring (UP), -1 upthrust (DOWN), 0 no call. Uses x[0 .. i] only."""
    if i < FIRST_CALL_S or i >= len(x) or not np.isfinite(x[i]):
        return 0, np.nan, np.nan
    ref = x[max(0, i - LOOK_S):i - RECENT_S]
    rec = x[i - RECENT_S + 1:i + 1]
    L, H = _nanext(ref, np.min), _nanext(ref, np.max)
    lo, hi = _nanext(rec, np.min), _nanext(rec, np.max)
    xi = x[i]
    bull = np.isfinite(L) and np.isfinite(lo) and lo <= L - PIERCE and L < xi <= L + MAX_AWAY
    bear = np.isfinite(H) and np.isfinite(hi) and hi >= H + PIERCE and H - MAX_AWAY <= xi < H
    return (1 if bull and not bear else -1 if bear and not bull else 0), L, H


def signals(x: np.ndarray, dec: np.ndarray) -> pd.DataFrame:
    """The call at every decision second, whether its level is the session's own extreme so far, and the 60-s change."""
    rows = []
    for i in dec:
        i = int(i)
        c, L, H = sweep_at(x, i)
        lvl = L if c == 1 else H if c == -1 else np.nan
        sofar = x[:max(0, i - RECENT_S)]
        ext = _nanext(sofar, np.min) if c == 1 else _nanext(sofar, np.max) if c == -1 else np.nan
        mom = x[i] - x[i - MOM_S] if i >= MOM_S and i < len(x) else np.nan
        rows.append({"i": i, "call": c, "level": lvl, "day_extreme": bool(c != 0 and np.isfinite(ext) and lvl == ext),
                     "mom60": mom})
    return pd.DataFrame(rows, columns=["i", "call", "level", "day_extreme", "mom60"])


def events(D: pd.DataFrame) -> np.ndarray:
    """True at the first decision row of each run of consecutive call rows (5 s apart, same call) within a session."""
    flag = np.zeros(len(D), bool)
    prev = (None, 0, None)
    for k, (d, c, i) in enumerate(zip(D["day"], D["call"], D["i"])):
        same = d == prev[0] and c == prev[1] and prev[2] is not None and i - prev[2] == ol.DECIDE_EVERY_S
        flag[k] = c != 0 and not same
        prev = (d, c, i)
    return flag


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _fresh(cache: Path, src: Path) -> bool:
    return cache.exists() and src.exists() and cache.stat().st_mtime >= src.stat().st_mtime


def session_data(day: str, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
                 out_dir: Path = OUT_DIR) -> Tuple[Optional[np.ndarray], Optional[pd.DataFrame], Dict]:
    """(index series, Part Z table, meta). The table is read-only from the ledger folder if it exists, else built in
    memory with Part Z's own code and cached in this part's folder only. The index comes from Part Z's reader."""
    src = Path(flow_dir) / f"{day}.csv.gz"
    if not src.exists():
        return None, None, {"label_source": None}
    icache, lcache = Path(out_dir) / "index" / f"{day}.pkl", Path(out_dir) / "labels" / f"{day}.pkl"
    L = bf.load_ledger(day, ledger_dir)
    ix = book = expiry = None
    if _fresh(icache, src):
        obj = pd.read_pickle(icache)
        if obj.get("version") == TABLE_VERSION:
            ix, expiry = obj["ix"], obj["expiry"]
    need_labels = L is None and not (_fresh(lcache, src) and pd.read_pickle(lcache).get("version") == TABLE_VERSION)
    if ix is None or need_labels:
        ix, book, expiry = ol.read_session(src, day)
        icache.parent.mkdir(parents=True, exist_ok=True)
        pd.to_pickle({"version": TABLE_VERSION, "day": day, "ix": ix, "expiry": expiry}, icache)
    if L is not None:
        return ix, L[0], {**L[1], "label_source": "part_z_table"}
    if not need_labels:
        obj = pd.read_pickle(lcache)
        return ix, obj["table"], obj["meta"]
    T = ol.build_session(day, ix, book) if (np.isfinite(ix).any() and book) else None
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day, "label_source": "built_in_memory"}
    lcache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "meta": meta, "table": T}, lcache)
    return ix, T, meta


def assemble(days: Sequence[str], flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
             out_dir: Path = OUT_DIR) -> Tuple[pd.DataFrame, Dict]:
    """Every labelled decision row of every session, with the SWEEP call (rows without a call are kept for coverage)."""
    parts = []
    info: Dict = {"used": [], "skipped": [], "expiry_day": {}, "label_source": {}}
    for d in days:
        ix, table, meta = session_data(d, flow_dir, ledger_dir, out_dir)
        if ix is None or table is None:
            info["skipped"].append(d)
            continue
        info["used"].append(d)
        info["expiry_day"][d] = bool(meta.get("expiry_day"))
        info["label_source"][d] = meta.get("label_source")
        T = table[table["decision"] & table["cls_index"].notna()][TABLE_COLS].copy()
        parts.append(T.merge(signals(ix, T["i"].to_numpy()), on="i", how="left"))
    if not parts:
        return pd.DataFrame(), info
    D = pd.concat(parts, ignore_index=True).sort_values(["day", "i"]).reset_index(drop=True)
    D["clean"] = D["cls_index"].isin(ol.CLEAN)
    D["y"] = np.where(D["cls_index"] == "clean_up", 1.0, np.where(D["cls_index"] == "clean_down", 0.0, np.nan))
    D["event"] = events(D)
    D["expiry_day"] = D["day"].map(info["expiry_day"]).astype(bool)
    return D, info


# ─── scoring ────────────────────────────────────────────────────────────────────────────────────────────────────
def as_p(call: np.ndarray) -> np.ndarray:
    return 0.5 + 0.5 * np.sign(np.asarray(call, float))


def pipeline(D: pd.DataFrame, spacing: int = PIPE_SPACING_S) -> Dict:
    """One trade at each event's first row, >= spacing s after the session's previous trade; the side's Part Z net."""
    E = D[D["event"]]
    keep, last = [], {}
    for k, (d, i) in enumerate(zip(E["day"], E["i"])):
        if d in last and i - last[d] < spacing:
            continue
        last[d] = int(i)
        keep.append(k)
    T = E.iloc[keep]
    days = T["day"].to_numpy()
    ce, pe, c = T["ce_net"].to_numpy(float), T["pe_net"].to_numpy(float), T["call"].to_numpy(float)
    mom = T["mom60"].to_numpy(float)
    side = np.where(c > 0, ce, pe)
    with np.errstate(invalid="ignore"):
        mom_side = np.where(mom > 0, ce, np.where(mom < 0, pe, np.nan))
        fade_side = np.where(mom > 0, pe, np.where(mom < 0, ce, np.nan))
    return {"events": int(len(E)), "trades": int(len(T)), "trades_without_net": int((~np.isfinite(side)).sum()),
            "trades_clean_share": float(T["clean"].mean()) if len(T) else None,
            "SWEEP": bf.net_summary(days, side), "RANDOM": bf.net_summary(days, (ce + pe) / 2.0),
            "MOM": bf.net_summary(days, mom_side), "FADE": bf.net_summary(days, fade_side),
            "PERFECT": bf.net_summary(days, np.fmax(ce, pe))}


def gate(accuracy: float, low: float, pipe_mean: Optional[float], n_events: int, n_rows: int) -> str:
    if n_events < MIN_EVENTS or n_rows < MIN_ROWS:
        return "TOO_FEW"
    ok = (np.isfinite(accuracy) and np.isfinite(low) and accuracy >= GATE_ACC and low > GATE_LOW
          and pipe_mean is not None and np.isfinite(pipe_mean) and pipe_mean > 0)
    return "STAGE1_OPEN" if ok else "STOP"


def _acc(mask: np.ndarray, ok: np.ndarray) -> Dict:
    mask = np.asarray(mask, bool)
    return {"n": int(mask.sum()), "accuracy": float(ok[mask].mean()) if mask.any() else None}


def analyse(D: pd.DataFrame, info: Dict, n_boot: int = N_BOOT) -> Dict:
    called = D["call"].to_numpy(float) != 0
    Cm = called & D["clean"].to_numpy(bool)
    C = D[Cm].reset_index(drop=True)
    p = as_p(C["call"])
    ok = bf.correct(p, C["y"].to_numpy())
    primary = bf.score(C, p, n_boot)
    low = bf.boot_acc(C["day"].to_numpy(), ok, (GATE_Q,), n_boot)[0] if len(C) else float("nan")
    pipe = pipeline(D)
    verdict = gate(primary["accuracy"], low, pipe["SWEEP"]["mean_net"], int(D["event"].sum()), int(len(C)))
    mom = C["mom60"].to_numpy(float)
    rules = {"SWEEP": p, "ALWAYS_UP": np.ones(len(C)), "ALWAYS_DOWN": np.zeros(len(C)),
             "MOM": bf.sign_rule(mom), "FADE": bf.sign_rule(-mom)}
    days = C["day"].to_numpy()
    c = C["call"].to_numpy(float)
    return {
        "sessions": info["used"], "skipped_sessions": info["skipped"], "label_source": info["label_source"],
        "decision_rows": int(len(D)), "called_rows": int(called.sum()),
        "coverage": float(called.mean()) if len(D) else None,
        "clean_called_rows": int(len(C)), "clean_called_up": int((C["y"] == 1).sum()),
        "clean_called_down": int((C["y"] == 0).sum()), "events": int(D["event"].sum()),
        "events_by_session": {d: int(D.loc[D["day"] == d, "event"].sum()) for d in info["used"]},
        "primary": {"rule": "SWEEP", "rows": "all clean decision rows where it calls", **primary,
                    "gate_low_q": GATE_Q, "gate_low": low,
                    "gate": {"accuracy_min": GATE_ACC, "q": GATE_Q, "low_above": GATE_LOW, "pipeline_mean_above": 0.0,
                             "min_events": MIN_EVENTS, "min_clean_called_rows": MIN_ROWS},
                    "verdict": verdict},
        "pipeline_view": pipe,
        "rules_on_called_clean_rows": {k: bf.score(C, v, n_boot) for k, v in rules.items()} if len(C) else {},
        "bull_vs_bear": {"BULL": _acc(c > 0, ok), "BEAR": _acc(c < 0, ok)},
        "day_extreme_level": {"yes": _acc(C["day_extreme"].to_numpy(bool), ok),
                              "no": _acc(~C["day_extreme"].to_numpy(bool), ok)},
        "by_session": {d: _acc(days == d, ok) for d in info["used"]},
        "by_bucket": {b: _acc(C["bucket"].to_numpy() == b, ok) for b in [x[0] for x in ol.BUCKETS]},
        "expiry_day": _acc(C["expiry_day"].to_numpy(bool), ok), "other_days": _acc(~C["expiry_day"].to_numpy(bool), ok),
        "untouched_session": {"day": UNTOUCHED_DAY, **_acc(days == UNTOUCHED_DAY, ok)},
        "options_view_called_clean": {"SWEEP": bf.net_summary(days, bf.side_nets(C, p)),
                                      "PERFECT": bf.net_summary(days, bf.side_nets(C, C["y"].to_numpy(float)))},
    }


def other_reports(models_dir: Path = MODELS_DIR) -> List[Path]:
    own = (Path(models_dir) / REPORT_DIR.name).resolve()
    return sorted(p for p in Path(models_dir).glob("*/stage0_report.json") if p.parent.resolve() != own)


def frozen_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    return sorted(Path(models_dir).glob("*/frozen_*.pkl")) + sorted(Path(models_dir).glob("*/manifest.json"))


def other_stage0(paths: Sequence[Path]) -> Dict[str, Dict]:
    out = {}
    for p in paths:
        try:
            rep = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            continue
        out[Path(p).parent.name] = {"protocol": rep.get("protocol"),
                                    "primary": {k: rep.get("primary", {}).get(k)
                                                for k in ("rows", "n", "accuracy", "ci95", "verdict")}}
    return out


def run(report: Path = REPORT, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR, out_dir: Path = OUT_DIR,
        days: Sequence[str] = STAGE0_DAYS, n_boot: int = N_BOOT,
        fingerprint_files: Optional[Sequence[Path]] = None, models_dir: Path = MODELS_DIR) -> Dict:
    report = Path(report)
    if report.exists():
        raise FileExistsError(f"{report} exists: Stage 0 runs once")
    others = other_reports(models_dir)
    files = list(FINGERPRINT_FILES if fingerprint_files is None else fingerprint_files) + others + \
        frozen_files(models_dir)
    before = bf.fingerprints(files)
    started = datetime.now()
    D, info = assemble(days, flow_dir, ledger_dir, out_dir)
    if D.empty:
        rep = {"verdict": "NO_DATA", "skipped_sessions": info["skipped"]}
    else:
        rep = analyse(D, info, n_boot)
        rep["other_parts_quoted"] = other_stage0(others)
    after = bf.fingerprints(files)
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
    print(f"Sessions {len(rep['sessions'])}, decision rows {rep['decision_rows']}, called {rep['called_rows']} "
          f"(coverage {rep['coverage']:.3f}), clean called {rep['clean_called_rows']} (up {rep['clean_called_up']}, "
          f"down {rep['clean_called_down']}), events {rep['events']}")
    print(f"SWEEP accuracy {pr['accuracy']}  95% {pr['ci95']}  0.625% point {pr['gate_low']}  -> {pr['verdict']}")
    for k in ("pipeline_view", "rules_on_called_clean_rows", "bull_vs_bear", "day_extreme_level", "by_session",
              "by_bucket", "expiry_day", "untouched_session", "options_view_called_clean", "events_by_session",
              "other_parts_quoted"):
        print(f"{k}:", json.dumps(ol._clean(rep.get(k))))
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
            print("No Stage 0 report yet. Run after 15:45: python -m ml_pipeline.sweep_reclaim stage0")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
