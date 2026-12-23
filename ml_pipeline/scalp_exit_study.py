"""
Scalping exit & market-movement study (research step 2) — ATM NIFTY CE/PE, REAL 1-minute option candles.
=========================================================================================================
Question: for TRUE scalps on the ATM option (₹ target, ₹ stop, 2–10 minute max hold), how often does the premium hit
+₹T before −₹S, what hit rate is needed to break even after spread + charges, and when / on which contracts are
₹-moves largest relative to cost? Entries are UNCONDITIONAL (every minute, both CE and PE) — this measures the market,
not a signal. Any exit design chosen from here must still be validated on fresh data with a real entry signal.

Fill model (per unit): entry = open of the minute after the signal minute + half-spread. Within each 1-min candle:
target hit if high >= entry_open + T, stop hit if low <= entry_open − S; both in the same candle -> STOP (conservative).
Exit: target at entry_open + T − half-spread; stop at entry_open − S − half-spread − slippage; time exit at the close of the
last minute − half-spread. Charges: brokerage ₹20/order, STT, exchange, SEBI, GST, stamp (lot 65).
Contract sets: 'weekly' = ATM of the nearest weekly, skipping expiry day (5 sessions of real data);
'nearest_available' = nearest expiry with real data (30 sessions); 'expiry_day' = ATM of the contract expiring that day.

CLI: python -m ml_pipeline.scalp_exit_study
"""
import json
import logging
import sqlite3
from datetime import date, datetime
from typing import Dict, List

import numpy as np
import pandas as pd

from .config import DB_PATH, MODELS_DIR, LOT_SIZE_NIFTY
from .option_backtest import expiry_table, pick_expiry
from .scalp_engine import charges, clean

logger = logging.getLogger("ScalpExitStudy")
OUT = MODELS_DIR / "scalp_exit_study.json"
TARGETS = [5, 8, 10, 15, 20]
STOPS = [5, 8, 10, 15]
HOLDS = [2, 5, 10]
SCEN = {"base": {"hs": 0.25, "slip": 0.5}, "pessimistic": {"hs": 0.5, "slip": 1.0}}   # live ATM spread seen 0.3–0.6
BUCKETS = [("09:16", "09:44", "open 09:15-09:45"), ("09:45", "10:59", "09:45-11:00"), ("11:00", "12:59", "11:00-13:00"),
           ("13:00", "14:29", "13:00-14:30"), ("14:30", "15:05", "14:30-15:05")]


def _ro():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)


def _grid(day: date) -> pd.DatetimeIndex:
    return pd.date_range(f"{day} 09:15", f"{day} 15:29", freq="1min")


def load():
    c = _ro()
    ix = pd.read_sql("SELECT timestamp, close FROM candles WHERE symbol='NIFTY' AND timeframe='ONE_MINUTE' "
                     "AND timestamp >= '2026-10-01' ORDER BY timestamp", c)
    oc = pd.read_sql("SELECT timestamp, expiry, strike, optionType, open, high, low, close FROM option_candles", c)
    c.close()
    ix["ts"] = pd.to_datetime(ix["timestamp"])
    oc["ts"] = pd.to_datetime(oc["timestamp"])
    oc["day"] = oc.ts.dt.date
    return ix.drop_duplicates("ts").set_index("ts")["close"], oc


def contract_for(day: date, mode: str, table, avail: Dict[date, List[str]]):
    if mode == "weekly":
        return pick_expiry(day, table, "skip0")
    if mode == "expiry_day":
        return day if day.isoformat() in avail.get(day, []) else None
    ex = sorted(date.fromisoformat(e) for e in avail.get(day, []) if date.fromisoformat(e) > day)
    return ex[0] if ex else None


