"""
Momentum-Start Labeler v12
==========================
Question answered for every CLOSED 5-min bar i:

  "If I buy at the OPEN of the next bar, does a real directional move start
   from here — reaching the target before the stop — within the horizon?"

Why this catches the START of momentum (and not the end):
  * Entry is the next bar's open (what you can actually get live), not the
    close of the bar that already moved.
  * A bar late in a move is labelled 0, because from there the target is no
    longer reached before the stop — the move is spent. The model therefore
    learns what the beginning of a move looks like, not its middle or end.
  * Barriers are ATR-scaled, so "a move" means the same thing on quiet and
    volatile days (a fixed 7 points is noise on a 25-point-ATR day).
  * Stop is checked before target inside the same bar (conservative).
  * Trades never cross into the next session.

Traps: a bar that breaks out of its 6-bar box and then hits the stop is a
failed breakout. It is labelled 0 and given extra weight, so the model learns
to distrust breakouts that look like it.

Labels: 0 = no trade, 1 = BUY CE, 2 = BUY PE
Meta columns (used by training / backtest):
  sample_weight, ret_ce_pts, ret_pe_pts (net index-point outcome of each side,
  before costs), mfe_ce_atr, mfe_pe_atr, outcome_ce, outcome_pe, status
"""

from typing import Tuple, Optional, List
import numpy as np
import pandas as pd

from .features import extract_time_features, calc_atr
from .config import (
    LABEL_TARGET_ATR, LABEL_STOP_ATR, LABEL_HORIZON_BARS,
    LABEL_MIN_TARGET_PTS, LABEL_FIRST_ENTRY_MIN, LABEL_LAST_ENTRY_MIN,
)


def _side_outcome(direction: int, entry: float, tgt: float, stop: float,
                  highs: np.ndarray, lows: np.ndarray, closes: np.ndarray):
    """Walk forward bar by bar. Returns (outcome, ret_pts, mfe_pts)."""
    mfe = 0.0
    for k in range(len(highs)):
        if direction > 0:
            adverse, favour = entry - lows[k], highs[k] - entry
        else:
            adverse, favour = highs[k] - entry, entry - lows[k]
        mfe = max(mfe, favour)
        if adverse >= stop:                 # stop first (conservative)
            return "loss", -stop, mfe
        if favour >= tgt:
            return "win", tgt, mfe
    final = (closes[-1] - entry) * direction if len(closes) else 0.0
    return "timeout", final, mfe


def generate_triple_barrier_labels(
    df: pd.DataFrame,
    tiers: Optional[List[dict]] = None,          # kept for backward compatibility
    target_atr: float = LABEL_TARGET_ATR,
    stop_atr: float = LABEL_STOP_ATR,
    horizon: int = LABEL_HORIZON_BARS,
) -> Tuple[pd.Series, pd.DataFrame]:
    n = len(df)
    o = df["open"].to_numpy(float)
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    atr = calc_atr(df["high"], df["low"], df["close"], period=14).to_numpy(float)

    ts = pd.to_datetime(df["timestamp"])
    day = ts.dt.date.to_numpy()
    mins = extract_time_features(df["timestamp"])["minutes_since_open"].to_numpy()

    box_hi = df["high"].shift(1).rolling(6, min_periods=3).max().to_numpy()
    box_lo = df["low"].shift(1).rolling(6, min_periods=3).min().to_numpy()

    labels = np.zeros(n, dtype=int)
    weights = np.ones(n, dtype=float)
    ret_ce = np.full(n, np.nan)
    ret_pe = np.full(n, np.nan)
    mfe_ce = np.full(n, np.nan)
    mfe_pe = np.full(n, np.nan)
    out_ce = np.array([""] * n, dtype=object)
    out_pe = np.array([""] * n, dtype=object)
    status = np.array(["skip"] * n, dtype=object)

    for i in range(n - 1):
        if not (LABEL_FIRST_ENTRY_MIN <= mins[i] <= LABEL_LAST_ENTRY_MIN):
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        # future bars of the SAME session only, starting with the entry bar
        j_end = i + 1
        while j_end < n and j_end <= i + horizon and day[j_end] == day[i]:
            j_end += 1
        if j_end <= i + 1:
            continue
        fh, fl, fc = h[i + 1:j_end], l[i + 1:j_end], c[i + 1:j_end]
        entry = o[i + 1]
        tgt = max(target_atr * a, LABEL_MIN_TARGET_PTS)
        stp = max(stop_atr * a, LABEL_MIN_TARGET_PTS * stop_atr / target_atr)

        oc, rc, mc = _side_outcome(+1, entry, tgt, stp, fh, fl, fc)
        op, rp, mp = _side_outcome(-1, entry, tgt, stp, fh, fl, fc)
        ret_ce[i], ret_pe[i] = rc, rp
        mfe_ce[i], mfe_pe[i] = mc / a, mp / a
        out_ce[i], out_pe[i] = oc, op

        broke_up = np.isfinite(box_hi[i]) and c[i] > box_hi[i]
        broke_dn = np.isfinite(box_lo[i]) and c[i] < box_lo[i]

        if oc == "win" and op != "win":
            labels[i] = 1
            weights[i] = 1.0 + 0.25 * min(mc / a, 4.0)     # bigger runs matter more
            status[i] = "ce_start"
        elif op == "win" and oc != "win":
            labels[i] = 2
            weights[i] = 1.0 + 0.25 * min(mp / a, 4.0)
            status[i] = "pe_start"
        else:
            labels[i] = 0
            if (broke_up and oc == "loss") or (broke_dn and op == "loss"):
                weights[i] = 1.5                             # failed breakout = TRAP example
                status[i] = "trap"
            else:
                status[i] = "no_move"

    meta = pd.DataFrame({
        "sample_weight": weights,
        "ret_ce_pts": ret_ce, "ret_pe_pts": ret_pe,
        "mfe_ce_atr": mfe_ce, "mfe_pe_atr": mfe_pe,
        "outcome_ce": out_ce, "outcome_pe": out_pe,
        "status": status,
    }, index=df.index)
    label_series = pd.Series(labels, index=df.index, name="target_label")

    valid = status != "skip"
    dist = pd.Series(labels[valid]).value_counts().sort_index()
    tot = max(int(valid.sum()), 1)
    print(f"[Labeler v12] tradable bars={tot}  NoTrade={dist.get(0, 0)} ({dist.get(0, 0)/tot*100:.1f}%)  "
          f"CE-start={dist.get(1, 0)} ({dist.get(1, 0)/tot*100:.1f}%)  "
          f"PE-start={dist.get(2, 0)} ({dist.get(2, 0)/tot*100:.1f}%)  "
          f"traps={int((status == 'trap').sum())}")
    return label_series, meta
