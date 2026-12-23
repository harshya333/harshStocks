"""
FastAPI ML Inference Server v4.0
==================================
Runs on port 3001. Next.js calls this for ML predictions.
Start: python -m ml_pipeline.api_server

V4 Endpoints:
  GET  /predict              — Get latest ML signal (strict v4 filters)
  GET  /health               — Model status
  GET  /metrics              — CV precision/recall + backtest metrics
  GET  /paper-trade/stats    — Real-time paper trading stats from PaperTracker
  GET  /paper-trade/summary  — DB-stored paper trade summary
  GET  /data/status          — Live data feeder status
  POST /data/refresh         — Manual data refresh
"""

import os
import sys
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional
import pandas as pd

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.concurrency import run_in_threadpool
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    import uvicorn
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False
    print("[ERROR] FastAPI not installed. Run: pip install fastapi uvicorn")
    sys.exit(1)

from .config import MODELS_DIR, DB_PATH, PAPER_TRADING_MODE
from .db_manager import load_candles, load_candles_with_futures_volume, init_db, get_connection
from .inference import ProductionInferenceEngine
from .live_data_feeder import start_feeder, stop_feeder, get_feeder_status
from .paper_tracker import PaperTradingTracker

logger = logging.getLogger("APIServer")


class _NoiseFilter(logging.Filter):
    """Drop harmless noise that flooded ml_server.log (20 MB+):
    - Windows Proactor 'ConnectionResetError [WinError 10054]' when a client (watchdog) hangs up
    - access-log lines for the watchdog's /health ping every 10 s"""
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "_call_connection_lost" in msg:
            return False
        if record.exc_info and isinstance(record.exc_info[1], ConnectionResetError):
            return False
        if record.name == "uvicorn.access" and '"GET /health' in msg:
            return False
        return True


logging.getLogger("asyncio").addFilter(_NoiseFilter())
logging.getLogger("uvicorn.access").addFilter(_NoiseFilter())
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

# ─── App Setup ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="NIFTY Options ML API v4",
    description="Real-time options signal generation — strict V4 filters, same paper/live quality",
    version="4.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global engine + tracker (loaded once at startup)
engine:  Optional[ProductionInferenceEngine] = None
tracker: Optional[PaperTradingTracker]       = None

# V11: Feature cache to avoid rebuilding 120 features on 300 candles every request
# Cache invalidated when new candle arrives (different timestamp)
_feature_cache = {
    "last_candle_ts": None,
    "candle_count": 0,
    "last_predict_time": __import__("time").time(),
}

# V11: Track server start time for health/freshness
import time as _time
_server_start_time = _time.time()


def _preload_ml_libs() -> bool:
    """Import scikit-learn and LightGBM once, here, before the background threads start. LightGBM checks for
    scikit-learn only on its first import; when two threads import them for the first time together, that check can
    fail and lightgbm.LGBMClassifier stays unusable for the whole process (1 Dec 2026: the order-flow EOD training
    failed with 'scikit-learn is required for lightgbm.sklearn' although it is installed)."""
    try:
        import sklearn.base, sklearn.metrics  # noqa: F401
        import lightgbm  # noqa: F401
        from lightgbm.compat import SKLEARN_INSTALLED
    except Exception as e:
        logger.warning("ML libraries failed to load: %s", e)
        return False
    if not SKLEARN_INSTALLED:
        logger.warning("LightGBM cannot see scikit-learn: order-flow training and scoring will fail")
    return bool(SKLEARN_INSTALLED)


