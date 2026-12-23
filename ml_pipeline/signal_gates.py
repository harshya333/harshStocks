"""
Live signal gates (V12) — shared by training evaluation AND live inference,
so the backtest measures exactly what the live system would have done.

  * late-entry guard : price has already run too far -> the move is spent
  * trap score       : evidence the breakout is failing / being faded
"""

from typing import Dict, Tuple
import pandas as pd

from .config import LATE_ENTRY_MAX_RUN_ATR, TRAP_BLOCK_SCORE


def _g(row, key, default=0.0) -> float:
    try:
        v = float(row.get(key, default))
        return v if v == v else default          # NaN -> default
    except Exception:
        return default


def late_entry(row: pd.Series, direction: str) -> Tuple[bool, float]:
    """True if price already travelled > LATE_ENTRY_MAX_RUN_ATR in the signal direction."""
    run = _g(row, "run_up_atr_6") if direction == "BUY_CE" else _g(row, "run_dn_atr_6")
    return run > LATE_ENTRY_MAX_RUN_ATR, run


def trap_score(row: pd.Series, direction: str) -> Tuple[int, Dict[str, float]]:
    """0..10 — higher means more evidence this is a trap / failing move."""
    s, d = 0, {}
    ce = direction == "BUY_CE"
    wick_against = _g(row, "upper_wick_ratio") if ce else _g(row, "lower_wick_ratio")
    if wick_against > 0.5:
        s += 2; d["rejection_wick"] = round(wick_against, 2)
    fb = _g(row, "false_breakout_count_10bar")
    if fb >= 2:
        s += 2; d["recent_false_breakouts"] = int(fb)
    dc = _g(row, "direction_changes_10bar")
    if dc >= 7:
        s += 1; d["choppy_direction_changes"] = int(dc)
    broke = _g(row, "box_break_up") > 0 if ce else _g(row, "box_break_dn") > 0
    vsr = _g(row, "volume_surge_ratio", 1.0)
    if broke and vsr < 0.7:
        s += 2; d["breakout_without_volume"] = round(vsr, 2)
    trap_feat = _g(row, "bull_trap_score") if ce else _g(row, "bear_trap_score")
    if trap_feat > 0.5:
        s += 2; d["trap_pattern"] = 1
    cp = _g(row, "close_position", 0.5)
    if (ce and cp < 0.4) or (not ce and cp > 0.6):
        s += 1; d["weak_close"] = round(cp, 2)
    return s, d


def passes_gates(row: pd.Series, direction: str) -> Tuple[bool, str, Dict]:
    late, run = late_entry(row, direction)
    if late:
        return False, f"LATE: price already ran {run:.1f} ATR — move likely spent", {"run_atr": round(run, 2)}
    ts, td = trap_score(row, direction)
    if ts >= TRAP_BLOCK_SCORE:
        return False, f"TRAP risk {ts}/10: {', '.join(td)}", {"trap_score": ts, "trap_details": td}
    return True, "OK", {"trap_score": ts, "trap_details": td, "run_atr": round(run, 2)}
