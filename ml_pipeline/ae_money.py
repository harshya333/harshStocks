"""
Part BE — "AE-money": a money-first forward reading of Part AE's frozen LightGBM (research only). Pre-registered in
docs/SCALP_RESEARCH.md "Part BE" (14 Dec 2026, a93bba7), committed BEFORE this code; every number below is fixed by
that text. The owner said "Yes, register both" on 14 Dec 2026.

Model: Part AE's frozen model, SHA-256 checked (lgb_shadow.load_frozen) before and after scoring. Nothing is retrained.
Sessions: recorder sessions from 15 Dec 2026 that pass Part AE's amendment-A count rule (>= 75 % decision rows labelled).
Trades: Part AC/AE pipeline view (RV_HIGH causal threshold, |p - 0.5| >= 0.05, side CE if p > 0.5, <= 1 trade / 300 s).
Net per unit: Part Z's executable net restated with the dated charges of costs.py (STT 0.15 % from 1 Apr 2026).
PASS at look 10 / 20 / 30: >= 100 trades AND session-bootstrap 2.5 % point > 0; CONTINUE before look 30, FAIL at it.
Also (amendment C): Part AE's own "pipeline net > 0" recomputed at 0.15 % on Part AE's counted sessions.

Reads: data/flow_1s, Part Z tables of the training sessions (causal threshold only), Part AE's frozen model.
Writes: data/ae_money/ (per-session caches, running tally) and ml_pipeline/models/ae_money/ (look reports). Nothing
else; nothing in the app imports this module. No signal, no order.

CLI (score refuses 09:00-15:45 on weekdays):
  python -m ml_pipeline.ae_money score
  python -m ml_pipeline.ae_money status
"""
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from . import costs
from . import direction_engine as de
from . import lgb_shadow as ls
from . import outcome_ledger as ol
from .config import MODELS_DIR, PROJECT_ROOT
from .orderflow_features import FLOW_DIR

logger = logging.getLogger("AeMoney")

OUT_DIR = PROJECT_ROOT / "data" / "ae_money"
REPORT_DIR = MODELS_DIR / "ae_money"
PROTOCOL = "docs/SCALP_RESEARCH.md Part BE (a93bba7)"

# ── fixed by the pre-registration ──
FIRST_DAY = "2026-12-15"
LOOKS = (10, 20, 30)
MIN_TRADES = 100
MARGIN, SPACING_S = ls.PIPE_MARGIN, ls.PIPE_SPACING_S          # 0.05, 300 (Part AC / AE)
N_BOOT, SEED = 2000, 7

for _p in (OUT_DIR, REPORT_DIR):                 # isolation: never write into another test's folders
    assert _p.resolve() not in {FLOW_DIR.resolve(), ol.OUT_DIR.resolve(), ls.OUT_DIR.resolve(),
                                ls.MODEL_DIR.resolve(), de.OUT_DIR.resolve(), de.REPORT_DIR.resolve()}


# ─── trades ─────────────────────────────────────────────────────────────────────────────────────────────────────
def select_trades(D: pd.DataFrame, p: np.ndarray, margin: float = MARGIN, spacing: int = SPACING_S) -> pd.DataFrame:
    """Part AC's pipeline selection (same rule as direction_engine.pipeline), returning the trade rows."""
    hi = D["rv_high"].to_numpy(bool)
    det = D[hi].reset_index(drop=True)
    pd_ = np.asarray(p, float)[hi]
    rows: List[int] = []
    last: Dict[str, int] = {}
    for k, (d, i) in enumerate(zip(det["day"], det["i"])):
        if not (np.isfinite(pd_[k]) and abs(pd_[k] - 0.5) >= margin):
            continue
        if d in last and i - last[d] < spacing:
            continue
        last[d] = int(i)
        rows.append(k)
    T = det.iloc[rows].copy()
    T["p"] = pd_[rows]
    T["side"] = np.where(T["p"] > 0.5, "CE", "PE")
    return T.reset_index(drop=True)


def restated_nets(T: pd.DataFrame, rate_day: Optional[str] = None) -> pd.DataFrame:
    """Add net per unit at the dated charges of each trade's own day (or `rate_day`), for the picked side and both
    sides (description). Part Z's legacy net is restated exactly via costs.renet."""
    T = T.copy()
    for s in ("ce", "pe"):
        day = T["day"] if rate_day is None else pd.Series(rate_day, index=T.index)
        T[f"{s}_net_new"] = [float(costs.renet(e, n, d)) if np.isfinite(e) and np.isfinite(n) else np.nan
                             for e, n, d in zip(T[f"{s}_entry"].astype(float), T[f"{s}_net"].astype(float), day)]
    up = T["side"] == "CE"
    T["net"] = np.where(up, T["ce_net_new"], T["pe_net_new"])
    T["net_legacy"] = np.where(up, T["ce_net"], T["pe_net"])
    return T


