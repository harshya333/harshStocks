"""Part BQ - closing-auction buy under the first auction rules (3 Aug - 4 Dec 2026). BUY side only.

Pre-registered in docs/SCALP_RESEARCH.md "Part BQ" (15 Dec 2026) before any 15:15-15:30 price was read.
At 15:14:59, the last second before the closing auction, buy the folder's ATM CE (V1 ALWAYS_CE) or the leg of the
day's direction (V2 DAY_DIR: futures 15:14:59 vs 09:15:59); sell at 15:29:59.
Stage 1 development 3 Aug - 30 Sep 2026; Stage 2 holdout 1 Oct - 30 Nov 2026, chosen variant only, run once.

CLI: python -m ml_pipeline.research.closing_auction.auction_buy stage1 | stage2
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import costs

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
B1S = PROJECT_ROOT / "data" / "breeze_1s"
REPORT1 = HERE / "part_bq_stage1_report.json"
REPORT2 = HERE / "part_bq_stage2_report.json"

DEV, HOLD = ("2026-08-03", "2026-09-30"), ("2026-10-01", "2026-11-30")
T_OPEN, T_IN, T_OUT = "09:15:59", "15:14:59", "15:29:59"
FILL, FILL_HI, STALE_S, Q = 0.15, 0.50, 10, 65
VARIANTS = ("ALWAYS_CE", "DAY_DIR")
HOLM = (0.025, 0.05)
MIN_DEV, MIN_HOLD = 30, 20


def last_price(df, day: str, hms: str, stale: int = STALE_S):
    """Last 1-second close with volume > 0 at or before `day hms`, at most `stale` seconds old; else None."""
    if df is None:
        return None
    at = pd.Timestamp(f"{day} {hms}")
    x = df[(df["_ts"] <= at) & (df["volume"] > 0)]
    if not len(x) or (at - x["_ts"].iloc[-1]).total_seconds() > stale:
        return None
    return float(x["close"].iloc[-1])


def _read(f: Path) -> pd.DataFrame:
    df = pd.read_csv(f, usecols=["datetime", "close", "volume"])
    df["_ts"] = pd.to_datetime(df["datetime"])
    return df.sort_values("_ts")


def load_day(day: str) -> dict:
    """{'FUT': df, ('CE', K): df, ('PE', K): df} for the nearest option expiry and the nearest future in the folder."""
    files = sorted((B1S / day).glob("*.csv.gz"))
    opts = [f for f in files if f.name.split("_")[0] in ("CE", "PE")]
    futs = [f for f in files if f.name.split("_")[0] == "FUT"]
    out = {}
    if opts:
        exp = min(f.name[:-7].split("_")[2] for f in opts)
        for f in opts:
            t, k, e = f.name[:-7].split("_")
            if e == exp:
                out[(t, float(k))] = _read(f)
    if futs:
        out["FUT"] = _read(min(futs, key=lambda f: f.name[:-7].split("_")[1]))
    return out


def atm(prices: dict):
    """Strike whose CE and PE prices are closest (ties: lower strike); prices = {(type, K): price or None}."""
    ks = sorted(k for (t, k), p in prices.items()
                if t == "CE" and p is not None and prices.get(("PE", k)) is not None)
    return min(ks, key=lambda k: (abs(prices[("CE", k)] - prices[("PE", k)]), k)) if ks else None


def leg_for(variant: str, fut_open, fut_in):
    if variant == "ALWAYS_CE":
        return "CE"
    if fut_open is None or fut_in is None or fut_in == fut_open:
        return None
    return "CE" if fut_in > fut_open else "PE"


def net(buy: float, sell: float, day: str, fill: float) -> float:
    """Rs per Q units of one buy at `buy` + fill, sold at `sell` - fill (at least 0.05), with dated charges."""
    b, s = buy + fill, max(sell - fill, 0.05)
    return (s - b - float(costs.charges_per_unit(b, s, day, Q))) * Q


def day_trades(day: str) -> dict:
    data = load_day(day)
    fut = data.pop("FUT", None)
    p_in = {k: last_price(v, day, T_IN) for k, v in data.items()}
    K = atm(p_in)
    f_open, f_in, f_out = last_price(fut, day, T_OPEN), last_price(fut, day, T_IN), last_price(fut, day, T_OUT)
    row = {"day": day, "K": K, "fut_move": (f_out - f_in) if f_in is not None and f_out is not None else None}
    for v in VARIANTS:
        leg = leg_for(v, f_open, f_in)
        b = p_in.get((leg, K)) if K is not None and leg else None
        s = last_price(data.get((leg, K)), day, T_OUT) if b is not None else None
        row[v] = None if b is None or s is None else {
            "leg": leg, "buy": b, "sell": s, "net": net(b, s, day, FILL), "net_hi": net(b, s, day, FILL_HI)}
    return row


def window_days(win) -> list:
    return sorted(p.name for p in B1S.iterdir() if p.is_dir() and win[0] <= p.name <= win[1])


def boot_p(x, n: int = 10000, seed: int = 7):
    x = np.asarray(x, float)
    if len(x) < 2:
        return None
    rng = np.random.default_rng(seed)
    return float((x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1) <= 0).mean())


def summarize(rows: list, v: str, halves: bool = False) -> dict:
    T = pd.DataFrame([dict(day=r["day"], **r[v]) for r in rows if r.get(v)])
    if not len(T):
        return {"n": 0}
    x = T["net"]
    out = {"n": int(len(x)), "ce": int((T["leg"] == "CE").sum()), "pe": int((T["leg"] == "PE").sum()),
           "mean": float(x.mean()), "median": float(x.median()), "win": float((x > 0).mean()),
           "total": float(x.sum()), "worst": float(x.min()), "best": float(x.max()),
           "mean_fill_hi": float(T["net_hi"].mean()), "p_boot": boot_p(x.to_numpy()),
           "by_month": {k: round(float(s)) for k, s in T.groupby(T["day"].str[:7])["net"].sum().items()}}
    if halves:
        days = sorted(T["day"])
        mid = days[len(days) // 2]
        h1, h2 = T[T["day"] < mid]["net"], T[T["day"] >= mid]["net"]
        out.update({"second_half_from": mid, "half1": float(h1.mean()) if len(h1) else None,
                    "half2": float(h2.mean()) if len(h2) else None})
    return out


def _fut_stats(rows: list) -> dict:
    fm = [r["fut_move"] for r in rows if r["fut_move"] is not None]
    return {"n": len(fm), "mean": float(np.mean(fm)) if fm else None,
            "share_up": float(np.mean([m > 0 for m in fm])) if fm else None}


def stage1() -> dict:
    assert not REPORT1.exists(), "Part BQ Stage 1 already run once"
    rows = [day_trades(d) for d in window_days(DEV)]
    res = {v: summarize(rows, v) for v in VARIANTS}
    order = sorted(VARIANTS, key=lambda v: res[v].get("p_boot") if res[v].get("p_boot") is not None else 1.0)
    holm = {v: False for v in VARIANTS}
    for lvl, v in zip(HOLM, order):
        if res[v].get("p_boot") is not None and res[v]["p_boot"] <= lvl:
            holm[v] = True
        else:
            break
    for v in VARIANTS:
        s = res[v]
        s["checks"] = {"n>=30": s.get("n", 0) >= MIN_DEV, "mean>0": (s.get("mean") or -1) > 0,
                       "fill_hi>0": (s.get("mean_fill_hi") or -1) > 0, "holm": holm[v]}
        s["verdict"] = "PASS" if all(s["checks"].values()) else "FAIL"
    passing = [v for v in order if res[v]["verdict"] == "PASS"]
    rep = {"protocol": "SCALP_RESEARCH Part BQ Stage 1", "window": DEV, "days": len(rows),
           "selected": passing[0] if passing else None, "results": res, "fut_move": _fut_stats(rows), "rows": rows}
    REPORT1.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


def stage2() -> dict:
    assert not REPORT2.exists(), "Part BQ Stage 2 already run once"
    v = json.loads(REPORT1.read_text(encoding="utf-8")).get("selected")
    if not v:
        return {"verdict": "NOT_RUN", "reason": "no variant passed Stage 1; the holdout stays unread"}
    rows = [day_trades(d) for d in window_days(HOLD)]
    s = summarize(rows, v, halves=True)
    s["checks"] = {"n>=20": s.get("n", 0) >= MIN_HOLD, "mean>0": (s.get("mean") or -1) > 0,
                   "both_halves>0": (s.get("half1") or -1) > 0 and (s.get("half2") or -1) > 0,
                   "fill_hi>0": (s.get("mean_fill_hi") or -1) > 0}
    s["verdict"] = "PASS" if all(s["checks"].values()) else ("TOO_FEW" if not s["checks"]["n>=20"] else "FAIL")
    rep = {"protocol": "SCALP_RESEARCH Part BQ Stage 2", "window": HOLD, "variant": v, "days": len(rows),
           "result": s, "fut_move": _fut_stats(rows), "rows": rows}
    REPORT2.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("stage1", "stage2"):
        r = stage1() if cmd == "stage1" else stage2()
        print(json.dumps({k: v for k, v in r.items() if k != "rows"}, indent=1))
    else:
        print(__doc__)
