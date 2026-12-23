"""0DTE-R1: buy-only expiry-day scalping after a strong NIFTY move (owner approved 22 Dec 2026). Research only.

RULES, written and committed BEFORE the single run. Nothing below may change after the result is seen.
Data    : the 13 complete expiry days 2026-09-22..2026-12-15 (DAYS). Real Breeze 1-s prices of the EXPIRING contract,
          NIFTY 1-min closes. 1, 8 and 15 Dec were already looked at in Step 0 (descriptive), so they are not unseen.
          The other dev days and all validation days are NOT read here.
Decide  : at each 1-min close T from 09:45 to 14:50, flat only, at most 4 trades a day, one position at a time.
Strong  : |NIFTY move over the last L min| >= 1.0 x the move the ATM straddle implies for L min.   L = 5, 15, 30
Side    : FOLLOW = CE after a rise, PE after a fall. FADE = the opposite. Never sells an option short.
Gate    : NONE, or FAST = realised volatility of the last 15 min / implied volatility >= 1.30.
Contract: strike nearest the index at T. Hold 10 or 20 min.           3 x 2 x 2 x 2 = 24 versions.
Fill    : buy at the HIGH of second T+2 s plus Rs 0.10; sell at the LOW of the exit second minus Rs 0.10 (measured
          round-trip spread on recorder expiry days is about Rs 0.14). Stress: Rs 0.25 a side.
Costs   : costs.charges_per_unit, 1 lot of 65, dated by day.
Random  : the average of buying CE and buying PE at the same moments with the same fills.
LEAD    : a version with n >= 20, mean >= Rs 100 per lot per trade, both halves (first 7 / last 6 days) > 0,
          mean > random, stress mean > 0, AND luck p <= 0.10. Highest mean wins. Otherwise NO LEAD.
Luck p  : exact test over all 2^13 day-by-day side flips of the best mean among versions with n >= 20 (24 tries priced in).
A LEAD is only a reason to test the same version on new expiry days. It is not a pass and adds nothing to the app.

CLI (once; refuses weekdays 09:00-15:45): python -m ml_pipeline.research.zero_dte_scalp1
"""
import itertools
import json
import math
import sqlite3
import sys
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.config import PROJECT_ROOT
from ml_pipeline.research.zero_dte_step0.step0 import implied_total_vol

DATA = PROJECT_ROOT / "data" / "breeze_0dte"
DB = PROJECT_ROOT / "db" / "custom.db"
OUT = PROJECT_ROOT / "data" / "research_zero_dte_scalp1"
DAYS = ("2026-09-22", "2026-09-29", "2026-10-06", "2026-10-13", "2026-10-19", "2026-10-27", "2026-11-03",
        "2026-11-09", "2026-11-17", "2026-11-23", "2026-12-01", "2026-12-08", "2026-12-15")
FIRST_HALF = 7
LOT, N_SEC, N_MIN = 65, 22501, 375
FROM_M, TO_M = 30, 335                  # minutes after 09:15 at the 1-min close: 09:45 .. 14:50
STRONG, FAST, RV_MIN = 1.0, 1.30, 15
DELAY_S, SLIP, STRESS, MAX_DAY = 2, 0.10, 0.25, 4
MIN_N, MIN_RS, MAX_P = 20, 100.0, 0.10
VERSIONS = [dict(L=L, side=s, gate=g, hold=h) for L in (5, 15, 30) for s in ("FOLLOW", "FADE")
            for g in ("NONE", "FAST") for h in (10, 20)]


def name(v: Dict) -> str:
    return f"{v['side']}-{v['L']}m-{v['gate']}-hold{v['hold']}"


# ─── data ───────────────────────────────────────────────────────────────────────────────────────────────────────
def load_index(day: str) -> np.ndarray:
    """px[m] = NIFTY at m minutes after 09:15, known at that moment (the bar labelled m-1 closes at m)."""
    px = np.full(N_MIN + 1, np.nan)
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as c:
        rows = c.execute("select timestamp, close from candles where symbol='NIFTY' and timeframe='ONE_MINUTE' and "
                         "substr(timestamp,1,10)=?", (day,)).fetchall()
    for ts, close in rows:
        m = int(ts[11:13]) * 60 + int(ts[14:16]) - 555
        if 0 <= m < N_MIN:
            px[m + 1] = float(close)
    return px


def load_book(day: str) -> Dict:
    """{(strike, 'CE'|'PE'): {'high','low','close'}} on the second grid; a price is carried for at most 5 seconds."""
    assert day in DAYS
    book = {}
    t0 = pd.Timestamp(f"{day} 09:15:00")
    for p in sorted((DATA / day).glob("*.csv.gz")):
        side, k, _ = p.name.split("_")
        d = pd.read_csv(p, usecols=["datetime", "high", "low", "close"])
        d.index = (pd.to_datetime(d["datetime"]) - t0).dt.total_seconds().astype(int)
        d = d[~d.index.duplicated(keep="last")].sort_index().reindex(range(N_SEC)).ffill(limit=5)
        book[(int(k), side)] = {c: d[c].to_numpy(float) for c in ("high", "low", "close")}
    return book


# ─── one trade, one day ─────────────────────────────────────────────────────────────────────────────────────────
def fill(o: Optional[Dict], e: int, x: int, day: str, slip: float) -> float:
    """Net points per unit of buying at second e and selling at second x; NaN when a price is missing."""
    if o is None or x >= N_SEC:
        return float("nan")
    buy, sell = o["high"][e] + slip, max(o["low"][x] - slip, 0.05)
    if not (np.isfinite(buy) and np.isfinite(o["low"][x])):
        return float("nan")
    return float(sell - buy - costs.charges_per_unit(buy, sell, day))


