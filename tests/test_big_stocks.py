"""BS-1 on made-up prices only."""
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline.research import best_fade as bf
from ml_pipeline.research import big_stocks as bs
from ml_pipeline.research import long_history as lh

N = lh.NMIN


def bars(day, close, vol):
    ts = [f"{day}T{9 + (15 + i) // 60:02d}:{(15 + i) % 60:02d}:00+05:30" for i in range(N)]
    return pd.DataFrame({"ts": ts, "open": close, "high": close, "low": close, "close": close, "volume": vol})


def weekdays(first, n):
    d, out = date.fromisoformat(first), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def money(days, per_day, gain, seed=0):
    """Sharp moves with random money; `gain` is added to fading a broad move."""
    r, k = np.random.default_rng(seed), len(days) * per_day
    T = pd.DataFrame({"day": np.repeat(days, per_day), "m": np.tile(np.arange(per_day) * 40 + 40, len(days)), "L": 1, "vix": 15.0,
                      "r5": r.choice([-1.2, 1.2], k), "sp15": r.uniform(0.6, 1.8, k), "broad": r.random(k), "vol": r.random(k) * 2})
    for n, s in (("ce", -1), ("pe", 1)):
        T[f"{n}lim"] = r.normal(-60, 700, k) + gain * ((T["broad"] > 2 / 3) & (np.sign(T["r5"]) == s))
        T[f"{n}lims"], T[f"{n}limx"] = T[f"{n}lim"] - 20, T["m"] + 20
    return T


