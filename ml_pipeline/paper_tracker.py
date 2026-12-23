"""
Real-Time Paper Trading Tracker v4.0
=====================================
Tracks every signal in real-time, simulates entry/exit, calculates P&L.
Stores to DB table `paper_trades`. Provides running stats for UI.

Usage:
  tracker = PaperTradingTracker()
  tracker.on_signal(signal_result)      # call when signal fires
  tracker.update_open_trades(candles)   # call every bar to check exits
  stats = tracker.get_stats()           # for UI display
"""

import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

from .config import RISK_FREE_RATE, LOT_SIZE_NIFTY
from .features import bs_price_ce, bs_price_pe
from .db_manager import get_connection, init_db

logger = logging.getLogger("PaperTracker")

# Costs (Angel One structure)
BROKERAGE    = 20.0         # Rs.20 per order
STT_RATE     = 0.000625
EXCHANGE     = 0.00053
GST_RATE     = 0.18
STAMP        = 0.00003
SLIPPAGE     = 2.0          # Rs.2 per leg


def _trade_cost(entry: float, exit_p: float, lot_size: int) -> float:
    slip       = SLIPPAGE * 2
    brok       = BROKERAGE * 2
    buy_turn   = entry  * lot_size
    sell_turn  = exit_p * lot_size
    stt        = sell_turn * STT_RATE
    exch       = (buy_turn + sell_turn) * EXCHANGE
    gst        = (brok + exch) * GST_RATE
    stamp      = buy_turn * STAMP
    return slip + brok + stt + exch + gst + stamp


