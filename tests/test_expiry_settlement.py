"""Part BP code checks on synthetic data only (no test-day files are read)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.expiry_settlement import settle_avg as bp


def _bars(day, values):
    rows = []
    for i, v in enumerate(values):
        hh, mm = divmod(15 * 60 + i, 60)
        rows.append({"datetime": f"{day} {hh:02d}:{mm:02d}:00", "open": v, "high": v, "low": v, "close": v})
    return pd.DataFrame(rows)


class TestSettlementAverage(unittest.TestCase):
    def test_estimate_fixes_the_past_and_fills_the_rest_with_the_last_close(self):
        b = _bars("2024-07-11", [100.0] * 19 + [130.0] + [999.0] * 10)
        self.assertAlmostEqual(bp.settle_estimate(b, "15:20"), (19 * 100 + 130 + 10 * 130) / 30, places=9)
        self.assertAlmostEqual(bp.settle_estimate(b, "15:30"), (19 * 100 + 130 + 10 * 999) / 30, places=9)

    def test_estimate_uses_typical_price_and_needs_every_bar(self):
        b = _bars("2024-07-11", [100.0] * 20)
        b.loc[0, ["high", "low", "close"]] = [106.0, 94.0, 103.0]
        self.assertAlmostEqual(bp.settle_estimate(b, "15:20"), (101.0 + 19 * 100 + 10 * 100) / 30, places=9)
        self.assertIsNone(bp.settle_estimate(b.drop(index=5), "15:20"))

    def test_leg_price_takes_the_last_trade_at_most_10_seconds_old(self):
        sec = pd.DataFrame({"datetime": ["2024-07-11 15:19:45", "2024-07-11 15:19:55", "2024-07-11 15:20:00",
                                         "2024-07-11 15:20:01"], "close": [5.0, 6.0, 7.0, 8.0], "volume": [9, 9, 0, 9]})
        self.assertEqual(bp.leg_price(sec, "2024-07-11", "15:20"), 6.0)
        self.assertIsNone(bp.leg_price(sec.iloc[:1], "2024-07-11", "15:20"))

    def test_pick_needs_an_edge_of_five_after_the_fill(self):
        self.assertEqual(bp.pick(24320.0, 24300.0, 14.5, 0.5)[0], "CE")    # 20 - 14.65 = 5.35
        self.assertIsNone(bp.pick(24320.0, 24300.0, 15.5, 0.5))           # 4.35
        self.assertEqual(bp.pick(24280.0, 24300.0, 3.0, 12.0)[0], "PE")     # 20 - 12.15 = 7.85
        self.assertIsNone(bp.pick(24320.0, 24300.0, None, None))

    def test_trade_net_adds_exercise_stt_only_above_the_sale_rate(self):
        d1, d2 = "2024-07-11", "2026-05-01"                                 # sale STT 0.0625 % / 0.15 %
        exp1 = (30 - 10 - float(costs.charges_per_unit(10, 30, d1, 65)) - (0.00125 - 0.000625) * 30) * 65
        exp2 = (30 - 10 - float(costs.charges_per_unit(10, 30, d2, 65))) * 65
        self.assertAlmostEqual(bp.trade_net(10.0, 30.0, d1), exp1, places=6)
        self.assertAlmostEqual(bp.trade_net(10.0, 30.0, d2), exp2, places=6)
        self.assertLess(bp.trade_net(10.0, 0.0, d1), -10 * 65)

    def test_run_refuses_a_second_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.json"
            p.write_text("{}")
            with mock.patch.object(bp, "REPORT", p), self.assertRaises(AssertionError):
                bp.run()


if __name__ == "__main__":
    unittest.main()
