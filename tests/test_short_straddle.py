"""Part BF (short ATM straddle with per-leg stops) on synthetic data only: stop and time-exit fills, nets with dated
charges, strike choice from the forward at 09:20, the run-once and stage guards, day ranges that never touch the
reserves in Stage 1, and the market-hours refusal."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.short_straddle import short_straddle as ss


def _write_day(root: Path, day: str, expiry: str, ce: dict, pe: dict):
    d = root / day
    d.mkdir(parents=True, exist_ok=True)
    t = pd.date_range(f"{day} 09:15:00", f"{day} 15:29:59", freq="1s")
    for side, legs in (("CE", ce), ("PE", pe)):
        for k, fn in legs.items():
            pd.DataFrame({"datetime": t.strftime("%Y-%m-%d %H:%M:%S"), "close": fn(np.arange(len(t)))}).to_csv(
                d / f"{side}_{k}_{expiry}.csv.gz", index=False)
    (d / "_complete").write_text("ok")


def _flat_day(root, day, expiry="2026-06-16", spot=23300.0, ce_fn=None, pe_fn=None):
    ks = [23200, 23250, 23300, 23350, 23400]
    ce = {k: (lambda i, k=k: np.full(len(i), max(spot - k, 0) + 60.0)) for k in ks}
    pe = {k: (lambda i, k=k: np.full(len(i), max(k - spot, 0) + 60.0)) for k in ks}
    if ce_fn: ce[23300] = ce_fn
    if pe_fn: pe[23300] = pe_fn
    _write_day(root, day, expiry, ce, pe)


class TestShortStraddle(unittest.TestCase):
    def test_constants_fixed(self):
        self.assertEqual((ss.ENTRY, ss.EXIT), ("09:20:00", "15:15:00"))
        self.assertEqual(ss.STOPS, {"SL25": 0.25, "SL50": 0.50})
        self.assertEqual((ss.HALF_SPREAD, ss.HALF_SPREAD_HI, ss.STOP_SLIP), (0.15, 0.30, 0.50))
        self.assertEqual((ss.DEV_FIRST, ss.DEV_LAST), ("2026-05-14", "2026-08-31"))
        self.assertEqual((ss.DEV_ALPHA, ss.VAL_ALPHA), (0.0125, 0.025))

    def test_leg_stop_and_time_exit(self):
        px = np.full(1000, 100.0)
        px[500:] = 130.0                                     # +30 % jump
        r = ss.leg_trade(px, 10, 900, 0.25, 0.15)
        self.assertTrue(r["stopped"]); self.assertEqual(r["exit_i"], 500)
        self.assertAlmostEqual(r["buy"], 130.0 + 0.15 + 0.50)
        r = ss.leg_trade(px, 10, 900, 0.50, 0.15)            # 30 % < 50 % stop
        self.assertFalse(r["stopped"]); self.assertAlmostEqual(r["buy"], 130.15)
        px2 = np.full(1000, 100.0); px2[900] = np.nan
        self.assertAlmostEqual(ss.leg_trade(px2, 10, 900, None, 0.15)["buy"], 100.15)   # last finite close

    def test_day_net_flat_market_earns_nothing_but_costs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _flat_day(root, "2026-06-10")
            calls, puts, exp = ss.hb.read_day("2026-06-10", root)
            r = ss.day_trade(calls, puts, "2026-06-10", 0.25)
            self.assertTrue(r["ok"]); self.assertEqual(r["strike"], 23300.0)
            ch = 2 * float(costs.charges_per_unit(60.15, 59.85, "2026-06-10", 65))
            self.assertAlmostEqual(r["net_unit"], -0.6 - ch, places=6)

    def test_decay_day_earns_and_stop_day_loses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            decay = lambda i: 60.0 - 40.0 * i / len(i)        # both legs decay 60 -> ~20
            _flat_day(root, "2026-06-11", ce_fn=decay, pe_fn=decay)
            c, p, _ = ss.hb.read_day("2026-06-11", root)
            self.assertGreater(ss.day_trade(c, p, "2026-06-11", 0.25)["net_unit"], 50)
            spike = lambda i: np.where(i > 3000, 90.0, 60.0)   # CE +50 % after the entry
            _flat_day(root, "2026-06-12", ce_fn=spike)
            c, p, _ = ss.hb.read_day("2026-06-12", root)
            r = ss.day_trade(c, p, "2026-06-12", 0.25)
            self.assertTrue(r["ce_stopped"]); self.assertFalse(r["pe_stopped"]); self.assertLess(r["net_unit"], -15)

    def test_stats(self):
        self.assertEqual(ss.longest_losing([1, -1, -2, 3, -1, -1, -1]), 3)
        self.assertAlmostEqual(ss.drawdown([10, -5, -10, 20]), 15.0)
        self.assertGreater(ss.boot_low([5, 6, 7, 8, 9] * 5, 0.0125), 0)

    def test_dev_days_never_touch_reserves_and_run_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("2026-05-12", "2026-06-10", "2026-08-31", "2026-09-01", "2026-10-05"):
                _flat_day(root, d)
            days = ss.days_between(ss.DEV_FIRST, ss.DEV_LAST, root)
            self.assertEqual(days, ["2026-06-10", "2026-08-31"])
            rep, out = root / "dev.json", root / "out"
            with mock.patch.object(ss.hb, "read_day", wraps=ss.hb.read_day) as rd:
                res = ss.run_dev(root, rep, out)
                self.assertTrue(all(c.args[0] in days for c in rd.call_args_list))
            self.assertEqual(res["verdict"], "NO_GO")                     # flat days only lose costs
            with self.assertRaises(SystemExit):
                ss.run_dev(root, rep, out)
            with self.assertRaises(SystemExit):                          # no validation after NO_GO
                ss.run_validation(root, rep, root / "val.json", out)

    def test_validation_needs_dev_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                ss.run_validation(Path(tmp), Path(tmp) / "none.json", Path(tmp) / "v.json", Path(tmp))

    def test_refuses_in_market_hours(self):
        with mock.patch.object(ss, "datetime") as dt:
            dt.now.return_value = datetime(2026, 12, 15, 11, 0)
            with mock.patch.object(ss, "run_dev") as rd:
                self.assertEqual(ss.main(["x", "dev"]), 2)
                rd.assert_not_called()


if __name__ == "__main__":
    unittest.main()
