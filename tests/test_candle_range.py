"""Part AS candle size forecast: candle maths, causality, panel labels (synthetic data only)."""
import unittest

import numpy as np

from ml_pipeline import candle_range as cr


def toy_model():
    m = {"b0": 0.0, "b_last": 0.5, "b_day": 0.2, "b_tod": 0.3, "q20": -0.4, "q80": 0.4}
    return {"3m": {**m, "tod": [float(np.log(10))] * 125}, "5m": {**m, "tod": [float(np.log(14))] * 75}}


def walk(seed=1):
    r = np.random.default_rng(seed)
    return 24000 + np.cumsum(r.normal(0, 0.6, cr.GRID_N))


class CandleRangeTests(unittest.TestCase):
    def test_candle_range_open_close(self):
        x = np.full(cr.GRID_N, np.nan)
        x[:180] = np.linspace(100, 110, 180)
        x[50] = 95
        c = cr.candles(x, 180)
        self.assertAlmostEqual(c["range"][0], 15.0)
        self.assertEqual(c["open"][0], 100)
        self.assertEqual(c["close"][0], 110)
        self.assertTrue(np.isnan(c["range"][1]))           # empty candle does not count

    def test_low_coverage_candle_skipped(self):
        x = np.full(cr.GRID_N, np.nan)
        x[:100] = 1.0                                      # 100 / 180 < 80 %
        self.assertTrue(np.isnan(cr.candles(x, 180)["range"][0]))

    def test_ffill_limit(self):
        x = np.array([1.0] + [np.nan] * 12)
        y = cr.ffill(x, 10)
        self.assertTrue(np.all(y[:11] == 1.0))
        self.assertTrue(np.all(np.isnan(y[11:])))

    def test_forecast_ignores_future_and_current_candle(self):
        x, m = walk(), toy_model()
        now = 3600 + 100                                   # 100 s into a 3-min candle
        a = cr.live_view(x, now, m)
        y = x.copy()
        y[3600:] += np.linspace(0, 500, cr.GRID_N - 3600)  # change the candle in progress and the future
        b = cr.live_view(y, now, m)
        for s in ("3m", "5m"):
            self.assertEqual(a[s]["forecast_pts"], b[s]["forecast_pts"])
            self.assertEqual(a[s]["band_lo"], b[s]["band_lo"])

    def test_before_0930_no_forecast(self):
        v = cr.live_view(walk(), 600, toy_model())
        self.assertNotEqual(v["3m"]["status"], "ok")
        self.assertNotIn("forecast_pts", v["5m"])

    def test_band_and_label(self):
        v = cr.live_view(walk(), 7200, toy_model())
        for s in ("3m", "5m"):
            d = v[s]
            self.assertEqual(d["status"], "ok")
            self.assertLess(d["band_lo"], d["forecast_pts"])
            self.assertGreater(d["band_hi"], d["forecast_pts"])
            self.assertIn(d["label"], ("active", "normal", "quiet"))
        self.assertIn("not forecast", v["direction"])

    def test_forward_log_matches_panel(self):
        """The forward-check rows give the same forecast the panel showed during that candle."""
        from ml_pipeline.scalp_engine import cs_rows
        x, m = walk(3), toy_model()
        rows = cs_rows(x, 3 * 3600, m)
        self.assertTrue(rows)
        for r in rows[::7]:
            s = cr.SIZES[r["size"]]
            v = cr.live_view(x, r["open_s"] + s // 2, m)[r["size"]]
            self.assertEqual(v["forecast_pts"], r["forecast_pts"])
            self.assertEqual(r["in_band"], r["band_lo"] <= r["actual_pts"] <= r["band_hi"])

    def test_index_frozen_guard(self):
        from ml_pipeline.scalp_engine import INDEX_FROZEN_S, index_frozen_s
        x = walk(5)
        self.assertLess(index_frozen_s(x, 20000), 5)                  # a live index changes every few seconds
        y = x.copy()
        y[21600:] = y[21600]                                          # 15:15 onwards stuck at one value
        self.assertGreaterEqual(index_frozen_s(y, 21600 + 900), INDEX_FROZEN_S)
        self.assertEqual(index_frozen_s(y, 21600 + 30), 30)
        z = x.copy()
        z[19000:] = np.nan                                            # no data at all is not "frozen"
        self.assertEqual(index_frozen_s(z, 20000), 0)

    def test_missing_model(self):
        from pathlib import Path
        self.assertIsNone(cr.load_model(Path("no_such_model_file.json")))


if __name__ == "__main__":
    unittest.main()