def simulate(mode: str, ix: pd.Series, oc: pd.DataFrame, table) -> pd.DataFrame:
    cnt = oc.groupby(["day", "expiry"]).size()
    avail: Dict[date, List[str]] = {}
    for (d, e), n in cnt.items():
        if n >= 2000:
            avail.setdefault(d, []).append(e)
    rows = []
    days = sorted(d for d in oc.day.unique() if d.weekday() < 5)
    for d in days:
        e = contract_for(d, mode, table, avail)
        if e is None:
            continue
        sub = oc[(oc.day == d) & (oc.expiry == str(e))]
        if sub.empty:
            continue
        g = _grid(d)
        idx = ix.reindex(g).ffill(limit=2).to_numpy(float)
        if np.isnan(idx).mean() > 0.2:
            continue
        cache = {}
        for (k, t), x in sub.groupby(["strike", "optionType"]):
            x = x.set_index("ts").sort_index()
            x = x[~x.index.duplicated()].reindex(g)
            cache[(float(k), t)] = {c_: x[c_].ffill(limit=2).to_numpy(float) if c_ == "close" else x[c_].to_numpy(float)
                                    for c_ in ("open", "high", "low", "close")}
        hm = g.strftime("%H:%M")
        dte = (e - d).days
        for i in range(len(g) - 11):
            if not ("09:16" <= hm[i] <= "15:05") or not np.isfinite(idx[i]):
                continue
            K = round(idx[i] / 50.0) * 50.0
            for side in ("CE", "PE"):
                a = cache.get((K, side))
                if a is None:
                    continue
                o = a["open"][i + 1]
                H, L, C = a["high"][i + 1:i + 11], a["low"][i + 1:i + 11], a["close"][i + 1:i + 11]
                if not np.isfinite(o) or o <= 1 or np.isnan(C).any():
                    continue
                H = np.where(np.isfinite(H), H, C)
                L = np.where(np.isfinite(L), L, C)
                r = {"day": d, "hm": hm[i], "side": side, "dte": dte, "prem": o, "expiry_day": d == e,
                     "mfe2": H[:2].max() - o, "mfe5": H[:5].max() - o, "mfe10": H.max() - o,
                     "mae5": o - L[:5].min(), "idx_move5": None}
                for T in TARGETS:
                    h = np.flatnonzero(H >= o + T)
                    r[f"t{T}"] = int(h[0]) if len(h) else 99
                for S in STOPS:
                    h = np.flatnonzero(L <= o - S)
                    r[f"s{S}"] = int(h[0]) if len(h) else 99
                for N in HOLDS:
                    r[f"c{N}"] = C[N - 1]
                rows.append(r)
    return pd.DataFrame(rows)


def score(E: pd.DataFrame, T: int, S: int, N: int, hs: float, slip: float) -> pd.DataFrame:
    ti, si = E[f"t{T}"].to_numpy(), E[f"s{S}"].to_numpy()
    o = E["prem"].to_numpy(float)
    tgt = (ti < N) & (ti < si)               # same candle -> stop (conservative)
    stp = (si < N) & ~tgt
    buy = o + hs
    sell = np.where(tgt, o + T - hs, np.where(stp, o - S - hs - slip, E[f"c{N}"].to_numpy(float) - hs))
    sell = np.maximum(sell, 0.05)
    return pd.DataFrame({"net": sell - buy - charges_per_unit(buy, sell), "tgt": tgt, "stp": stp})


def charges_per_unit(buy, sell, q: int = LOT_SIZE_NIFTY):
    """Vectorised scalp_engine.charges() / qty (same formula: brokerage, STT, exchange, SEBI, GST, stamp)."""
    buy, sell = np.asarray(buy, float), np.asarray(sell, float)
    exch = 0.0003503 * (buy + sell) * q
    sebi = 1e-6 * (buy + sell) * q
    total = 40.0 + 0.001 * sell * q + exch + sebi + 0.18 * (40.0 + exch + sebi) + 0.00003 * buy * q
    return total / q


