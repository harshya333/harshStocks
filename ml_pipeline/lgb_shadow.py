"""
Part AE — frozen LightGBM direction model, forward shadow test (research only). Pre-registered in
docs/SCALP_RESEARCH.md "Part AE" (8 Dec 2026, 47f9e12), committed BEFORE this code; every number below is fixed by
that text. The owner said yes on 8 Dec 2026.

The model is Part AC's LightGBM recipe on Part AC's ten inputs, trained ONCE on the nine Part AC sessions and frozen.
It is judged only on recorder sessions from 9 Dec 2026, which did not exist when it was frozen.

Reads:  data/flow_1s/<day>.csv.gz, the Part Z tables of the training sessions and Part AC's input caches (read-only).
        Test-session labels come from Part Z's own code, run in memory; nothing is written into Part Z's folder.
Writes: data/lgb_shadow/ (per-session inputs, labels, running tally) and ml_pipeline/models/lgb_shadow/ (the frozen
        models, the manifest, the look reports). Nothing else. Nothing in the app imports this module.

CLI (freeze and score refuse 09:00-15:45 on weekdays):
  python -m ml_pipeline.lgb_shadow freeze    # once; refuses if the frozen model exists
  python -m ml_pipeline.lgb_shadow score     # scores every recorded test session; writes each look report once
  python -m ml_pipeline.lgb_shadow status
"""
import hashlib
import json
import logging
import platform
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import direction_engine as de
from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR

logger = logging.getLogger("LgbShadow")

OUT_DIR = PROJECT_ROOT / "data" / "lgb_shadow"
MODEL_DIR = MODELS_DIR / "lgb_shadow"
LGB_NAME, ENGINE_NAME, MANIFEST_NAME = "frozen_lgb.pkl", "frozen_engine.pkl", "manifest.json"
PROTOCOL = "docs/SCALP_RESEARCH.md Part AE (47f9e12) + amendment A"
TABLE_VERSION = 1

# ── fixed by the pre-registration ──
TRAIN_DAYS = de.STAGE0_DAYS                     # the nine Part AC sessions, 25 Nov - 7 Dec 2026
FIRST_TEST_DAY = "2026-12-09"                   # 8 Dec is neither trained on nor tested
LOOKS = (10, 20)
MIN_EPISODES = 60
PASS_ACC, PASS_LOW, HALF_ACC = 0.58, 0.52, 0.55
PIPE_MARGIN, PIPE_SPACING_S = 0.05, 300
COUNT_MIN_SHARE = 0.75                          # amendment A: >= 75 % of decision rows labelled
N_BOOT, SEED = de.N_BOOT, de.SEED

for _p in (OUT_DIR, MODEL_DIR):                 # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ol.REPORT_DIR.resolve(),
                                de.OUT_DIR.resolve(), de.REPORT_DIR.resolve(),
                                (MODELS_DIR / "orderflow_live").resolve(), (MODELS_DIR / "moment_start").resolve()}


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _cache_ok(cache: Path, src: Path) -> bool:
    return cache.exists() and src.exists() and cache.stat().st_mtime >= src.stat().st_mtime


