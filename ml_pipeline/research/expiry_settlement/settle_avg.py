"""Part BP - expiry-day settlement-average buy. BUY side only: one expiring ATM CE or PE, held to settlement.

Pre-registered in docs/SCALP_RESEARCH.md "Part BP" (15 Dec 2026) before any option price at the decision times was read.

Expiring NIFTY options settle on the index value built from the constituents' 15:00-15:30 average prices (the official
close in 2024-25; the settlement rule again from 7 Dec 2026). At decision time T the part of that average already fixed
plus the live index give a settlement estimate F. Buy the leg whose price is below its intrinsic value at F by at least
Rs 5 a unit and hold it to settlement.

CLI: python -m ml_pipeline.research.expiry_settlement.settle_avg run
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import costs

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
BM_DIR = PROJECT_ROOT / "data" / "breeze_bm"
IDX_DIR = PROJECT_ROOT / "data" / "breeze_1s"
DB = PROJECT_ROOT / "db" / "custom.db"
REPORT = HERE / "part_bp_report.json"

TIMES = ("15:20", "15:25")
HOLM = (0.025, 0.05)
THETA, FILL, FILL_HI, STALE_S = 5.0, 0.15, 0.50, 10
STT_EXERCISE, Q, MIN_TRADES, HALF_END = 0.00125, 65, 20, "2024-12-31"


def _minutes(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:5])


def settle_estimate(bars: pd.DataFrame, t: str):
    """Settlement estimate at decision time t ('HH:MM') from 1-minute index bars stamped at their start.

    Typical prices (H+L+C)/3 of the bars 15:00 .. t-1 are fixed; each minute left to 15:30 is filled with the last
    bar's close. None if any of those bars is missing."""
    hm = bars["datetime"].astype(str).str[11:16]
    past = bars[(hm >= "15:00") & (hm < t)].sort_values("datetime")
    n_past = _minutes(t) - _minutes("15:00")
    if n_past <= 0 or n_past > 30 or len(past) != n_past or past["datetime"].astype(str).str[11:16].nunique() != n_past:
        return None
    typ = (past["high"] + past["low"] + past["close"]) / 3.0
    return float((typ.sum() + (30 - n_past) * float(past["close"].iloc[-1])) / 30.0)


def leg_price(sec: pd.DataFrame, day: str, t: str):
    """Last 1-second close with volume > 0 at or before `day t:00`, at most STALE_S seconds old; else None."""
    s = sec.assign(_ts=pd.to_datetime(sec["datetime"])).sort_values("_ts")
    at = pd.Timestamp(f"{day} {t}:00")
    x = s[(s["_ts"] <= at) & (s["volume"] > 0)]
    if not len(x) or (at - x["_ts"].iloc[-1]).total_seconds() > STALE_S:
        return None
    return float(x["close"].iloc[-1])


def value_at(leg: str, K: float, level: float) -> float:
    return max(level - K, 0.0) if leg == "CE" else max(K - level, 0.0)


def edges(F, K, ce, pe, fill=FILL) -> dict:
    e = {}
    if ce is not None:
        e["CE"] = value_at("CE", K, F) - (ce + fill)
    if pe is not None:
        e["PE"] = value_at("PE", K, F) - (pe + fill)
    return e


def pick(F, K, ce, pe, theta=THETA, fill=FILL):
    """(leg, edge) for the leg with the larger edge if it is >= theta, else None."""
    e = edges(F, K, ce, pe, fill)
    if not e:
        return None
    leg = max(e, key=e.get)
    return (leg, e[leg]) if e[leg] >= theta else None


def trade_net(buy: float, value: float, day: str, q: int = Q) -> float:
    """Rs per q units: bought at `buy` (fill included), held to settlement worth `value` a unit. Exercise STT 0.125 %
    is charged where it exceeds the dated sale STT already in costs.charges_per_unit."""
    ch = float(costs.charges_per_unit(buy, value, day, q))
    extra = max(STT_EXERCISE - costs.stt_rate(day), 0.0) * value
    return (value - buy - ch - extra) * q


def boot_p(x, n: int = 10000, seed: int = 7):
    """One-sided bootstrap p: share of resampled means <= 0."""
    x = np.asarray(x, float)
    if len(x) < 2:
        return None
    rng = np.random.default_rng(seed)
    return float((x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1) <= 0).mean())


def test_days() -> list:
    """(day, strike, CE file, PE file) for each folder holding exactly one expiring CE and PE at the same strike."""
    out = []
    for d in sorted(p.name for p in BM_DIR.iterdir() if p.is_dir()):
        ce, pe = sorted(BM_DIR.glob(f"{d}/CE_*_{d}.csv.gz")), sorted(BM_DIR.glob(f"{d}/PE_*_{d}.csv.gz"))
        if len(ce) == 1 and len(pe) == 1 and ce[0].name.split("_")[1] == pe[0].name.split("_")[1]:
            out.append((d, float(ce[0].name.split("_")[1]), ce[0], pe[0]))
    return out


def _official(days) -> dict:
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        sql = f"select date, max(underlying) from option_eod where date in ({','.join('?' * len(days))}) group by date"
        return {d: float(u) for d, u in con.execute(sql, list(days)).fetchall() if u}
    finally:
        con.close()


