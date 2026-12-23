"""
Part AF — Absorption, Stage 0 (research only). Pre-registered in docs/SCALP_RESEARCH.md "Part AF" (8 Dec 2026,
02b5073), committed BEFORE this code; every number below is fixed by that text.

Mechanism: a large patient buyer rests at the bid and keeps refilling it. Sellers who hit that bid get filled but the
bid does not go lower (absorption, "effort without result"). When the sellers run out the price lifts. So in the heavy
stocks: support holding and resistance breaking means UP; the opposite means DOWN.

Reads:  data/flow_1s/<day>.csv.gz -- EQ rows (the inputs) and IDX rows (report-only baselines and earliness), with
        Part AD's reader; every other kind is dropped on load (owner's rule, 7 Dec 2026).
        data/outcome_ledger/<day>.pkl -- the Part Z tables, read-only. A session without one (8 Dec) gets its table
        from Part Z's own code in memory, cached only in this part's folder.
Writes: data/absorption/{inputs,labels}/<day>.pkl and ml_pipeline/models/absorption/stage0_report.json.
Nothing imports this module. No signal, no order.

CLI (refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.absorption stage0     # runs once; refuses if the report exists
  python -m ml_pipeline.absorption status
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
from .orderflow_v2 import sigma, zchg

logger = logging.getLogger("Absorption")

OUT_DIR = PROJECT_ROOT / "data" / "absorption"
REPORT_DIR = MODELS_DIR / "absorption"
REPORT = REPORT_DIR / "stage0_report.json"
TABLE_VERSION = 1
PROTOCOL = "docs/SCALP_RESEARCH.md Part AF (02b5073)"

# ── sessions (Part AF "Data and labels") ──
STAGE0_DAYS = ("2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07",
               "2026-12-08")
UNTOUCHED_DAY = "2026-12-08"                   # never used by any direction test before Part AF
# ── inputs (Part AF "The three inputs") ──
HOLD_S = 10                                    # a hit level "held" if it stands over t .. t+10
WINDOWS = (300, 900)
MIN_EVENTS = 10                                # pooled sell hits and buy lifts per window
MIN_STOCK_EVENTS, BREADTH_THR, MIN_STOCKS = 5, 0.10, 5
INPUTS = ["absorb300", "absorb900", "absorb_breadth300"]
REPORT_ONLY = ["mom60", "mom300", "bflow300", "early_up", "early_dn"]   # never inputs
PRICE_TOL = 1e-9
# ── rule and gate (Part AF "The rule" / "Stage 0 gate") ──
GATE_ACC, GATE_Q, GATE_LOW = 0.56, 0.025 / 3, 0.50      # third primary test on these sessions: 0.83 % point
PIPE_MARGIN, PIPE_SPACING_S = 0.25, 300
N_BOOT, SEED = 2000, 7

FINGERPRINT_FILES = list(bf.FINGERPRINT_FILES) + [bf.REPORT]

for _p in (OUT_DIR, REPORT_DIR):               # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ol.REPORT_DIR.resolve(),
                                bf.OUT_DIR.resolve(), bf.REPORT_DIR.resolve(),
                                (PROJECT_ROOT / "data" / "flow_features").resolve(),
                                (PROJECT_ROOT / "data" / "moment_start").resolve(),
                                (PROJECT_ROOT / "data" / "orderflow_v2").resolve(),
                                (MODELS_DIR / "moment_start").resolve(), (MODELS_DIR / "orderflow_live").resolve()}


def second_grid(day: str) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15:00", f"{day} 15:30:00", freq="1s")


# ─── building blocks (pure functions) ───────────────────────────────────────────────────────────────────────────
def fwd_extreme(x: np.ndarray, hold: int, fn: str) -> np.ndarray:
    """min or max of x over seconds t .. t+hold (missing values skipped; NaN if none is finite)."""
    s = pd.Series(np.asarray(x, float)[::-1]).rolling(hold + 1, min_periods=1)
    return (s.min() if fn == "min" else s.max()).to_numpy()[::-1]


def stock_events(f: pd.DataFrame, hold: int = HOLD_S) -> Dict[str, np.ndarray]:
    """Per second of one stock, the rupees of sell hits (SR), of held sell hits (SRH), of buy lifts (BR) and of held
    buy lifts (BRH), and the counts nS, nB -- each placed at t+hold, the second the event becomes known."""
    S, R, _ = bf.stock_flow(f)
    bid, ask = bf._a(f, "best_bid"), bf._a(f, "best_ask")
    b0, a0 = bf.lag(bid, 1), bf.lag(ask, 1)
    lo, hi = fwd_extreme(bid, hold, "min"), fwd_extreme(ask, hold, "max")
    with np.errstate(invalid="ignore"):
        sell = (S < 0) & (R > 0) & np.isfinite(b0) & np.isfinite(lo)
        buy = (S > 0) & (R > 0) & np.isfinite(a0) & np.isfinite(hi)
        sell_held = sell & (lo >= b0 - PRICE_TOL)
        buy_held = buy & (hi <= a0 + PRICE_TOL)
    raw = {"SR": np.where(sell, R, 0.0), "SRH": np.where(sell_held, R, 0.0), "BR": np.where(buy, R, 0.0),
           "BRH": np.where(buy_held, R, 0.0), "nS": sell.astype(float), "nB": buy.astype(float)}
    return {k: np.nan_to_num(bf.lag(v, hold), nan=0.0) for k, v in raw.items()}


def absorb_ratio(ev: Dict[str, np.ndarray], w: int, min_n: int) -> np.ndarray:
    """(held sell-hit rupees / sell-hit rupees) - (held buy-lift rupees / buy-lift rupees) over the last w s;
    NaN if fewer than min_n sell hits or min_n buy lifts, or a denominator is 0."""
    r = {k: bf.roll_sum(v, w) for k, v in ev.items()}
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = (r["nS"] >= min_n) & (r["nB"] >= min_n) & (r["SR"] > 0) & (r["BR"] > 0)
        return np.where(ok, r["SRH"] / r["SR"] - r["BRH"] / r["BR"], np.nan)


def breadth(per_stock: List[Dict[str, np.ndarray]], w: int = 300) -> np.ndarray:
    """(stocks with their own w-s value > +0.10 minus stocks < -0.10) / stocks with a value; NaN if fewer than 5."""
    if not per_stock:
        return np.array([])
    M = np.vstack([absorb_ratio(ev, w, MIN_STOCK_EVENTS) for ev in per_stock])
    have = np.isfinite(M).sum(0)
    with np.errstate(invalid="ignore"):
        up, dn = (M > BREADTH_THR).sum(0), (M < -BREADTH_THR).sum(0)
        return np.where(have >= MIN_STOCKS, (up - dn) / np.maximum(have, 1), np.nan)


def held_shares(ev: Dict[str, np.ndarray]) -> Dict[str, Optional[float]]:
    return {"sell_hits": int(ev["nS"].sum()), "buy_lifts": int(ev["nB"].sum()),
            "sell_held_rupee_share": float(ev["SRH"].sum() / ev["SR"].sum()) if ev["SR"].sum() > 0 else None,
            "buy_held_rupee_share": float(ev["BRH"].sum() / ev["BR"].sum()) if ev["BR"].sum() > 0 else None}


# ─── the per-session input table ────────────────────────────────────────────────────────────────────────────────
def build_inputs(day: str, raw: pd.DataFrame, grid: Optional[pd.DatetimeIndex] = None) -> Tuple[pd.DataFrame, Dict]:
    """The three inputs (plus the report-only columns) at every 5-s decision second, and per-stock held shares."""
    grid = second_grid(day) if grid is None else grid
    n = len(grid)
    dec = bf.decision_seconds(n)
    inst = bf.frames(raw, grid)
    cols = ["i"] + INPUTS + REPORT_ONLY
    stats: Dict = {"stocks": [], "held": {}}
    if not len(dec):
        return pd.DataFrame(columns=cols), stats
    G: Dict[str, np.ndarray] = {c: np.full(n, np.nan) for c in INPUTS + ["bflow300"]}
    stocks = [v for v in inst if v["kind"] == "EQ"]
    if stocks:
        pooled = {k: np.zeros(n) for k in ("SR", "SRH", "BR", "BRH", "nS", "nB")}
        S_all, R_all, act = np.zeros(n), np.zeros(n), np.zeros(n)
        per_stock = []
        for v in stocks:
            ev = stock_events(v["f"])
            for k in pooled:
                pooled[k] += ev[k]
            per_stock.append(ev)
            S, R, dv = bf.stock_flow(v["f"])
            S_all += S
            R_all += R
            act += (dv > 0).astype(float)
            stats["stocks"].append(v["symbol"])
            stats["held"][v["symbol"]] = held_shares(ev)
        for w in WINDOWS:
            G[f"absorb{w}"] = absorb_ratio(pooled, w, MIN_EVENTS)
        G["absorb_breadth300"] = breadth(per_stock, 300)
        G["bflow300"] = bf.basket_flow(S_all, R_all, act, 300)
    idx = next((v["f"] for v in inst if v["kind"] == "IDX"), None)
    ix = bf._a(idx, "ltp") if idx is not None else np.full(n, np.nan)
    sg = sigma(ix)
    G["mom60"], G["mom300"] = zchg(ix, sg, 60), zchg(ix, sg, 300)
    out = pd.DataFrame({"i": dec})
    for c in INPUTS + ["mom60", "mom300", "bflow300"]:
        out[c] = G[c][dec]
    er = [bf.earliness(ix, int(i)) for i in dec]
    out["early_up"], out["early_dn"] = [e[0] for e in er], [e[1] for e in er]
    return out[cols], stats


def _fresh(cache: Path, src: Path) -> bool:
    return cache.exists() and src.exists() and cache.stat().st_mtime >= src.stat().st_mtime


def build_day(day: str, flow_dir: Path = FLOW_DIR, out_dir: Path = OUT_DIR) -> Tuple[pd.DataFrame, Dict]:
    src, out = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "inputs" / f"{day}.pkl"
    if _fresh(out, src):
        try:
            obj = pd.read_pickle(out)
            if obj.get("version") == TABLE_VERSION:
                return obj["inputs"], obj["stats"]
        except Exception as exc:                # unreadable cache -> rebuild
            logger.warning("cache %s unreadable (%s); rebuilding", out, exc)
    X, stats = build_inputs(day, bf.read_flow(src))
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "day": day, "inputs": X, "stats": stats}, out)
    return X, stats


def session_labels(day: str, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
                   out_dir: Path = OUT_DIR) -> Tuple[Optional[pd.DataFrame], Dict]:
    """The Part Z table: read-only from the ledger folder if it exists, else built in memory with Part Z's own code
    and cached in this part's folder only."""
    L = bf.load_ledger(day, ledger_dir)
    if L is not None:
        return L[0], {**L[1], "label_source": "part_z_table"}
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "labels" / f"{day}.pkl"
    if not src.exists():
        return None, {"label_source": None}
    if _fresh(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["table"], obj["meta"]
    ix, book, expiry = ol.read_session(src, day)
    T = ol.build_session(day, ix, book) if (np.isfinite(ix).any() and book) else None
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day, "label_source": "built_in_memory"}
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "meta": meta, "table": T}, cache)
    return T, meta