# ─── training rows and the freeze (once) ────────────────────────────────────────────────────────────────────────
def ac_inputs(day: str, flow_dir: Path, ac_cache_dir: Path) -> pd.DataFrame:
    """Part AC's ten inputs of a training session: Part AC's own cache, read-only; built in memory if it is missing."""
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(ac_cache_dir) / f"{day}.pkl"
    if _cache_ok(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == de.TABLE_VERSION:
            return obj["inputs"]
    return de.build_inputs(day, de.read_flow(src))


def training_rows(flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR, ac_cache_dir: Path = de.OUT_DIR,
                  days: Sequence[str] = TRAIN_DAYS) -> Tuple[pd.DataFrame, List[str]]:
    """Every clean decision row of the training sessions with Part AC's inputs and the label (1 = clean_up)."""
    parts, used = [], []
    for d in days:
        L = de.load_ledger(d, ledger_dir)
        if L is None or not (Path(flow_dir) / f"{d}.csv.gz").exists():
            continue
        table, _ = L
        T = table[table["decision"] & table["cls_index"].isin(ol.CLEAN)][["day", "i", "cls_index"]]
        parts.append(T.merge(ac_inputs(d, flow_dir, ac_cache_dir), on="i", how="left"))
        used.append(d)
    if not parts:
        return pd.DataFrame(), used
    D = pd.concat(parts, ignore_index=True)
    D["y"] = (D["cls_index"] == "clean_up").astype(float)
    return D, used


def freeze(model_dir: Path = MODEL_DIR, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
           ac_cache_dir: Path = de.OUT_DIR) -> Dict:
    """Train FROZEN_LGB and FROZEN_ENGINE once on the training sessions; save them with a SHA-256 manifest."""
    md = Path(model_dir)
    if (md / LGB_NAME).exists() or (md / ENGINE_NAME).exists() or (md / MANIFEST_NAME).exists():
        raise FileExistsError(f"{md} already holds a frozen model: Part AE freezes once")
    D, used = training_rows(flow_dir, ledger_dir, ac_cache_dir)
    if D.empty or D["y"].nunique() < 2:
        raise RuntimeError("no usable training rows")
    X, y = D[de.INPUTS].to_numpy(float), D["y"].to_numpy(float)
    lgb, eng = de.fit_lgb(X, y), de.fit_engine(X, y)
    md.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(lgb, md / LGB_NAME)
    pd.to_pickle(eng, md / ENGINE_NAME)
    import lightgbm
    import sklearn
    p_train = de.predict_lgb(lgb, X)
    man = {"protocol": PROTOCOL, "created_at": datetime.now().isoformat(timespec="seconds"),
           "train_sessions": used, "train_rows": int(len(D)), "train_up": int(y.sum()),
           "train_down": int(len(y) - y.sum()), "inputs": list(de.INPUTS), "lgb_params": de.LGB_PARAMS,
           "train_accuracy_in_sample": float(de.correct(p_train, y).mean()),
           "first_test_day": FIRST_TEST_DAY, "looks": list(LOOKS),
           "sha256": {LGB_NAME: sha256(md / LGB_NAME), ENGINE_NAME: sha256(md / ENGINE_NAME)},
           "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                        "lightgbm": lightgbm.__version__, "sklearn": sklearn.__version__}}
    (md / MANIFEST_NAME).write_text(json.dumps(ol._clean(man), indent=2), encoding="utf-8")
    return man


def load_frozen(model_dir: Path = MODEL_DIR) -> Tuple[object, Dict, Dict]:
    """The frozen models, after checking their SHA-256 against the manifest (refuses if either changed)."""
    md = Path(model_dir)
    man = json.loads((md / MANIFEST_NAME).read_text(encoding="utf-8"))
    for name, h in man["sha256"].items():
        if sha256(md / name) != h:
            raise RuntimeError(f"{name} differs from the frozen SHA-256; refusing to score")
    return pd.read_pickle(md / LGB_NAME), pd.read_pickle(md / ENGINE_NAME), man


# ─── test sessions: inputs (Part AC's code) and labels (Part Z's code, in memory) ──────────────────────────────
def test_days(flow_dir: Path = FLOW_DIR) -> List[str]:
    return sorted(p.name[:10] for p in Path(flow_dir).glob("*.csv.gz") if p.name[:10] >= FIRST_TEST_DAY)


def session_labels(day: str, flow_dir: Path, out_dir: Path) -> Tuple[Optional[pd.DataFrame], Dict]:
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "labels" / f"{day}.pkl"
    if _cache_ok(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["table"], obj["meta"]
    ix, book, expiry = ol.read_session(src, day)
    meta = {"day": day, "expiry": expiry, "expiry_day": expiry == day,
            "index_seconds": int(np.isfinite(ix).sum()), "contracts": len(book), "full": False}
    T = None
    if np.isfinite(ix).any() and book:
        T = ol.build_session(day, ix, book)
        dec = T[T["decision"]]
        meta["labelled_share"] = float(dec["cls_index"].notna().mean()) if len(dec) else 0.0
        meta["full"] = meta["labelled_share"] >= COUNT_MIN_SHARE       # "counted" (amendment A)
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "meta": meta, "table": T}, cache)
    return T, meta


def session_inputs(day: str, flow_dir: Path, out_dir: Path) -> pd.DataFrame:
    src, cache = Path(flow_dir) / f"{day}.csv.gz", Path(out_dir) / "inputs" / f"{day}.pkl"
    if _cache_ok(cache, src):
        obj = pd.read_pickle(cache)
        if obj.get("version") == TABLE_VERSION:
            return obj["inputs"]
    X = de.build_inputs(day, de.read_flow(src))
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"version": TABLE_VERSION, "day": day, "inputs": X}, cache)
    return X