def states(px: np.ndarray, book: Dict) -> Dict[int, Dict]:
    """What is known at each decision minute: strike, implied volatility per root-second, fast ratio, moves."""
    out = {}
    for m in range(FROM_M, TO_M + 1):
        if not np.isfinite(px[m]):
            continue
        K = int(math.floor(px[m] / 50 + 0.5)) * 50
        ce, pe = book.get((K, "CE")), book.get((K, "PE"))
        if ce is None or pe is None:
            continue
        c, p = ce["close"][m * 60 - 1], pe["close"][m * 60 - 1]
        F = K + c - p
        s = float(implied_total_vol(c + p, F, K)[0])
        if not np.isfinite(s):
            continue
        iv = F * s / math.sqrt(N_SEC - 1 - m * 60)
        w = px[m - RV_MIN:m + 1]
        rv = math.sqrt(float(np.sum(np.diff(w) ** 2)) / (RV_MIN * 60)) if np.isfinite(w).all() else np.nan
        out[m] = {"K": K, "iv": iv, "ratio": rv / iv, **{f"mv{L}": px[m] - px[m - L] for L in (5, 15, 30)}}
    return out


def trade_day(day: str, v: Dict, st: Dict[int, Dict], book: Dict) -> List[Dict]:
    rows, free = [], 0
    for m in range(FROM_M, TO_M + 1):
        s = st.get(m)
        if s is None or m * 60 < free or len(rows) >= MAX_DAY:
            continue
        mv = s[f"mv{v['L']}"]
        if not (np.isfinite(mv) and mv != 0 and abs(mv) >= STRONG * s["iv"] * math.sqrt(v["L"] * 60)):
            continue
        if v["gate"] == "FAST" and not s["ratio"] >= FAST:
            continue
        e = m * 60 + DELAY_S
        x = e + v["hold"] * 60
        a, b = ("CE", "PE") if (mv > 0) == (v["side"] == "FOLLOW") else ("PE", "CE")
        A, B = book.get((s["K"], a)), book.get((s["K"], b))
        r = {"version": name(v), "day": day, "m": m, "K": s["K"], "side": a, "net": fill(A, e, x, day, SLIP),
             "other": fill(B, e, x, day, SLIP), "stress": fill(A, e, x, day, STRESS)}
        if not all(np.isfinite(r[c]) for c in ("net", "other", "stress")):
            continue
        rows.append(r)
        free = x
    return rows


# ─── verdict ────────────────────────────────────────────────────────────────────────────────────────────────────
def summarise(T: pd.DataFrame, days=DAYS) -> pd.DataFrame:
    first, out = set(days[:FIRST_HALF]), []
    for v in VERSIONS:
        g = T[T["version"] == name(v)] if len(T) else T
        if not len(g):
            out.append({"version": name(v), "n": 0})
            continue
        h, rs = g["day"].isin(first), g["net"] * LOT
        out.append({"version": name(v), "n": len(g), "days": g["day"].nunique(), "rs": rs.mean(), "total": rs.sum(),
                    "win": (rs > 0).mean(), "half1": rs[h].mean(), "half2": rs[~h].mean(),
                    "random": (g["net"] + g["other"]).mean() / 2 * LOT, "stress": g["stress"].mean() * LOT})
    return pd.DataFrame(out)


def luck_p(T: pd.DataFrame, days=DAYS) -> Optional[float]:
    """Share of all day-by-day CE/PE flips whose best version (n >= MIN_N) is at least as good as the real best."""
    A, B, N = [], [], []
    for v in VERSIONS:
        g = T[T["version"] == name(v)] if len(T) else T
        if len(g) >= MIN_N:
            A.append(g.groupby("day")["net"].sum().reindex(days, fill_value=0.0).to_numpy())
            B.append(g.groupby("day")["other"].sum().reindex(days, fill_value=0.0).to_numpy())
            N.append(len(g))
    if not A:
        return None
    A, B, N = np.array(A), np.array(B), np.array(N, float)
    flips = np.array(list(itertools.product((0, 1), repeat=len(days))), float)
    best = (((1 - flips) @ A.T + flips @ B.T) / N).max(axis=1)          # row 0 = no flip = the real result
    return float((best >= best[0] - 1e-12).mean())


def verdict(S: pd.DataFrame, p: Optional[float]) -> Dict:
    ok = S[(S["n"] >= MIN_N)]
    if len(ok):
        ok = ok[(ok["rs"] >= MIN_RS) & (ok["half1"] > 0) & (ok["half2"] > 0) & (ok["rs"] > ok["random"])
                & (ok["stress"] > 0)]
    lead = ok.sort_values("rs", ascending=False)["version"].iloc[0] if len(ok) and p is not None and p <= MAX_P else None
    return {"verdict": "LEAD" if lead else "NO LEAD", "lead": lead, "luck_p": p,
            "versions_passing_all_but_luck": list(ok["version"]) if len(ok) else []}


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if (OUT / "report.json").exists():
        print("Refused: this test has already been run once.")
        return 3
    rows = []
    for day in DAYS:
        assert (DATA / day / "_complete").exists(), day
        book = load_book(day)
        st = states(load_index(day), book)
        for v in VERSIONS:
            rows += trade_day(day, v, st, book)
        print(day, "decision minutes", len(st), flush=True)
    T = pd.DataFrame(rows)
    S = summarise(T)
    out = {"run_at": now.isoformat(timespec="seconds"), **verdict(S, luck_p(T))}
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_csv(OUT / "trades.csv", index=False)
    S.to_csv(OUT / "versions.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(S.round(2).to_string(index=False))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