def assemble(days: Sequence[str], flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
             out_dir: Path = OUT_DIR) -> Tuple[pd.DataFrame, Dict]:
    """Labelled decision rows of every session with a label table, joined with the inputs (as Part AD's assemble)."""
    parts, tables = [], {}
    info: Dict = {"used": [], "skipped": [], "expiry_day": {}, "inputs": {}, "stats": {}, "label_source": {}}
    for d in days:
        if not (Path(flow_dir) / f"{d}.csv.gz").exists():
            info["skipped"].append(d)
            continue
        table, meta = session_labels(d, flow_dir, ledger_dir, out_dir)
        if table is None:
            info["skipped"].append(d)
            continue
        tables[d] = table
        info["used"].append(d)
        info["expiry_day"][d] = bool(meta.get("expiry_day"))
        info["label_source"][d] = meta.get("label_source")
        X, stats = build_day(d, flow_dir, out_dir)
        info["inputs"][d], info["stats"][d] = X, stats
        T = table[table["decision"] & table["cls_index"].notna()]
        T = T[["day", "i", "t", "bucket", "rv300", "cls_index", "ce_net", "pe_net"]].copy()
        parts.append(T.merge(X, on="i", how="left"))
    if not parts:
        return pd.DataFrame(), info
    D = pd.concat(parts, ignore_index=True).sort_values(["day", "i"]).reset_index(drop=True)
    D["clean"] = D["cls_index"].isin(ol.CLEAN)
    D["y"] = np.where(D["cls_index"] == "clean_up", 1.0, np.where(D["cls_index"] == "clean_down", 0.0, np.nan))
    D["first"] = bf.first_rows(D)
    D["expiry_day"] = D["day"].map(info["expiry_day"]).astype(bool)
    ctx = ol.causal_context(tables)
    thr = D["day"].map({d: (np.nan if c["rv_thr"] is None else c["rv_thr"]) for d, c in ctx.items()}).to_numpy(float)
    with np.errstate(invalid="ignore"):
        D["rv_high"] = D["rv300"].to_numpy(float) >= thr
    info["rv_thr"] = {d: c["rv_thr"] for d, c in ctx.items()}
    return D, info


