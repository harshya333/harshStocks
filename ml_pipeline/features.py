"""
Production Feature Engineering Engine v5.0 (95+ Features)
==========================================================
V5 Additions (20+ new features for Signal Stability & Trap Detection):
  E. Volume & Liquidity (12 features): VWAP, volume surge, CVD, OI change, divergence
  F. Trap Detection     ( 8 features): false breakout count, wick rejection, direction
                                        changes, bull/bear trap composite scores
  G. Signal Stability   ( 3 features): price_vs_vwap, vwap_slope, cumulative_delta

V4 Features (kept):
  A. Volatility Expansion Predictors (4)
  B. Price Structure / S&R (4)
  C. Volume Quality (REPLACED by E — real volume features)
  D. Momentum Quality (4)

Philosophy: Volume confirms conviction. Traps are caught by wick rejection +
volume divergence + false breakout history. Signal must persist 3+ bars.
"""

import math
from typing import List
import numpy as np
import pandas as pd
from scipy.stats import norm
from .config import RISK_FREE_RATE


# ─── Core Indicator Functions ──────────────────────────────────────────────────

def calc_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Average True Range"""
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False).mean()


def calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI"""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    return 100.0 - (100.0 / (1.0 + rs))


# ─── Black-Scholes Functions ──────────────────────────────────────────────────

