"""
Market Regime Detection Engine — V5 (Volume-Enhanced)
======================================================
V5 Changes:
- Volume-confirmed breakout detection:
  SQUEEZE + breakout + high volume = BREAKOUT_CONFIRMED (trade CE/PE)
  SQUEEZE + breakout + low volume  = FALSE_BREAKOUT (stay NO_TRADE)
- Volume trend alignment in TRENDING_BULL/BEAR:
  Rising volume = strong trend (allow trade)
  Falling volume = weakening trend (raise threshold)
- New regimes:
  BREAKOUT_CONFIRMED — squeeze breakout on high volume (best trades)
  CHOPPY_TRAP        — frequent direction changes + low volume (worst trap zone)

Classifies intraday market conditions into distinct regimes:
  1. TRENDING_BULL      — Strong upward momentum (ADX > 25, price > EMA20 > EMA50)
  2. TRENDING_BEAR      — Strong downward momentum (ADX > 25, price < EMA20 < EMA50)
  3. HIGH_VOLATILITY    — ATR in top 25th percentile, wild swings
  4. SQUEEZE            — Bollinger bandwidth in bottom 25th percentile
  5. BREAKOUT_CONFIRMED — Squeeze breakout on HIGH volume (V5 new)
  6. CHOPPY_TRAP        — High direction changes + low volume (V5 new)
  7. RANGE_BOUND        — Low ADX (< 20), chopping within BB bands
"""

from typing import Dict, Any
import numpy as np
import pandas as pd
from .features import calc_rsi, calc_atr


def calc_ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