@app.on_event("startup")
async def startup():
    global engine, tracker
    init_db()
    engine  = ProductionInferenceEngine(symbol="NIFTY")
    tracker = PaperTradingTracker.load_from_db()
    logger.info("ML Inference Engine ready. Model: %s", engine.model_version)
    logger.info("Paper tracker loaded: %d historical trades", len(tracker.closed_trades))
    _preload_ml_libs()
    # Live data feeder starts as background thread (non-blocking)
    import threading
    import os as _os
    if _os.getenv("ML_DISABLE_FEEDER") == "1":
        logger.info("Live data feeder disabled (ML_DISABLE_FEEDER=1)")
        return
    def _start_feeder():
        try:
            start_feeder()  # V12: fetches right after every 5-min candle closes
            logger.info("Live data feeder thread started")
        except Exception as e:
            logger.warning("Live data feeder failed to start: %s", e)
    threading.Thread(target=_start_feeder, daemon=True, name="FeederStarter").start()
    # V13: news collection + decision-engine tables
    try:
        from .news_events import start_news_loop
        start_news_loop()
    except Exception as e:
        logger.warning("News loop failed to start: %s", e)
    def _fit_if_missing():
        from .decision_engine import SCENARIO_PATH, EDGES_PATH, fit_scenario_model, fit_setup_edges
        if not SCENARIO_PATH.exists() or not EDGES_PATH.exists():
            df = load_candles_with_futures_volume("NIFTY", "FIVE_MINUTE")
            fit_scenario_model(df); fit_setup_edges(df)
            logger.info("Decision engine tables fitted")
    threading.Thread(target=_fit_if_missing, daemon=True, name="DecisionFit").start()
    # V13-A: real-time tick stream (Angel One WebSocket) — runs only in market hours
    try:
        from .tick_stream import start_stream
        start_stream()
        logger.info("Tick stream service started")
    except Exception as e:
        logger.warning("Tick stream failed to start: %s", e)
    # V14: option-setup paper trading with REAL quotes (ATC) + contract registry refresh
    threading.Thread(target=_option_setup_loop, daemon=True, name="OptionSetupLoop").start()
    # Scalping dashboard: separate engine + separate paper table (independent of ATC)
    threading.Thread(target=_scalp_loop, daemon=True, name="ScalpLoop").start()
    # MR1: the frozen MR-1 rule as visible PAPER signals (owner, 22 Dec 2026: "Yes, add it"); NOT PROVEN, never an order
    try:
        from .fade_live import loop as _fade_loop
        threading.Thread(target=_fade_loop, daemon=True, name="FadeLive").start()
    except Exception as e:
        logger.warning("MR1 paper signals failed to start: %s", e)
    # Research data: per-minute option order-flow snapshots from the tick stream (no signals, no orders)
    threading.Thread(target=_flow_loop, daemon=True, name="FlowRecorder").start()
    # Part U: live order-flow engine (SHADOW unless the model passed AND the owner switched signals on)
    try:
        from .orderflow_live import start as _of_live_start
        _of_live_start()
    except Exception as e:
        logger.warning("order-flow live engine failed to start: %s", e)
    # live health alerts (stream, ticks, recording, disk, backup) -> /health/alerts + Windows notification
    try:
        from .health_monitor import start as _health_start
        _health_start()
    except Exception as e:
        logger.warning("health monitor failed to start: %s", e)


_flow_eod: dict = {}


def _flow_loop():
    import time as _time
    from .flow_recorder import init_table, record_minute, record_second, flush_seconds
    try:
        init_table()
    except Exception as e:
        logger.warning("flow table init failed: %s", e)
    while True:
        try:
            now = datetime.now()
            if now.weekday() < 5 and "09:15" <= now.strftime("%H:%M") <= "15:30":
                record_second(now)          # per-second file (scalping research)
                record_minute(now)          # per-minute table
                _time.sleep(0.2)
            else:
                flush_seconds()
                # after the close: build order-flow features/labels and run the (guarded) walk-forward model once a day
                if now.weekday() < 5 and now.strftime("%H:%M") >= "15:35" and _flow_eod.get("day") != now.date():
                    _flow_eod["day"] = now.date()
                    try:
                        from .orderflow_features import build_all, train_walkforward
                        built = build_all()
                        rep = train_walkforward()
                        logger.info("order-flow EOD: built %s, model status %s", built, rep.get("status"))
                    except Exception as e:
                        logger.warning("order-flow EOD job failed: %s", e)
                    try:                    # Part U: shadow rows, live/EOD parity check, next session's models
                        from .orderflow_live import eod as _of_live_eod
                        _of_live_eod(now.date().isoformat())
                    except Exception as e:
                        logger.warning("order-flow live EOD failed: %s", e)
                    try:                    # Part R: descriptive trade post-mortem (never changes any rule)
                        from .scalp_postmortem import build as _pm_build
                        pm = _pm_build()
                        logger.info("scalp post-mortem: %s closed, %s with recording", pm["n_closed"], pm["n_recorded"])
                    except Exception as e:
                        logger.warning("scalp post-mortem failed: %s", e)
                    try:                    # copy the irreplaceable data to the backup folder(s), verified
                        from .data_backup import run as _backup_run
                        _backup_run()
                    except Exception as e:
                        logger.warning("data backup failed: %s", e)
                _time.sleep(30)
        except Exception as e:
            logger.warning("flow loop error: %s", e)
            _time.sleep(5)


