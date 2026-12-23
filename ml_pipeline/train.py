"""
V12 Trainer — honest walk-forward validation for momentum-START signals
=======================================================================
1. Labels  : momentum-start labels (labeler.py): next-bar-open entry, ATR barriers.
2. Features: leak-free, causal (features.py). Compact set (model.py).
3. Walk-forward by TRADING DAY: train on all earlier days, predict the next
   block of days. Labels never cross a session, so no purge leak.
4. Thresholds are chosen on the first part of the out-of-sample period
   ("selection") and judged on a later, untouched part ("holdout").
5. The simulation applies the SAME live gates as inference (late-entry guard,
   trap score), one trade at a time, and subtracts realistic costs.
6. The model is marked validated only if the holdout is profitable after costs.
   Unvalidated models still load, but live signals are flagged "UNVALIDATED"
   and are blocked entirely when PAPER_TRADING_MODE is False.

Run:  python -m ml_pipeline.train
"""

import json
import logging
import contextlib
import io
from typing import Dict, Any, Tuple

import numpy as np
import pandas as pd
import cloudpickle
from sklearn.metrics import roc_auc_score

from .config import (
    MODELS_DIR, LOT_SIZE_NIFTY, COST_INDEX_PTS, LABEL_HORIZON_BARS,
    LABEL_TARGET_ATR, LABEL_STOP_ATR,
)
from .db_manager import load_candles_with_futures_volume
from .features import build_features
from .labeler import generate_triple_barrier_labels
from .model import MomentumStartModel, FEATURES, MODEL_VERSION
from .signal_gates import passes_gates

logger = logging.getLogger("Trainer")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

N_TEST_BLOCKS      = 5
MIN_TRAIN_FRACTION = 0.35
SELECTION_FRACTION = 0.6      # first 60% of OOS days pick thresholds, last 40% = holdout
THRESH_GRID        = np.round(np.arange(0.30, 0.701, 0.025), 3)
GATE_MIN_TRADES    = 20
GATE_MIN_PF        = 1.15
DELTA              = 0.5      # ATM option ~ 0.5 x index move


# ─── Walk-forward out-of-sample predictions ──────────────────────────────────

def walk_forward_oos(X: pd.DataFrame, y: pd.Series, meta: pd.DataFrame, days: np.ndarray) -> pd.DataFrame:
    valid = (meta["status"] != "skip").to_numpy()
    uniq = sorted(set(days))
    n_train0 = max(15, int(len(uniq) * MIN_TRAIN_FRACTION))
    blocks = np.array_split(np.array(uniq[n_train0:], dtype=object), N_TEST_BLOCKS)
    parts = []
    for b, block in enumerate(blocks, 1):
        if len(block) == 0:
            continue
        tr = (days < block[0]) & valid
        te = np.isin(days, block) & valid
        m = MomentumStartModel().fit(X[tr], y[tr], sample_weight=meta["sample_weight"].to_numpy()[tr])
        p = m.predict_proba(X[te])
        o = pd.DataFrame(p, columns=["p0", "p1", "p2"], index=X.index[te])
        o["block"] = b
        parts.append(o)
        logger.info("WF block %d: train days<%s (%d rows) -> test %d days (%d rows)",
                    b, block[0], int(tr.sum()), len(block), int(te.sum()))
    oos = pd.concat(parts)
    oos["y"] = y.loc[oos.index]
    oos["ret_ce"] = meta.loc[oos.index, "ret_ce_pts"]
    oos["ret_pe"] = meta.loc[oos.index, "ret_pe_pts"]
    oos["day"] = days[X.index.get_indexer(oos.index)]
    oos["pos"] = X.index.get_indexer(oos.index)
    # live-gate verdicts for both directions (same function inference uses)
    feat_rows = X.loc[oos.index]
    oos["gate_ce"] = [passes_gates(r, "BUY_CE")[0] for _, r in feat_rows.iterrows()]
    oos["gate_pe"] = [passes_gates(r, "BUY_PE")[0] for _, r in feat_rows.iterrows()]
    oos["run_up"] = feat_rows["run_up_atr_6"].to_numpy()
    oos["run_dn"] = feat_rows["run_dn_atr_6"].to_numpy()
    return oos


# ─── Trade simulation (one position at a time) ───────────────────────────────

