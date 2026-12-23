"""Part BQ code checks on synthetic data only (no Breeze day is read)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.closing_auction import auction_buy as bq

DAY = "2026-08-05"


def _sec(rows):
    df = pd.DataFrame(rows, columns=["datetime", "close", "volume"])
    df["_ts"] = pd.to_datetime(df["datetime"])
    return df


def _write(folder: Path, name: str, rows):
    pd.DataFrame(rows, columns=["datetime", "open", "high", "low", "close", "volume", "open_interest"]).to_csv(
        folder / name, index=False)


def _bar(t, px, vol=5):
    return [f"{DAY} {t}", px, px, px, px, vol, 0]


class TestClosingAuction(unittest.TestCase):
    def test_last_price_needs_volume_and_at_most_10_seconds(self):
        df = _sec([[f"{DAY} 15:14:40", 10.0, 3], [f"{DAY} 15:14:50", 11.0, 3], [f"{DAY} 15:14:59", 12.0, 0]])
        self.assertEqual(bq.last_price(df, DAY, "15:14:59"), 11.0)
        self.assertIsNone(bq.last_price(df.iloc[:1], DAY, "15:14:59"))
        self.assertIsNone(bq.last_price(None, DAY, "15:14:59"))

    def test_atm_is_the_strike_with_the_closest_ce_and_pe(self):
        p = {("CE", 25000.0): 80.0, ("PE", 25000.0): 40.0, ("CE", 25050.0): 55.0, ("PE", 25050.0): 62.0,
             ("CE", 25100.0): 30.0}
        self.assertEqual(bq.atm(p), 25050.0)
        self.assertIsNone(bq.atm({("CE", 25000.0): 1.0, ("PE", 25000.0): None}))

    def test_leg_for_each_variant(self):
        self.assertEqual(bq.leg_for("ALWAYS_CE", None, None), "CE")
        self.assertEqual(bq.leg_for("DAY_DIR", 25000.0, 25080.0), "CE")
        self.assertEqual(bq.leg_for("DAY_DIR", 25000.0, 24950.0), "PE")
        self.assertIsNone(bq.leg_for("DAY_DIR", 25000.0, 25000.0))
        self.assertIsNone(bq.leg_for("DAY_DIR", None, 25000.0))

    def test_net_applies_fills_floor_and_charges(self):
        b, s = 50.15, 59.85
        exp = (s - b - float(costs.charges_per_unit(b, s, DAY, 65))) * 65
        self.assertAlmostEqual(bq.net(50.0, 60.0, DAY, 0.15), exp, places=6)
        self.assertAlmostEqual(bq.net(1.0, 0.0, DAY, 0.15),
                               (0.05 - 1.15 - float(costs.charges_per_unit(1.15, 0.05, DAY, 65))) * 65, places=6)

    def test_day_trades_on_a_synthetic_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root / DAY
            d.mkdir()
            for k, ce_in, pe_in, ce_out, pe_out in ((25000, 80.0, 40.0, 95.0, 30.0), (25050, 56.0, 60.0, 70.0, 49.0)):
                _write(d, f"CE_{k}_2026-08-11.csv.gz", [_bar("15:14:58", ce_in), _bar("15:29:59", ce_out)])
                _write(d, f"PE_{k}_2026-08-11.csv.gz", [_bar("15:14:58", pe_in), _bar("15:29:59", pe_out)])
            _write(d, "CE_25050_2026-08-18.csv.gz", [_bar("15:14:58", 1.0), _bar("15:29:59", 99.0)])   # later expiry: ignored
            _write(d, "FUT_2026-08-25.csv.gz", [_bar("09:15:59", 25000.0), _bar("15:14:59", 25060.0),
                                                _bar("15:29:59", 25090.0)])
            with mock.patch.object(bq, "B1S", root):
                r = bq.day_trades(DAY)
        self.assertEqual(r["K"], 25050.0)
        self.assertAlmostEqual(r["fut_move"], 30.0)
        self.assertEqual(r["ALWAYS_CE"]["leg"], "CE")
        self.assertEqual((r["ALWAYS_CE"]["buy"], r["ALWAYS_CE"]["sell"]), (56.0, 70.0))
        self.assertEqual(r["DAY_DIR"]["leg"], "CE")

    def test_stage1_refuses_a_second_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.json"
            p.write_text("{}")
            with mock.patch.object(bq, "REPORT1", p), self.assertRaises(AssertionError):
                bq.stage1()


if __name__ == "__main__":
    unittest.main()