def _scalp_loop():
    """Every ~1 s in market hours: manage SCALPING paper positions (live bid only). Independent of ATC."""
    import time as _time
    from .scalp_engine import candle_size_step, p2_step, init_table, monitor_step, strategy_step
    try:
        init_table()
    except Exception as e:
        logger.warning("scalp table init failed: %s", e)
    while True:
        try:
            now = datetime.now()
            if now.weekday() < 5 and "09:15" <= now.strftime("%H:%M") <= "15:30":
                monitor_step(now)
                try:
                    strategy_step(now)          # evaluates once per newly closed 1-min bar
                except Exception as e:
                    logger.warning("scalp strategy step error: %s", e)
                try:
                    p2_step(now)        # P2 practice signals (Part AH rule; paper only)
                except Exception as e:
                    logger.warning("scalp P2 step error: %s", e)
                try:
                    candle_size_step(now)   # Part AS candle size panel (size only; no signal, no trade)
                except Exception as e:
                    logger.warning("scalp candle-size step error: %s", e)
                _time.sleep(1.0)
            else:
                _time.sleep(30)
        except Exception as e:
            logger.warning("scalp loop error: %s", e)
            _time.sleep(5)


def _option_setup_loop():
    """Every ~20 s in market hours: evaluate the ATC setup, open/manage/close its paper trades using
    live bid/ask quotes. Never places real orders."""
    import time as _time
    from .option_setups import paper_step
    from .option_history import register_contracts
    from .live_data_feeder import _get_client
    try:
        register_contracts()
    except Exception as e:
        logger.warning("contract registry refresh failed: %s", e)
    last_reg = datetime.now().date()
    while True:
        try:
            now = datetime.now()
            if now.date() != last_reg:
                register_contracts()
                last_reg = now.date()
            hm = now.strftime("%H:%M")
            if now.weekday() < 5 and "09:20" <= hm <= "15:15":
                candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE", limit=1500)
                last = pd.to_datetime(candles["timestamp"].iloc[-1]) if len(candles) else None
                if last is not None and last.date() == now.date():
                    spot = None
                    try:
                        from .tick_stream import live_snapshot
                        ix = (live_snapshot() or {}).get("index") or {}
                        spot = ix.get("ltp") if ix.get("live") else None
                    except Exception:
                        pass
                    client = _get_client()
                    if client is not None:
                        paper_step(candles, client, now, spot)
        except Exception as e:
            logger.warning("option setup loop error (continuing): %s", e)
        _time.sleep(20)


# ─── Models ──────────────────────────────────────────────────────────────────

class PaperTradeLog(BaseModel):
    signal: str
    entry_price: float
    exit_price: float
    entry_time: str
    exit_time: str
    exit_reason: str   # TARGET_HIT / STOPLOSS_HIT / MANUAL / TRAILING_SL
    notes: Optional[str] = ""


# ─── Endpoints ───────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    import time as _t
    if engine is None or engine.model is None:
        return {"status": "degraded", "model": None, "paper_mode": PAPER_TRADING_MODE}
    uptime_sec = int(_t.time() - _server_start_time)
    return {
        "status": "ok",
        "model_version": engine.model_version,
        "model_validated": engine.validated,
        "paper_mode": PAPER_TRADING_MODE,
        "timestamp": datetime.now().isoformat(),
        "server_time": datetime.now().isoformat(),
        "uptime_seconds": uptime_sec,
        "last_predict_age_sec": int(_t.time() - _feature_cache.get("last_predict_time", _t.time())),
    }