def summarise(E: pd.DataFrame) -> Dict:
    out = {"entries": int(len(E)), "days": int(E.day.nunique()),
           "premium_median": round(float(E.prem.median()), 1), "dte_values": sorted(int(x) for x in E.dte.unique())}
    # 1) how often ₹-moves are available (unconditional, either side considered separately)
    out["move_available"] = {f"+{T} within {N} min": round(100 * float((E[f"t{T}"] < N).mean()), 1)
                             for N in HOLDS for T in TARGETS}
    out["mfe_median_rs"] = {f"{N}min": round(float(E[f"mfe{N}"].median()), 2) for N in (2, 5, 10)}
    # 2) exit grid
    grid = {}
    for sc, p in SCEN.items():
        g = []
        for T in TARGETS:
            for S in STOPS:
                for N in HOLDS:
                    r = score(E, T, S, N, p["hs"], p["slip"])
                    w = r.net[r.tgt]
                    l = r.net[r.stp]
                    be = (float(-l.mean()) / (float(w.mean()) - float(l.mean()))) if len(w) and len(l) else None
                    g.append({"T": T, "S": S, "N": N, "exp_pts": round(float(r.net.mean()), 3),
                              "hit_target_pct": round(100 * float(r.tgt.mean()), 1),
                              "hit_stop_pct": round(100 * float(r.stp.mean()), 1),
                              "time_exit_pct": round(100 * float((~r.tgt & ~r.stp).mean()), 1),
                              "win_rate_needed_pct": round(100 * be, 1) if be else None,
                              "target_vs_stop_pct": round(100 * float(r.tgt.sum() / max(r.tgt.sum() + r.stp.sum(), 1)), 1)})
        grid[sc] = sorted(g, key=lambda x: -x["exp_pts"])
    out["exit_grid_best5"] = {k: v[:5] for k, v in grid.items()}
    out["exit_grid_all_base"] = grid["base"]
    # 3) time-of-day profile for one representative scalp (₹10 / ₹10 / 5 min)
    r = score(E, 10, 10, 5, **{"hs": SCEN["base"]["hs"], "slip": SCEN["base"]["slip"]})
    E2 = E.assign(net=r.net.values, tgt=r.tgt.values, stp=r.stp.values)
    tod = {}
    for a, b, name in BUCKETS:
        s = E2[(E2.hm >= a) & (E2.hm <= b)]
        if len(s):
            tod[name] = {"n": int(len(s)), "plus10_within5_pct": round(100 * float((s.t10 < 5).mean()), 1),
                         "mfe5_median": round(float(s.mfe5.median()), 2),
                         "T10S10N5_target_first_pct": round(100 * float(s.tgt.sum() / max(s.tgt.sum() + s.stp.sum(), 1)), 1),
                         "T10S10N5_exp_pts": round(float(s.net.mean()), 2)}
    out["time_of_day"] = tod
    out["by_side_T10S10N5"] = {sd: {"exp_pts": round(float(E2[E2.side == sd].net.mean()), 2),
                                    "target_first_pct": round(100 * float(E2[E2.side == sd].tgt.sum() /
                                                                          max(E2[E2.side == sd].tgt.sum() + E2[E2.side == sd].stp.sum(), 1)), 1)}
                               for sd in ("CE", "PE")}
    out["by_dte_T10S10N5"] = {int(k): {"n": int(len(v)), "prem_median": round(float(v.prem.median()), 1),
                                       "plus10_within5_pct": round(100 * float((v.t10 < 5).mean()), 1),
                                       "exp_pts": round(float(v.net.mean()), 2)} for k, v in E2.groupby("dte")}
    return out


def run() -> Dict:
    ix, oc = load()
    table = expiry_table()
    res = {"generated_at": datetime.now().isoformat(timespec="seconds"), "costs": SCEN,
           "note": "Unconditional entries every minute (both CE and PE): this measures the market and the cost hurdle, "
                   "not a trading signal.", "sets": {}}
    for mode in ("weekly", "nearest_available", "expiry_day"):
        E = simulate(mode, ix, oc, table)
        if E.empty:
            res["sets"][mode] = {"entries": 0}
            continue
        res["sets"][mode] = summarise(E)
        logger.info("%s: %d entries over %d days", mode, len(E), E.day.nunique())
    OUT.write_text(json.dumps(clean(res), indent=1, default=str))
    return res


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    r = run()
    for k, v in r["sets"].items():
        print("=====", k, {kk: v.get(kk) for kk in ("entries", "days", "premium_median", "dte_values")})
        if not v.get("entries"):
            continue
        print(" move available %:", v["move_available"])
        print(" median MFE Rs:", v["mfe_median_rs"])
        for sc in ("base", "pessimistic"):
            print(" best exits", sc, v["exit_grid_best5"][sc][:3])
        g = {(x["T"], x["S"], x["N"]): x for x in v["exit_grid_all_base"]}
        for key in ((5, 5, 2), (8, 8, 5), (10, 10, 5), (10, 5, 5), (15, 10, 10), (20, 10, 10)):
            print("  T/S/N", key, g[key])
        print(" time of day:", v["time_of_day"])
        print(" by side:", v["by_side_T10S10N5"])
        print(" by dte:", v["by_dte_T10S10N5"])
