"""
Real-Time Inference Engine v12 — MODEL-FIRST, closed candles, trap-aware
=======================================================================
What changed vs V11 and why:
  * V11 "momentum modes" A/C/D/E/F fired AFTER price had already moved
    (e.g. "3 green candles in a row") with a hard-coded 75% confidence and
    skipped every safety filter. Measured on your own signal log, CE signals
    fired a median 1.7 ATR above the 30-min low — i.e. late. They are removed.
  * Decisions are made ONLY on CLOSED 5-min candles. The candle that is still
    forming is dropped, so a signal can't appear and vanish mid-candle.
  * One decision per closed candle, cached. Repeated polls (dashboard, price
    stream, proxy) return the same answer and log it once. Previously one
    candle was logged up to 65 times and the 20-trades/day cap filled up.
  * Live gates shared with training: late-entry guard + trap score.
  * Confidence = the model's probability, not a constant.
  * If the model did not pass out-of-sample validation it is flagged
    UNVALIDATED (paper trading) or fully blocked (live mode).
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

import numpy as np
import pandas as pd
import joblib
import cloudpickle

from .config import (
    MODELS_DIR, MAX_DAILY_LOSS, MAX_TRADES_PER_DAY, PAPER_TRADING_MODE,
    NO_TRADE_START, SQUAREOFF_TIME, RISK_FREE_RATE,
    LABEL_TARGET_ATR, LABEL_STOP_ATR, LABEL_MIN_TARGET_PTS,
    LABEL_FIRST_ENTRY_MIN, LABEL_LAST_ENTRY_MIN,
    SAME_DIR_COOLDOWN_BARS, REVERSE_COOLDOWN_BARS, WATCH_PROB_FRACTION,
)
from .db_manager import get_connection, init_db, save_signal_state, load_signal_state
from .features import build_features, bs_price_ce, bs_price_pe, extract_time_features
from .regime_detector import MarketRegimeDetector
from .signal_gates import passes_gates

logger = logging.getLogger("Inference")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

BAR_MINUTES = 5
DELTA = 0.5
# Seconds since the LAST closed candle closed. A new candle closes every 300 s, so the newest closed
# candle is normally 0-300 s old; it is stale only when the NEXT candle is >150 s overdue (300 + 150).
# (Was 150 -> showed STALE for half of every 5-min candle even with a perfect feed.)
STALE_DATA_MAX_SEC = 450


def _signal_quality(conf: float, validated: bool) -> str:
    if not validated:
        return "UNVALIDATED"
    if conf >= 0.65:
        return "HIGH"
    if conf >= 0.55:
        return "GOOD"
    if conf >= 0.45:
        return "MEDIUM"
    return "LOW"


def _advice(quality: str, signal: str) -> str:
    return {
        "HIGH":        f"{signal}: strong early-momentum setup. Enter at market, respect the stop.",
        "GOOD":        f"{signal}: early-momentum setup. Enter with normal size, respect the stop.",
        "MEDIUM":      f"{signal}: borderline setup. Reduced size, respect the stop.",
        "LOW":         f"{signal}: weak setup. Paper trade only.",
        "UNVALIDATED": f"{signal}: model has NOT proven an edge out-of-sample. Paper trade only.",
    }.get(quality, "")


def _closed_candles(df: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Drop the still-forming candle (bar start + 5 min > now)."""
    if df.empty:
        return df
    last_ts = pd.to_datetime(df["timestamp"].iloc[-1])
    if last_ts + timedelta(minutes=BAR_MINUTES) > now:
        return df.iloc[:-1]
    return df