@app.get("/predict")
async def predict(
    ignore_time: bool = False,
    ce_ltp: Optional[float] = None,
    pe_ltp: Optional[float] = None
):
    """
    V10 Main prediction endpoint.
    Returns signal + confidence + dynamic targets + real option pricing.
    Strict filters: timestamp-deduplicated stabilizer, trap score gate, regime filter.
    Wrapped in full exception safety — server NEVER crashes from prediction errors.
    """
    if engine is None or engine.model is None:
        raise HTTPException(status_code=503, detail="Model not loaded — run train.py first")

    try:
        import time as _t
        t0 = _t.time()
        
        # V10: Only load last 400 candles for prediction (not all 5000+)
        # Features need ~50 candles lookback, 400 gives plenty of buffer
        candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE", limit=600)
        if len(candles) < 60:
            raise HTTPException(status_code=503, detail=f"Insufficient data: {len(candles)} candles (need 60+)")

        # V11: Check if candle data is same as cached — skip redundant computation
        last_ts = str(candles.iloc[-1].get("timestamp", ""))
        n_candles = len(candles)
        cache_hit = (
            _feature_cache["last_candle_ts"] == last_ts 
            and _feature_cache["candle_count"] == n_candles
        )
        
        result     = engine.predict(candles, ignore_time_filter=ignore_time, ce_ltp=ce_ltp, pe_ltp=pe_ltp)
        try:
            last_bar = pd.to_datetime(candles["timestamp"].iloc[-1])
            result["data_age_sec"] = int((datetime.now() - last_bar).total_seconds()) - 300
        except Exception:
            pass
        
        # Update cache tracking
        _feature_cache["last_candle_ts"] = last_ts
        _feature_cache["candle_count"] = n_candles
        _feature_cache["last_predict_time"] = _t.time()

        elapsed_ms = (_t.time() - t0) * 1000
        if elapsed_ms > 5000:
            logger.warning("Predict took %.0fms (slow!)", elapsed_ms)
        
        # V11: Add server freshness info to response
        result["server_time"] = datetime.now().isoformat()
        result["predict_latency_ms"] = round(elapsed_ms, 0)

        # V13: check open paper trades against each NEW closed candle (exits never ran before)
        if tracker and not ignore_time and result.get("is_new"):
            try:
                ts = pd.to_datetime(candles["timestamp"])
                row = candles[ts == pd.to_datetime(result.get("timestamp"))]
                if len(row):
                    tracker.update_open_trades(row.iloc[-1].to_dict())
            except Exception as te:
                logger.warning("Paper exit check failed (non-fatal): %s", te)

        # Paper-trade each signal ONCE (decisions are cached per closed candle)
        if tracker and not ignore_time and result.get("is_new") and result.get("signal") in ("BUY_CE", "BUY_PE"):
            try:
                tracker.on_signal(result)
            except Exception as te:
                logger.warning("Paper tracker error (non-fatal): %s", te)

        return result
    except HTTPException:
        raise  # Re-raise HTTP exceptions as-is
    except Exception as e:
        logger.error("Predict endpoint error (returning safe fallback): %s", e, exc_info=True)
        return {
            "symbol": "NIFTY",
            "timestamp": datetime.now().isoformat(),
            "signal": "NO_TRADE",
            "confidence": 0.0,
            "signal_quality": "AVOID",
            "reason": f"Internal error (auto-recovered): {str(e)[:100]}",
            "probabilities": {"NO_TRADE": 100.0, "BUY_CE": 0.0, "BUY_PE": 0.0},
            "model_version": engine.model_version if engine else "unknown",
            "paper_mode": PAPER_TRADING_MODE,
        }


@app.get("/metrics")
async def metrics():
    """Return model CV metrics for dashboard display."""
    metrics_path = MODELS_DIR / "nifty_metrics.json"
    if not metrics_path.exists():
        raise HTTPException(status_code=404, detail="No metrics file found")
    with open(metrics_path) as f:
        return json.load(f)


