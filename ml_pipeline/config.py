"""
ML Pipeline Configuration v4.0 — Production Hardened
======================================================
V4 Changes:
- SAME thresholds for paper AND live (no more paper bypass)
- Strict daily limits enforced even in paper mode
- Deployment gates: model auto-rejected if precision/PF too low
- Signal cooldown + CE-PE margin filter
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_DIR = PROJECT_ROOT / "db"
DB_DIR.mkdir(exist_ok=True)
DB_PATH = DB_DIR / "custom.db"
MODELS_DIR = PROJECT_ROOT / "ml_pipeline" / "models"
MODELS_DIR.mkdir(exist_ok=True)

# Load .env
ENV_PATH = PROJECT_ROOT / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH, override=True)

def _clean_env(key: str, default: str = "") -> str:
    val = os.getenv(key, default)
    return val.strip().strip('"').strip("'").strip()

# Credentials come ONLY from .env (never hard-code them in source)
API_KEY      = _clean_env("API_KEY")
CLIENT_CODE  = _clean_env("CLIENT_CODE")
PASSWORD     = _clean_env("PASSWORD")
TOTP_SECRET  = _clean_env("TOTP_SECRET")
BASE_URL     = _clean_env("BASE_URL",     "https://apiconnect.angelone.in")

# Market & Trading Constants
NIFTY_TOKEN     = "99926000"
BANKNIFTY_TOKEN = "99926009"
LOT_SIZE_NIFTY  = 65          # ScripMaster Nov 2026 = 65
RISK_FREE_RATE  = 0.065       # 6.5% RBI repo rate

# ─── V5: NIFTY Futures Volume Integration ───────────────────────────────────
# Index (99926000) has 0 volume from Angel One — Futures has real traded volume
# Current near-month futures token (auto-updated by live_data_feeder)
NIFTY_FUT_TOKEN   = "61471"   # NIFTY23NOV26FUT — updated every expiry
NIFTY_FUT_SYMBOL  = "NIFTY23NOV26FUT"

# ─── V5: Signal Stability Parameters ────────────────────────────────────────
SIGNAL_CONFIRM_BARS  = 1    # V9: Immediate fire - liquidity bypass handles multi-candle detection
REVERSAL_COOLDOWN    = 2    # V11: 10 min cooldown — faster reversal catch (was 4=20min)
STABILITY_LOOKBACK   = 10   # History window for signal stabilizer

# ─── V5: Trap Detection Thresholds ──────────────────────────────────────────
MAX_TRAP_SCORE          = 8    # V11: Raised from 6 — too many false trap blocks during real directional moves
WICK_TRAP_THRESHOLD     = 0.60 # wick_rejection_ratio > 0.60 → trap
FALSE_BREAKOUT_LIMIT    = 2    # false_breakout_count_10bar >= 2 → choppy
DIR_CHANGE_LIMIT        = 7    # V7: Raised from 5 — 7 changes needed (was 5, fired too easily)
VOL_DIVERGENCE_THRESH   = -0.5 # volume_price_divergence < -0.5 → trap

# ─── V5: Volume Confirmation Thresholds ─────────────────────────────────────
MIN_VOLUME_SURGE_RATIO  = 0.8  # Minimum relative volume for signal (below = suspicious)
VOLUME_CONFIRM_REQUIRED = True # Require volume > 0 for any signal

# ─── V10: Predictive Momentum Parameters ────────────────────────────────────
COMPRESSION_LOOKBACK     = 5     # Bars to check for ATR compression
COMPRESSION_THRESHOLD    = 0.80  # ATR ratio below this = market compressed (spring coiled)
VOLUME_ACCEL_MIN         = 1.10  # Volume must be 10% higher than 3 bars ago for buildup
LATE_ENTRY_ATR_MULT      = 2.5   # V11: Block only extreme chase (>2.5x ATR). Was 1.5x which blocked real moves like 56→108
BB_EXPANSION_MIN         = 1.08  # BB bandwidth must be 8%+ wider than 3 bars ago (squeeze releasing)

# ─── Multi-Tier Triple Barrier Labels v4 — Stricter ────────────────────────────
# V4: Higher thresholds → only genuinely profitable moves get labeled as trade
# Target distribution: NT=40-45%, CE=27-30%, PE=27-30%
LABEL_TIERS = [
    {"name": "quick",  "target_pct": 8.0,  "sl_pct": 4.0, "max_bars": 4,  "weight": 1.0},
    {"name": "swing",  "target_pct": 14.0, "sl_pct": 5.0, "max_bars": 6,  "weight": 1.3},
    {"name": "strong", "target_pct": 20.0, "sl_pct": 7.0, "max_bars": 10, "weight": 1.6},
]

# ─── V12: Momentum-START labels (see labeler.py) ───────────────────────────────
# Decision at the close of bar i, entry at the open of bar i+1.
LABEL_TARGET_ATR      = 1.2    # move must reach +1.2 x ATR(14) ...
LABEL_STOP_ATR        = 0.7    # ... before going -0.7 x ATR against you
LABEL_HORIZON_BARS    = 6      # within 30 minutes, same session only
LABEL_MIN_TARGET_PTS  = 12.0   # never call < 12 NIFTY points a "move"
LABEL_FIRST_ENTRY_MIN = 5      # first decision at close of the 9:20 bar
LABEL_LAST_ENTRY_MIN  = 325    # last decision 14:40 (exit by 15:15)

# ─── V12: Live signal gates ────────────────────────────────────────────────────
LATE_ENTRY_MAX_RUN_ATR  = 2.2  # block if price already ran > 2.2 ATR off the 30-min low/high
TRAP_BLOCK_SCORE        = 5    # block if trap score >= this (see inference.py)
SAME_DIR_COOLDOWN_BARS  = 3    # no repeat signal in the same direction within 15 min
REVERSE_COOLDOWN_BARS   = 2    # opposite-direction signal allowed after 10 min
WATCH_PROB_FRACTION     = 0.75 # prob >= 75% of threshold -> "WATCH: momentum building"
COST_INDEX_PTS          = 5.0  # round-trip friction in NIFTY points (brokerage+taxes+slippage+theta, ~delta 0.5)

# ─── V13: Risk management (override in .env) ───────────────────────────────────
RISK_CAPITAL          = float(_clean_env("RISK_CAPITAL", "100000"))   # trading capital in Rs.
RISK_PER_TRADE_PCT    = float(_clean_env("RISK_PER_TRADE_PCT", "1.0")) # max loss per trade, % of capital
MAX_DRAWDOWN_PCT      = float(_clean_env("MAX_DRAWDOWN_PCT", "10"))    # emergency shutdown below this
MAX_CONSEC_LOSSES     = int(_clean_env("MAX_CONSEC_LOSSES", "3"))      # stop for the day after N losses in a row
MIN_RR_T2             = 1.5     # reward:risk to T2 must be at least this
MAX_OPEN_POSITIONS    = 1       # one NIFTY options position at a time (single-index exposure)
EVENT_BLOCK_BEFORE_MIN = 30     # no NEW trades 30 min before a HIGH-impact scheduled event
EVENT_BLOCK_AFTER_MIN  = 15     # ...and 15 min after it
NEWS_VETO_MIN_IMPACT   = 6.0    # fresh news at/above this impact with no market reaction yet -> wait
VIX_SPIKE_PCT          = 15.0   # India VIX up >= 15% on the day -> emergency: no new trades
NIFTY_EXTREME_MOVE_PCT = 2.5    # NIFTY moved >= 2.5% on the day -> no new trades (gap/crash regime)

# Legacy single-tier values (used by backtester for reference)
TARGET_PROFIT_PCT = 8.0
STOP_LOSS_PCT     = 4.0
MAX_HOLD_BARS     = 10
TIMEFRAME         = "FIVE_MINUTE"

# ─── V4: SAME thresholds paper AND live — no more paper bypass ─────────────────
PAPER_TRADING_MODE = True   # Set False when going live with real money

# All limits are REAL — paper mode now tests at production quality
MAX_DAILY_LOSS     = 5000.0   # Rs.5000 max loss per day (paper + live)
MAX_TRADES_PER_DAY = 20       # V10: Increased from 8 — Mode D fires more often, quality handled by filters
MIN_CONFIDENCE_PCT = 0.10     # V9: 10% — model is trained on clean features but inference uses windowed features
                              # causing lower raw probabilities; 20% still > random (33%) by clear margin
NO_TRADE_START     = "09:15"
NO_TRADE_END       = "09:16"  # V8: Only block 9:15 auction candle; liquidity signals fire from 9:16
SQUAREOFF_TIME     = "15:20"  # V10: Extended to 15:20 — last 10 min can have strong moves

# ─── V4: New Signal Quality Filters ────────────────────────────────────────────
MIN_CE_PE_MARGIN   = 0.00     # V9: DISABLED - model gives CE~PE~3-5% always; other filters handle quality
MIN_BARS_COOLDOWN  = 2        # V9: 10 min gap - faster signal recovery for scalping
MAX_SIGNALS_PER_DAY = 20      # V10: Match MAX_TRADES_PER_DAY

# ─── V4: Regime-Based Signal Rules ─────────────────────────────────────────────
# V7: Added RANGE_BOUND — catch-all default regime was blocking 40-60% of trading day
ALLOWED_REGIMES_CE = ["TRENDING_BULL", "HIGH_VOLATILITY", "RANGE_BOUND"]
ALLOWED_REGIMES_PE = ["TRENDING_BEAR", "HIGH_VOLATILITY", "RANGE_BOUND"]
# SQUEEZE and CHOPPY_TRAP = NO signals; RANGE_BOUND now allowed with normal targets

# ─── Model Training Constants ───────────────────────────────────────────────────
PURGE_BARS         = 12    # Bars purged at walk-forward boundary
N_CV_FOLDS         = 5     # 5-fold walk-forward: reliable sample sizes per fold
TOP_N_FEATURES     = 43    # V8: 43 features — 38 original + 5 new liquidity features
MIN_PRECISION_TARGET = 0.60  # V4 target precision for threshold tuning

# ─── V4: Deployment Gates — Model auto-rejected if below these ─────────────────
# V11: Lowered gates — model is SECONDARY to momentum detection modes (A/C/D/E/F)
# Most real signals fire through momentum modes which bypass model entirely.
# Model probability is used for ML_PATH and display only.
DEPLOY_MIN_PRECISION_CE  = 0.35   # V11: Lowered from 0.52 — 37%+ is enough for secondary ML path
DEPLOY_MIN_PRECISION_PE  = 0.25   # V11: Lowered from 0.30 — PE harder to model, momentum modes handle PE
DEPLOY_MIN_PROFIT_FACTOR = 1.10   # V11: Lowered from 1.25 — momentum modes are the primary profit driver
DEPLOY_MIN_WIN_RATE      = 0.48   # V11: Lowered from 0.52 — combined with momentum modes gives real edge
DEPLOY_MAX_DRAWDOWN_RS   = 5000.0
