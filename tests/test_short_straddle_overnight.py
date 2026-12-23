"""Part BG (overnight short ATM straddle, bhavcopy) on synthetic tables only: expiry and strike choice, close -> next
open fills and dated charges, skips, the stage guards, Stage 1 never reading beyond its window, market-hours refusal."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research.short_straddle import overnight as on


def _table(days, und, close=100.0, open_=95.0, expiries=("2025-06-05", "2025-06-12"), vol=1000.0):
    rows = []
    for d, u in zip(days, und):
        for e in expiries:
            for k in (24600.0, 24650.0, 24700.0, 24750.0, 24800.0):
                for s in ("CE", "PE"):
                    rows.append({"date": d, "expiry": e, "strike": k, "side": s, "open": open_, "close": close,
                                 "volume": vol, "underlying": u, "lot": 75})
    return pd.DataFrame(rows)


class TestOvernight(unittest.TestCase):
    def test_constants_fixed(self):
        self.assertEqual((on.SELL_COST, on.BUY_COST, on.BUY_COST_HI), (0.25, 1.00, 2.00))
        self.assertEqual((on.DEV_FIRST, on.DEV_LAST, on.VAL_FIRST), ("2025-06-02", "2025-12-31", "2026-01-01"))
        self.assertEqual((on.DEV_MIN_MONTHS, on.VAL_MIN_MONTHS, on.VAL_MONTH_MIN_NIGHTS), (5, 7, 10))

    def test_one_night(self):
        df = _table(["2025-06-02", "2025-06-03"], [24712.0, 24700.0])
        r = on.nights(df)[0]
        self.assertTrue(r["ok"]); self.assertEqual(r["strike"], 24700.0); self.assertEqual(r["expiry"], "2025-06-05")
        ch = float(costs.charges_per_unit(96.0, 99.75, "2025-06-02", 75))
        self.assertAlmostEqual(r["net_unit"], 2 * (99.75 - 96.0 - ch), places=6)

    def test_expiring_contract_not_held(self):
        df = _table(["2025-06-05", "2025-06-06"], [24700.0, 24700.0])
        self.assertEqual(on.nights(df)[0]["expiry"], "2025-06-12")

    def test_skip_zero_open_or_volume(self):
        a = _table(["2025-06-02"], [24700.0]); b = _table(["2025-06-03"], [24700.0], open_=0.0)
        self.assertFalse(on.nights(pd.concat([a, b]))[0]["ok"])
        b = _table(["2025-06-03"], [24700.0], vol=0.0)
        self.assertFalse(on.nights(pd.concat([a, b]))[0]["ok"])

    def test_stage_guards_and_window(self):
        days = list(pd.bdate_range("2025-06-02", "2026-01-09").strftime("%Y-%m-%d"))
        df = _table(days, [24700.0] * len(days), expiries=("2026-06-30",))
        with tempfile.TemporaryDirectory() as tmp:
            rep = Path(tmp) / "dev.json"
            with mock.patch.object(on, "nights", wraps=on.nights) as nf:
                res = on.run("dev", df, rep, out_dir=Path(tmp))
                self.assertTrue(all(c.args[0]["date"].max() <= "2026-01-05" for c in nf.call_args_list))
            self.assertEqual(res["verdict"], "GO_TO_VALIDATION")         # synthetic: premium falls 100 -> 95 nightly
            with self.assertRaises(SystemExit):
                on.run("dev", df, rep, out_dir=Path(tmp))
            with self.assertRaises(SystemExit):
                on.run("validate", df, Path(tmp) / "v.json", dev_report=Path(tmp) / "missing.json", out_dir=Path(tmp))

    def test_refuses_in_market_hours(self):
        with mock.patch.object(on, "datetime") as dt:
            dt.now.return_value = datetime(2026, 12, 15, 11, 0)
            with mock.patch.object(on, "run") as r:
                self.assertEqual(on.main(["x", "dev"]), 2); r.assert_not_called()


if __name__ == "__main__":
    unittest.main()