@app.get("/model/report")
async def model_report():
    """V12: honest out-of-sample report of the loaded model."""
    if engine is None or engine.model is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return {"model_version": engine.model_version, "validated": engine.validated, **engine.report}


@app.post("/model/reload")
async def model_reload():
    """V12: load a freshly trained model without restarting the server."""
    engine.load_model()
    return {"reloaded": True, "model_version": engine.model_version, "validated": engine.validated}


# ─── V13 decision-support endpoints ───────────────────────────────────────────

@app.get("/context")
async def context():
    from .market_context import get_context
    return await run_in_threadpool(get_context)      # network calls: never on the event loop (21 Dec 2026)


@app.get("/news")
async def news(hours: int = 18, min_impact: float = 2.0):
    from .news_events import recent_news, upcoming_events
    return {"news": recent_news(hours=hours, min_impact=min_impact, limit=25), "events": upcoming_events(hours_ahead=72)}


@app.get("/risk")
async def risk():
    from .decision_engine import risk_state
    return risk_state()


@app.get("/decision")
async def decision():
    """Full decision-support view for the last CLOSED candle (never a forming one)."""
    from .decision_engine import build_decision
    from .market_context import get_context, option_chain_levels
    from .news_events import recent_news, upcoming_events, assess_reactions
    try:
        candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE", limit=900)
        ml = engine.predict(candles.copy()) if engine else {}
        # Network fetches (NSE, Angel, Yahoo) run in a worker thread: on the event loop they froze every page and
        # the health check for 4-15 s (21 Dec 2026). The model call stays where it was.
        ctx = await run_in_threadpool(get_context)
        spot = float(candles["close"].iloc[-1])
        try:
            assess_reactions(candles.tail(400), float((ml or {}).get("atr_pts") or 15.0))
        except Exception as e:
            logger.warning("news reaction check failed: %s", e)
        chain = await run_in_threadpool(option_chain_levels, spot)
        try:
            from .tick_stream import live_snapshot, status as stream_status
            stream = {**live_snapshot(), "stream": stream_status()}
        except Exception:
            stream = {}
        from .option_setups import clean as _clean    # NaN/inf -> null (live tick values can be NaN)
        return await run_in_threadpool(lambda: _clean(build_decision(      # read-only, 3-6 s of features + DB reads
            candles, ml or {}, ctx, recent_news(hours=18, min_impact=2.0, limit=15),
            upcoming_events(hours_ahead=30), chain if "error" not in chain else {}, stream=stream)))
    except Exception as e:
        logger.error("decision failed: %s", e, exc_info=True)
        return {"action": "NO_TRADE", "no_trade_reasons": [f"SYSTEM: decision engine error ({str(e)[:120]})"]}


@app.get("/setups")
async def setups():
    """V14: live status of the option-buying setup(s) with the full option plan."""
    from .option_setups import evaluate
    candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE", limit=1500)
    spot = None
    try:
        from .tick_stream import live_snapshot
        ix = (live_snapshot() or {}).get("index") or {}
        spot = ix.get("ltp") if ix.get("live") else None
    except Exception:
        pass
    return evaluate(candles, datetime.now(), spot)


@app.get("/setups/paper")
async def setups_paper(limit: int = 50):
    from .option_setups import paper_trades, validation_status
    return {"validation": validation_status(), "trades": paper_trades(limit)}


@app.get("/options/research")
async def options_research():
    """V14: option-buyer research results (calibration, strategy re-scoring, option-P&L model)."""
    from .option_setups import clean
    out = {}
    for name in ("option_calibration", "option_backtest_report", "option_edge_report", "atc_evidence"):
        p = MODELS_DIR / f"{name}.json"
        if p.exists():
            try:
                out[name] = json.loads(p.read_text())
            except Exception:
                out[name] = "unreadable"
    return clean(out)


class PositionIn(BaseModel):
    side: str                 # CE / PE
    entry_spot: float
    entry_premium: float = 0.0
    stop: float
    t1: float
    t2: float
    t3: float
    entry_time: str
    booked_t1: bool = False
    booked_t2: bool = False