# ─── ABSORB (fixed signs, scales only), FIT (description), scoring ──────────────────────────────────────────────
def absorb_score(X: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Mean of the three inputs, each divided by its scale and clipped to +-4; a missing input counts 0."""
    return bf._prep(X, scale).mean(axis=1)


def loso_absorb(D: pd.DataFrame, inputs_by_day: Dict[str, pd.DataFrame]) -> Tuple[np.ndarray, Dict]:
    """Each session's score uses scales from the other sessions' decision rows only (all rows; labels not used)."""
    s = np.full(len(D), np.nan)
    scales: Dict[str, List[float]] = {}
    for d in sorted(D["day"].unique()):
        others = [inputs_by_day[o][INPUTS] for o in inputs_by_day if o != d]
        if not others:
            continue
        sc = bf._scale_of(pd.concat(others, ignore_index=True).to_numpy(float))
        te = (D["day"] == d).to_numpy()
        s[te] = absorb_score(D.loc[te, INPUTS].to_numpy(float), sc)
        scales[d] = [float(v) for v in sc]
    return s, scales


def loso_fit(D: pd.DataFrame) -> np.ndarray:
    p = np.full(len(D), np.nan)
    for d in sorted(D["day"].unique()):
        tr = D[(D["day"] != d) & D["clean"]]
        if tr.empty:
            continue
        te = (D["day"] == d).to_numpy()
        p[te] = bf.predict_lr(bf.fit_lr(tr[INPUTS].to_numpy(float), tr["y"].to_numpy(float)),
                              D.loc[te, INPUTS].to_numpy(float))
    return p


def gate(accuracy: float, low: float) -> str:
    """Stage 1 opens only if accuracy >= 0.56 AND the session-bootstrap 0.83 % point > 0.50."""
    return "STAGE1_OPEN" if (np.isfinite(accuracy) and np.isfinite(low) and accuracy >= GATE_ACC and low > GATE_LOW) \
        else "STOP"


def rules_on(R: pd.DataFrame, s: np.ndarray, p_fit: np.ndarray, n_boot: int) -> Dict[str, Dict]:
    """ABSORB, FIT, the baselines and each input's sign rule, scored on the rows R (description)."""
    rules = {"ABSORB": bf.as_p(s), "FIT": p_fit, "ALWAYS_UP": np.ones(len(R)), "ALWAYS_DOWN": np.zeros(len(R)),
             "MOM": bf.sign_rule(R["mom60"]), "FADE": bf.sign_rule(-R["mom60"].to_numpy(float)),
             "MOM300": bf.sign_rule(R["mom300"]), "FLOW": bf.sign_rule(R["bflow300"])}
    for c in INPUTS:
        rules[f"SIGN_{c}"] = bf.sign_rule(R[c])
    return {k: bf.score(R, v, n_boot) for k, v in rules.items()}


def mechanism_rows(C: pd.DataFrame, s: np.ndarray, n_boot: int) -> Dict[str, Dict]:
    """ABSORB on the clean rows where its sign agrees / disagrees with FLOW (bflow300) and with MOM300."""
    out = {}
    sa = np.sign(np.nan_to_num(s, nan=0.0))
    p = bf.as_p(s)
    for name, col in (("flow", "bflow300"), ("mom300", "mom300")):
        sb = np.sign(np.nan_to_num(C[col].to_numpy(float), nan=0.0))
        both = (sa != 0) & (sb != 0)
        for tag, m in (("disagrees_with_", both & (sa != sb)), ("agrees_with_", both & (sa == sb))):
            R = C[m].reset_index(drop=True)
            out[tag + name] = bf.score(R, p[m], n_boot) if len(R) else {"n": 0, "accuracy": None,
                                                                         "ci95": [None, None]}
    return out


def other_stage0(paths: Sequence[Path]) -> Dict[str, Dict]:
    """Primary results of the other parts' Stage 0 reports, quoted (never recomputed)."""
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


def other_reports(models_dir: Path = MODELS_DIR) -> List[Path]:
    own = (Path(models_dir) / REPORT_DIR.name).resolve()
    return sorted(p for p in Path(models_dir).glob("*/stage0_report.json") if p.parent.resolve() != own)


def frozen_files(models_dir: Path = MODELS_DIR) -> List[Path]:
    """Every frozen model and manifest of other parts (fingerprinted, never read)."""
    return sorted(Path(models_dir).glob("*/frozen_*.pkl")) + sorted(Path(models_dir).glob("*/manifest.json"))


def analyse(D: pd.DataFrame, info: Dict, n_boot: int = N_BOOT) -> Dict:
    """Primary: ABSORB accuracy on ALL clean decision rows; everything else is description."""
    s_all, scales = loso_absorb(D, info["inputs"])
    p_fit_all = loso_fit(D)
    views = {"all_clean": D["clean"].to_numpy(bool), "first_rows": D["first"].to_numpy(bool),
             "clean_rv_high": D["clean"].to_numpy(bool) & D["rv_high"].to_numpy(bool)}
    Cm = views["all_clean"]
    C = D[Cm].reset_index(drop=True)
    s, p_fit = s_all[Cm], p_fit_all[Cm]
    ok = bf.correct(bf.as_p(s), C["y"].to_numpy())
    primary = bf.score(C, bf.as_p(s), n_boot)
    low_gate = bf.boot_acc(C["day"].to_numpy(), ok, (GATE_Q,), n_boot)[0]
    verdict = gate(primary["accuracy"], low_gate)
    by_view = {name: rules_on(D[m].reset_index(drop=True), s_all[m], p_fit_all[m], n_boot)
               for name, m in views.items()}
    Fm = views["first_rows"]
    F = D[Fm].reset_index(drop=True)
    un = (C["day"] == UNTOUCHED_DAY).to_numpy()
    full = bf.fit_lr(D.loc[D["clean"], INPUTS].to_numpy(float), D.loc[D["clean"], "y"].to_numpy(float)) \
        if D["clean"].any() else None
    return {
        "sessions": info["used"], "skipped_sessions": info["skipped"], "label_source": info["label_source"],
        "rv_thr": info.get("rv_thr"),
        "decision_rows": int(len(D)), "clean_rows": int(len(C)), "clean_rows_up": int((C["y"] == 1).sum()),
        "clean_rows_down": int((C["y"] == 0).sum()), "episodes": int(len(F)),
        "episodes_up": int((F["y"] == 1).sum()), "episodes_down": int((F["y"] == 0).sum()),
        "input_coverage_all_rows": {c: float(np.isfinite(D[c].to_numpy(float)).mean()) for c in INPUTS},
        "primary": {"rule": "ABSORB", "rows": "all clean decision rows", **primary,
                    "gate_low_q": GATE_Q, "gate_low": low_gate,
                    "gate": {"accuracy_min": GATE_ACC, "q": GATE_Q, "low_above": GATE_LOW}, "verdict": verdict},
        "untouched_session": {"day": UNTOUCHED_DAY, "n": int(un.sum()),
                              "accuracy": float(ok[un].mean()) if un.any() else None},
        "mechanism_rows": mechanism_rows(C, s, n_boot),
        "absorb_description_all_clean": bf.describe(C, s, p_fit),
        "absorb_description_first_rows": bf.describe(F, s_all[Fm], p_fit_all[Fm]),
        "rules_by_view": by_view,
        "options_view_first_rows": bf.options_view(F, s_all[Fm]),
        "options_view_all_clean": bf.options_view(C, s),
        "absorb_scales_by_left_out_session": {d: dict(zip(INPUTS, v)) for d, v in scales.items()},
        "pipeline_view": bf.pipeline(D, s_all, PIPE_MARGIN, PIPE_SPACING_S),
        "fit_coefficients_all_sessions": None if full is None else
        {c: {"coef": float(w), "scale": float(sc)} for c, w, sc in zip(INPUTS, full["coef"], full["scale"])},
        "held_shares_by_session": {d: st["held"] for d, st in info["stats"].items()},
        "rv_high_breakeven_accuracy": bf.RV_HIGH_BREAKEVEN,
    }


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
    print(f"Sessions {len(rep['sessions'])} {rep['label_source']}, clean rows {rep['clean_rows']} "
          f"(up {rep['clean_rows_up']}, down {rep['clean_rows_down']}), episodes {rep['episodes']}")
    print(f"ABSORB accuracy on all clean rows {pr['accuracy']:.3f}  95% {pr['ci95']}  0.83% point "
          f"{pr['gate_low']:.3f}  -> {pr['verdict']}")
    print("Untouched session:", json.dumps(ol._clean(rep["untouched_session"])))
    views = rep["rules_by_view"]
    print(f"  {'rule':<24} " + "  ".join(f"{v:>26}" for v in views))
    for k in views["all_clean"]:
        print(f"  {k:<24} " + "  ".join(f"{views[v][k]['accuracy']:.3f} [{views[v][k]['ci95'][0]:.3f}, "
                                        f"{views[v][k]['ci95'][1]:.3f}]".rjust(26) for v in views))
    print("Mechanism rows:", json.dumps(ol._clean(rep["mechanism_rows"])))
    print("By session:", json.dumps(ol._clean(rep["absorb_description_all_clean"]["by_session"])))
    print("Options view (all clean):", json.dumps(ol._clean(rep["options_view_all_clean"])))
    print("Pipeline view:", json.dumps(ol._clean(rep["pipeline_view"])))
    print("Other parts:", json.dumps(ol._clean(rep.get("other_parts_quoted"))))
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
            print("No Stage 0 report yet. Run after 15:45: python -m ml_pipeline.absorption stage0")
            return 0
        print_summary(json.loads(REPORT.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