def frame(days: Sequence[str], tables: Dict[str, pd.DataFrame], metas: Dict[str, Dict],
          inputs: Dict[str, pd.DataFrame], ctx: Dict[str, Dict]) -> pd.DataFrame:
    """Labelled decision rows of the given test sessions, joined with the inputs (as Part AC's assemble)."""
    parts = []
    for d in days:
        T = tables[d]
        T = T[T["decision"] & T["cls_index"].notna()][["day", "i", "t", "bucket", "rv300", "cls_index", "ce_net",
                                                         "pe_net"]].copy()
        parts.append(T.merge(inputs[d], on="i", how="left"))
    D = pd.concat(parts, ignore_index=True).sort_values(["day", "i"]).reset_index(drop=True)
    D["clean"] = D["cls_index"].isin(ol.CLEAN)
    D["y"] = np.where(D["cls_index"] == "clean_up", 1.0, np.where(D["cls_index"] == "clean_down", 0.0, np.nan))
    D["first"] = de.first_rows(D)
    D["expiry_day"] = D["day"].map({d: bool(metas[d]["expiry_day"]) for d in days}).astype(bool)
    thr = D["day"].map({d: (np.nan if ctx[d]["rv_thr"] is None else ctx[d]["rv_thr"]) for d in days}).to_numpy(float)
    with np.errstate(invalid="ignore"):
        D["rv_high"] = D["rv300"].to_numpy(float) >= thr
    return D


# ─── evaluation and the look rule ───────────────────────────────────────────────────────────────────────────────
def _acc_on(mask: np.ndarray, p: np.ndarray, y: np.ndarray) -> Optional[float]:
    mask = np.asarray(mask, bool)
    return float(de.correct(p[mask], y[mask]).mean()) if mask.any() else None


def evaluate(D: pd.DataFrame, lgb, eng, n_boot: int = N_BOOT) -> Dict:
    """Primary: FROZEN_LGB on all clean decision rows. Everything else is description."""
    X = D[de.INPUTS].to_numpy(float)
    p, pe = de.predict_lgb(lgb, X), de.predict_engine(eng, X)
    y = D["y"].to_numpy(float)
    cm, fm = D["clean"].to_numpy(bool), D["first"].to_numpy(bool)
    hm = cm & D["rv_high"].to_numpy(bool)
    C, F = D[cm].reset_index(drop=True), D[fm].reset_index(drop=True)
    primary = de.score(C, p[cm], n_boot)
    days = sorted(D["day"].unique())
    half = len(days) // 2
    halves = [days[:half], days[half:]]
    half_acc = [_acc_on(cm & D["day"].isin(h).to_numpy(), p, y) for h in halves]
    pipe = de.pipeline(D, p, PIPE_MARGIN, PIPE_SPACING_S)
    pipe["FROZEN_LGB"] = pipe.pop("ENGINE")
    mom = D["mom60"].to_numpy(float)
    rules = {"FROZEN_LGB": p, "FROZEN_ENGINE": pe, "MOM": de.sign_rule(mom), "FADE": de.sign_rule(-mom),
             "ALWAYS_UP": np.ones(len(D)), "ALWAYS_DOWN": np.zeros(len(D))}
    by_view = {}
    for name, m in (("all_clean", cm), ("first_rows", fm), ("clean_rv_high", hm)):
        R = D[m].reset_index(drop=True)
        by_view[name] = {k: de.score(R, v[m], n_boot) for k, v in rules.items()}
    options = {k: de.net_summary(C["day"].to_numpy(), de.side_nets(C, rules[k][cm]))
               for k in ("FROZEN_LGB", "FROZEN_ENGINE", "MOM", "FADE", "ALWAYS_UP", "ALWAYS_DOWN")}
    options["PERFECT"] = de.net_summary(C["day"].to_numpy(), de.side_nets(C, C["y"].to_numpy(float)))
    return {
        "sessions": days, "decision_rows": int(len(D)), "clean_rows": int(cm.sum()),
        "clean_rows_up": int((C["y"] == 1).sum()), "clean_rows_down": int((C["y"] == 0).sum()),
        "episodes": int(fm.sum()), "episodes_up": int((F["y"] == 1).sum()), "episodes_down": int((F["y"] == 0).sum()),
        "primary": {"rule": "FROZEN_LGB", "rows": "all clean decision rows", **primary},
        "halves": {"sessions": halves, "accuracy": half_acc},
        "pipeline_view": pipe,
        "rules_by_view": by_view,
        "lgb_description_all_clean": de.describe(C, p[cm]) if len(C) else None,
        "options_view_all_clean": options,
    }