@app.post("/position/advice")
async def position_advice(p: PositionIn):
    """Exit intelligence for an open position: HOLD / BOOK_PARTIAL / MOVE_STOP / TIGHTEN / EXIT."""
    from .decision_engine import exit_advice
    from .news_events import recent_news
    candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE", limit=600)
    return exit_advice(candles, p.dict(), news=recent_news(hours=6, min_impact=2.0, limit=25))


@app.get("/stream/status")
def stream_status():
    from .tick_stream import status
    from .raw_recorder import status as raw_status
    return {**status(), "raw_recorder": raw_status()}


@app.get("/stream/live")
def stream_live():
    """Latest ticks (index, VIX, future, ATM options) with exchange timestamps and age."""
    from .tick_stream import live_snapshot, status
    return {**live_snapshot(), "stream": {k: status().get(k) for k in ("connected", "seconds_since_last_message", "ticks", "reconnects", "last_error")}}


# ─── Scalping dashboard (separate engine; NOT ATC) ─────────────────────────────
class ScalpOpenIn(BaseModel):
    token: str
    lots: int = 1
    target_pts: Optional[float] = None
    stop_pts: Optional[float] = None
    note: str = ""


class ScalpCloseIn(BaseModel):
    id: int


@app.get("/scalp/overview")
def scalp_overview():
    from .scalp_engine import overview, clean
    return clean(overview())


@app.get("/scalp/signal")
def scalp_signal():
    """Minimal NIFTY 50 SCALPING page: one decision + active positions."""
    from .scalp_engine import signal_view, clean
    return clean(signal_view())


@app.get("/scalp/candle-size")
def scalp_candle_size():
    """Part AS: size band for the 3-min / 5-min candle in progress. Direction is not forecast."""
    from .scalp_engine import candle_size_view, clean
    return clean(candle_size_view())


@app.get("/scalp/ml-status")
def scalp_ml_status():
    """Order-flow scalping model: sessions recorded, labels, walk-forward status (research; no signals)."""
    from .orderflow_features import status
    from .scalp_engine import clean
    return clean(status())


@app.get("/scalp/orderflow-live")
def scalp_orderflow_live():
    """Part U: live order-flow engine state (mode SHADOW/SIGNALS, last decision, parity check)."""
    from .orderflow_live import status as _st
    from .scalp_engine import clean
    return clean(_st())


@app.get("/health/alerts")
def health_alerts():
    """Active live-health alerts (empty list = all fine) and the backup state."""
    from .health_monitor import alerts
    from .data_backup import status as backup_status
    from .scalp_engine import clean
    return clean({**alerts(), "backup": backup_status()})


@app.get("/scalp/postmortem")
def scalp_postmortem():
    """Part R: descriptive post-mortem of closed scalping paper trades (built after 15:35; never a test)."""
    from .scalp_postmortem import cached
    from .scalp_engine import clean
    return clean(cached())


@app.get("/scalp/trades")
def scalp_trades(limit: int = 100, source: Optional[str] = None):
    from .scalp_engine import trades, clean
    return clean({"trades": trades(limit, source)})


@app.get("/scalp/analytics")
def scalp_analytics():
    from .scalp_engine import analytics, clean
    return clean(analytics())


@app.post("/scalp/paper/open")
async def scalp_open(p: ScalpOpenIn):
    from .scalp_engine import open_paper
    return open_paper(p.token, p.lots, p.target_pts, p.stop_pts, p.note, source="MANUAL")


@app.post("/scalp/paper/close")
async def scalp_close(p: ScalpCloseIn):
    from .scalp_engine import close_paper
    return close_paper(p.id, "MANUAL")


@app.get("/features/importance")
async def feature_importance():
    """Top features by LightGBM importance."""
    imp_path = MODELS_DIR / "nifty_feature_importance.json"
    if not imp_path.exists():
        raise HTTPException(status_code=404, detail="No feature importance file")
    with open(imp_path) as f:
        return json.load(f)


