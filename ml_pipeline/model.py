"""
MomentumStartModel (V12)
========================
Small, regularised LightGBM bag (3 seeds) predicting
  P(no move), P(bullish move starts next bar), P(bearish move starts next bar).

Deliberately compact: with a few thousand bars, 120+ features overfit badly
(measured: out-of-sample AUC fell from ~0.53 to ~0.50 with the full set).
"""

from typing import Dict, List, Any
import numpy as np
import pandas as pd
import lightgbm as lgb

MODEL_VERSION = "v12-momentum-start"

FEATURES: List[str] = [
    # how far the move has already gone (exhaustion vs start)
    "run_up_atr_6", "run_dn_atr_6", "run_up_atr_12", "run_dn_atr_12",
    "bars_since_low_12", "bars_since_high_12",
    # leaving a tight box / opening range
    "box_range_atr", "box_break_up", "box_break_dn", "or_break_up_atr", "or_break_dn_atr",
    "compression_ratio_5bar", "bb_expansion_rate",
    # trend context & impulse
    "ext_ema20_atr", "ema20_slope_atr", "ema45_slope_atr",
    "ret1_atr", "ret3_atr", "ret12_atr", "body_vs_avg10", "close_position",
    "rsi_14", "adx_14", "di_diff",
    # day context
    "day_range_pos", "day_range_atr", "gap_atr", "dist_prev_close_atr", "minutes_since_open", "dte",
    # participation (NIFTY futures volume / OI)
    "volume_surge_ratio", "volume_trend_ema", "vol_x_box_break", "price_vs_vwap", "vwap_slope_5bar",
    "cum_vol_delta_10", "oi_change_pct",
    # trap evidence
    "upper_wick_ratio", "lower_wick_ratio", "wick_rejection_ratio_5bar",
    "direction_changes_10bar", "false_breakout_count_10bar",
    "atr_pct",
]

LGB_PARAMS: Dict[str, Any] = dict(
    n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=60,
    subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
    verbosity=-1, n_jobs=-1,
)


class MomentumStartModel:
    def __init__(self, features: List[str] = None, seeds=(11, 22, 33)):
        self.features = list(features or FEATURES)
        self.selected_features = self.features          # name used elsewhere
        self.seeds = seeds
        self.models: List[lgb.LGBMClassifier] = []
        self.class_precision_thresholds: Dict[int, float] = {1: 0.45, 2: 0.45}
        self.validated: bool = False
        self.report: Dict[str, Any] = {}
        self.version = MODEL_VERSION
        self.classes_ = np.array([0, 1, 2])

    def fit(self, X: pd.DataFrame, y: pd.Series, sample_weight=None):
        self.models = []
        for s in self.seeds:
            m = lgb.LGBMClassifier(**LGB_PARAMS, random_state=s)
            m.fit(X[self.features], y, sample_weight=sample_weight)
            self.models.append(m)
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        Xf = X.reindex(columns=self.features)            # NaN = unknown (LightGBM handles it)
        out = np.zeros((len(Xf), 3))
        for m in self.models:
            p = m.predict_proba(Xf)
            for i, cls in enumerate(m.classes_):
                out[:, int(cls)] += p[:, i]
        return out / max(len(self.models), 1)

    def feature_importance(self) -> pd.DataFrame:
        imp = np.mean([m.feature_importances_ for m in self.models], axis=0)
        return (pd.DataFrame({"feature": self.features, "importance": imp})
                .sort_values("importance", ascending=False))
