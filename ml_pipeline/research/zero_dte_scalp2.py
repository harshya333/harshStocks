"""0DTE-R2: ONE frozen buy-only rule on 19 expiry days nobody has looked at (owner approved 22 Dec 2026). Research only.

RULES, written and committed BEFORE the last 9 of the 19 days were downloaded and before any result on any of the 19.
Rule    : FADE-5m-FAST-hold20 of 0DTE-R1 (zero_dte_scalp1.py, 322b6f9), unchanged in every number:
          at a 1-min close 09:45..14:50, if |NIFTY 5-min move| >= the move the ATM straddle implies AND realised
          volatility of the last 15 min / implied >= 1.30, BUY the expiring ATM PE after a rise, CE after a fall.
          Hold 20 min. Max 4 trades a day, one at a time. Same fills, slippage and dated charges, 1 lot of 65.
Data    : DAYS = the 19 remaining dev expiry days 2026-05-19..2026-09-15. All 19 must be complete before the run.
          14 Jul has no NIFTY minutes 09:15-12:04 in the DB: they are filled from one free Breeze 1-min index call, used
          only if its closes agree with the DB where both exist (median gap <= 1 point on >= 30 minutes). If not, that
          day trades only from where its data starts. No other day is altered and no day is dropped.
PASS    : n >= 15, mean >= Rs 100 per lot, both halves (first 10 / last 9 days by date) > 0, mean > random side,
          stress (Rs 0.25 a side) mean > 0, and one-sided luck p <= 0.10 (exact, all day-by-day side flips).
          n < 15 = INCONCLUSIVE. Anything else = FAIL, and this rule is closed: no re-tuning on these days.
Known   : R1 found this rule after the fact on 16 trades, so its +Rs 958 is probably inflated. About 23 trades expected.
Next    : a PASS only allows the same rule on the 39 validation days (separate owner yes), then paper trading.

CLI (once; refuses weekdays 09:00-15:45): python -m ml_pipeline.research.zero_dte_scalp2 [index | run]
"""
import json
import sys
from datetime import date, datetime
from typing import Dict, Optional

import numpy as np
import pandas as pd

from ml_pipeline.research import zero_dte_scalp1 as r1

OUT = r1.PROJECT_ROOT / "data" / "research_zero_dte_scalp2"
DAYS = ("2026-05-19", "2026-05-26", "2026-06-02", "2026-06-09", "2026-06-16", "2026-06-23", "2026-06-25",
        "2026-06-30", "2026-07-07", "2026-07-14", "2026-07-21", "2026-07-28", "2026-08-04", "2026-08-11",
        "2026-08-18", "2026-08-25", "2026-09-01", "2026-09-08", "2026-09-15")
FIRST_HALF = 10
RULE = dict(L=5, side="FADE", gate="FAST", hold=20)
FILL_DAY = "2026-07-14"
FILL_FILE = OUT / f"index_{FILL_DAY}.csv"
MIN_N, MIN_RS, MAX_P = 15, 100.0, 0.10
assert RULE in r1.VERSIONS and not set(DAYS) & set(r1.DAYS)


def load_book(day: str) -> Dict:
    """Same as r1.load_book, for this test's days."""
    assert day in DAYS or day in r1.DAYS
    book, t0 = {}, pd.Timestamp(f"{day} 09:15:00")
    for p in sorted((r1.DATA / day).glob("*.csv.gz")):
        side, k, _ = p.name.split("_")
        d = pd.read_csv(p, usecols=["datetime", "high", "low", "close"])
        d.index = (pd.to_datetime(d["datetime"]) - t0).dt.total_seconds().astype(int)
        d = d[~d.index.duplicated(keep="last")].sort_index().reindex(range(r1.N_SEC)).ffill(limit=5)
        book[(int(k), side)] = {c: d[c].to_numpy(float) for c in ("high", "low", "close")}
    return book