def bs_greeks(s: float, k: float, t: float, r: float, sigma: float):
    """Black-Scholes Delta, Gamma, Theta, Vega for ATM options"""
    if t <= 1e-5 or sigma <= 1e-4:
        return 0.5, -0.5, 0.0, 0.0, 0.0
    d1 = (math.log(s / k) + (r + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    delta_ce = norm.cdf(d1)
    delta_pe = delta_ce - 1.0
    gamma = norm.pdf(d1) / (s * sigma * math.sqrt(t))
    vega = (s * norm.pdf(d1) * math.sqrt(t)) / 100.0
    theta_ce = (-(s * norm.pdf(d1) * sigma) / (2.0 * math.sqrt(t)) - r * k * math.exp(-r * t) * norm.cdf(d2)) / 365.0
    return delta_ce, delta_pe, gamma, theta_ce, vega


def bs_price_ce(s: float, k: float, t: float, r: float, sigma: float) -> float:
    if t <= 1e-5:
        return max(0.0, s - k)
    d1 = (math.log(s / k) + (r + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    return s * norm.cdf(d1) - k * math.exp(-r * t) * norm.cdf(d2)


def bs_price_pe(s: float, k: float, t: float, r: float, sigma: float) -> float:
    if t <= 1e-5:
        return max(0.0, k - s)
    d1 = (math.log(s / k) + (r + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    return k * math.exp(-r * t) * norm.cdf(-d2) - s * norm.cdf(-d1)


def solve_implied_volatility(market_price: float, s: float, k: float, t: float, r: float, option_type: str = "CE") -> float:
    """Newton-Raphson + bisection IV solver"""
    if t <= 1e-5 or market_price <= 0:
        return 0.15
    sigma = 0.20
    for _ in range(12):
        price = bs_price_ce(s, k, t, r, sigma) if option_type == "CE" else bs_price_pe(s, k, t, r, sigma)
        diff = price - market_price
        if abs(diff) < 0.05:
            return max(0.05, min(1.5, sigma))
        _, _, _, _, vega = bs_greeks(s, k, t, r, sigma)
        if vega < 1e-4:
            break
        sigma -= diff / (vega * 100.0)
    low_s, high_s = 0.05, 1.5
    for _ in range(15):
        mid = (low_s + high_s) / 2.0
        p = bs_price_ce(s, k, t, r, mid) if option_type == "CE" else bs_price_pe(s, k, t, r, mid)
        if abs(p - market_price) < 0.1:
            return mid
        if p < market_price:
            low_s = mid
        else:
            high_s = mid
    return mid


# ─── Time Features ────────────────────────────────────────────────────────────

def extract_time_features(timestamps: pd.Series) -> pd.DataFrame:
    """Category 5: Time-based features"""
    df_time = pd.DataFrame(index=timestamps.index)
    ts = pd.to_datetime(timestamps)
    open_time = ts.dt.hour * 60 + ts.dt.minute
    df_time['minutes_since_open'] = (open_time - (9 * 60 + 15)).clip(lower=0, upper=375)
    df_time['day_of_week'] = ts.dt.dayofweek
    # NIFTY weekly options expire on TUESDAY (NSE change effective Sep 2025)
    df_time['dte'] = (1 - df_time['day_of_week']) % 7
    df_time['is_expiry_day'] = (df_time['day_of_week'] == 1).astype(int)
    df_time['session_phase'] = 2
    df_time.loc[df_time['minutes_since_open'] <= 45, 'session_phase'] = 1
    df_time.loc[df_time['minutes_since_open'] >= 285, 'session_phase'] = 3
    return df_time


# ─── MAIN FEATURE BUILDER ────────────────────────────────────────────────────

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes 60 features on 5-min OHLCV data.
    Categories:
      1. Price-Based Momentum       (8 features)  - original
      2. Volatility                  (5 features)  - original
      3. Options Greeks & Premiums   (12 features) - original
      4. Oscillators & Trend         (5 features)  - original
      5. Time & Session              (5 features)  - original
      6. Price Action                (5 features)  - original
      7. Micro-Momentum             (8 features)  - NEW
      8. Multi-Timeframe            (4 features)  - NEW
      9. Market Regime Detection    (4 features)  - NEW
     10. Enhanced Patterns          (4 features)  - NEW
    """
    if len(df) < 50:
        return pd.DataFrame()

    df = df.copy()
    close = df['close']
    high = df['high']
    low = df['low']
    open_p = df['open']

    feats = pd.DataFrame(index=df.index)

    # ═══ Category 1: Price-Based Momentum (8 features) ═══════════════════════
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    atr14 = calc_atr(high, low, close, period=14).replace(0, 1e-4)

    feats['ema9_ema20_dist'] = (ema9 - ema20) / atr14
    feats['ema20_ema50_dist'] = (ema20 - ema50) / atr14
    feats['price_vs_ema200'] = (close - ema200) / atr14
    feats['rsi_14'] = calc_rsi(close, 14)
    feats['rsi_7'] = calc_rsi(close, 7)
    feats['rsi_roc'] = feats['rsi_14'].diff(3).fillna(0)

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_sig = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_sig
    feats['macd_hist_atr'] = macd_hist / atr14
    feats['macd_slope'] = macd_hist.diff(1).fillna(0)

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std().replace(0, 1e-4)
    upper_bb = sma20 + 2.0 * std20
    lower_bb = sma20 - 2.0 * std20
    feats['bollinger_b'] = (close - lower_bb) / (upper_bb - lower_bb + 1e-6)

    # ═══ Category 2: Volatility (5 features) ═════════════════════════════════
    feats['atr_14'] = atr14
    feats['atr_pct'] = (atr14 / close) * 100.0
    feats['bb_bandwidth'] = (upper_bb - lower_bb) / (sma20 + 1e-6)
    feats['parkinson_vol'] = np.sqrt((np.log(high / low) ** 2) / (4.0 * np.log(2.0)))
    feats['return_vol_20'] = close.pct_change().rolling(20).std() * np.sqrt(75)

    # ═══ Category 3: Options Greeks & Premiums (12 features) ═════════════════
    atm_strike = (close / 50.0).round() * 50.0
    feats['atm_strike_dist'] = (close - atm_strike) / atr14

    time_feats = extract_time_features(df['timestamp'])
    t_years = ((time_feats['dte'] * 375.0 + (375.0 - time_feats['minutes_since_open'])) / (375.0 * 365.0)).clip(lower=1e-4)

    est_iv = (feats['return_vol_20'].clip(0.08, 0.40)).fillna(0.14)
    feats['atm_iv'] = est_iv * 100.0
    feats['iv_percentile'] = feats['atm_iv'].rolling(50, min_periods=10).apply(
        lambda x: (x.iloc[-1] - x.min()) / (x.max() - x.min() + 1e-6) if len(x) > 0 else 0.5
    )
    feats['iv_roc'] = feats['atm_iv'].diff(5).fillna(0)

    greeks_arr = [
        bs_greeks(s=c, k=k, t=tv, r=RISK_FREE_RATE, sigma=iv)
        for c, k, tv, iv in zip(close, atm_strike, t_years, est_iv)
    ]
    feats['atm_delta_ce'] = [g[0] for g in greeks_arr]
    feats['atm_delta_pe'] = [g[1] for g in greeks_arr]
    feats['atm_gamma'] = [g[2] for g in greeks_arr]
    feats['atm_theta_decay'] = [g[3] for g in greeks_arr]
    feats['atm_vega'] = [g[4] for g in greeks_arr]

    feats['atm_ce_est_premium'] = [bs_price_ce(c, k, tv, RISK_FREE_RATE, iv) for c, k, tv, iv in zip(close, atm_strike, t_years, est_iv)]
    feats['atm_pe_est_premium'] = [bs_price_pe(c, k, tv, RISK_FREE_RATE, iv) for c, k, tv, iv in zip(close, atm_strike, t_years, est_iv)]
    feats['option_rr_ratio'] = feats['atm_ce_est_premium'] / (feats['atm_pe_est_premium'] + 1e-3)

    # ═══ Category 4: Oscillators & Trend Strength (5 features) ═══════════════
    lowest14 = low.rolling(14).min()
    highest14 = high.rolling(14).max()
    feats['stoch_k'] = ((close - lowest14) / (highest14 - lowest14 + 1e-6)) * 100.0
    feats['stoch_d'] = feats['stoch_k'].rolling(3).mean()
    feats['williams_r'] = ((highest14 - close) / (highest14 - lowest14 + 1e-6)) * -100.0

    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    plus_di = pd.Series(plus_dm, index=df.index).ewm(alpha=1/14).mean() / atr14 * 100.0
    minus_di = pd.Series(minus_dm, index=df.index).ewm(alpha=1/14).mean() / atr14 * 100.0
    feats['di_diff'] = plus_di - minus_di
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-6) * 100.0
    feats['adx_14'] = dx.ewm(alpha=1/14).mean()

    # ═══ Category 5: Time & Session (5 features) ═════════════════════════════
    for col in time_feats.columns:
        feats[col] = time_feats[col]

    # ═══ Category 6: Price Action (5 features) ═══════════════════════════════
    candle_range = (high - low).replace(0, 1e-4)
    feats['candle_body_pct'] = (close - open_p).abs() / candle_range
    feats['upper_wick_ratio'] = (high - np.maximum(close, open_p)) / candle_range
    feats['lower_wick_ratio'] = (np.minimum(close, open_p) - low) / candle_range

    is_green = (close > open_p).astype(int)
    feats['consecutive_momentum'] = is_green.groupby((is_green != is_green.shift()).cumsum()).cumsum()
    is_red = (close < open_p).astype(int)
    feats['consecutive_down'] = is_red.groupby((is_red != is_red.shift()).cumsum()).cumsum()

    # ═══════════════════════════════════════════════════════════════════════════
    # ═══ NEW FEATURES (20 additional for small-move detection) ════════════════
    # ═══════════════════════════════════════════════════════════════════════════

    # ═══ Category 7: Micro-Momentum (8 features) — catches ₹192→₹200 moves ══
    # Close position within candle (0=near low, 1=near high)
    feats['close_position'] = (close - low) / (high - low + 1e-6)

    # Rate of Change at multiple horizons
    feats['roc_3'] = close.pct_change(3) * 100.0
    feats['roc_5'] = close.pct_change(5) * 100.0
    feats['roc_10'] = close.pct_change(10) * 100.0

    # Price acceleration (momentum of momentum)
    feats['price_acceleration'] = feats['roc_3'].diff(2).fillna(0)

    # Breakout above N-bar high / breakdown below N-bar low
    feats['breakout_5bar'] = (close > high.rolling(5).max().shift(1)).astype(float)
    feats['breakdown_5bar'] = (close < low.rolling(5).min().shift(1)).astype(float)

    # Micro-trend strength: sum of last 3 candle directions normalised by ATR
    feats['micro_trend_3bar'] = close.diff(1).rolling(3).sum() / atr14

    # ═══ Category 8: Multi-Timeframe (4 features) — 15-min confirmation ══════
    # Aggregate 5-min candles into 15-min equivalent
    close_15m = close.rolling(3).apply(lambda x: x.iloc[-1], raw=False)
    high_15m = high.rolling(3).max()
    low_15m = low.rolling(3).min()

    feats['rsi_14_15m'] = calc_rsi(close_15m, 14)
    feats['ema9_15m_dist'] = (close - close_15m.ewm(span=9, adjust=False).mean()) / atr14
    # 15-min candle direction
    feats['candle_dir_15m'] = (close_15m - close_15m.shift(1)).apply(
        lambda x: 1.0 if x > 0 else (-1.0 if x < 0 else 0.0)
    )
    # 15-min ATR ratio (current vs 15m ATR)
    atr_15m = calc_atr(high_15m, low_15m, close_15m, period=14).replace(0, 1e-4)
    feats['atr_ratio_5m_15m'] = atr14 / atr_15m

    # ═══ Category 9: Market Regime Detection (4 features) ════════════════════
    # Is market trending? (ADX > 25)
    feats['regime_trending'] = (feats['adx_14'] > 25).astype(float)

    # Is market in high volatility? (ATR% above 75th percentile)
    atr_pct_q75 = feats['atr_pct'].rolling(50, min_periods=10).quantile(0.75)
    feats['regime_volatile'] = (feats['atr_pct'] > atr_pct_q75).astype(float)

    # Is market in a squeeze? (BB bandwidth below 25th percentile)
    bb_q25 = feats['bb_bandwidth'].rolling(50, min_periods=10).quantile(0.25)
    feats['regime_squeeze'] = (feats['bb_bandwidth'] < bb_q25).astype(float)

    # Momentum regime: trending up vs trending down vs flat
    feats['momentum_regime'] = np.where(
        feats['ema9_ema20_dist'] > 0.5, 1.0,
        np.where(feats['ema9_ema20_dist'] < -0.5, -1.0, 0.0)
    )

    # ═══ Category 10: Enhanced Patterns (4 features) ═════════════════════════
    # Bullish engulfing: current close > prev high, current open < prev low
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    feats['bullish_engulfing'] = (
        (close > open_p) &       # Green candle
        (close > prev_high) &    # Close above prev high
        (open_p < prev_low)      # Open below prev low
    ).astype(float)

    feats['bearish_engulfing'] = (
        (close < open_p) &       # Red candle
        (close < prev_low) &     # Close below prev low
        (open_p > prev_high)     # Open above prev high
    ).astype(float)

    # Hammer pattern: long lower wick, small body, near high
    feats['hammer_pattern'] = (
        (feats['lower_wick_ratio'] > 0.6) &
        (feats['candle_body_pct'] < 0.3) &
        (feats['close_position'] > 0.7)
    ).astype(float)

    # Shooting star: long upper wick, small body, near low
    feats['shooting_star'] = (
        (feats['upper_wick_ratio'] > 0.6) &
        (feats['candle_body_pct'] < 0.3) &
        (feats['close_position'] < 0.3)
    ).astype(float)

    # ═══ Category 11: Option Premium Momentum (6 features) ═══════════════════
    # Directly captures ₹8-10 option premium moves — the core trading signal
    # Estimated ATM CE and PE premium series
    ce_prem = pd.Series(
        [bs_price_ce(c, k, tv, RISK_FREE_RATE, iv) for c, k, tv, iv in zip(close, atm_strike, t_years, est_iv)],
        index=df.index
    )
    pe_prem = pd.Series(
        [bs_price_pe(c, k, tv, RISK_FREE_RATE, iv) for c, k, tv, iv in zip(close, atm_strike, t_years, est_iv)],
        index=df.index
    )

    # Rate of change of CE/PE premium (captures momentum in option price)
    feats['ce_premium_roc_3'] = ce_prem.pct_change(3).fillna(0) * 100.0
    feats['pe_premium_roc_3'] = pe_prem.pct_change(3).fillna(0) * 100.0
    feats['ce_premium_roc_5'] = ce_prem.pct_change(5).fillna(0) * 100.0
    feats['pe_premium_roc_5'] = pe_prem.pct_change(5).fillna(0) * 100.0

    # CE vs PE momentum divergence (when CE rising fast and PE falling = strong CE signal)
    feats['ce_pe_momentum_divergence'] = feats['ce_premium_roc_3'] - feats['pe_premium_roc_3']

    # Premium acceleration — second derivative (momentum of momentum)
    feats['ce_premium_accel'] = feats['ce_premium_roc_3'].diff(2).fillna(0)
    feats['pe_premium_accel'] = feats['pe_premium_roc_3'].diff(2).fillna(0)

    # ═══ Category 12: Volatility Regime Features (4 features) ════════════════
    # Intraday high-low range as % of close (captures expansion/contraction)
    feats['hl_range_pct'] = ((high - low) / close.replace(0, 1e-4)) * 100.0

    # Rolling Z-score of close (how far from mean in std devs)
    roll_mean = close.rolling(20, min_periods=5).mean()
    roll_std  = close.rolling(20, min_periods=5).std().replace(0, 1e-4)
    feats['close_zscore'] = (close - roll_mean) / roll_std

    # Volume Z-score (volume spike detection normalised)
    if 'volume' in df.columns:
        vol_s = df['volume'].replace(0, 1e-4)
        vm = vol_s.rolling(20, min_periods=5).mean().replace(0, 1e-4)
        vs = vol_s.rolling(20, min_periods=5).std().replace(0, 1e-4)
        feats['volume_zscore'] = (vol_s - vm) / vs
    else:
        feats['volume_zscore'] = 0.0

    # Realised vol change (short vs long window)
    short_vol = close.pct_change().rolling(5,  min_periods=2).std() * 100
    long_vol  = close.pct_change().rolling(20, min_periods=5).std() * 100
    feats['vol_regime_ratio'] = (short_vol / long_vol.replace(0, 1e-4)).fillna(1.0)

    # ═══ Category 13: V4 Predictive / Leading Features (15 features) ══════════
    # These predict FUTURE moves, not just describe the past

    # ─── A. Volatility Expansion Predictors (4) ─────────────────────────────
    # How many consecutive bars has BB bandwidth been below 25th pct? (squeeze length)
    bb_q25_roll = feats['bb_bandwidth'].rolling(50, min_periods=10).quantile(0.25)
    in_squeeze   = (feats['bb_bandwidth'] < bb_q25_roll).astype(float)
    # Cumulative squeeze bars (resets when squeeze ends)
    squeeze_cumsum = in_squeeze.groupby((in_squeeze != in_squeeze.shift()).cumsum()).cumsum()
    feats['squeeze_bars'] = squeeze_cumsum * in_squeeze  # 0 if not in squeeze

    # ATR expansion rate: rising ATR over 5 bars = move starting
    atr_5bar_change = atr14.diff(5).fillna(0)
    feats['atr_expansion_5bar'] = atr_5bar_change / atr14.replace(0, 1e-4)

    # Range contraction: (current H-L) / ATR14 — low ratio = coiled spring
    current_range = (high - low).replace(0, 1e-4)
    feats['range_vs_atr'] = current_range / atr14.replace(0, 1e-4)

    # BB squeeze pct: how deep in squeeze (0=top of range, 1=tightest ever)
    bb_q0_roll = feats['bb_bandwidth'].rolling(50, min_periods=10).quantile(0.05)
    bb_q100_roll = feats['bb_bandwidth'].rolling(50, min_periods=10).quantile(0.95)
    feats['bb_squeeze_pct'] = (
        (feats['bb_bandwidth'] - bb_q0_roll) /
        (bb_q100_roll - bb_q0_roll + 1e-6)
    ).clip(0, 1)

    # ─── B. Price Structure / S&R (4) ───────────────────────────────────────
    # Distance from intraday high/low (resets each trading day)
    # V12 LEAK FIX: running (causal) day high/low. transform('max') used the
    # whole day's high in training — i.e. future data the live model never sees.
    _day_key  = pd.to_datetime(df['timestamp']).dt.date
    day_high  = high.groupby(_day_key).cummax()
    day_low   = low.groupby(_day_key).cummin()
    day_open  = open_p.groupby(_day_key).transform('first')

    feats['dist_from_day_high'] = (day_high - close) / atr14.replace(0, 1e-4)
    feats['dist_from_day_low']  = (close - day_low)  / atr14.replace(0, 1e-4)
    feats['day_open_dist']      = (close - day_open)  / atr14.replace(0, 1e-4)

    # Distance from nearest 50-point round number (psychological S/R)
    nearest_50 = (close / 50.0).round() * 50.0
    feats['round_number_dist'] = (close - nearest_50).abs() / atr14.replace(0, 1e-4)

    # ─── C. Volume & Liquidity Features V5 (12 features) ─────────────────────
    # V5: Uses NIFTY Futures volume (merged into index candles).
    # If volume=0 (market closed / weekend), all features default to neutral.
    has_volume = 'volume' in df.columns and df['volume'].sum() > 0

    if has_volume:
        vol_s     = df['volume'].replace(0, np.nan).ffill().fillna(1.0)
        vol_mean20 = vol_s.rolling(20, min_periods=5).mean().replace(0, 1.0)
        vol_mean5  = vol_s.rolling(5,  min_periods=2).mean().replace(0, 1.0)

        # 1. Volume surge ratio: current bar vs 20-bar avg (>1.5 = institutional spike)
        feats['volume_surge_ratio'] = (vol_s / vol_mean20).clip(0, 10)

        # 2. Volume EMA trend: short EMA / long EMA (>1 = volume rising)
        vol_ema5  = vol_s.ewm(span=5,  adjust=False).mean()
        vol_ema20 = vol_s.ewm(span=20, adjust=False).mean()
        feats['volume_trend_ema'] = (vol_ema5 / (vol_ema20 + 1e-4)).clip(0, 5)

        # 3. Intraday VWAP (cumulative, resets each day)
        day_grp = pd.to_datetime(df['timestamp']).dt.date
        tp = (high + low + close) / 3.0
        feats['vwap'] = (
            (tp * vol_s).groupby(day_grp).cumsum() /
            (vol_s.groupby(day_grp).cumsum() + 1e-4)
        )

        # 4. Price vs VWAP (ATR-normalized) — above=bullish, below=bearish
        feats['price_vs_vwap'] = (close - feats['vwap']) / atr14.replace(0, 1e-4)

        # 5. VWAP slope over 5 bars (institutional flow direction)
        feats['vwap_slope_5bar'] = feats['vwap'].diff(5).fillna(0) / atr14.replace(0, 1e-4)

        # 6. Cumulative Volume Delta (approx buy-sell imbalance)
        # Up candle vol = buy pressure, down candle vol = sell pressure
        price_dir = (close - close.shift(1)).fillna(0)
        buy_vol   = vol_s.where(price_dir > 0, 0)
        sell_vol  = vol_s.where(price_dir < 0, 0)
        delta_bar = buy_vol - sell_vol
        feats['cum_vol_delta_10'] = delta_bar.rolling(10, min_periods=1).sum() / (vol_mean20 * 10 + 1e-4)

        # 7. Volume-Price Divergence (TRAP WARNING)
        # Price making new 5-bar high but volume declining = TRAP
        price_new_high = (close >= close.rolling(5, min_periods=2).max()).astype(float)
        vol_declining  = (vol_s < vol_mean5).astype(float)
        price_new_low  = (close <= close.rolling(5, min_periods=2).min()).astype(float)
        # Bearish divergence (price up, vol down) = -1; Bullish div = +1
        feats['volume_price_divergence'] = (
            price_new_low  * (1 - vol_declining) * 1.0 -   # Bullish: new low + rising vol
            price_new_high * vol_declining                  # Bearish: new high + falling vol (trap)
        )

        # 8. Volume at highs vs lows (asymmetric interest)
        near_high = (close >= close.rolling(10).max() * 0.998).astype(float)
        near_low  = (close <= close.rolling(10).min() * 1.002).astype(float)
        vol_at_high = (vol_s * near_high).rolling(10, min_periods=1).sum()
        vol_at_low  = (vol_s * near_low).rolling(10, min_periods=1).sum()
        vol_total   = vol_s.rolling(10, min_periods=1).sum().replace(0, 1.0)
        feats['vol_at_highs_ratio'] = (vol_at_high / vol_total).clip(0, 1)
        feats['vol_at_lows_ratio']  = (vol_at_low  / vol_total).clip(0, 1)

        # 9. High volume bar pct (last 10 bars with volume > 1.5x avg)
        feats['high_vol_bar_pct'] = (vol_s > vol_mean20 * 1.5).astype(float).rolling(10, min_periods=1).mean()

        # 10. OI change % (from futures OI — if available)
        if 'oi' in df.columns and df['oi'].sum() > 0:
            oi_s = df['oi'].replace(0, np.nan).ffill().fillna(0)
            feats['oi_change_pct'] = oi_s.pct_change(5).fillna(0).clip(-0.5, 0.5)
        else:
            feats['oi_change_pct'] = 0.0

        # ─── V8: Enhanced Liquidity Features (5 new) ─────────────────────────
        # 11. Volume Acceleration: rate of change of volume bar-over-bar
        # > 2.0 = sudden volume explosion (institutional entry)
        vol_prev = vol_s.shift(1).replace(0, 1e-4)
        feats['volume_acceleration'] = (vol_s / vol_prev).clip(0, 10).fillna(1.0)

        # 12. Volume Momentum 3-bar: avg vol last 3 bars / avg vol prior 3 bars
        # Catches sustained liquidity buildup (not just a 1-bar spike)
        vol_avg_last3 = vol_s.rolling(3, min_periods=1).mean()
        vol_avg_prev3 = vol_s.shift(3).rolling(3, min_periods=1).mean().replace(0, 1e-4)
        feats['volume_momentum_3bar'] = (vol_avg_last3 / vol_avg_prev3).clip(0, 10).fillna(1.0)

        # 13. Volume Concentration: what % of last 5 bars' volume is in latest bar
        # > 0.40 = single bar dominates (institutional block order)
        vol_sum5 = vol_s.rolling(5, min_periods=1).sum().replace(0, 1e-4)
        feats['volume_concentration'] = (vol_s / vol_sum5).clip(0, 1).fillna(0.2)

        # 14. Liquidity-Weighted Price Momentum: (abs price change * volume) / avg
        # High value = big move ON high volume (genuine, not noise)
        price_change_abs = close.diff(1).abs().fillna(0)
        feats['liquidity_price_momentum'] = (
            (price_change_abs * vol_s) / (vol_mean20 * atr14.replace(0, 1e-4) + 1e-4)
        ).clip(0, 20).fillna(0)

        # 15. Volume Breakout Flag: binary — vol > 2x avg AND strong candle body (> 60%)
        # Direct breakout detector for the model (mirrors V8 fast_momentum check)
        candle_body_pct_liq = (close - open_p).abs() / (high - low).replace(0, 1e-4)
        feats['volume_breakout_flag'] = (
            ((vol_s > vol_mean20 * 2.0) & (candle_body_pct_liq > 0.6)).astype(float)
        )

    else:
        # No volume data — neutral defaults (model learns to ignore these when 0)
        feats['volume_surge_ratio']      = 1.0
        feats['volume_trend_ema']        = 1.0
        feats['vwap']                    = close
        feats['price_vs_vwap']          = 0.0
        feats['vwap_slope_5bar']        = 0.0
        feats['cum_vol_delta_10']       = 0.0
        feats['volume_price_divergence'] = 0.0
        feats['vol_at_highs_ratio']     = 0.5
        feats['vol_at_lows_ratio']      = 0.5
        feats['high_vol_bar_pct']       = 0.5
        feats['oi_change_pct']          = 0.0
        # V8: liquidity feature defaults (no volume = no liquidity signal)
        feats['volume_acceleration']     = 1.0
        feats['volume_momentum_3bar']    = 1.0
        feats['volume_concentration']    = 0.2
        feats['liquidity_price_momentum'] = 0.0
        feats['volume_breakout_flag']    = 0.0

    # ─── F. Trap Detection Features (8 features) ──────────────────────────────
    # These detect false breakouts, whipsaws, and bull/bear traps
    # They work even without volume (price-based trap signals)

    # 1. Wick rejection ratio (5-bar avg): high upper/lower wick = price rejected
    candle_range = (high - low).replace(0, 1e-4)
    candle_body  = (close - open_p).abs()
    upper_wick   = high - close.where(close > open_p, open_p)
    lower_wick   = close.where(close < open_p, open_p) - low
    upper_wick   = upper_wick.clip(lower=0)
    lower_wick   = lower_wick.clip(lower=0)
    total_wick   = upper_wick + lower_wick
    feats['wick_rejection_ratio_5bar'] = (total_wick / candle_range).rolling(5, min_periods=1).mean().clip(0, 1)

    # 2. Direction changes in last 10 bars (high = choppy/trap zone)
    price_change = close.diff(1).fillna(0)
    dir_up   = (price_change > 0).astype(int)
    dir_dn   = (price_change < 0).astype(int)
    dir_flip = (dir_up != dir_up.shift(1)).astype(int)
    feats['direction_changes_10bar'] = dir_flip.rolling(10, min_periods=1).sum()

    # 3. False breakout count (last 10 bars)
    # A false breakout: price closes outside 5-bar high/low but next bar returns inside
    roll5_high = high.rolling(5, min_periods=2).max().shift(1)
    roll5_low  = low.rolling(5,  min_periods=2).min().shift(1)
    broke_high = (high > roll5_high).fillna(False)
    broke_low  = (low  < roll5_low ).fillna(False)
    # A breakout that reverses = close returns inside after the breakout bar
    high_breakout_reversed = (broke_high.shift(1).fillna(False) & (close < roll5_high).fillna(False)).astype(int)
    low_breakout_reversed  = (broke_low.shift(1).fillna(False)  & (close > roll5_low).fillna(False)).astype(int)
    feats['false_breakout_count_10bar'] = (
        (high_breakout_reversed | low_breakout_reversed).astype(int)
        .rolling(10, min_periods=1).sum()
    )

    # 4. Price consolidation bars before current move (>= 3 tight bars = coiled spring)
    range_tight = ((high - low) < atr14 * 0.5).astype(int)
    feats['consolidation_bars_before'] = range_tight.rolling(5, min_periods=1).sum()

    # 5. Bull Trap Score: new 5-bar high + bearish close (red candle) + large upper wick
    new_5bar_high  = (close >= close.rolling(5, min_periods=2).max()).astype(float)
    bearish_close  = (close < open_p).astype(float)
    large_up_wick  = (upper_wick > candle_body * 1.5).astype(float)
    feats['bull_trap_score'] = (new_5bar_high * bearish_close * large_up_wick).rolling(3, min_periods=1).max()

    # 6. Bear Trap Score: new 5-bar low + bullish close (green candle) + large lower wick
    new_5bar_low   = (close <= close.rolling(5, min_periods=2).min()).astype(float)
    bullish_close  = (close > open_p).astype(float)
    large_dn_wick  = (lower_wick > candle_body * 1.5).astype(float)
    feats['bear_trap_score'] = (new_5bar_low * bullish_close * large_dn_wick).rolling(3, min_periods=1).max()

    # 7. Range recapture (bear trap): price broke below support then recaptured
    prev_low = low.rolling(10, min_periods=3).min().shift(2)
    feats['range_recapture'] = (
        ((low.shift(1) < prev_low).fillna(False) & (close > prev_low).fillna(False)).astype(float)
    )

    # 8. Composite whipsaw score (0-3 scale)
    feats['whipsaw_score'] = (
        (feats['direction_changes_10bar'] >= 5).astype(float) +
        (feats['wick_rejection_ratio_5bar'] > 0.55).astype(float) +
        (feats['false_breakout_count_10bar'] >= 2).astype(float)
    )

    # ─── D. Momentum Quality (4) ────────────────────────────────────────────
    # RSI divergence: price making new 5-bar high but RSI not (bearish div)
    price_5bar_high = close.rolling(5, min_periods=2).max()
    rsi_5bar_high   = feats['rsi_14'].rolling(5, min_periods=2).max()
    new_price_high  = (close >= price_5bar_high).astype(float)
    new_rsi_high    = (feats['rsi_14'] >= rsi_5bar_high).astype(float)
    # Bearish divergence: price new high, RSI not → -1; Bullish div: price new low, RSI not → +1
    price_5bar_low  = close.rolling(5, min_periods=2).min()
    rsi_5bar_low    = feats['rsi_14'].rolling(5, min_periods=2).min()
    new_price_low   = (close <= price_5bar_low).astype(float)
    new_rsi_low     = (feats['rsi_14'] <= rsi_5bar_low).astype(float)
    feats['rsi_divergence'] = (
        (new_price_low * (1 - new_rsi_low)) -   # Bullish divergence = +1
        (new_price_high * (1 - new_rsi_high))    # Bearish divergence = -1
    )

    # MACD zero-line cross distance: bars since MACD histogram crossed zero
    macd_hist_sign = (macd_hist > 0).astype(int)
    sign_change    = (macd_hist_sign != macd_hist_sign.shift(1)).astype(int)
    # V12 LEAK FIX: bars SINCE the last cross (the old reversed-expanding version
    # counted bars until the NEXT cross, i.e. it looked into the future).
    _cross_grp = sign_change.cumsum()
    bars_since_cross = sign_change.groupby(_cross_grp).cumcount()
    feats['macd_cross_bars'] = bars_since_cross.clip(0, 20).astype(float)

    # EMA9 slope change: second derivative of EMA9 (acceleration)
    ema9_slope       = ema9.diff(1)
    feats['ema9_slope_accel'] = ema9_slope.diff(2).fillna(0) / atr14.replace(0, 1e-4)

    # Higher low pattern: count consecutive higher lows (3-bar)
    low_diff = low.diff(1)
    higher_low = (low_diff > 0).astype(float)
    lower_low  = (low_diff < 0).astype(float)
    feats['higher_low_3bar'] = higher_low.rolling(3, min_periods=1).sum() - \
                                lower_low.rolling(3, min_periods=1).sum()

    # ─── E. V6 Institutional & Smart Money Flow (7 features) ────────────────
    # 1. Institutional Money Flow Proxy (Chaikin / Order Flow Proxy)
    hl_spread = (high - low).replace(0, 1e-4)
    cl_dist   = (close - low) - (high - close)
    feats['inst_flow_proxy'] = (cl_dist / hl_spread) * feats['volume_surge_ratio']

    # 2. Institutional Absorption: huge volume in tight candle = smart money absorption
    candle_range_pct = (high - low) / close.replace(0, 1e-4) * 100.0
    feats['inst_absorption'] = feats['volume_surge_ratio'] / (candle_range_pct + 1e-4)

    # 3. PCR / Sentiment Proxy: Put-Call ratio indicator
    if 'pcr' in df.columns and df['pcr'].notna().any():
        feats['pcr_proxy'] = df['pcr'].ffill().fillna(1.0)
    else:
        feats['pcr_proxy'] = 1.0 + (feats['price_vs_vwap'].clip(-0.5, 0.5) * 0.2) + (feats['cum_vol_delta_10'].clip(-0.5, 0.5) * 0.3)

    # 4. PCR Trend: 5-bar momentum of smart money sentiment
    feats['pcr_trend_5bar'] = feats['pcr_proxy'].diff(5).fillna(0)

    # 5. Smart Money Divergence: retail chasing new high/low while smart money delta opposes
    feats['smart_money_divergence'] = (
        (new_price_low * (feats['cum_vol_delta_10'] > 0).astype(float)) -
        (new_price_high * (feats['cum_vol_delta_10'] < 0).astype(float))
    )

    # 6. Strike Gravity: normalized proximity to 100-point strikes (where major OI clusters)
    strike_dist_100 = (close % 100)
    feats['strike_gravity_100'] = (strike_dist_100 - 50.0).abs() / 50.0  # 1.0 at round strike, 0.0 midway

    # 7. Gamma Flip Zone: ATM proximity where dealer gamma hedging causes sudden violent whipsaws
    nearest_atm = (close / 50.0).round() * 50.0
    feats['gamma_flip_risk'] = 1.0 / (1.0 + (close - nearest_atm).abs() / (atr14 + 1e-4))

    # ═══ Category 14: V10 Predictive Pre-Momentum Features (5 features) ═════
    # These detect conditions BEFORE momentum starts — not after

    # 1. Compression Ratio 5-bar: ATR shrinking = spring coiling before explosion
    #    < 0.80 = compressed, < 0.65 = heavily compressed (big move imminent)
    atr_recent5 = atr14.rolling(5, min_periods=2).mean()
    atr_prior10 = atr14.shift(5).rolling(10, min_periods=3).mean().replace(0, 1e-4)
    feats['compression_ratio_5bar'] = (atr_recent5 / atr_prior10).clip(0.3, 3.0).fillna(1.0)

    # 2. BB Expansion Rate: BB squeeze releasing = breakout starting
    #    > 1.1 = bands expanding (move starting), < 0.9 = still contracting
    bb_bw_3ago = feats['bb_bandwidth'].shift(3).replace(0, 1e-6)
    feats['bb_expansion_rate'] = (feats['bb_bandwidth'] / bb_bw_3ago).clip(0.3, 5.0).fillna(1.0)

    # 3. Volume Acceleration 3-bar: volume building up over last 3 bars
    #    > 1.3 = strong volume buildup (smart money entering before move)
    if has_volume:
        vol_3ago = vol_s.shift(3).replace(0, 1e-4)
        feats['volume_accel_3bar'] = (vol_s / vol_3ago).clip(0.1, 10.0).fillna(1.0)
    else:
        feats['volume_accel_3bar'] = 1.0

    # 4. EMA Convergence: how close are EMA9 and EMA20? 
    #    < 0.3 = converged (about to cross → trend change imminent)
    feats['ema_convergence'] = ((ema9 - ema20).abs() / atr14.replace(0, 1e-4)).clip(0, 5).fillna(1.0)

    # 5. First Move Score: composite score for first directional candle after compression
    #    Combines: body strength + volume presence + range break
    _body_pct = feats['candle_body_pct'].clip(0, 1)
    _vol_ok = (feats.get('volume_surge_ratio', pd.Series(1.0, index=df.index)) > 0.8).astype(float)
    _range_break = feats['breakout_5bar'] + feats['breakdown_5bar']  # 1 if broke out
    feats['first_move_score'] = (_body_pct * 0.4 + _vol_ok * 0.3 + _range_break * 0.3).clip(0, 1)

    # ═══ Category 15: V12 Momentum-START vs EXHAUSTION features ══════════════
    # The question the model must answer is "is a move beginning, or is it
    # already done?". These describe how far price has already travelled,
    # whether it is leaving a tight box, and where it sits in the day's range.
    feats = feats.copy()                                  # de-fragment before adding more columns
    atr_s = atr14.replace(0, 1e-4)
    ll6, hh6  = low.rolling(6, min_periods=2).min(),  high.rolling(6, min_periods=2).max()
    ll12, hh12 = low.rolling(12, min_periods=2).min(), high.rolling(12, min_periods=2).max()
    feats['run_up_atr_6']   = (close - ll6) / atr_s       # how far above the 30-min low
    feats['run_dn_atr_6']   = (hh6 - close) / atr_s       # how far below the 30-min high
    feats['run_up_atr_12']  = (close - ll12) / atr_s
    feats['run_dn_atr_12']  = (hh12 - close) / atr_s
    feats['bars_since_low_12']  = low.rolling(12, min_periods=2).apply(lambda x: len(x) - 1 - np.argmin(x), raw=True)
    feats['bars_since_high_12'] = high.rolling(12, min_periods=2).apply(lambda x: len(x) - 1 - np.argmax(x), raw=True)

    # Prior consolidation box = the 6 bars BEFORE this one
    box_hi = high.shift(1).rolling(6, min_periods=3).max()
    box_lo = low.shift(1).rolling(6, min_periods=3).min()
    feats['box_range_atr'] = (box_hi - box_lo) / atr_s    # small = coiled
    feats['box_break_up']  = (close - box_hi) / atr_s     # > 0 = closed above the box
    feats['box_break_dn']  = (box_lo - close) / atr_s     # > 0 = closed below the box

    feats['ext_ema20_atr']   = (close - ema20) / atr_s    # stretch from mean
    feats['ema20_slope_atr'] = ema20.diff(3) / atr_s
    ema45 = close.ewm(span=45, adjust=False).mean()      # ~15-min EMA15
    feats['ema45_slope_atr'] = ema45.diff(3) / atr_s
    feats['ret1_atr']  = close.diff(1) / atr_s
    feats['ret3_atr']  = close.diff(3) / atr_s
    feats['ret12_atr'] = close.diff(12) / atr_s           # last hour

    body = (close - open_p).abs()
    feats['body_vs_avg10'] = (body / body.shift(1).rolling(10, min_periods=3).mean().replace(0, 1e-4)).clip(0, 10)

    # Day context (causal running values)
    feats['day_range_pos'] = ((close - day_low) / (day_high - day_low + 1e-6)).clip(0, 1)
    feats['day_range_atr'] = (day_high - day_low) / atr_s
    mins_open = time_feats['minutes_since_open']
    or_mask = mins_open < 15                              # opening range = first 3 bars
    or_hi = high.where(or_mask).groupby(_day_key).cummax().groupby(_day_key).ffill()
    or_lo = low.where(or_mask).groupby(_day_key).cummin().groupby(_day_key).ffill()
    after_or = (~or_mask).astype(float)
    feats['or_break_up_atr'] = ((close - or_hi) / atr_s * after_or).fillna(0)
    feats['or_break_dn_atr'] = ((or_lo - close) / atr_s * after_or).fillna(0)

    day_last_close = close.groupby(_day_key).last()
    prev_close_map = day_last_close.shift(1)
    prev_close = _day_key.map(prev_close_map).astype(float)
    feats['gap_atr']            = ((day_open - prev_close) / atr_s).fillna(0)
    feats['dist_prev_close_atr'] = ((close - prev_close) / atr_s).fillna(0)

    # Breakout + participation interaction (genuine vs trap breakouts)
    vsr = feats['volume_surge_ratio'] if 'volume_surge_ratio' in feats else 1.0
    feats['vol_x_box_break'] = vsr * (feats['box_break_up'].clip(lower=0) - feats['box_break_dn'].clip(lower=0))

    # ═══ Clean NaNs (causal only — no backward fill) ═══════════════════════════
    feats = feats.replace([np.inf, -np.inf], np.nan).ffill().fillna(0)

    # Bars with no real volume (old history: expired futures contracts can't be
    # downloaded) -> volume features are UNKNOWN (NaN), not a fake constant.
    if 'volume' in df.columns:
        no_vol = (df['volume'].fillna(0) <= 0).to_numpy()
        if no_vol.any() and not no_vol.all():
            vol_cols = [c for c in VOLUME_FEATURES if c in feats.columns]
            feats.loc[no_vol, vol_cols] = np.nan

    return feats


VOLUME_FEATURES = [
    'volume_zscore', 'volume_surge_ratio', 'volume_trend_ema', 'vwap', 'price_vs_vwap', 'vwap_slope_5bar',
    'cum_vol_delta_10', 'volume_price_divergence', 'vol_at_highs_ratio', 'vol_at_lows_ratio',
    'high_vol_bar_pct', 'oi_change_pct', 'volume_acceleration', 'volume_momentum_3bar',
    'volume_concentration', 'liquidity_price_momentum', 'volume_breakout_flag', 'inst_flow_proxy',
    'inst_absorption', 'volume_accel_3bar', 'vol_x_box_break', 'pcr_proxy', 'pcr_trend_5bar',
    'smart_money_divergence', 'first_move_score',
]
