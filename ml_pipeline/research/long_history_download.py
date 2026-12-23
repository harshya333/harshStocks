"""LH-1 data: free official 1-min NIFTY and BANKNIFTY candles and daily India VIX from Angel, Jan 2016 - Jun 2024
(owner: "Yes, start", 22 Dec 2026). Writes only data/angel_history/; the app database is not touched.
Nothing after 2024-06-30 is requested: Jul 2024 - May 2025 holds the MR-1 exam days.

CLI: python -m ml_pipeline.research.long_history_download      (resumes; refuses weekdays 09:00-15:45)
"""
import logging
import sys
import time
from datetime import date, datetime, timedelta

import pandas as pd

from ml_pipeline import fade_live as fl
from ml_pipeline.config import PROJECT_ROOT

OUT = PROJECT_ROOT / "data" / "angel_history"
FIRST, LAST, STEP = date(2016, 1, 1), date(2024, 6, 30), 25
SYMBOLS = {"NIFTY": fl.INDEX_TOKEN, "BANKNIFTY": "99926009"}
COLS = ["ts", "open", "high", "low", "close", "volume"]


def read(token: str, interval: str, a: date, b: date) -> pd.DataFrame:
    assert FIRST - timedelta(days=30) <= a <= b <= LAST
    for k in range(6):
        try:
            r = fl._candles(token, interval, f"{a} 09:15", f"{b} 15:30")
            if r:
                return pd.DataFrame([x[:6] for x in r], columns=COLS)
        except Exception as e:                                                      # rate limit or a network error
            print("retry", a, type(e).__name__, flush=True)
        time.sleep(3 * (k + 1))
    raise RuntimeError(f"no candles for {a}..{b}")


def main() -> int:
    now = datetime.now()
    if now.weekday() < 5 and "09:00" <= now.strftime("%H:%M") < "15:45":
        print("Refused: runs after 15:45 on weekdays.")
        return 2
    logging.disable(logging.INFO)
    OUT.mkdir(parents=True, exist_ok=True)
    jobs, a = [], FIRST
    while a <= LAST:
        b = min(a + timedelta(days=STEP - 1), LAST)
        jobs += [(s, t, "ONE_MINUTE", a, b) for s, t in SYMBOLS.items()]
        a = b + timedelta(days=1)
    for y in range(2015, 2025):
        a, b = max(date(y, 1, 1), FIRST - timedelta(days=30)), min(date(y, 12, 31), LAST)
        jobs.append(("INDIAVIX", fl.VIX_TOKEN, "ONE_DAY", a, b))
    for i, (s, t, iv, a, b) in enumerate(jobs):
        p = OUT / f"{s}_{a}_{b}.pkl"
        if p.exists():
            continue
        d = read(t, iv, a, b)
        tmp = p.with_suffix(".tmp")
        d.to_pickle(tmp)
        tmp.replace(p)
        if i % 40 == 0:
            print(i, "of", len(jobs), s, a, "rows", len(d), flush=True)
        time.sleep(0.6)
    print("done", len(jobs), "files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
