"""NDF-1: the locked expiry-day fade rule (0DTE-R2), tried on NORMAL (non-expiry) days (owner asked 22 Dec 2026).
Research only, buyer only.

RULES, written and committed BEFORE the single run. One version, nothing tuned.
Rule    : at a 1-min close 09:45..14:50, if |NIFTY 5-min move| >= the move the ATM straddle implies AND realised
          volatility of the last 15 min / implied >= 1.30, BUY the ATM PE after a rise, CE after a fall (nearest weekly
          expiry). Hold 20 min, max 4 trades a day, one at a time, 1 lot of 65, dated charges. Same as 0DTE-R2.
Implied : total straddle volatility spread over the TRADING seconds left to expiry (rest of today + 22,500 for each
          later trading day up to the expiry). With zero later days this is exactly the 0DTE-R2 formula.
Fill    : HIGH of second T+2 plus Rs 0.25; LOW of the exit second minus Rs 0.25 (measured normal-day spread is about
          Rs 0.45, against 0.14 on expiry days). Stress: Rs 0.40 a side.
Data    : complete Breeze 1-s days 2026-05-14..2026-12-04 that are not expiry days; days with fewer than 350 NIFTY
          minutes up to 15:10 are left out (this removes only the 8 Nov special session). Earlier tests used these days
          for OTHER rules, so they are not fresh. Normal days before 14 May are NOT read: kept for a later check.
PASS    : n >= 40, mean >= Rs 100 per lot, both halves of the days > 0, mean > random side, stress > 0, luck p <= 0.05
          (20,000 random day-by-day side flips). n < 40 = INCONCLUSIVE. Anything else = FAIL and closed for normal days.
Prior   : simpler fades failed on normal days (H3, AU, C1), so a PASS is unlikely. It would only allow the same rule on
          the older normal days, with a separate owner yes. This run does not change 0DTE-R2.

CLI (once; refuses weekdays 09:00-15:45): python -m ml_pipeline.research.normal_day_fade
"""
import json
import math
import os
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline.research import zero_dte_scalp1 as r1
from ml_pipeline.research.zero_dte_scalp2 import RULE

DATA = r1.PROJECT_ROOT / "data" / "breeze_1s"
OUT = r1.PROJECT_ROOT / "data" / "research_normal_day_fade"
LO, HI = "2026-05-14", "2026-12-04"
SLIP, STRESS = 0.25, 0.40
MIN_N, MIN_RS, MAX_P, FLIPS, SEED = 40, 100.0, 0.05, 20000, 7
DAY_SEC, MIN_INDEX = 22500, 350


def calendar() -> Dict[str, List[str]]:
    with sqlite3.connect(f"file:{r1.DB}?mode=ro", uri=True) as c:
        return {"days": [r[0] for r in c.execute("select distinct date from option_eod order by 1")],
                "expiries": [r[0] for r in c.execute("select distinct expiry from option_eod order by 1")]}


def test_days(cal: Dict) -> List[str]:
    ds = sorted(p.parent.name for p in DATA.glob("*/_complete"))
    ds = [d for d in ds if LO <= d <= HI and d not in set(cal["expiries"])]
    return [d for d in ds if np.isfinite(r1.load_index(d)[1:357]).sum() >= MIN_INDEX]


def load_book(day: str, root=None):
    """CE/PE prices on the second grid (a price is carried at most 5 s) and the expiry. Futures files are never read."""
    book, exp, t0 = {}, set(), pd.Timestamp(f"{day} 09:15:00")
    for p in sorted((root or DATA).joinpath(day).glob("[CP]E_*.csv.gz")):
        side, k, e = p.name.split("_")
        exp.add(e[:10])
        d = pd.read_csv(p, usecols=["datetime", "high", "low", "close"])
        s = (pd.to_datetime(d["datetime"], format="%Y-%m-%d %H:%M:%S") - t0).dt.total_seconds().astype(int)
        d.index = s
        d = d[~d.index.duplicated(keep="last")].sort_index().reindex(range(r1.N_SEC)).ffill(limit=5)
        book[(int(k), side)] = {c: d[c].to_numpy(float) for c in ("high", "low", "close")}
    assert len(exp) == 1, (day, exp)
    return book, exp.pop()


