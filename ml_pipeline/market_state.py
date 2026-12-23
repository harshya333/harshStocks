"""
Market State Engine (V13)
=========================
Vectorised, causal (closed-candle) classification used by BOTH the live
decision engine and the backtests, so what is validated is what runs live.

1. movement_stages(feats, candles) -> per bar, per direction:
     EARLY        first impulse out of a tight box, not yet extended
     CONFIRMED    the bar after an EARLY bar holds above/below the breakout level
     FALSE_BREAK  pierced the box but closed back inside, or an EARLY move failed next bar
     EXHAUSTION   long extended run + overbought/oversold + momentum stalling
     REVERSAL     exhaustion in the last 3 bars, then a decisive opposite bar
2. intraday_regime(feats) -> TREND_UP / TREND_DOWN / RANGE / HIGH_VOL / LOW_VOL
   (event-driven / risk-on-off come from market_context.py at run time)

Every threshold here was fixed on the FIRST half of the history and checked on
the SECOND half (see ml_pipeline/research_v13.py and docs/V13_REPORT.md).
"""

from typing import Dict
import numpy as np
import pandas as pd

# ── thresholds (chosen on first-half data only) ───────────────────────────────
BOX_MAX_ATR      = 2.5   # prior 6-bar range must be < 2.5 ATR to count as a "box"
IMPULSE_ATR      = 0.5   # breakout bar body/close move >= 0.5 ATR
CLOSE_POS_MIN    = 0.6   # close in top 40% of the bar (bull) / bottom 40% (bear)
FRESH_RUN_MAX    = 1.8   # not more than 1.8 ATR off the 30-min low/high already
CONFIRM_RUN_MAX  = 2.2
EXHAUST_RUN      = 3.0   # >= 3 ATR off the 1-hour low/high
EXHAUST_RSI_HI   = 70
EXHAUST_RSI_LO   = 30
REL_VOL_STRONG   = 1.2

STAGES = ("EARLY", "CONFIRMED", "FALSE_BREAK", "EXHAUSTION", "REVERSAL")


def _num(f: pd.DataFrame, col: str, default: float = np.nan) -> pd.Series:
    return f[col].astype(float) if col in f.columns else pd.Series(default, index=f.index)


