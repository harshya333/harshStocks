"""Dated option-buying charges (SCALP_RESEARCH Part BE amendment C): STT by trade date, agreement with the legacy
formula before 1 Apr 2026, exact recovery of the exit price from a legacy net, and the engine using the new rates."""
import unittest
from datetime import date, datetime

import numpy as np

from ml_pipeline import costs
from ml_pipeline import orderflow_features as of
from ml_pipeline import scalp_engine as se


class TestCosts(unittest.TestCase):
    def test_stt_dates(self):
        self.assertEqual(costs.stt_rate("2024-09-30"), 0.000625)
        self.assertEqual(costs.stt_rate("2024-10-01"), 0.001)
        self.assertEqual(costs.stt_rate("2026-03-31"), 0.001)
        self.assertEqual(costs.stt_rate("2026-04-01"), 0.0015)
        self.assertEqual(costs.stt_rate(date(2026, 12, 14)), 0.0015)
        self.assertEqual(costs.stt_rate(datetime(2026, 12, 14, 10, 0)), 0.0015)

    def test_hand_calculation(self):
        # 65 units, buy 100, sell 110 on 14 Dec 2026
        c = costs.charges(100.0, 110.0, 65, "2026-12-14")
        buy, sell = 6500.0, 7150.0
        exch, sebi = 0.0003503 * (buy + sell), 1e-6 * (buy + sell)
        want = 40 + 0.0015 * sell + exch + sebi + 0.18 * (40 + exch + sebi) + 0.00003 * buy
        self.assertAlmostEqual(c["total"], round(want, 2), places=2)
        self.assertAlmostEqual(c["stt"], round(0.0015 * sell, 2), places=2)

    def test_legacy_formula_matches_old_rate_period(self):
        b, s = np.array([80.0, 150.0, 220.0]), np.array([90.0, 140.0, 0.05])
        self.assertTrue(np.allclose(costs.charges_per_unit(b, s, "2025-06-01"), of.charges_per_unit(b, s)))

    def test_exit_recovery_exact(self):
        rng = np.random.default_rng(1)
        b = rng.uniform(20, 300, 500)
        s = np.maximum(b + rng.normal(0, 15, 500), 0.05)
        legacy_net = s - b - of.charges_per_unit(b, s)
        self.assertTrue(np.allclose(costs.exit_from_legacy_net(b, legacy_net), s, atol=1e-9))
        new = costs.renet(b, legacy_net, "2026-12-14")
        self.assertTrue(np.allclose(legacy_net - new, 0.0005 * s, atol=1e-9))   # only STT differs

    def test_engine_uses_dated_rates(self):
        self.assertEqual(se.charges(100.0, 110.0, 65, "2026-12-14")["total"],
                         costs.charges(100.0, 110.0, 65, "2026-12-14")["total"])
        self.assertGreater(se.charges(100.0, 110.0, 65)["stt"], 0.0011 * 110 * 65)   # today: 0.15 %

    def test_practice_total_at_current_charges(self):
        rows = [{"entry_price": 100.0, "exit_price": 110.0, "qty": 65, "gross_rs": 650.0,
                 "closed_at": "2026-12-10T10:00:00"}]
        want = 650.0 - costs.charges(100.0, 110.0, 65, "2026-12-10")["total"]
        self.assertAlmostEqual(se._net_at_current_charges(rows), round(want, 2), places=2)


if __name__ == "__main__":
    unittest.main()