def summary(T: pd.DataFrame, col: str = "net") -> Dict:
    v = T[col].to_numpy(float)
    ok = np.isfinite(v)
    if not ok.any():
        return {"n": 0, "mean_net": None, "ci95": [None, None]}
    lo, hi = ol.boot_ci(T["day"].to_numpy()[ok], v[ok], N_BOOT, SEED)
    return {"n": int(ok.sum()), "mean_net": float(v[ok].mean()), "ci95": [float(lo), float(hi)]}


def evaluate(T: pd.DataFrame, det: pd.DataFrame) -> Dict:
    """Primary: pooled mean net per unit at dated charges. The rest is description only."""
    prim = summary(T)
    rng = np.random.default_rng(SEED)
    rnd = [np.nanmean(np.where(rng.random(len(T)) < 0.5, T["ce_net_new"], T["pe_net_new"])) for _ in range(200)] \
        if len(T) else []
    return {
        "primary": {"measure": "mean net per unit, dated charges (STT 0.15 %)", **prim},
        "trades_per_session": {d: int(n) for d, n in T.groupby("day").size().items()},
        "mean_net_per_session": {d: float(g["net"].mean()) for d, g in T.groupby("day")},
        "description": {
            "at_legacy_stt_0.10": summary(T, "net_legacy"),
            "ALWAYS_CE": summary(T.assign(x=T["ce_net_new"]), "x"),
            "ALWAYS_PE": summary(T.assign(x=T["pe_net_new"]), "x"),
            "RANDOM_mean_of_200": float(np.mean(rnd)) if rnd else None,
            "PERFECT": summary(T.assign(x=np.fmax(T["ce_net_new"], T["pe_net_new"])), "x"),
            "clean_share": float(T["clean"].mean()) if len(T) else None,
            "side_share_CE": float((T["side"] == "CE").mean()) if len(T) else None,
            "detector_rows": int(len(det)),
        },
    }


def look_verdict(look: int, ev: Dict) -> (str, Dict[str, bool]):
    n, low = ev["primary"]["n"], ev["primary"]["ci95"][0]
    checks = {"trades_at_least_100": n >= MIN_TRADES,
              "bootstrap_2.5pct_above_0": low is not None and np.isfinite(low) and low > 0.0}
    if all(checks.values()):
        return "PASS", checks
    return ("FAIL" if look >= LOOKS[-1] else "CONTINUE"), checks


# ─── data (Part AE's functions, own caches) ─────────────────────────────────────────────────────────────────────
def _frame_with_entries(days: Sequence[str], tables, metas, inputs, ctx) -> pd.DataFrame:
    D = ls.frame(days, tables, metas, inputs, ctx)
    ent = pd.concat([tables[d][["day", "i", "ce_entry", "pe_entry"]] for d in days], ignore_index=True)
    for c in ("ce_entry", "pe_entry"):
        ent[c] = pd.to_numeric(ent[c], errors="coerce")
    return D.merge(ent, on=["day", "i"], how="left")


def _trades_for(days: Sequence[str], tables, metas, inputs, ctx, lgb) -> (pd.DataFrame, pd.DataFrame):
    D = _frame_with_entries(days, tables, metas, inputs, ctx)
    p = de.predict_lgb(lgb, D[de.INPUTS].to_numpy(float))
    T = restated_nets(select_trades(D, p))
    return T, D[D["rv_high"].to_numpy(bool)]


