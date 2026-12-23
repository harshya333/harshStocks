"""
Dated transaction charges for buying NIFTY index options (one place for every rate; SCALP_RESEARCH Part BE
amendment C, 14 Dec 2026).

STT on the sale of an option (on premium) by trade date:
  before 1 Oct 2024: 0.0625 %   1 Oct 2024 - 31 Mar 2026: 0.10 %   from 1 Apr 2026: 0.15 % (NSE circular FATAX/73524)
Other parts (unchanged): brokerage Rs 20 per executed order, NSE transaction charge 0.03503 % of premium turnover,
SEBI fee Rs 10 per crore, GST 18 % on brokerage + exchange + SEBI, stamp duty 0.003 % on the buy side.
The bid/ask spread is not a charge: it is already in the ask-in / bid-out fills.

Older code keeps its own formulas where a running pre-registered test depends on them
(`orderflow_features.charges_per_unit`, used by Parts I-L, Z, AE, AH); Amendment C re-checks those tests with this
module instead of changing them.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, Optional, Union

import numpy as np

from .config import LOT_SIZE_NIFTY

STT_SELL_OPTION = (("2024-10-01", 0.000625), ("2026-04-01", 0.001), (None, 0.0015))   # (valid before, rate)
BROKERAGE_PER_ORDER = 20.0
EXCHANGE = 0.0003503
SEBI = 1e-6
GST = 0.18
STAMP_BUY = 0.00003

DayLike = Union[None, str, date, datetime]


def _day(d: DayLike) -> str:
    if d is None:
        return date.today().isoformat()
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d)[:10]


def stt_rate(day: DayLike = None) -> float:
    """STT rate on the sale of an option for a trade on `day` (default: today)."""
    d = _day(day)
    for before, rate in STT_SELL_OPTION:
        if before is None or d < before:
            return rate
    return STT_SELL_OPTION[-1][1]


def charges(entry: float, exit_: float, qty: int, day: DayLike = None) -> Dict[str, float]:
    """Charges (Rs) of one round trip: buy `qty` at `entry`, sell at `exit_`, on `day`."""
    buy, sell = float(entry) * qty, float(exit_) * qty
    brokerage = 2 * BROKERAGE_PER_ORDER
    stt = stt_rate(day) * sell
    exch = EXCHANGE * (buy + sell)
    sebi = SEBI * (buy + sell)
    gst = GST * (brokerage + exch + sebi)
    stamp = STAMP_BUY * buy
    total = brokerage + stt + exch + sebi + gst + stamp
    return {"brokerage": round(brokerage, 2), "stt": round(stt, 2), "exchange": round(exch, 2),
            "sebi": round(sebi, 2), "gst": round(gst, 2), "stamp": round(stamp, 2), "total": round(total, 2),
            "stt_rate": stt_rate(day)}


def charges_per_unit(buy, sell, day: DayLike = None, q: int = LOT_SIZE_NIFTY):
    """Vectorised charges per unit (premium points) of a 1-order-each-way round trip of `q` units."""
    buy, sell = np.asarray(buy, float), np.asarray(sell, float)
    exch = EXCHANGE * (buy + sell) * q
    sebi = SEBI * (buy + sell) * q
    brokerage = 2 * BROKERAGE_PER_ORDER
    return (brokerage + stt_rate(day) * sell * q + exch + sebi + GST * (brokerage + exch + sebi)
            + STAMP_BUY * buy * q) / q


def exit_from_legacy_net(entry, net, q: int = LOT_SIZE_NIFTY):
    """Exact sell price behind a net per unit computed with the legacy 0.10 % formula
    (`orderflow_features.charges_per_unit`): net = s - b - cpu(b, s), and cpu is linear in s."""
    b, n = np.asarray(entry, float), np.asarray(net, float)
    k = (EXCHANGE + SEBI) * (1 + GST)
    slope = 0.001 + k                                                   # d cpu / d s
    const = 2 * BROKERAGE_PER_ORDER * (1 + GST) / q + k * b + STAMP_BUY * b
    return (n + b + const) / (1.0 - slope)


def renet(entry, net, day: DayLike, q: int = LOT_SIZE_NIFTY):
    """A legacy net per unit restated with the dated charges of `day`."""
    s = exit_from_legacy_net(entry, net, q)
    return s - np.asarray(entry, float) - charges_per_unit(entry, s, day, q)
