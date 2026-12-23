"""LH-3 on made-up prices only."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline.research import daily_trade_real as d3
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import zero_dte_scalp1 as r1
from tests.test_long_history import day, walk_path


def opt(v=100.0):
    return {k: np.full(r1.N_SEC, v) for k in ("high", "low", "close")}


class T(unittest.TestCase):
    def test_first_moment_with_prices_is_traded(self):
        px = np.full(376, 25010.0)
        up = opt()
        up["low"][50 * 60 + 2 + 1200:] = 120.0
        bad = opt()
        bad["high"][:45 * 60] = np.nan
        book = {(25000, "CE"): {**up, "high": bad["high"]}, (25000, "PE"): opt()}
        r = d3.first_trade("2026-10-15", px, book, [(40, 1), (50, 1), (60, 1)], False)[0]
        self.assertEqual((r["m"], r["K"], r["side"], r["tries"]), (50, 25000, 1, 2))
        self.assertTrue(1100 < r["rs"] < 1300 and r["other"] < 0 and r["stress"] < r["rs"])
        self.assertEqual(d3.first_trade("2026-10-15", px, {}, [(40, 1)], False), [])

    def test_picks_take_the_better_side_and_use_the_level(self):
        D = {"2026-10-15": day(walk_path())}
        f = lambda A: A["r5"].to_numpy() * 100
        T = lh.day_table("2026-10-15", D["2026-10-15"])
        got = d3.picks(D, f, 150.0)["2026-10-15"]
        want = [(int(m), int(np.sign(x))) for m, x in zip(T["m"], T["r5"]) if abs(x) >= 1.5]
        self.assertEqual(got, want)

    def test_verdict(self):
        days = [f"d{i:03d}" for i in range(100)]
        P = pd.DataFrame({"day": days, "rs": 200.0, "other": -300.0, "stress": 150.0})
        self.assertEqual(d3.verdict(P, days)["verdict"], "PASS")
        self.assertEqual(d3.verdict(P.head(70), days)["verdict"], "FAIL")
        P.loc[:49, "rs"] = -10.0
        self.assertEqual(d3.verdict(P, days)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