class PaperTradingTracker:
    """
    Lightweight in-memory paper trading tracker.
    Persists results to DB for dashboard display.
    """

    def __init__(self, lot_size: int = LOT_SIZE_NIFTY):
        self.lot_size    = lot_size
        self.open_trades: List[Dict] = []
        self.closed_trades: List[Dict] = []
        init_db()
        self._ensure_table()

    def _ensure_table(self):
        """Create paper_trades table if not exists."""
        try:
            conn = get_connection()
            cur  = conn.cursor()
            cur.execute("""
            CREATE TABLE IF NOT EXISTS paper_trades (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_time   TEXT,
                exit_time    TEXT,
                signal       TEXT,
                confidence   REAL,
                entry_price  REAL,
                exit_price   REAL,
                exit_reason  TEXT,
                gross_pnl    REAL,
                costs        REAL,
                net_pnl      REAL,
                win          INTEGER,
                regime       TEXT,
                spot_price   REAL
            );
            """)
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error("Table creation failed: %s", e)

    def on_signal(self, signal_result: Dict[str, Any]) -> Optional[Dict]:
        """
        Call when a new signal fires. Opens a paper trade.
        signal_result: the dict returned by ProductionInferenceEngine.predict()
        """
        sig = signal_result.get("signal", "NO_TRADE")
        if sig not in ("BUY_CE", "BUY_PE"):
            return None

        entry_prem = signal_result.get("entry_premium", 0.0)
        if entry_prem <= 0:
            logger.warning("Signal %s has no entry premium, skipping paper trade", sig)
            return None

        target_pct = signal_result.get("dynamic_targets", {}).get("target_pct", 8.0)
        sl_pct     = signal_result.get("dynamic_targets", {}).get("sl_pct",     4.0)

        trade = {
            "id":           len(self.closed_trades) + len(self.open_trades) + 1,
            "signal":       sig,
            "confidence":   signal_result.get("confidence", 0.0),
            "entry_time":   signal_result.get("timestamp", str(datetime.now())),
            "entry_price":  entry_prem + SLIPPAGE,  # slippage on entry
            "target_price": entry_prem * (1 + target_pct / 100),
            "sl_price":     entry_prem * (1 - sl_pct / 100),
            "current_sl":   entry_prem * (1 - sl_pct / 100),
            "spot_at_entry":signal_result.get("spot_price", 0.0),
            "atm_strike":   signal_result.get("atm_strike", 0.0),
            # V13: index-based exits (same levels the plan shows) — option P&L ~ delta x index move
            "target_index_pts": float(signal_result.get("target_index_pts") or 0.0),
            "stop_index_pts":   float(signal_result.get("stop_index_pts") or 0.0),
            "regime":       signal_result.get("market_regime", {}).get("regime", "UNKNOWN"),
            "bars_held":    0,
            "max_bars":     6,   # V12: same 30-min horizon the model was trained on
        }

        self.open_trades.append(trade)
        logger.info("Paper trade opened: %s @ %.2f | target=%.2f SL=%.2f",
                    sig, trade["entry_price"], trade["target_price"], trade["sl_price"])
        return trade

    def update_open_trades(self, current_candle: Dict[str, Any]) -> List[Dict]:
        """
        V13: called on EVERY new closed 5-min candle (api_server). Previously this was never
        called, so paper trades never closed and the daily-loss limit could never trigger.
        Exits are checked on the INDEX (stop first, conservative), and the option exit price
        is entry premium +/- delta(0.5) x index move.
        """
        spot_h = float(current_candle.get("high", 0.0))
        spot_l = float(current_candle.get("low", 0.0))
        spot_c = float(current_candle.get("close", 0.0))
        ts = str(current_candle.get("timestamp", datetime.now()))
        DELTA = 0.5
        closed_this_bar, remaining = [], []
        for trade in self.open_trades:
            if ts <= str(trade["entry_time"]):
                remaining.append(trade); continue
            trade["bars_held"] += 1
            d = 1 if trade["signal"] == "BUY_CE" else -1
            e_spot = float(trade.get("spot_at_entry") or 0.0)
            stp, tgt = trade.get("stop_index_pts") or 0.0, trade.get("target_index_pts") or 0.0
            exit_pts, reason = None, None
            if e_spot and stp and ((spot_l - (e_spot - stp)) <= 0 if d > 0 else (spot_h - (e_spot + stp)) >= 0):
                exit_pts, reason = -stp, "stop_loss"
            elif e_spot and tgt and ((spot_h - (e_spot + tgt)) >= 0 if d > 0 else (spot_l - (e_spot - tgt)) <= 0):
                exit_pts, reason = tgt, "target"
            elif trade["bars_held"] >= trade["max_bars"] or ts[11:16] >= "15:15":
                exit_pts, reason = (spot_c - e_spot) * d, "time_exit"
            if exit_pts is None:
                remaining.append(trade); continue
            entry = trade["entry_price"]
            exit_price = max(0.5, entry + DELTA * exit_pts - SLIPPAGE)
            gross = (exit_price - entry) * self.lot_size
            costs = _trade_cost(entry, exit_price, self.lot_size)
            closed = {**trade, "exit_time": ts, "exit_price": round(exit_price, 2), "exit_reason": reason,
                      "gross_pnl": round(gross, 2), "costs": round(costs, 2), "net_pnl": round(gross - costs, 2),
                      "win": (gross - costs) > 0}
            self.closed_trades.append(closed)
            closed_this_bar.append(closed)
            self._save_trade(closed)
            logger.info("Paper trade closed: %s %s | Entry=%.2f Exit=%.2f | PnL=Rs.%.0f",
                        trade["signal"], reason, entry, exit_price, gross - costs)
        self.open_trades = remaining
        return closed_this_bar

    def _save_trade(self, trade: Dict):
        """Persist closed trade to DB."""
        try:
            conn = get_connection()
            cur  = conn.cursor()
            cur.execute("""
            INSERT INTO paper_trades
              (entry_time, exit_time, signal, confidence, entry_price, exit_price,
               exit_reason, gross_pnl, costs, net_pnl, win, regime, spot_price)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                trade.get("entry_time"),  trade.get("exit_time"),
                trade.get("signal"),      trade.get("confidence"),
                trade.get("entry_price"), trade.get("exit_price"),
                trade.get("exit_reason"), trade.get("gross_pnl"),
                trade.get("costs"),       trade.get("net_pnl"),
                int(trade.get("win", False)), trade.get("regime"),
                trade.get("spot_at_entry"),
            ))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error("Save trade failed: %s", e)

    def get_stats(self) -> Dict[str, Any]:
        """Returns running paper trading statistics for UI display."""
        if not self.closed_trades:
            return {
                "total_trades":   0,
                "wins":           0,
                "losses":         0,
                "win_rate":       0.0,
                "profit_factor":  0.0,
                "net_pnl":        0.0,
                "avg_win":        0.0,
                "avg_loss":       0.0,
                "last_5_trades":  [],
                "open_trades":    len(self.open_trades),
                "status":         "No trades yet — waiting for signal",
            }

        wins   = [t for t in self.closed_trades if t["win"]]
        losses = [t for t in self.closed_trades if not t["win"]]
        win_rate     = len(wins) / len(self.closed_trades) * 100
        gross_profit = sum(t["net_pnl"] for t in wins)
        gross_loss   = abs(sum(t["net_pnl"] for t in losses))
        pf = gross_profit / gross_loss if gross_loss > 0 else float("inf")
        net_pnl = sum(t["net_pnl"] for t in self.closed_trades)

        return {
            "total_trades":  len(self.closed_trades),
            "wins":          len(wins),
            "losses":        len(losses),
            "win_rate":      round(win_rate, 1),
            "profit_factor": round(pf, 2),
            "net_pnl":       round(net_pnl, 2),
            "avg_win":       round(float(np.mean([t["net_pnl"] for t in wins])), 2)   if wins else 0.0,
            "avg_loss":      round(float(np.mean([t["net_pnl"] for t in losses])), 2) if losses else 0.0,
            "last_5_trades": self.closed_trades[-5:][::-1],
            "open_trades":   len(self.open_trades),
            "status":        "GOOD" if pf >= 1.5 and win_rate >= 55 else
                             "IMPROVING" if pf >= 1.0 else "POOR — do not go live",
        }

    @classmethod
    def load_from_db(cls, lot_size: int = LOT_SIZE_NIFTY) -> "PaperTradingTracker":
        """Load historical paper trades from DB for UI display."""
        tracker = cls(lot_size=lot_size)
        try:
            conn = get_connection()
            rows = pd.read_sql("SELECT * FROM paper_trades ORDER BY entry_time", conn)
            conn.close()
            for _, row in rows.iterrows():
                tracker.closed_trades.append(row.to_dict())
        except Exception as e:
            logger.error("Load from DB failed: %s", e)
        return tracker