def movement_stages(feats: pd.DataFrame, candles: pd.DataFrame) -> pd.DataFrame:
    """Return boolean columns <STAGE>_UP / <STAGE>_DN aligned to feats.index."""
    c = candles.reindex(feats.index)
    close, high, low = c["close"].astype(float), c["high"].astype(float), c["low"].astype(float)
    atr = _num(feats, "atr_14").replace(0, np.nan)

    box_hi = high.shift(1).rolling(6, min_periods=3).max()
    box_lo = low.shift(1).rolling(6, min_periods=3).min()
    box_rng = (box_hi - box_lo) / atr
    compressed = box_rng < BOX_MAX_ATR

    ret1 = _num(feats, "ret1_atr", 0.0)
    cpos = _num(feats, "close_position", 0.5)
    run_up6, run_dn6 = _num(feats, "run_up_atr_6", 0.0), _num(feats, "run_dn_atr_6", 0.0)
    run_up12, run_dn12 = _num(feats, "run_up_atr_12", 0.0), _num(feats, "run_dn_atr_12", 0.0)
    rsi = _num(feats, "rsi_14", 50.0)
    uw, lw = _num(feats, "upper_wick_ratio", 0.0), _num(feats, "lower_wick_ratio", 0.0)
    same_day = pd.to_datetime(c.index.to_series() if "timestamp" not in c else c["timestamp"]).dt.date
    new_day = same_day != same_day.shift(1)

    early_up = (close > box_hi) & compressed & (ret1 >= IMPULSE_ATR) & (cpos >= CLOSE_POS_MIN) & (run_up6 <= FRESH_RUN_MAX)
    early_dn = (close < box_lo) & compressed & (ret1 <= -IMPULSE_ATR) & (cpos <= 1 - CLOSE_POS_MIN) & (run_dn6 <= FRESH_RUN_MAX)
    early_up &= ~new_day
    early_dn &= ~new_day

    prev_early_up = early_up.shift(1, fill_value=False)
    prev_early_dn = early_dn.shift(1, fill_value=False)
    prev_box_hi, prev_box_lo = box_hi.shift(1), box_lo.shift(1)
    confirmed_up = prev_early_up & (close > prev_box_hi) & (close >= close.shift(1)) & (run_up6 <= CONFIRM_RUN_MAX)
    confirmed_dn = prev_early_dn & (close < prev_box_lo) & (close <= close.shift(1)) & (run_dn6 <= CONFIRM_RUN_MAX)

    false_up = ((high > box_hi) & (close <= box_hi) & (uw >= 0.4)) | (prev_early_up & (close < prev_box_hi))
    false_dn = ((low < box_lo) & (close >= box_lo) & (lw >= 0.4)) | (prev_early_dn & (close > prev_box_lo))

    exhaust_up = (run_up12 >= EXHAUST_RUN) & (rsi >= EXHAUST_RSI_HI) & ((ret1 < 0.2) | (uw > 0.4))
    exhaust_dn = (run_dn12 >= EXHAUST_RUN) & (rsi <= EXHAUST_RSI_LO) & ((ret1 > -0.2) | (lw > 0.4))

    recent_ex_up = exhaust_up.rolling(3, min_periods=1).max().shift(1, fill_value=0).astype(bool)
    recent_ex_dn = exhaust_dn.rolling(3, min_periods=1).max().shift(1, fill_value=0).astype(bool)
    reversal_dn = recent_ex_up & (ret1 <= -0.5) & (close < low.shift(1))     # top reversal -> bearish
    reversal_up = recent_ex_dn & (ret1 >= 0.5) & (close > high.shift(1))     # bottom reversal -> bullish

    out = pd.DataFrame({
        "EARLY_UP": early_up, "EARLY_DN": early_dn,
        "CONFIRMED_UP": confirmed_up, "CONFIRMED_DN": confirmed_dn,
        "FALSE_BREAK_UP": false_up, "FALSE_BREAK_DN": false_dn,
        "EXHAUSTION_UP": exhaust_up, "EXHAUSTION_DN": exhaust_dn,
        "REVERSAL_UP": reversal_up, "REVERSAL_DN": reversal_dn,
    }, index=feats.index).fillna(False).astype(bool)
    out["box_hi"], out["box_lo"] = box_hi, box_lo
    return out


def intraday_regime(feats: pd.DataFrame) -> pd.Series:
    """Per-bar intraday regime from price action only (causal)."""
    slope = _num(feats, "ema45_slope_atr", 0.0)
    adx = _num(feats, "adx_14", 20.0)
    atr_pct = _num(feats, "atr_pct", 0.05)
    atr_rank = atr_pct.rolling(375 * 5, min_periods=300).rank(pct=True)   # vs last ~5 sessions
    reg = pd.Series("RANGE", index=feats.index, dtype=object)
    reg[(atr_rank <= 0.2)] = "LOW_VOL"
    reg[(slope > 0.35) & (adx > 20)] = "TREND_UP"
    reg[(slope < -0.35) & (adx > 20)] = "TREND_DOWN"
    reg[(atr_rank >= 0.9)] = "HIGH_VOL"
    return reg


def stage_of_last_bar(stages: pd.DataFrame) -> Dict[str, str]:
    """Strongest stage per direction on the last bar (priority order)."""
    last = stages.iloc[-1]
    res = {}
    for d in ("UP", "DN"):
        res[d] = next((s for s in ("REVERSAL", "CONFIRMED", "EARLY", "FALSE_BREAK", "EXHAUSTION") if bool(last[f"{s}_{d}"])), "NONE")
    return res