class T(unittest.TestCase):
    def test_grid_price_and_volume_use_only_the_past(self):
        g = bs.stock_grid(bars("2022-03-01", np.arange(N) + 100.0, np.arange(N) + 1.0))["2022-03-01"]
        self.assertEqual((g["c"][1], g["c"][10]), (100.0, 109.0))
        self.assertEqual(g["v"][10], 6 + 7 + 8 + 9 + 10)                # minutes 6..10
        self.assertEqual(g["v"][N], sum(range(N - 4, N + 1)))
        self.assertTrue(np.isnan(g["v"][4]))

    def test_minute_without_a_trade_keeps_the_last_price(self):
        b = bars("2022-03-01", np.arange(N) + 100.0, 1.0).drop(index=[7])
        g = bs.stock_grid(b)["2022-03-01"]
        self.assertEqual((g["c"][8], g["v"][10]), (g["c"][7], 4.0))
        self.assertEqual(bs.stock_grid(b.head(200)), {})

    def test_base_volume_never_sees_today_or_old_periods(self):
        days = weekdays("2022-03-01", 15)
        G = {d: {"v": np.full(N + 1, float(i))} for i, d in enumerate(days)}
        self.assertEqual(bs.base_volume(G, days[14])[50], np.mean(range(4, 14)))
        self.assertTrue(np.isnan(bs.base_volume(G, days[4])).all())
        self.assertEqual(bs.base_volume(G, days[5])[50], 2.0)
        self.assertTrue(np.isnan(bs.base_volume(G, "2026-05-14")).all())

    def test_measures(self):
        c, m = 100 * np.exp(np.linspace(0, 0.01, N + 1)), np.array([50, 100])
        stock = lambda beta, v: {"c": 50 * (c / 100) ** beta, "v": np.full(N + 1, v), "base": np.full(N + 1, 2.0)}
        r = bs.measures(c, m, [stock(b, 6.0) for b in (1, 1, 1, 1, 2, 0.5, 0.5, 0, -1, -1)])
        np.testing.assert_allclose(r["broad"], 0.6)                     # capped to 0..1, stocks against the move count 0
        np.testing.assert_allclose(r["vol"], 3.0)
        d = bs.measures(1 / c, m, [stock(-1, 6.0)] * 10)
        np.testing.assert_allclose(d["broad"], 1.0)                     # the same for a fall
        self.assertTrue(np.isnan(bs.measures(c, m, [stock(1, 6.0)] * 7)["broad"]).all())
        bad = {**stock(1, 6.0), "base": np.full(N + 1, np.nan)}
        self.assertTrue(np.isnan(bs.measures(c, m, [stock(1, 6.0)] * 7 + [bad] * 3)["vol"]).all())

    def test_sides(self):
        t = pd.DataFrame({"r5": [2, -2, 1.2, 2.0], "sp15": [1.0, 1.0, 2.0, 1.0], "vix": [12, 15, 15, 15.0], "broad": [.9, .1, .9, .55],
                          "vol": [3, 0.5, 0.5, 3.0]})
        cut, v = {"broad": [.3, .5, .7], "vol": [1, 1.5, 2]}, dict(how="fade", speed="all", size=1.0, vix=0.0)
        g = lambda **k: bs.side_of(t, {**v, **k}, cut).tolist()
        self.assertEqual(g(filter="none"), [-1, 1, -1, -1])
        self.assertEqual(g(filter="none", how="follow"), [1, -1, 1, 1])
        self.assertEqual((g(filter="broad"), g(filter="narrow")), ([-1, 0, -1, 0], [0, 1, 0, 0]))
        self.assertEqual((g(filter="broad+volhigh"), g(filter="narrow+vollow")), ([-1, 0, 0, -1], [0, 1, 0, 0]))
        self.assertEqual((g(filter="none", vix=13.0), g(filter="none", speed="slow"), g(filter="none", size=1.5)),
                         ([0, 1, -1, -1], [-1, 1, 0, -1], [-1, 1, 0, -1]))

    def test_dates_and_family(self):
        self.assertEqual((len(bs.FAMILY), len({json.dumps(v) for v in bs.FAMILY})), (128, 128))
        self.assertTrue(all(bs.allowed(a.isoformat()) and bs.allowed(b.isoformat()) for _, _, a, b in bs.jobs()))
        self.assertFalse(any(bs.allowed(d) for d in ("2024-07-01", "2025-05-30", "2026-02-02", "2026-05-13", "2026-12-16")))
        with self.assertRaises(AssertionError):
            bs.read("1", date(2024, 7, 1), date(2024, 7, 5))

    def run_all(self, gain_dev, gain_final):
        tmp, D = Path(tempfile.mkdtemp()), weekdays("2022-01-03", 380)
        T = {"dev": money(D, 6, gain_dev), "A": money(weekdays("2023-07-03", 240), 6, gain_final, 1),
             "B": money(weekdays("2026-05-20", 120), 6, gain_final, 2)}
        with mock.patch.object(bs, "FROZEN", tmp / "f.json"), mock.patch.object(bs, "OUT", tmp), mock.patch("builtins.print"), \
                mock.patch.object(bs, "table", lambda k: T[k]), mock.patch.object(bs, "history", lambda: dict.fromkeys(D)):
            self.assertEqual(bs.dev(), 0)
            self.assertEqual(bs.dev(), 3)                               # never twice
            fz = json.loads((tmp / "f.json").read_text())
            if fz["winner"] is None:
                self.assertEqual(bs.final(), 3)
                return fz, None
            self.assertEqual((bs.final(), bs.final()), (0, 3))
            return fz, json.loads((tmp / "final_report.json").read_text())

    def test_a_real_effect_is_found_and_passes(self):
        fz, rep = self.run_all(500, 500)
        self.assertEqual((fz["winner"]["how"], fz["winner"]["filter"][:5]), ("fade", "broad"))
        self.assertEqual(rep["verdict"], "PASS")

    def test_an_effect_that_dies_later_fails(self):
        self.assertEqual(self.run_all(500, 0)[1]["verdict"], "FAIL")

    def test_noise_never_passes(self):
        fz, rep = self.run_all(0, 0)
        self.assertTrue(rep is None or rep["verdict"] != "PASS")

    def test_exit_after_the_loss_limit_frees_the_next_trade(self):
        t = money(["2022-03-01"], 3, 0).assign(m=[40, 50, 61], r5=1.2)
        self.assertEqual(bs.trades(t, dict(how="fade", speed="all", size=1.0, vix=0.0, filter="none"), {})["m"].tolist(), [40, 61])

    def test_refused_in_market_hours(self):
        with mock.patch.object(bs, "datetime") as d, mock.patch("builtins.print"):
            d.now.return_value = __import__("datetime").datetime(2026, 12, 23, 11, 0)
            self.assertEqual(bs.main(["x", "dev"]), 2)


if __name__ == "__main__":
    unittest.main()