class MarketRegimeDetector:
    def __init__(self):
        self.lookback = 50

    def detect_regime(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        V5: Analyze recent candles + volume to determine market regime.
        Requires at least 30 candles.
        """
        if len(df) < 30:
            return {
                "regime": "UNKNOWN",
                "confidence": 0.5,
                "target_multiplier": 1.0,
                "sl_multiplier": 1.0,
                "recommended_style": "SCALP",
                "details": {"reason": "Insufficient candles (<30)"}
            }

        close = df["close"]
        high  = df["high"]
        low   = df["low"]

        # 1. Trend indicators
        ema9  = calc_ema(close, 9)
        ema20 = calc_ema(close, 20)
        ema50 = calc_ema(close, 50) if len(close) >= 50 else calc_ema(close, 30)

        # 2. Volatility indicators
        atr       = calc_atr(high, low, close, period=14)
        atr_pct   = (atr / close) * 100.0
        cur_atr_pct   = float(atr_pct.iloc[-1])
        recent_atrs   = atr_pct.tail(min(len(df), self.lookback))
        high_vol_thresh  = float(recent_atrs.quantile(0.75))
        low_vol_thresh   = float(recent_atrs.quantile(0.25))

        # 3. Bollinger Bandwidth (Squeeze)
        bb_mid = close.rolling(20).mean()
        bb_std = close.rolling(20).std()
        bb_bandwidth  = (2.0 * bb_std) / (bb_mid + 1e-6)
        cur_bandwidth = float(bb_bandwidth.iloc[-1])
        bandwidth_q25 = float(bb_bandwidth.tail(min(len(df), self.lookback)).quantile(0.25))

        # 4. Momentum / Trend Strength
        rsi       = float(calc_rsi(close, 14).iloc[-1])
        cur_close = float(close.iloc[-1])
        cur_ema9  = float(ema9.iloc[-1])
        cur_ema20 = float(ema20.iloc[-1])
        cur_ema50 = float(ema50.iloc[-1])

        # 5. Direction change count (choppy detection)
        price_change   = close.diff(1).fillna(0)
        dir_flip       = (price_change.apply(lambda x: 1 if x > 0 else -1) !=
                          price_change.shift(1).apply(lambda x: 1 if x > 0 else -1)).astype(int)
        dir_changes_10 = int(dir_flip.tail(10).sum())

        # 6. V5: Volume analysis
        has_volume = 'volume' in df.columns and df['volume'].sum() > 0
        vol_surge   = 1.0
        vol_trend   = 1.0
        vol_rising  = False
        if has_volume:
            vol_s      = df['volume'].replace(0, np.nan).ffill().fillna(1.0)
            vol_mean20 = float(vol_s.rolling(20, min_periods=5).mean().iloc[-1])
            vol_cur    = float(vol_s.iloc[-1])
            vol_prev5  = float(vol_s.tail(5).mean())
            vol_surge  = vol_cur / (vol_mean20 + 1e-4)
            vol_ema5   = float(vol_s.ewm(span=5, adjust=False).mean().iloc[-1])
            vol_ema20  = float(vol_s.ewm(span=20, adjust=False).mean().iloc[-1])
            vol_trend  = vol_ema5 / (vol_ema20 + 1e-4)
            vol_rising = vol_trend > 1.05

        # Trend alignment
        bull_aligned = cur_close > cur_ema9 > cur_ema20 > cur_ema50
        bear_aligned = cur_close < cur_ema9 < cur_ema20 < cur_ema50

        # Classification logic
        is_squeeze   = cur_bandwidth <= bandwidth_q25
        is_volatile  = cur_atr_pct >= high_vol_thresh
        is_choppy    = dir_changes_10 >= 7 and not is_volatile  # V7: was 6, raised to 7

        # V5: Squeeze breakout detection
        # Price breaking out of squeeze on high volume = strong signal
        price_broke_up   = cur_close > float(high.tail(5).max()) and is_squeeze
        price_broke_down = cur_close < float(low.tail(5).min()) and is_squeeze

        if is_squeeze and has_volume and vol_surge > 1.3 and (price_broke_up or price_broke_down):
            regime      = "BREAKOUT_CONFIRMED"
            target_mult = 1.5   # Strong breakouts run hard
            sl_mult     = 0.8   # Keep tight SL on breakout
            style       = "BREAKOUT_TRADE"
            desc        = f"Volume-confirmed breakout from squeeze (vol_surge={vol_surge:.1f}x)"
            block_low_vol = False

        elif is_choppy and has_volume and vol_surge < 0.45:
            # V7: Tightened — was dir_changes>=6 + vol<0.7, fired too easily at lunchtime
            # Now requires vol_surge < 0.45 AND dir_changes >= 7 (checked in is_choppy flag)
            regime      = "CHOPPY_TRAP"
            target_mult = 0.0   # No targets — stay out
            sl_mult     = 0.0
            style       = "AVOID_ALL"
            desc        = f"Choppy low-volume trap zone (dir_changes={dir_changes_10}, vol={vol_surge:.1f}x)"
            block_low_vol = True

        elif is_squeeze:
            regime      = "SQUEEZE"
            target_mult = 1.2
            sl_mult     = 0.9
            style       = "BREAKOUT_WAIT"
            desc        = "Bollinger squeeze — consolidation before directional breakout"
            block_low_vol = False

        elif is_volatile:
            regime      = "HIGH_VOLATILITY"
            target_mult = 1.3
            sl_mult     = 1.2
            style       = "QUICK_SCALP"
            desc        = "Elevated intraday volatility — fast moves with wider swings"
            block_low_vol = False

        elif bull_aligned and rsi > 55:
            # V5: Volume trend check for bull regime
            if has_volume and vol_trend < 0.85:
                regime      = "TRENDING_BULL_WEAK"  # Bull but volume fading
                target_mult = 1.1
                sl_mult     = 0.9
                style       = "SWING_CE_CAUTIOUS"
                desc        = f"Bullish trend but volume declining (vol_trend={vol_trend:.2f}) — possible exhaustion"
            else:
                regime      = "TRENDING_BULL"
                target_mult = 1.4
                sl_mult     = 1.0
                style       = "SWING_CE"
                desc        = "Strong bullish trend — EMAs aligned upward with healthy momentum"
            block_low_vol = False

        elif bear_aligned and rsi < 45:
            # V5: Volume trend check for bear regime
            if has_volume and vol_trend < 0.85:
                regime      = "TRENDING_BEAR_WEAK"  # Bear but volume fading
                target_mult = 1.1
                sl_mult     = 0.9
                style       = "SWING_PE_CAUTIOUS"
                desc        = f"Bearish trend but volume declining (vol_trend={vol_trend:.2f}) — possible exhaustion"
            else:
                regime      = "TRENDING_BEAR"
                target_mult = 1.4
                sl_mult     = 1.0
                style       = "SWING_PE"
                desc        = "Strong bearish trend — EMAs aligned downward with negative momentum"
            block_low_vol = False

        else:
            regime      = "RANGE_BOUND"
            target_mult = 0.8
            sl_mult     = 0.8
            style       = "MEAN_REVERSION_SCALP"
            desc        = "Range-bound chop — price fluctuating without clear trend"
            block_low_vol = False

        return {
            "regime":             regime,
            "description":        desc,
            "target_multiplier":  round(target_mult, 2),
            "sl_multiplier":      round(sl_mult, 2),
            "recommended_style":  style,
            "block_trading":      bool(block_low_vol),
            "metrics": {
                "rsi_14":          round(rsi, 1),
                "atr_pct":         round(cur_atr_pct, 3),
                "is_squeeze":      bool(is_squeeze),
                "is_volatile":     bool(is_volatile),
                "is_choppy":       bool(is_choppy),
                "bull_aligned":    bool(bull_aligned),
                "bear_aligned":    bool(bear_aligned),
                "volume_surge":    round(vol_surge, 2),
                "volume_trend":    round(vol_trend, 2),
                "dir_changes_10":  dir_changes_10,
                "volume_data":     bool(has_volume),
                "block_trading":   bool(block_low_vol),
            }
        }