def spread_over_trading_time(st: Dict[int, Dict], later_days: int) -> Dict[int, Dict]:
    """Restate r1.states (which assumes expiry today at 15:30) for an option with `later_days` more trading days."""
    out = {}
    for m, s in st.items():
        left = DAY_SEC - m * 60
        f = math.sqrt(left / (left + DAY_SEC * later_days))
        out[m] = {**s, "iv": s["iv"] * f, "ratio": s["ratio"] / f}
    return out


def day_trades(args) -> List[Dict]:
    day, later = args
    book, _ = load_book(day)
    st = spread_over_trading_time(r1.states(r1.load_index(day), book), later)
    rows = r1.trade_day(day, RULE, st, book)
    for r in rows:
        e = r["m"] * 60 + r1.DELAY_S
        x = e + RULE["hold"] * 60
        a, b = book[(r["K"], r["side"])], book[(r["K"], "PE" if r["side"] == "CE" else "CE")]
        r.update(net=r1.fill(a, e, x, day, SLIP), other=r1.fill(b, e, x, day, SLIP),
                 stress=r1.fill(a, e, x, day, STRESS), later_days=later, entry=float(a["high"][e]))
    return rows


def luck_p(T: pd.DataFrame) -> float:
    g = T.groupby("day")[["net", "other"]].sum().to_numpy()
    flip = np.random.default_rng(SEED).random((FLIPS, len(g))) < 0.5
    s = np.where(flip, g[:, 1], g[:, 0]).sum(axis=1)
    return float((1 + (s >= g[:, 0].sum() - 1e-9).sum()) / (FLIPS + 1))


def verdict(T: pd.DataFrame, days: List[str]) -> Dict:
    if not len(T):
        return {"verdict": "INCONCLUSIVE", "n": 0, "days_tested": len(days)}
    rs, h = T["net"] * r1.LOT, T["day"].isin(days[:(len(days) + 1) // 2])
    m = lambda x: float(x.mean()) if len(x) else float("nan")
    r = {"n": len(T), "days_tested": len(days), "days_traded": int(T["day"].nunique()), "mean_rs": m(rs),
         "total_rs": float(rs.sum()), "win": m(rs > 0), "half1": m(rs[h]), "half2": m(rs[~h]),
         "random": m((T["net"] + T["other"]) / 2 * r1.LOT), "follow": m(T["other"] * r1.LOT),
         "stress": m(T["stress"] * r1.LOT), "luck_p": luck_p(T)}
    ok = (r["mean_rs"] >= MIN_RS and r["half1"] > 0 and r["half2"] > 0 and r["mean_rs"] > r["random"]
          and r["stress"] > 0 and r["luck_p"] <= MAX_P)
    return {"verdict": "INCONCLUSIVE" if len(T) < MIN_N else "PASS" if ok else "FAIL", **r}


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if (OUT / "report.json").exists():
        print("Refused: this test has already been run once.")
        return 3
    cal = calendar()
    days = test_days(cal)
    jobs = []
    for d in days:
        e = {p.name.split("_")[2][:10] for p in DATA.joinpath(d).glob("[CP]E_*.csv.gz")}
        assert len(e) == 1, (d, e)
        jobs.append((d, sum(d < x <= min(e) for x in cal["days"])))
    assert all(1 <= n <= 7 for _, n in jobs), jobs
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 4) - 2))) as ex:
        rows = [r for part in ex.map(day_trades, jobs, chunksize=4) for r in part]
    T = pd.DataFrame(rows)
    out = {"run_at": now.isoformat(timespec="seconds"), **verdict(T, days)}
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_csv(OUT / "trades.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