def simulate(oos: pd.DataFrame, th_ce: float, th_pe: float, use_gates: bool = True,
             sides=("CE", "PE")) -> Dict[str, Any]:
    trades = []
    busy_until = -1
    for _, r in oos.sort_values("pos").iterrows():
        if r["pos"] <= busy_until:
            continue
        sig = None
        if "CE" in sides and r["p1"] >= th_ce and r["p1"] > r["p2"] and (not use_gates or r["gate_ce"]):
            sig = "CE"
        elif "PE" in sides and r["p2"] >= th_pe and r["p2"] > r["p1"] and (not use_gates or r["gate_pe"]):
            sig = "PE"
        if sig is None:
            continue
        ret = r["ret_ce"] if sig == "CE" else r["ret_pe"]
        if not np.isfinite(ret):
            continue
        trades.append({"side": sig, "net_pts": float(ret) - COST_INDEX_PTS, "day": r["day"],
                       "win": bool(r["y"] == (1 if sig == "CE" else 2)),
                       "run": float(r["run_up"] if sig == "CE" else r["run_dn"])})
        busy_until = r["pos"] + LABEL_HORIZON_BARS
    return _stats(pd.DataFrame(trades))


def _stats(t: pd.DataFrame) -> Dict[str, Any]:
    if t.empty:
        return {"n": 0, "n_ce": 0, "n_pe": 0, "win_rate": 0.0, "avg_net_pts": 0.0,
                "total_net_pts": 0.0, "profit_factor": 0.0, "max_dd_pts": 0.0,
                "median_run_atr_at_entry": None, "trades_per_day": 0.0}
    r = t["net_pts"]
    eq = r.cumsum()
    gross_win, gross_loss = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": int(len(t)), "n_ce": int((t.side == "CE").sum()), "n_pe": int((t.side == "PE").sum()),
        "win_rate": round(float((r > 0).mean()), 3),
        "target_hit_rate": round(float(t["win"].mean()), 3),
        "avg_net_pts": round(float(r.mean()), 2),
        "total_net_pts": round(float(r.sum()), 1),
        "profit_factor": round(float(gross_win / gross_loss), 2) if gross_loss > 0 else 99.0,
        "max_dd_pts": round(float((eq.cummax() - eq).max()), 1),
        "median_run_atr_at_entry": round(float(t["run"].median()), 2),
        "trades_per_day": round(len(t) / max(t["day"].nunique(), 1), 2),
    }


def choose_thresholds(sel: pd.DataFrame) -> Tuple[float, float]:
    best = {}
    for side, col in (("CE", "p1"), ("PE", "p2")):
        best_t, best_score = THRESH_GRID[-1], -np.inf
        for t in THRESH_GRID:
            st = simulate(sel, t, t, use_gates=True, sides=(side,))
            if st["n"] < 8:
                continue
            # prefer total profit, lightly penalise tiny samples
            score = st["total_net_pts"] - 2.0 * max(0, 15 - st["n"])
            if score > best_score:
                best_t, best_score = t, score
        best[side] = float(best_t)
    return best["CE"], best["PE"]


def _pts_to_rs(pts: float) -> float:
    return round(pts * DELTA * LOT_SIZE_NIFTY, 0)


# ─── Main ────────────────────────────────────────────────────────────────────

