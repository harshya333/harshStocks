"""
Part R — scalping trade post-mortem (DESCRIPTIVE ONLY; see docs/SCALP_RESEARCH.md Part R).

Replays every CLOSED trade in scalp_paper_trades against the per-second Angel recording (data/flow_1s) and reports
what the market looked like before entry and what happened after. Nothing here may change any strategy rule: a
pattern seen here is only an idea for a new pre-registered Part, tested on data not used to find it.

Run:  python -m ml_pipeline.scalp_postmortem      (writes models/scalp_postmortem.json)
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .db_manager import get_connection
from .orderflow_features import FLOW_DIR, _mid, _ofi_aggr, load_day

logger = logging.getLogger("ScalpPostmortem")

OUT = Path(__file__).resolve().parent / "models" / "scalp_postmortem.json"
PART = "R"
MIN_GROUP = 30          # below this a group is "too few trades: description only"

METRICS = [
    # key, label, unit
    ("spread0", "Spread at entry (ask − bid)", "₹"),
    ("paid_vs_mid", "Paid vs mid at entry", "₹"),
    ("fut_mv30", "Future move 30 s before × side", "pts"),
    ("fut_mv60", "Future move 60 s before × side", "pts"),
    ("fut_mv120", "Future move 120 s before × side", "pts"),
    ("opt_mv30", "Option mid move 30 s before", "₹"),
    ("opt_mv60", "Option mid move 60 s before", "₹"),
    ("fut_ofi15", "Future OFI 15 s × side", ""),
    ("fut_ofi60", "Future OFI 60 s × side", ""),
    ("opt_ofi15", "Option OFI 15 s", ""),
    ("fut_aggr30", "Future aggressor share 30 s × side", ""),
    ("opt_aggr30", "Option aggressor share 30 s", ""),
    ("opt_imb1", "Option level-1 imbalance", ""),
    ("mfe", "Best bid − entry (MFE)", "₹"),
    ("mae", "Worst bid − entry (MAE)", "₹"),
    ("t_mfe", "Seconds to MFE", "s"),
    ("t_mae", "Seconds to MAE", "s"),
    ("fut_mv_hold", "Future move entry → exit × side", "pts"),
    ("held_s", "Seconds held", "s"),
    ("costs_rs", "Costs (recorded)", "₹"),
    ("gross_rs", "Gross (recorded)", "₹"),
    ("net_rs", "Net (recorded)", "₹"),
]

DISCLOSURE = ("Descriptive only — not a test. No rule, filter, threshold, target, stop or time window may be changed "
              "because of this report. A pattern here is only an idea: it must be written as a new pre-registered Part "
              "and tested on sessions recorded after that Part's commit. The 18 P1 trades of 25–26 Nov were already "
              "looked at before Part R was written.")


def _f(x) -> Optional[float]:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _outcome(reason: Optional[str]) -> str:
    r = (reason or "").upper()
    for k in ("TARGET", "STOP", "TIME"):
        if r.startswith(k):
            return k
    return "OTHER"


def _closed_trades() -> pd.DataFrame:
    with get_connection() as c:
        return pd.read_sql("SELECT * FROM scalp_paper_trades WHERE status='CLOSED' ORDER BY opened_at", c)


def _at(a: np.ndarray, i: int) -> Optional[float]:
    return _f(a[i]) if 0 <= i < len(a) else None


def _move(a: np.ndarray, i: int, k: int) -> Optional[float]:
    x, y = _at(a, i), _at(a, i - k)
    return None if x is None or y is None else x - y


def _trade_metrics(tr: pd.Series, grid: pd.DatetimeIndex, inst: Dict, fut: Optional[Dict]) -> Dict:
    t0 = pd.Timestamp(tr["opened_at"]).floor("s")
    t1 = pd.Timestamp(tr["closed_at"]).floor("s")
    s = 1.0 if tr["side"] == "CE" else -1.0
    row = {"id": int(tr["id"]), "strategy": tr["strategy"] or tr["source"], "source": tr["source"],
           "symbol": tr["symbol"], "side": tr["side"], "opened_at": tr["opened_at"], "closed_at": tr["closed_at"],
           "exit_reason": tr["exit_reason"], "outcome": _outcome(tr["exit_reason"]),
           "entry_price": _f(tr["entry_price"]), "costs_rs": _f(tr["costs_rs"]), "gross_rs": _f(tr["gross_rs"]),
           "net_rs": _f(tr["net_rs"]), "held_s": _f((t1 - t0).total_seconds()), "recorded": False}
    opt = inst.get(str(tr["token"]))
    if opt is None or t0 < grid[0] or t0 > grid[-1]:
        row["missing"] = "option not in the per-second recording" if opt is None else "outside the recorded session"
        return row
    i0 = int((t0 - grid[0]).total_seconds())
    i1 = min(int((t1 - grid[0]).total_seconds()), len(grid) - 1)
    o = opt["f"]
    ob, oa = o["best_bid"].to_numpy(float), o["best_ask"].to_numpy(float)
    om = _mid(o)
    oo = _ofi_aggr(o, "o")
    entry = row["entry_price"]
    b0, a0 = _at(ob, i0), _at(oa, i0)
    row["recorded"] = b0 is not None and a0 is not None
    if not row["recorded"]:
        row["missing"] = "no recorded book at the entry second"
    row["spread0"] = None if not row["recorded"] else a0 - b0
    row["paid_vs_mid"] = None if not row["recorded"] or entry is None else entry - (a0 + b0) / 2
    row["opt_mv30"], row["opt_mv60"] = _move(om, i0, 30), _move(om, i0, 60)
    row["opt_ofi15"], row["opt_aggr30"] = _at(oo["o_ofi15"], i0), _at(oo["o_aggr30"], i0)
    qb, qa = _at(o["bid_qty1"].to_numpy(float), i0), _at(o["ask_qty1"].to_numpy(float), i0)
    row["opt_imb1"] = (qb - qa) / (qb + qa) if qb is not None and qa is not None and qb + qa > 0 else None
    seg = ob[i0:i1 + 1]
    if entry is not None and np.isfinite(seg).any():
        row["mfe"], row["mae"] = float(np.nanmax(seg)) - entry, float(np.nanmin(seg)) - entry
        row["t_mfe"], row["t_mae"] = float(np.nanargmax(seg)), float(np.nanargmin(seg))
    if fut is not None:
        F = fut["f"]
        fm = _mid(F)
        fo = _ofi_aggr(F, "f")
        sm = lambda v: None if v is None else s * v
        row["fut_mv30"], row["fut_mv60"], row["fut_mv120"] = (sm(_move(fm, i0, k)) for k in (30, 60, 120))
        row["fut_ofi15"], row["fut_ofi60"] = sm(_at(fo["f_ofi15"], i0)), sm(_at(fo["f_ofi60"], i0))
        row["fut_aggr30"] = sm(_at(fo["f_aggr30"], i0))
        x, y = _at(fm, i1), _at(fm, i0)
        row["fut_mv_hold"] = None if x is None or y is None else s * (x - y)
    return row


def _group(rows: List[Dict]) -> Dict:
    n = len(rows)
    out = {"n": n, "description_only": n < MIN_GROUP,
           "net_rs_sum": round(sum(r["net_rs"] or 0 for r in rows), 2), "mean": {}, "n_values": {}}
    for k, _, _ in METRICS:
        vals = [r.get(k) for r in rows if r.get(k) is not None]
        out["n_values"][k] = len(vals)
        out["mean"][k] = round(float(np.mean(vals)), 3) if vals else None
    return out


def build(save: bool = True) -> Dict:
    trades = _closed_trades()
    recorded_days = set(p.name[:10] for p in FLOW_DIR.glob("*.csv.gz"))
    rows: List[Dict] = []
    for day, g in trades.groupby(trades["opened_at"].str[:10]):
        if day not in recorded_days:
            for _, tr in g.iterrows():
                rows.append({"id": int(tr["id"]), "strategy": tr["strategy"] or tr["source"], "source": tr["source"],
                             "symbol": tr["symbol"], "side": tr["side"], "opened_at": tr["opened_at"],
                             "closed_at": tr["closed_at"], "exit_reason": tr["exit_reason"],
                             "outcome": _outcome(tr["exit_reason"]), "entry_price": _f(tr["entry_price"]),
                             "costs_rs": _f(tr["costs_rs"]), "gross_rs": _f(tr["gross_rs"]),
                             "net_rs": _f(tr["net_rs"]), "recorded": False, "missing": "no recording that day"})
            continue
        grid, inst = load_day(day)
        fut = next((v for v in inst.values() if v["kind"] == "FUT"), None)
        for _, tr in g.iterrows():
            rows.append(_trade_metrics(tr, grid, inst, fut))
    rec = [r for r in rows if r["recorded"]]
    strategies = {}
    for strat in sorted(set(r["strategy"] for r in rec)):
        rs_ = [r for r in rec if r["strategy"] == strat]
        strategies[strat] = {
            "all": _group(rs_),
            "winners": _group([r for r in rs_ if (r["net_rs"] or 0) > 0]),
            "losers": _group([r for r in rs_ if (r["net_rs"] or 0) <= 0]),
            "by_outcome": {k: _group([r for r in rs_ if r["outcome"] == k])
                           for k in ("TARGET", "STOP", "TIME", "OTHER") if any(r["outcome"] == k for r in rs_)},
        }
    rep = {"part": PART, "generated_at": datetime.now().isoformat(timespec="seconds"),
           "disclosure": DISCLOSURE, "min_group": MIN_GROUP,
           "metrics": [{"key": k, "label": l, "unit": u} for k, l, u in METRICS],
           "n_closed": len(rows), "n_recorded": len(rec), "strategies": strategies,
           "trades": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]}
    if save:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    return rep


def cached() -> Dict:
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"part": PART, "status": "NOT_BUILT", "disclosure": DISCLOSURE,
            "note": "Built after the close (15:35) each trading day."}


if __name__ == "__main__":
    r = build()
    print(json.dumps({"n_closed": r["n_closed"], "n_recorded": r["n_recorded"],
                      "strategies": {k: {g: v[g]["n"] for g in ("all", "winners", "losers")}
                                     for k, v in r["strategies"].items()}}, indent=1))