def score(flow_dir: Path = FLOW_DIR, ledger_dir: Path = ol.OUT_DIR, out_dir: Path = OUT_DIR,
          report_dir: Path = REPORT_DIR, model_dir: Path = ls.MODEL_DIR) -> Dict:
    lgb, _eng, man = ls.load_frozen(model_dir)
    started = datetime.now()
    tables, metas, inputs, unusable = {}, {}, {}, []
    for d in ls.TRAIN_DAYS:                      # earlier sessions: causal RV_HIGH threshold only (as Part AE)
        L = de.load_ledger(d, ledger_dir)
        if L is not None:
            tables[d] = L[0]
    days = ls.test_days(flow_dir)               # from 9 Dec, as Part AE (threshold context + amendment C)
    for d in days:
        T, meta = ls.session_labels(d, flow_dir, out_dir)
        metas[d] = meta
        if T is None:
            unusable.append(d)
            continue
        tables[d] = T
        inputs[d] = ls.session_inputs(d, flow_dir, out_dir)
    ctx = ol.causal_context(tables)
    scored = [d for d in days if d in inputs]
    counted_all = [d for d in scored if metas[d]["full"]]
    counted = [d for d in counted_all if d >= FIRST_DAY]
    rep: Dict = {"protocol": PROTOCOL, "generated_at": started.isoformat(timespec="seconds"),
                 "frozen_sha256": man["sha256"], "first_day": FIRST_DAY, "counted_sessions": counted,
                 "partial_sessions": [d for d in scored if d >= FIRST_DAY and d not in counted],
                 "unusable_sessions": [d for d in unusable if d >= FIRST_DAY]}
    # amendment C: Part AE's own pipeline condition at dated charges, on Part AE's counted sessions
    ae_counted = [d for d in counted_all if d >= ls.FIRST_TEST_DAY]
    if ae_counted:
        T_ae, _ = _trades_for(ae_counted, tables, metas, inputs, ctx, lgb)
        rep["amendment_c_part_ae"] = {"sessions": ae_counted, "pipeline_dated_charges": summary(T_ae),
                                      "pipeline_legacy": summary(T_ae, "net_legacy"),
                                      "note": "A Part AE PASS counts only if pipeline_dated_charges.mean_net > 0"}
    if counted:
        T, det = _trades_for(counted, tables, metas, inputs, ctx, lgb)
        rep["running"] = evaluate(T, det)
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        T.to_csv(out / "trades_running.csv", index=False)
    looks: Dict[str, str] = {}
    Path(report_dir).mkdir(parents=True, exist_ok=True)
    for look in LOOKS:
        path = Path(report_dir) / f"look{look}_report.json"
        if path.exists():
            looks[str(look)] = json.loads(path.read_text(encoding="utf-8"))["verdict"]
            continue
        if looks and "PASS" in looks.values():
            break
        if len(counted) >= look:
            T, det = _trades_for(counted[:look], tables, metas, inputs, ctx, lgb)
            ev = evaluate(T, det)
            verdict, checks = look_verdict(look, ev)
            body = {"protocol": PROTOCOL, "look": look, "generated_at": started.isoformat(timespec="seconds"),
                    "sessions": counted[:look], "frozen_sha256": man["sha256"], "verdict": verdict, "checks": checks,
                    **ev}
            path.write_text(json.dumps(ol._clean(body), indent=2), encoding="utf-8")
            looks[str(look)] = verdict
    rep["looks"] = looks
    rep["status"] = ("PASS" if "PASS" in looks.values() else
                     "FAIL" if looks.get(str(LOOKS[-1])) == "FAIL" else "RUNNING")
    ls.load_frozen(model_dir)                    # the frozen files are still exactly as frozen
    rep["seconds"] = round((datetime.now() - started).total_seconds(), 1)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "running.json").write_text(json.dumps(ol._clean(rep), indent=2), encoding="utf-8")
    return rep


def status(out_dir: Path = OUT_DIR) -> Optional[Dict]:
    p = Path(out_dir) / "running.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _market_hours(now: datetime) -> bool:
    return now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45"


def main(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "score":
        if _market_hours(datetime.now()):
            print("Refused: Part BE scores after 15:45 on weekdays (or at the weekend).")
            return 2
        rep = score()
    elif cmd == "status":
        rep = status()
        if rep is None:
            print("Not scored yet. After 15:45: python -m ml_pipeline.ae_money score")
            return 0
    else:
        print(__doc__)
        return 1
    r = rep.get("running", {}).get("primary")
    print(f"Part BE status: {rep['status']}  looks {rep['looks'] or '-'}  counted {len(rep['counted_sessions'])}"
          f" of {LOOKS} (from {FIRST_DAY})")
    print(f"  running: {r if r else 'no counted session yet'}")
    if "amendment_c_part_ae" in rep:
        a = rep["amendment_c_part_ae"]
        print(f"  amendment C (Part AE pipeline at 0.15 % STT, {len(a['sessions'])} sessions): "
              f"{a['pipeline_dated_charges']}  legacy {a['pipeline_legacy']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