def look_verdict(look: int, ev: Dict) -> Tuple[str, Dict[str, bool]]:
    """PASS needs all four conditions; otherwise CONTINUE before the last look and FAIL at it."""
    acc, low = ev["primary"]["accuracy"], ev["primary"]["ci95"][0]
    pipe_mean = ev["pipeline_view"]["FROZEN_LGB"]["mean_net"]
    halves = ev["halves"]["accuracy"]

    def ok(v, bar, strict=False):
        return v is not None and np.isfinite(v) and (v > bar if strict else v >= bar)

    checks = {"episodes_at_least_60": ev["episodes"] >= MIN_EPISODES,
              "accuracy_at_least_0.58": ok(acc, PASS_ACC),
              "bootstrap_2.5pct_above_0.52": ok(low, PASS_LOW, strict=True),
              "both_halves_at_least_0.55": len(halves) == 2 and all(ok(h, HALF_ACC) for h in halves),
              "pipeline_net_above_0": ok(pipe_mean, 0.0, strict=True)}
    if all(checks.values()):
        return "PASS", checks
    return ("FAIL" if look >= LOOKS[-1] else "CONTINUE"), checks


# ─── score (any evening) ────────────────────────────────────────────────────────────────────────────────────────
def score(model_dir: Path = MODEL_DIR, flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR,
          out_dir: Path = OUT_DIR, n_boot: int = N_BOOT, fingerprint_files: Optional[Sequence[Path]] = None,
          models_dir: Path = MODELS_DIR) -> Dict:
    lgb, eng, man = load_frozen(model_dir)
    files = list(de.FINGERPRINT_FILES if fingerprint_files is None else fingerprint_files) + \
        sorted(Path(models_dir).glob("*/stage0_report.json"))
    before = de.fingerprints(files)
    started = datetime.now()
    tables: Dict[str, pd.DataFrame] = {}
    metas: Dict[str, Dict] = {}
    inputs: Dict[str, pd.DataFrame] = {}
    unusable: List[str] = []
    for d in TRAIN_DAYS:                        # earlier sessions for the causal RV_HIGH threshold only
        L = de.load_ledger(d, ledger_dir)
        if L is not None:
            tables[d] = L[0]
    days = test_days(flow_dir)
    for d in days:
        T, meta = session_labels(d, flow_dir, out_dir)
        metas[d] = meta
        if T is None:
            unusable.append(d)
            continue
        tables[d] = T
        inputs[d] = session_inputs(d, flow_dir, out_dir)
    ctx = ol.causal_context(tables)
    scored = [d for d in days if d in inputs]
    counted = [d for d in scored if metas[d]["full"]]
    rep: Dict = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
                 "frozen_sha256": man["sha256"], "test_sessions_scored": scored, "counted_sessions": counted,
                 "partial_sessions": [d for d in scored if d not in counted], "unusable_sessions": unusable,
                 "expiry_days": [d for d in scored if metas[d]["expiry_day"]]}
    if scored:
        D_all = frame(scored, tables, metas, inputs, ctx)
        X = D_all[de.INPUTS].to_numpy(float)
        p = de.predict_lgb(lgb, X)
        y = D_all["y"].to_numpy(float)
        cm = D_all["clean"].to_numpy(bool)
        rep["per_session"] = {d: {"full": bool(metas[d]["full"]), "clean_rows": int((cm & (D_all["day"] == d)).sum()),
                                  "accuracy_clean": _acc_on(cm & (D_all["day"] == d).to_numpy(), p, y),
                                  "episodes": int((D_all["first"] & (D_all["day"] == d)).sum())} for d in scored}
    if counted:
        rep["running_counted"] = evaluate(frame(counted, tables, metas, inputs, ctx), lgb, eng, n_boot)
    looks: Dict[str, str] = {}
    for look in LOOKS:
        path = Path(model_dir) / f"look{look}_report.json"
        if path.exists():
            looks[str(look)] = json.loads(path.read_text(encoding="utf-8"))["verdict"]
            continue
        if len(counted) >= look:
            ev = evaluate(frame(counted[:look], tables, metas, inputs, ctx), lgb, eng, n_boot)
            verdict, checks = look_verdict(look, ev)
            out = {"protocol": PROTOCOL, "look": look, "generated_at": started.isoformat(timespec="seconds"),
                   "frozen_sha256": man["sha256"], "verdict": verdict, "checks": checks, **ev}
            path.write_text(json.dumps(ol._clean(out), indent=2), encoding="utf-8")
            looks[str(look)] = verdict
    rep["looks"] = looks
    rep["status"] = ("PASS" if "PASS" in looks.values() else
                     "FAIL" if looks.get(str(LOOKS[-1])) == "FAIL" else "RUNNING")
    load_frozen(model_dir)                      # the frozen files are still exactly as frozen
    after = de.fingerprints(files)
    rep.update({"seconds": round((datetime.now() - started).total_seconds(), 1),
                "fingerprints_unchanged": before == after,
                "fingerprints_changed": [k for k in before if before[k] != after.get(k)]})
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "running.json").write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def print_summary(rep: Dict) -> None:
    print(f"Part AE status: {rep['status']}  looks {rep['looks'] or '-'}")
    print(f"Test sessions scored {len(rep['test_sessions_scored'])}, counted (full) {len(rep['counted_sessions'])}"
          f" of {LOOKS[0]} / {LOOKS[-1]}; partial {rep['partial_sessions']}; unusable {rep['unusable_sessions']}")
    for d, v in rep.get("per_session", {}).items():
        acc = "-" if v["accuracy_clean"] is None else f"{v['accuracy_clean']:.3f}"
        print(f"  {d}  full={v['full']}  clean rows {v['clean_rows']:5d}  episodes {v['episodes']:3d}  LGB {acc}")
    run = rep.get("running_counted")
    if run:
        pr = run["primary"]
        print(f"Running (counted sessions, description until a look): FROZEN_LGB {pr['accuracy']:.3f} "
              f"{pr['ci95']} on {run['clean_rows']} clean rows, {run['episodes']} episodes; pipeline "
              f"{run['pipeline_view']['FROZEN_LGB']}")
    print("Fingerprints unchanged:", rep["fingerprints_unchanged"])


def main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd in ("freeze", "score") and de._market_hours(datetime.now()):
        print("Refused: Part AE runs after 15:45 on weekdays (or at the weekend).")
        return 2
    if cmd == "freeze":
        try:
            man = freeze()
        except FileExistsError as exc:
            print(f"Refused: {exc}")
            return 3
        print(json.dumps(ol._clean({k: man[k] for k in ("train_sessions", "train_rows", "train_up", "train_down",
                                                         "train_accuracy_in_sample", "sha256")}), indent=2))
        return 0
    if cmd == "score":
        try:
            rep = score()
        except FileNotFoundError:
            print("No frozen model yet: run freeze first.")
            return 4
        except RuntimeError as exc:
            print(f"Refused: {exc}")
            return 5
        print_summary(rep)
        return 0
    if cmd == "status":
        p = OUT_DIR / "running.json"
        if not p.exists():
            print("Not scored yet. After 15:45: python -m ml_pipeline.lgb_shadow score")
            return 0
        print_summary(json.loads(p.read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sys.exit(main(sys.argv))