def _bars_between(ts_a: pd.Timestamp, ts_b: pd.Timestamp) -> int:
    if ts_a.date() != ts_b.date():
        return 10_000
    return int(abs((ts_b - ts_a).total_seconds()) // (BAR_MINUTES * 60))


class ProductionInferenceEngine:
    def __init__(self, symbol: str = "NIFTY"):
        self.symbol = symbol
        self.model = None
        self.model_version = "unknown"
        self.validated = False
        self.report: Dict[str, Any] = {}
        self.regime_detector = MarketRegimeDetector()
        self._cache_ts: Optional[str] = None
        self._cache: Optional[Dict[str, Any]] = None
        state = load_signal_state(symbol)
        self.last_fired_dir: Optional[str] = state.get("last_fired_dir")
        self.last_fired_ts: Optional[str] = state.get("last_candle_ts")
        self.load_model()

    # ── model ────────────────────────────────────────────────────────────────
    def load_model(self):
        pkl = MODELS_DIR / f"{self.symbol.lower()}_ensemble_model.pkl"
        jbl = MODELS_DIR / f"{self.symbol.lower()}_ensemble_model.joblib"
        try:
            if pkl.exists():
                with open(pkl, "rb") as f:
                    self.model = cloudpickle.load(f)
            elif jbl.exists() and jbl.stat().st_size > 100:
                self.model = joblib.load(jbl)
            else:
                logger.warning("No model found. Run: python -m ml_pipeline.train")
                return
        except Exception as e:
            logger.error("Model load failed (%s). Retrain with: python -m ml_pipeline.train", e)
            self.model = None
            return
        self.model_version = getattr(self.model, "version", "legacy")
        self.validated = bool(getattr(self.model, "validated", False))
        self.report = getattr(self.model, "report", {}) or {}
        self._cache_ts, self._cache = None, None
        logger.info("Loaded model %s (validated=%s)", self.model_version, self.validated)

    # ── risk ─────────────────────────────────────────────────────────────────
    def check_rms_safety(self, now: datetime, ignore_time_filter: bool = False) -> Dict[str, Any]:
        t = now.strftime("%H:%M")
        if not ignore_time_filter and (t < NO_TRADE_START or t >= SQUAREOFF_TIME):
            return {"allowed": False, "reason": f"Outside trading hours ({NO_TRADE_START}-{SQUAREOFF_TIME})"}
        init_db()
        conn = get_connection()
        cur = conn.cursor()
        day = now.strftime("%Y-%m-%d")
        # distinct signal candles today (dedup-safe)
        cur.execute("""SELECT COUNT(DISTINCT timestamp || signal), COALESCE(SUM(pnlPoints), 0)
                       FROM predictions WHERE symbol=? AND timestamp >= ? AND signal IN ('BUY_CE','BUY_PE')""",
                    (self.symbol, f"{day} 00:00:00"))
        n, pnl = cur.fetchone() or (0, 0.0)
        conn.close()
        if n >= MAX_TRADES_PER_DAY:
            return {"allowed": False, "reason": f"Max {MAX_TRADES_PER_DAY} signals/day reached ({n})"}
        if float(pnl) <= -MAX_DAILY_LOSS:
            return {"allowed": False, "reason": f"Daily loss limit Rs.{MAX_DAILY_LOSS:.0f} hit"}
        return {"allowed": True, "reason": "OK", "trades_today": int(n), "pnl_today": round(float(pnl), 2)}

    # ── main ─────────────────────────────────────────────────────────────────
    def predict(self, recent_candles: pd.DataFrame, ignore_time_filter: bool = False,
                ce_ltp: Optional[float] = None, pe_ltp: Optional[float] = None,
                now: Optional[datetime] = None) -> Dict[str, Any]:
        now = now or datetime.now()
        if self.model is None:
            return {"signal": "NO_TRADE", "confidence": 0.0, "signal_quality": "AVOID",
                    "reason": "Model not loaded — run: python -m ml_pipeline.train",
                    "model_version": self.model_version, "paper_mode": PAPER_TRADING_MODE}

        candles = _closed_candles(recent_candles.reset_index(drop=True), now)
        if len(candles) < 60:
            return {"signal": "NO_TRADE", "confidence": 0.0, "signal_quality": "AVOID",
                    "reason": f"Need 60+ closed candles, got {len(candles)}",
                    "model_version": self.model_version, "paper_mode": PAPER_TRADING_MODE}

        last_bar = pd.to_datetime(candles["timestamp"].iloc[-1])
        # Freshness is checked on EVERY call (never served from cache): a decision that was
        # valid at 15:20 must not be shown the next morning or on a holiday.
        if not ignore_time_filter:
            age = (now - (last_bar + timedelta(minutes=BAR_MINUTES))).total_seconds()
            if age > STALE_DATA_MAX_SEC:
                if last_bar.date() < now.date():
                    why = (f"No candles yet today (last: {last_bar:%d-%b %H:%M}) — market closed, "
                           f"exchange holiday, or data feed down")
                else:
                    why = f"Data stale: last closed candle is {age/60:.0f} min old — no signals until the feed catches up"
                return {"symbol": self.symbol, "timestamp": str(last_bar), "signal": "NO_TRADE",
                        "confidence": 0.0, "signal_quality": "AVOID", "reason": why, "stale": True,
                        "spot_price": float(candles["close"].iloc[-1]), "model_version": self.model_version,
                        "validated": self.validated, "paper_mode": PAPER_TRADING_MODE,
                        "probabilities": {"NO_TRADE": 100.0, "BUY_CE": 0.0, "BUY_PE": 0.0}}

        last_ts = f"{last_bar}|{int(bool(ignore_time_filter))}"   # cache per candle AND per mode
        if self._cache_ts == last_ts and self._cache is not None:
            res = dict(self._cache)
            res["is_new"] = False
            self._price(res, ce_ltp, pe_ltp)
            return res

        res = self._decide(candles, now, ignore_time_filter)
        self._price(res, ce_ltp, pe_ltp)
        res["is_new"] = True
        self._cache_ts, self._cache = last_ts, dict(res)
        if not ignore_time_filter:                     # research/back-fill calls are not real decisions
            self._log_prediction(res)
        return res

    def _decide(self, candles: pd.DataFrame, now: datetime, ignore_time: bool) -> Dict[str, Any]:
        feats = build_features(candles)
        row = feats.iloc[-1]
        last = candles.iloc[-1]
        cur_ts = pd.to_datetime(last["timestamp"])
        spot = float(last["close"])
        atr = float(row.get("atr_14", 15.0)) or 15.0
        probs = self.model.predict_proba(feats.iloc[[-1]])[0]
        p_no, p_ce, p_pe = (float(x) for x in probs)
        th = getattr(self.model, "class_precision_thresholds", {1: 0.45, 2: 0.45})
        th_ce, th_pe = float(th.get(1, 0.45)), float(th.get(2, 0.45))
        regime = self.regime_detector.detect_regime(candles.tail(120))
        tgt_pts = max(LABEL_TARGET_ATR * atr, LABEL_MIN_TARGET_PTS)
        stp_pts = max(LABEL_STOP_ATR * atr, LABEL_MIN_TARGET_PTS * LABEL_STOP_ATR / LABEL_TARGET_ATR)
        mins = float(extract_time_features(candles["timestamp"].iloc[[-1]])["minutes_since_open"].iloc[0])

        base = {
            "symbol": self.symbol, "timestamp": str(cur_ts),
            "candle_closed_at": str(cur_ts + timedelta(minutes=BAR_MINUTES)),
            "decided_at": now.isoformat(timespec="seconds"),
            "spot_price": spot, "atm_strike": round(spot / 50.0) * 50.0,
            "probabilities": {"NO_TRADE": round(p_no * 100, 1), "BUY_CE": round(p_ce * 100, 1), "BUY_PE": round(p_pe * 100, 1)},
            "thresholds": {"CE": round(th_ce * 100, 1), "PE": round(th_pe * 100, 1)},
            "market_regime": regime, "model_version": self.model_version,
            "validated": self.validated, "paper_mode": PAPER_TRADING_MODE,
            "model_report": {k: self.report.get(k) for k in ("oos_auc_ce", "oos_auc_pe", "holdout", "gate_reasons", "holdout_period")},
            "cv_precision_ce": round(float((self.report.get("holdout") or {}).get("target_hit_rate", 0)) * 100, 1),
            "cv_precision_pe": round(float((self.report.get("holdout") or {}).get("target_hit_rate", 0)) * 100, 1),
            "session_phase": int(row.get("session_phase", 2)),
            "atr_pts": round(atr, 1), "target_index_pts": round(tgt_pts, 1), "stop_index_pts": round(stp_pts, 1),
            "detection_mode": "ML_V12",
            # indicator values of the last CLOSED 5-min candle (dashboard tiles)
            "indicators": {k: (round(float(row.get(k)), 1) if row.get(k) is not None and np.isfinite(float(row.get(k))) else None)
                           for k in ("rsi_14", "adx_14", "di_diff")},
        }

        def no_trade(reason, quality="AVOID", signal="NO_TRADE", **extra):
            return {**base, "signal": signal, "confidence": round(max(p_ce, p_pe) * 100, 1),
                    "signal_quality": quality, "reason": reason, **extra}

        data_age = (now - (cur_ts + timedelta(minutes=BAR_MINUTES))).total_seconds()
        if not ignore_time and data_age > STALE_DATA_MAX_SEC:
            return no_trade(f"Data stale: last closed candle is {data_age/60:.0f} min old — no signals until the feed catches up",
                            stale=True)
        if not ignore_time and not (LABEL_FIRST_ENTRY_MIN <= mins <= LABEL_LAST_ENTRY_MIN):
            return no_trade("Outside signal window (9:25–14:45 candle closes)")
        rms = self.check_rms_safety(now, ignore_time)
        if not rms["allowed"]:
            return no_trade(rms["reason"], rms_blocked=True)

        if p_ce >= th_ce and p_ce > p_pe:
            signal, conf = "BUY_CE", p_ce
        elif p_pe >= th_pe and p_pe > p_ce:
            signal, conf = "BUY_PE", p_pe
        else:
            # early warning: probability approaching threshold
            if p_ce >= WATCH_PROB_FRACTION * th_ce and p_ce > p_pe:
                return no_trade(f"WATCH CE: momentum building ({p_ce*100:.0f}% vs {th_ce*100:.0f}% needed) — get ready",
                                quality="BUILDING", signal="WAIT", watch="BUY_CE")
            if p_pe >= WATCH_PROB_FRACTION * th_pe and p_pe > p_ce:
                return no_trade(f"WATCH PE: momentum building ({p_pe*100:.0f}% vs {th_pe*100:.0f}% needed) — get ready",
                                quality="BUILDING", signal="WAIT", watch="BUY_PE")
            return no_trade(f"No momentum start (CE {p_ce*100:.0f}% / PE {p_pe*100:.0f}%, need {th_ce*100:.0f}/{th_pe*100:.0f}%)")

        ok, why, gate = passes_gates(row, signal)
        if not ok:
            return no_trade(f"{signal} blocked — {why}", **gate)

        # cooldown (persisted across restarts)
        if self.last_fired_dir and self.last_fired_ts:
            bars = _bars_between(pd.Timestamp(self.last_fired_ts), cur_ts)
            if self.last_fired_dir == signal and bars < SAME_DIR_COOLDOWN_BARS:
                return no_trade(f"Cooldown — holding {signal} fired at {pd.Timestamp(self.last_fired_ts):%H:%M}", **gate)
            if self.last_fired_dir != signal and bars < REVERSE_COOLDOWN_BARS:
                return no_trade(f"Reversal cooldown — {self.last_fired_dir} fired {bars} bar(s) ago", **gate)

        if not self.validated and not PAPER_TRADING_MODE:
            return no_trade("Model not validated out-of-sample — live signals disabled", **gate)

        quality = _signal_quality(conf, self.validated)
        self.last_fired_dir, self.last_fired_ts = signal, str(cur_ts)
        save_signal_state(self.symbol, {"last_fired_dir": signal, "last_candle_ts": str(cur_ts),
                                        "signal_history": [], "last_fired_bar": 0, "bar_counter": 0, "reversal_count": 0})
        rsi = float(row.get("rsi_14", 50)); slope = float(row.get("ema20_slope_atr", 0)); r1 = float(row.get("ret1_atr", 0))
        up = signal == "BUY_CE"
        conf_details = {
            "rsi_confirms": bool((45 < rsi < 75) if up else (25 < rsi < 55)),
            "macd_confirms": bool(slope > 0 if up else slope < 0),
            "candles_confirm": bool(r1 > 0 if up else r1 < 0),
            "rsi_val": round(rsi, 1), "adx_val": round(float(row.get("adx_14", 0)), 1),
        }
        conf_details["total"] = int(conf_details["rsi_confirms"] + conf_details["macd_confirms"] + conf_details["candles_confirm"])
        logger.info("SIGNAL %s at %s close (p=%.2f, run=%.2f ATR, trap=%s, validated=%s)",
                    signal, cur_ts, conf, gate.get("run_atr", 0), gate.get("trap_score"), self.validated)
        return {**base, "signal": signal, "confidence": round(conf * 100, 1), "signal_quality": quality,
                "advice": _advice(quality, signal),
                "reason": f"Momentum START {signal}: p={conf*100:.0f}% ≥ {(th_ce if up else th_pe)*100:.0f}%, "
                          f"price only {gate.get('run_atr', 0):.1f} ATR into the move, trap {gate.get('trap_score', 0)}/10",
                "signal_confirmation": conf_details, "rms_passed": True,
                "rms_trades": rms.get("trades_today", 0), "rms_pnl": rms.get("pnl_today", 0.0), **gate}

    def _price(self, res: Dict[str, Any], ce_ltp: Optional[float], pe_ltp: Optional[float]):
        spot, k = res.get("spot_price"), res.get("atm_strike")
        if not spot:
            return
        t_years = max(1e-4, 2.0 / 365.0)
        iv = 0.13
        ce_live = ce_ltp is not None and float(ce_ltp) > 0
        pe_live = pe_ltp is not None and float(pe_ltp) > 0
        ce = float(ce_ltp) if ce_live else bs_price_ce(spot, k, t_years, RISK_FREE_RATE, iv)
        pe = float(pe_ltp) if pe_live else bs_price_pe(spot, k, t_years, RISK_FREE_RATE, iv)
        res["ce_premium"], res["pe_premium"] = round(ce, 2), round(pe, 2)
        sig = res.get("signal")
        entry = ce if sig == "BUY_CE" else pe if sig == "BUY_PE" else 0.0
        res["price_source"] = ("live_market" if (ce_live if sig == "BUY_CE" else pe_live) else "black_scholes") if entry else "n/a"
        tgt, stp = res.get("target_index_pts", 0), res.get("stop_index_pts", 0)
        if entry > 0:
            res["entry_premium"] = round(entry, 2)
            res["target_price"] = round(entry + DELTA * tgt, 2)
            res["sl_price"] = round(max(0.05, entry - DELTA * stp), 2)
            res["dynamic_targets"] = {
                "target_pct": round(DELTA * tgt / entry * 100, 1), "sl_pct": round(DELTA * stp / entry * 100, 1),
                "hold_time": "up to 30 min (exit at target, stop, or after 6 candles)",
                "vol_ratio": 1.0,
            }
        else:
            res.update({"entry_premium": 0.0, "target_price": 0.0, "sl_price": 0.0})

    def _log_prediction(self, res: Dict[str, Any]):
        """One row per closed candle decision."""
        try:
            init_db()
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM predictions WHERE symbol=? AND timestamp=? AND modelVersion=? LIMIT 1",
                        (res["symbol"], res["timestamp"], res["model_version"]))
            if cur.fetchone() is None:
                cur.execute("""INSERT INTO predictions (timestamp, symbol, signal, confidence, modelVersion, entryPrice)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (res["timestamp"], res["symbol"], res["signal"], res.get("confidence", 0.0),
                             res["model_version"], res.get("entry_premium") or None))
                conn.commit()
            conn.close()
        except Exception as e:
            logger.error("Failed to log prediction: %s", e)