def train_and_save_production_model(symbol: str = "NIFTY", **_ignored) -> MomentumStartModel:
    df = load_candles_with_futures_volume(symbol=symbol, timeframe="FIVE_MINUTE")
    if df.empty or len(df) < 1500:
        raise ValueError(f"Need 1500+ real 5-min candles, got {len(df)}. Run: python -m ml_pipeline.data_collector --days 180")
    df = df.reset_index(drop=True)

    X = build_features(df)
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        y, meta = generate_triple_barrier_labels(df)
    logger.info(buf.getvalue().strip())
    days = pd.to_datetime(df["timestamp"]).dt.date.to_numpy()

    logger.info("V12 training: %d candles, %d days, %d features", len(df), len(set(days)), len(FEATURES))
    oos = walk_forward_oos(X, y, meta, days)

    auc_ce = roc_auc_score(oos["y"] == 1, oos["p1"]) if (oos["y"] == 1).any() else 0.5
    auc_pe = roc_auc_score(oos["y"] == 2, oos["p2"]) if (oos["y"] == 2).any() else 0.5

    oos_days = sorted(oos["day"].unique())
    cut = oos_days[int(len(oos_days) * SELECTION_FRACTION)]
    sel, hold = oos[oos["day"] < cut], oos[oos["day"] >= cut]
    th_ce, th_pe = choose_thresholds(sel)

    sel_stats   = simulate(sel, th_ce, th_pe, use_gates=True)
    hold_stats  = simulate(hold, th_ce, th_pe, use_gates=True)
    hold_nogate = simulate(hold, th_ce, th_pe, use_gates=False)
    all_stats   = simulate(oos, th_ce, th_pe, use_gates=True)
    # reference: trading EVERY eligible bar at random direction-agnostic = what "no skill" costs
    baseline = simulate(oos.assign(p1=1.0, p2=0.0), 0.0, 1.1, use_gates=False, sides=("CE",))

    validated = (
        hold_stats["n"] >= GATE_MIN_TRADES
        and hold_stats["avg_net_pts"] > 0
        and hold_stats["profit_factor"] >= GATE_MIN_PF
        and sel_stats["avg_net_pts"] > 0
    )
    reasons = []
    if hold_stats["n"] < GATE_MIN_TRADES: reasons.append(f"holdout trades {hold_stats['n']} < {GATE_MIN_TRADES}")
    if hold_stats["avg_net_pts"] <= 0:     reasons.append(f"holdout avg {hold_stats['avg_net_pts']} pts/trade <= 0 after costs")
    if hold_stats["profit_factor"] < GATE_MIN_PF: reasons.append(f"holdout PF {hold_stats['profit_factor']} < {GATE_MIN_PF}")
    if sel_stats["avg_net_pts"] <= 0:      reasons.append("selection period not profitable")

    # Final model on ALL labelled data
    valid = (meta["status"] != "skip").to_numpy()
    model = MomentumStartModel().fit(X[valid], y[valid], sample_weight=meta["sample_weight"].to_numpy()[valid])
    model.class_precision_thresholds = {1: th_ce, 2: th_pe}
    model.validated = bool(validated)

    lab = y[valid].value_counts().to_dict()
    report = {
        "model_version": MODEL_VERSION,
        "validated": bool(validated),
        "gate_reasons": reasons or ["passed"],
        "n_candles": int(len(df)), "n_days": int(len(set(days))),
        "label_rule": f"next-bar-open entry; +{LABEL_TARGET_ATR} ATR before -{LABEL_STOP_ATR} ATR within {LABEL_HORIZON_BARS} bars",
        "label_dist": {"no_trade": int(lab.get(0, 0)), "ce_start": int(lab.get(1, 0)), "pe_start": int(lab.get(2, 0)),
                       "traps": int((meta["status"] == "trap").sum())},
        "oos_auc_ce": round(float(auc_ce), 3), "oos_auc_pe": round(float(auc_pe), 3),
        "thresholds": {"1": th_ce, "2": th_pe},
        "cost_index_pts": COST_INDEX_PTS,
        "selection": sel_stats, "holdout": hold_stats,
        "holdout_without_live_gates": hold_nogate,
        "all_oos": all_stats, "baseline_every_bar_ce": baseline,
        "holdout_period": f"{cut} .. {oos_days[-1]}",
    }
    model.report = report
    model.backtest_result = {   # legacy keys (pipeline_runner / UI)
        "total_trades": hold_stats["n"], "win_rate": hold_stats["win_rate"] * 100,
        "profit_factor": hold_stats["profit_factor"],
        "net_pnl_rs": _pts_to_rs(hold_stats["total_net_pts"]),
        "max_drawdown_rs": _pts_to_rs(hold_stats["max_dd_pts"]),
        "sharpe_ratio": 0.0, "meets_deployment_gate": bool(validated),
        "gate_reason": "; ".join(reasons) or "passed",
    }

    path = MODELS_DIR / f"{symbol.lower()}_ensemble_model.pkl"
    with open(path, "wb") as f:
        cloudpickle.dump(model, f)
    model.feature_importance().to_json(MODELS_DIR / f"{symbol.lower()}_feature_importance.json", orient="records", indent=2)

    hp = hold_stats
    metrics = {
        **report,
        # keys the dashboard already reads
        "mean_precision_ce": hp["target_hit_rate"] if hp["n_ce"] else 0.0,
        "mean_precision_pe": hp["target_hit_rate"] if hp["n_pe"] else 0.0,
        "n_features": len(FEATURES), "selected_features": FEATURES, "n_models": len(model.models),
        "catboost": False,
        "backtest": model.backtest_result,
    }
    with open(MODELS_DIR / f"{symbol.lower()}_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2, default=str)

    logger.info("=" * 70)
    logger.info("OOS AUC  CE=%.3f  PE=%.3f   (0.50 = no skill)", auc_ce, auc_pe)
    logger.info("Thresholds CE=%.3f PE=%.3f (chosen on selection period)", th_ce, th_pe)
    logger.info("Selection: %s", sel_stats)
    logger.info("HOLDOUT  : %s", hold_stats)
    logger.info("Holdout w/o gates: n=%d avg=%.2f", hold_nogate["n"], hold_nogate["avg_net_pts"])
    logger.info("VALIDATED: %s %s", validated, "" if validated else f"({'; '.join(reasons)})")
    logger.info("Saved %s", path)
    logger.info("=" * 70)
    return model


# Backward-compatible names
AccurateOptionsEnsemble = MomentumStartModel
OptionsModelEnsemble = MomentumStartModel

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="NIFTY")
    ap.add_argument("--optuna", action="store_true")   # accepted, unused (overfits on this data size)
    ap.add_argument("--trials", type=int, default=0)
    a = ap.parse_args()
    train_and_save_production_model(symbol=a.symbol)