def fill_index(px: np.ndarray, extra: Optional[np.ndarray]) -> np.ndarray:
    """Fill only missing minutes of px from extra, and only if both agree where both exist."""
    if extra is None:
        return px
    both = np.isfinite(px) & np.isfinite(extra)
    if both.sum() < 30 or np.median(np.abs(px[both] - extra[both])) > 1.0:
        return px
    return np.where(np.isfinite(px), px, extra)


def load_index(day: str) -> np.ndarray:
    px, extra = r1.load_index(day), None
    if day == FILL_DAY and FILL_FILE.exists():
        extra = np.full(r1.N_MIN + 1, np.nan)
        d = pd.read_csv(FILL_FILE)
        for ts, close in zip(pd.to_datetime(d["datetime"]), d["close"]):
            m = ts.hour * 60 + ts.minute - 555
            if 0 <= m < r1.N_MIN:
                extra[m + 1] = float(close)
    return fill_index(px, extra)


def luck_p(T: pd.DataFrame) -> Optional[float]:
    if not len(T):
        return None
    g = T.groupby("day")[["net", "other"]].sum()
    s = np.zeros(1)
    for a, b in g.to_numpy():                                    # every day-by-day side flip, row 0 = the real one
        s = np.concatenate([s + a, s + b])
    return float((s >= s[0] - 1e-9).mean())


def verdict(T: pd.DataFrame) -> Dict:
    n = len(T)
    if not n:
        return {"verdict": "INCONCLUSIVE", "n": 0}
    rs, h = T["net"] * r1.LOT, T["day"].isin(DAYS[:FIRST_HALF])
    r = {"n": n, "days_traded": int(T["day"].nunique()), "mean_rs": float(rs.mean()), "total_rs": float(rs.sum()),
         "win": float((rs > 0).mean()), "half1": float(rs[h].mean()), "half2": float(rs[~h].mean()),
         "random": float((T["net"] + T["other"]).mean() / 2 * r1.LOT), "stress": float(T["stress"].mean() * r1.LOT),
         "luck_p": luck_p(T)}
    ok = (r["mean_rs"] >= MIN_RS and r["half1"] > 0 and r["half2"] > 0 and r["mean_rs"] > r["random"]
          and r["stress"] > 0 and r["luck_p"] <= MAX_P)
    return {"verdict": "INCONCLUSIVE" if n < MIN_N else "PASS" if ok else "FAIL", **r}


def trades(days) -> pd.DataFrame:
    rows = []
    for day in days:
        book = load_book(day)
        rows += r1.trade_day(day, RULE, r1.states(load_index(day), book), book)
    return pd.DataFrame(rows)


def fetch_index() -> int:
    """One free Breeze call for the missing NIFTY minutes of 14 Jul. Prints no price."""
    from ml_pipeline import breeze_history as bh
    df, st = bh.fetch(bh.connect(), {"name": "IDX", "exch": "NSE", "product": "cash"}, date.fromisoformat(FILL_DAY),
                      bh.SESSION[0], bh.SESSION[1], "1minute")
    if df is None or df.empty:
        print("index call returned nothing:", st)
        return 4
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(FILL_FILE, index=False)
    print("NIFTY minutes on", FILL_DAY, "after filling:", int(np.isfinite(load_index(FILL_DAY)).sum()))
    return 0


def main(argv) -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    if argv[1:] == ["index"]:
        return fetch_index()
    if argv[1:] != ["run"]:
        print(__doc__)
        return 1
    if (OUT / "report.json").exists():
        print("Refused: this test has already been run once.")
        return 3
    missing = [d for d in DAYS if not (r1.DATA / d / "_complete").exists()]
    if missing:
        print("Refused: not all 19 days are downloaded. Missing:", missing)
        return 5
    T = trades(DAYS)
    out = {"run_at": now.isoformat(timespec="seconds"), "index_filled": FILL_FILE.exists(), **verdict(T)}
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_csv(OUT / "trades.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(T.assign(rs=(T["net"] * r1.LOT).round())[["day", "m", "K", "side", "rs"]].to_string(index=False) if len(T) else "")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