@app.post("/paper-trade/log")
async def log_paper_trade(trade: PaperTradeLog):
    """Log paper trade result for tracking P&L."""
    try:
        conn = get_connection()
        cur = conn.cursor()

        # Calculate P&L
        gross_pnl = trade.exit_price - trade.entry_price
        lot_size = 65  # NIFTY lot size
        gross_pnl_rupees = gross_pnl * lot_size
        entry_pct = (trade.exit_price - trade.entry_price) / trade.entry_price * 100

        # SQLite has no UPDATE ... ORDER BY/LIMIT by default -> target the row id
        cur.execute("""
        UPDATE predictions
        SET exitPrice = ?, pnlPoints = ?, exitReason = ?
        WHERE id = (SELECT id FROM predictions
                    WHERE symbol = 'NIFTY' AND signal = ? AND exitPrice IS NULL
                    ORDER BY timestamp DESC LIMIT 1);
        """, (trade.exit_price, gross_pnl_rupees, trade.exit_reason, trade.signal))
        conn.commit()
        conn.close()

        return {
            "logged": True,
            "gross_pnl_rupees": round(gross_pnl_rupees, 2),
            "pct_change": round(entry_pct, 2),
            "exit_reason": trade.exit_reason,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/paper-trade/stats")
async def paper_trade_stats():
    """V4: Real-time paper trading performance from PaperTracker."""
    if tracker is None:
        raise HTTPException(status_code=503, detail="Paper tracker not initialized")
    return tracker.get_stats()


@app.get("/paper-trade/summary")
async def paper_trade_summary():
    """Paper trading performance summary."""
    try:
        conn = get_connection()
        cur = conn.cursor()

        cur.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN pnlPoints > 0 THEN 1 ELSE 0 END) as wins,
            SUM(CASE WHEN pnlPoints <= 0 THEN 1 ELSE 0 END) as losses,
            SUM(pnlPoints) as total_pnl,
            AVG(pnlPoints) as avg_pnl,
            MAX(pnlPoints) as best_trade,
            MIN(pnlPoints) as worst_trade,
            AVG(confidence) as avg_confidence
        FROM predictions
        WHERE symbol = 'NIFTY' AND signal != 'NO_TRADE'
        AND exitPrice IS NOT NULL;
        """)
        row = cur.fetchone()

        cur.execute("""
        SELECT signal, COUNT(*) as count, AVG(confidence) as avg_conf
        FROM predictions WHERE symbol = 'NIFTY' AND signal != 'NO_TRADE'
        GROUP BY signal;
        """)
        by_signal = [{"signal": r[0], "count": r[1], "avg_confidence": round(r[2] or 0, 1)}
                     for r in cur.fetchall()]

        conn.close()

        total = row[0] or 0
        wins = row[1] or 0
        return {
            "total_trades": total,
            "wins": wins,
            "losses": row[2] or 0,
            "win_rate_pct": round(wins / max(total, 1) * 100, 1),
            "total_pnl_rupees": round(row[3] or 0, 2),
            "avg_pnl_rupees": round(row[4] or 0, 2),
            "best_trade_rupees": round(row[5] or 0, 2),
            "worst_trade_rupees": round(row[6] or 0, 2),
            "avg_confidence_pct": round(row[7] or 0, 1),
            "by_signal": by_signal,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/candles/count")
async def candle_count():
    """How many candles in DB."""
    candles = load_candles_with_futures_volume(symbol="NIFTY", timeframe="FIVE_MINUTE")
    return {"count": len(candles), "sufficient_for_inference": len(candles) >= 50}


@app.get("/data/flow-status")
def flow_status():
    """Order-flow recorder health: rows saved, last snapshot, stale rows skipped, errors."""
    from .flow_recorder import status
    return status()


@app.get("/data/status")
async def data_status():
    """Live data feeder status — shows data freshness."""
    return get_feeder_status()


@app.post("/data/refresh")
async def data_refresh():
    """Manually trigger a data refresh from Angel One (bypass the 60s timer)."""
    from .live_data_feeder import _fetch_and_save
    success = _fetch_and_save()
    status  = get_feeder_status()
    return {"triggered": True, "success": success, **status}


# ─── Run ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("ml_pipeline.api_server:app", host=os.getenv("ML_HOST", "0.0.0.0"), port=3001, reload=False)

