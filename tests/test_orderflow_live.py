"""Part U parity: replay a recorded session through the LIVE engine path (decide()) and compare its ATM features with
the end-of-day build. Needs data/flow_1s/2026-11-27.csv.gz and its feature file; skipped if they are missing.

    python -m tests.test_orderflow_live            # quick sample
    python -m tests.test_orderflow_live full       # every decision of the day (slow)
"""
import csv
import gzip
import sys
import time
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import orderflow_features as of
from ml_pipeline import orderflow_live as ol

DAY = "2026-11-27"


def _file_rows(day):
    with gzip.open(of.FLOW_DIR / f"{day}.csv.gz", "rt", newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        next(r)
        return [row for row in r if row and row[0] != "ts"]


def replay(day, times):
    """Run decide() at each time with the recorder's memory replaced by the day's file rows up to that second."""
    rows = _file_rows(day)
    ts = [r[0] for r in rows]
    cur = {"t": None}

    def recent_rows(since):
        import bisect
        hi = bisect.bisect_right(ts, cur["t"])
        lo = bisect.bisect_left(ts, since, 0, hi)
        return rows[lo:hi]

    def today_raw(upto):
        raw = of.read_raw(of.FLOW_DIR / f"{day}.csv.gz")
        return raw[raw["ts"] <= upto]

    ol._S.update(day=None, state=None, rows=[], ms=[], raw=None, raw_day=None)
    with mock.patch("ml_pipeline.flow_recorder.recent_rows", recent_rows), \
         mock.patch.object(ol, "_today_raw", today_raw), mock.patch.object(ol, "_flush_rows", lambda: None), \
         mock.patch.object(ol, "_load_models", lambda d: None):
        ol._S["models"] = {}
        for t in times:
            cur["t"] = t.isoformat()
            ol.decide(t)
    return pd.DataFrame(ol._S["rows"]), list(ol._S["ms"])


def compare(L, day):
    E = pd.read_pickle(of.FEAT_DIR / f"{day}.pkl")
    E = E[E["atm_off"] == 0]
    key = ["t", "strike", "side_name"]
    J = L.merge(E, on=key, suffixes=("_l", "_e"))
    bad = {}
    for f in of.FEATURES + ["i", "secs_open", "mny", "prem"]:
        a, b = J[f"{f}_l"].to_numpy(float), J[f"{f}_e"].to_numpy(float)
        n = int((~np.isclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)).sum())
        if n:
            bad[f] = n
    return len(L), len(J), bad


def sample_times(day, full=False):
    grid = of._second_grid(day)
    dec = [t for t in grid[::of.DECISION_EVERY_S] if of.DECISION_WINDOW[0] <= t.strftime("%H:%M:%S") <= of.DECISION_WINDOW[1]]
    if full:
        return dec
    # the first 40 decisions (start-up, first IV, partial windows), a consecutive block, and a spread over the day
    return sorted(set(dec[:40] + dec[1500:1560] + dec[::97]))


@unittest.skipUnless((of.FLOW_DIR / f"{DAY}.csv.gz").exists() and (of.FEAT_DIR / f"{DAY}.pkl").exists(), "no data")
class LiveParity(unittest.TestCase):
    def test_live_equals_eod(self):
        L, ms = replay(DAY, sample_times(DAY))
        n_live, n_cmp, bad = compare(L, DAY)
        self.assertGreater(n_cmp, 100)
        self.assertEqual(n_live, n_cmp)
        self.assertEqual(bad, {})


if __name__ == "__main__":
    full = len(sys.argv) > 1 and sys.argv[1] == "full"
    t0 = time.time()
    L, ms = replay(DAY, sample_times(DAY, full))
    n_live, n_cmp, bad = compare(L, DAY)
    print(f"{DAY}: live rows {n_live}, matched to EOD {n_cmp}, mismatching features {bad or 'NONE'}")
    print(f"compute per decision: median {np.median(ms):.0f} ms, p95 {np.percentile(ms, 95):.0f} ms, "
          f"max {max(ms):.0f} ms; total {time.time() - t0:.0f} s")