def summary(T: pd.DataFrame) -> dict:
    if not len(T):
        return {"n": 0}
    x = T["net"]
    h1, h2 = T[T["day"] <= HALF_END]["net"], T[T["day"] > HALF_END]["net"]
    return {"n": int(len(x)), "ce": int((T["leg"] == "CE").sum()), "pe": int((T["leg"] == "PE").sum()),
            "mean": float(x.mean()), "median": float(x.median()), "win": float((x > 0).mean()),
            "total": float(x.sum()), "worst": float(x.min()), "best": float(x.max()),
            "half1": float(h1.mean()) if len(h1) else None, "n_half1": int(len(h1)),
            "half2": float(h2.mean()) if len(h2) else None, "n_half2": int(len(h2)),
            "mean_fill_hi": float(T["net_hi"].mean()), "p_boot": boot_p(x.to_numpy()),
            "by_month": {k: round(float(v)) for k, v in T.groupby(T["day"].str[:7])["net"].sum().items()}}


def run() -> dict:
    assert not REPORT.exists(), "Part BP already run once"
    days = test_days()
    off = _official([d for d, *_ in days])
    trades, desc, skipped, mech = [], [], {}, []
    for d, K, f_ce, f_pe in days:
        f_idx = IDX_DIR / d / "IDX_1m.csv.gz"
        if d not in off or not f_idx.exists():
            skipped[d] = "no official close or no index file"
            continue
        bars, ce_s, pe_s, fsp = pd.read_csv(f_idx), pd.read_csv(f_ce), pd.read_csv(f_pe), off[d]
        full = settle_estimate(bars, "15:30")
        hm = bars["datetime"].astype(str).str[11:16]
        last = bars[hm <= "15:29"]["close"]
        if full is not None and len(last):
            mech.append({"day": d, "err_avg": abs(full - fsp), "err_last": abs(float(last.iloc[-1]) - fsp)})
        for t in TIMES:
            F = settle_estimate(bars, t)
            if F is None:
                skipped[f"{d} {t}"] = "index bar missing"
                continue
            px = {"CE": leg_price(ce_s, d, t), "PE": leg_price(pe_s, d, t)}
            for leg, p in px.items():
                if p is not None:
                    desc.append({"t": t, "day": d, "leg": leg, "price": p, "edge": value_at(leg, K, F) - p - FILL,
                                 "gross": value_at(leg, K, fsp) - p,
                                 "spot_gap": value_at(leg, K, F) - value_at(leg, K, float(bars[hm < t]["close"].iloc[-1]))})
            choice = pick(F, K, px["CE"], px["PE"])
            if choice is None:
                continue
            leg, edge = choice
            val = value_at(leg, K, fsp)
            trades.append({"t": t, "day": d, "K": K, "leg": leg, "F": round(F, 2), "fsp": fsp, "price": px[leg],
                           "edge": round(edge, 2), "value": round(val, 2),
                           "net": trade_net(px[leg] + FILL, val, d), "net_hi": trade_net(px[leg] + FILL_HI, val, d)})
    T = pd.DataFrame(trades, columns=["t", "day", "K", "leg", "F", "fsp", "price", "edge", "value", "net", "net_hi"])
    res = {t: summary(T[T["t"] == t]) for t in TIMES}
    order = sorted(TIMES, key=lambda t: res[t].get("p_boot") if res[t].get("p_boot") is not None else 1.0)
    holm = {t: False for t in TIMES}
    for lvl, t in zip(HOLM, order):
        if res[t].get("p_boot") is not None and res[t]["p_boot"] <= lvl:
            holm[t] = True
        else:
            break
    for t in TIMES:
        s = res[t]
        chk = {"n>=20": s.get("n", 0) >= MIN_TRADES, "mean>0": (s.get("mean") or -1) > 0,
               "both_halves>0": (s.get("half1") or -1) > 0 and (s.get("half2") or -1) > 0,
               "fill_hi>0": (s.get("mean_fill_hi") or -1) > 0, "holm": holm[t]}
        s["checks"] = chk
        s["verdict"] = "PASS" if all(chk.values()) else ("TOO_FEW" if not chk["n>=20"] else "FAIL")
    D = pd.DataFrame(desc)
    described = {}
    for (t, leg), g in (D.groupby(["t", "leg"]) if len(D) else []):
        described[f"{t} {leg}"] = {"n": int(len(g)), "mean_gross": round(float(g["gross"].mean()), 3),
                                   "mean_edge": round(float(g["edge"].mean()), 3),
                                   "corr_edge_gross": round(float(g["edge"].corr(g["gross"])), 3) if len(g) > 2 else None,
                                   "corr_spotgap_gross": round(float(g["spot_gap"].corr(g["gross"])), 3) if len(g) > 2 else None}
    M = pd.DataFrame(mech)
    rep = {"protocol": "SCALP_RESEARCH Part BP", "days": len(days), "skipped": skipped,
           "verdict": "PASS" if any(res[t]["verdict"] == "PASS" for t in TIMES) else "FAIL", "results": res,
           "mechanism": {"n": int(len(M)), "avg_err_median": round(float(M["err_avg"].median()), 2) if len(M) else None,
                         "avg_err_p90": round(float(M["err_avg"].quantile(0.9)), 2) if len(M) else None,
                         "last_err_median": round(float(M["err_last"].median()), 2) if len(M) else None,
                         "last_err_p90": round(float(M["err_last"].quantile(0.9)), 2) if len(M) else None},
           "described": described, "trades": T.round(3).to_dict("records")}
    REPORT.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    if (sys.argv[1] if len(sys.argv) > 1 else "") == "run":
        r = run()
        print(json.dumps({k: v for k, v in r.items() if k != "trades"}, indent=1))
    else:
        print(__doc__)
