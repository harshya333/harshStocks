"""NDF-1 checks on made-up numbers (only the trading calendar is read from the real database)."""
import math
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline.research import normal_day_fade as z
from ml_pipeline.research import zero_dte_scalp1 as r1

DAYS = [f"d{i:03d}" for i in range(100)]


def made(edge, seed=0, n=100):
    e = np.random.default_rng(seed).normal(0, 15, n)
    return pd.DataFrame({"day": DAYS[:n], "net": e + edge - 2, "other": -e - edge - 2, "stress": e + edge - 2.3})


class T(unittest.TestCase):
    def test_time_spreading(self):
        st = {60: {"iv": 2.0, "ratio": 1.0, "mv5": 3.0, "K": 1}}
        self.assertEqual(z.spread_over_trading_time(st, 0), st)
        s = z.spread_over_trading_time(st, 2)[60]
        f = math.sqrt((22500 - 3600) / (22500 * 3 - 3600))
        self.assertAlmostEqual(s["iv"], 2 * f)
        self.assertAlmostEqual(s["ratio"], 1 / f)

    def test_known_volatility_is_recovered(self):
        """A straddle priced from 1 point per root-second over 3 trading days gives back 1 point per root-second."""
        left = 22500 * 3 - 3600
        half = 0.79788 * math.sqrt(left) / 2
        a = np.full(r1.N_SEC, half)
        b = {(25000, s): {"high": a, "low": a, "close": a} for s in ("CE", "PE")}
        st = z.spread_over_trading_time(r1.states(np.full(376, 25000.0), b), 2)
        self.assertAlmostEqual(st[60]["iv"], 1.0, delta=0.01)

    def test_fills_use_the_wider_spread(self):
        a = np.full(r1.N_SEC, 60.0)
        b = {(25000, s): {"high": a, "low": a, "close": a} for s in ("CE", "PE")}
        px = np.full(376, 24976.0)
        px[100:] = 25020.0
        with mock.patch.object(z, "load_book", return_value=(b, "x")), mock.patch.object(r1, "load_index", return_value=px):
            r = z.day_trades(("2026-06-01", 1))
        self.assertEqual((r[0]["m"], r[0]["side"]), (100, "PE"))
        want = 59.75 - 60.25 - float(r1.costs.charges_per_unit(60.25, 59.75, "2026-06-01"))
        self.assertAlmostEqual(r[0]["net"], want)
        self.assertLess(r[0]["stress"], r[0]["net"])

    def test_verdicts(self):
        self.assertEqual(z.verdict(made(12), DAYS)["verdict"], "PASS")
        self.assertEqual(z.verdict(made(-12), DAYS)["verdict"], "FAIL")
        self.assertEqual(z.verdict(made(12, n=30), DAYS)["verdict"], "INCONCLUSIVE")
        self.assertEqual(z.verdict(pd.DataFrame(), DAYS)["verdict"], "INCONCLUSIVE")
        self.assertLessEqual([z.verdict(made(0, s), DAYS)["verdict"] for s in range(20)].count("PASS"), 2)

    def test_days(self):
        cal = z.calendar()
        d = z.test_days(cal)
        self.assertTrue(all(z.LO <= x <= z.HI for x in d))
        self.assertFalse(set(d) & set(cal["expiries"]))
        self.assertNotIn("2026-11-08", d)
        print("\nnormal days to test:", len(d), d[0], d[-1])


if __name__ == "__main__":
    unittest.main()
