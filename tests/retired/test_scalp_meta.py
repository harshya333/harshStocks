"""Part V (P1 meta-labelling) on synthetic data only: trigger, trade simulation, position rules, features known at T,
walk-forward without look-ahead, pass rules, the 130-day guard and the market-hours guard. No Breeze data is read."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import scalp_leadlag as L
from ml_pipeline import scalp_meta as sm
from ml_pipeline import orderflow_features as of


def _opt(n=3000, px=100.0, bars=None):
    c = np.full(n, np.nan)
    idx = np.arange(n) if bars is None else np.asarray(bars)
    c[idx] = px
    li, lp = L._last_bar(c)
    return {"close": c, "bar": np.isfinite(c), "vol": np.where(np.isfinite(c), 10.0, 0.0), "last_idx": li, "last_px": lp}


def _candles(day="2026-11-20", jump_at="10:00", jump=60.0):
    ix = pd.date_range(f"{day} 09:15", f"{day} 15:29", freq="1min")
    c = 25000 + np.zeros(len(ix))
    k = ix.get_loc(pd.Timestamp(f"{day} {jump_at}"))
    c[k:] += jump
    return pd.DataFrame({"open": c, "high": c + 2, "low": c - 2, "close": c}, index=ix)


class Trigger(unittest.TestCase):
    def test_burst_fires_with_features(self):
        tr = sm.triggers(_candles())
        self.assertEqual([x["T"].strftime("%H:%M") for x in tr], ["10:01", "10:02", "10:03"])  # 3-min move lasts 3 bars
        self.assertEqual([x["n_prior_triggers"] for x in tr], [0, 1, 2])
        t = tr[0]
        self.assertEqual(t["side"], "CE")
        self.assertEqual(t["T"], pd.Timestamp("2026-11-20 10:01"))       # bar start + 60 s
        self.assertEqual(t["strike"], 25050.0)
        self.assertEqual(t["n_prior_triggers"], 0)
        self.assertAlmostEqual(t["min_since_open"], 46.0)
        self.assertAlmostEqual(t["range_pos"], (25060 - 24998) / (25062 - 24998))

    def test_down_burst_is_pe(self):
        self.assertEqual(sm.triggers(_candles(jump=-60.0))[0]["side"], "PE")

    def test_window(self):
        self.assertEqual(sm.triggers(_candles(jump_at="09:25")), [])         # before 09:30
        self.assertEqual(sm.triggers(_candles(jump_at="15:05")), [])         # after 15:00

    def test_same_as_live_rule(self):
        from ml_pipeline.scalp_research import r2_trigger
        g = _candles()
        c = g["close"].to_numpy(float)
        atr = (g["high"] - g["low"]).rolling(14, min_periods=5).mean().to_numpy(float)
        e9 = g["close"].ewm(span=9, adjust=False).mean().to_numpy(float)
        e21 = g["close"].ewm(span=21, adjust=False).mean().to_numpy(float)
        hm = g.index.strftime("%H:%M")
        live = [g.index[i] + pd.Timedelta(seconds=60) for i in range(len(g))
                if "09:30" <= hm[i] <= "15:00" and r2_trigger(c, atr, e9, e21, None, None, i)]
        self.assertEqual([t["T"] for t in sm.triggers(g)], live)


class Trade(unittest.TestCase):
    def test_entry_window_skips_T_plus_1(self):
        o = _opt(bars=[101, 105, 600])
        r = sm.simulate_trade(o, 100, 3000)
        self.assertEqual(r["e"], 102 + 3)                                 # bar 101 = T+1 is not in (T+1, T+10]

    def test_no_fill_and_no_contract(self):
        self.assertEqual(sm.simulate_trade(_opt(bars=[101, 111]), 100, 3000)["status"], "no_fill")
        self.assertEqual(sm.simulate_trade(None, 100, 3000)["status"], "no_contract")

    def test_target_and_stop(self):
        o = _opt()
        o["close"][150:] = 111.0                                          # sell 110.5 >= entry 100.5 + 10
        o["last_idx"], o["last_px"] = L._last_bar(o["close"])
        r = sm.simulate_trade(o, 100, 3000)
        self.assertEqual((r["how"], r["x"]), ("target", 150))
        o = _opt()
        o["close"][160:] = 90.9                                           # sell 90.4 <= 90.5
        o["last_idx"], o["last_px"] = L._last_bar(o["close"])
        r = sm.simulate_trade(o, 100, 3000)
        self.assertEqual((r["how"], r["x"]), ("stop", 160))

    def test_time_exit_and_dropped(self):
        r = sm.simulate_trade(_opt(), 100, 3000)
        self.assertEqual((r["how"], r["x"]), ("time", 102 + 300))
        r = sm.simulate_trade(_opt(bars=[102, 380]), 100, 3000)            # last bar 22 s before entry + 300
        self.assertEqual(r["status"], "dropped")
        self.assertEqual(r["busy_to"], 402)

    def test_net_costs(self):
        n = float(sm.net(100.0, 100.0, 0.5))
        self.assertAlmostEqual(n, -1.0 - float(of.charges_per_unit(100.5, 99.5)), places=6)
        self.assertLess(float(sm.net(100.0, 110.0, 1.0)), float(sm.net(100.0, 110.0, 0.5)))


class Rules(unittest.TestCase):
    def _t(self, rows):
        return pd.DataFrame([{"day": "d", "T_i": a, "status": s, "busy_to": b} for a, s, b in rows])

    def test_one_position_and_cooldown(self):
        t = self._t([(100, "ok", 200), (150, "ok", 250), (319, "ok", 400), (320, "ok", 500)])
        self.assertEqual(list(sm.apply_rules(t)["T_i"]), [100, 320])          # 200 + 120 s cooldown

    def test_no_fill_opens_nothing_dropped_counts(self):
        t = self._t([(100, "no_fill", np.nan), (110, "dropped", 410), (500, "ok", 600), (731, "ok", 800)])
        self.assertEqual(list(sm.apply_rules(t)["T_i"]), [110, 731])

    def test_max_ten(self):
        t = self._t([(k * 1000, "ok", k * 1000 + 10) for k in range(15)])
        self.assertEqual(len(sm.apply_rules(t)), sm.MAX_TRADES_DAY)


class Features(unittest.TestCase):
    def test_known_at_T_only(self):
        D = mock.Mock()
        D.F = np.arange(1000, dtype=float)
        D.F[500:] += 1000                                                  # jump AT T: must not be seen
        D.expiry, D.day = "2026-11-24", "2026-11-20"
        o = _opt(1000)
        o["last_px"] = np.arange(1000, dtype=float)
        D.opt.return_value = o
        f = sm.breeze_features(D, "CE", 25000, 500)
        self.assertEqual((f["f_r10"], f["f_r30"], f["f_r60"]), (10.0, 30.0, 60.0))
        self.assertEqual((f["o_d60"], f["o_d180"], f["o_prem"]), (60.0, 180.0, 499.0))
        self.assertEqual((f["o_trade_secs60"], f["o_vol60"]), (60.0, 600.0))
        self.assertEqual(sm.breeze_features(D, "PE", 25000, 500)["f_r10"], -10.0)
        self.assertEqual(f["dte"], 2.0)                                    # Fri -> Tue, no calendar given
        self.assertEqual(len(sm.FEATURES), 18)


def _table(day, n, rng, signal=True):
    x = rng.normal(size=n)
    y = (x > 0).astype(int) if signal else rng.integers(0, 2, n)
    T = {f: rng.normal(size=n) for f in sm.FEATURES}
    T["r3_atr"] = x
    return pd.DataFrame({"day": day, "t": "x", "T_i": np.arange(n) * 700 + 1000, "side": "CE", "strike": 25000.0, **T,
                         "status": "ok", "e": 0, "busy_to": np.arange(n) * 700 + 1300, "entry_bar": 100.0,
                         "exit_bar": np.where(y == 1, 112.0, 89.0), "how": "x",
                         "net": sm.net(100.0, np.where(y == 1, 112.0, 89.0), 0.5), "y": y})


class WalkForward(unittest.TestCase):
    def test_no_lookahead_and_filter(self):
        rng = np.random.default_rng(0)
        days = [f"2026-08-{k:02d}" if k <= 31 else f"2026-09-{k - 31:02d}" for k in range(1, 46)]
        tables = {d: _table(d, 30, rng) for d in days}
        seen = []
        real_fit = sm.fit

        def spy(kind, X, y):
            seen.append(len(X))
            return real_fit(kind, X, y)
        with mock.patch.object(sm, "fit", side_effect=spy):
            res = sm.walk_forward(tables, days)
        self.assertEqual(sorted(res["BASE"]["day"].unique()), days[40:])  # first 40 days train only
        self.assertEqual(seen[0], 40 * 30)                                 # refit on all EARLIER days only
        self.assertEqual(seen[-1], 44 * 30)
        f, b = res["LGB-0.55"], res["BASE"]
        self.assertGreater(f["y"].mean(), b["y"].mean())                  # the informative feature is learned


class PassRules(unittest.TestCase):
    def _s(self, **kw):
        s = {"trades": 200, "expectancy_pts": 1.0, "boot_low": 0.2, "pf": 1.5, "exp_older_half": 0.5,
             "exp_newer_half": 0.6, "expectancy_stress_pts": 0.1, "vs_baseline_boot_low": 0.3}
        s.update(kw)
        return s

    def test_all_needed(self):
        self.assertTrue(all(sm.passes(self._s()).values()))
        self.assertTrue(all(sm.passes(self._s(pf=float("inf"))).values()))
        for k, v in [("trades", 149), ("boot_low", -0.1), ("pf", 1.19), ("exp_newer_half", -0.1),
                     ("expectancy_stress_pts", -0.01), ("vs_baseline_boot_low", -0.01), ("vs_baseline_boot_low", float("nan"))]:
            self.assertFalse(all(sm.passes(self._s(**{k: v})).values()), k)

    def test_paired_bootstrap(self):
        rng = np.random.default_rng(1)
        days = [f"d{k:03d}" for k in range(90)]
        B = pd.DataFrame({"day": np.repeat(days, 4), "status": "ok", "net": rng.normal(-1, 5, 360)})
        self.assertLessEqual(sm.paired_boot_low(B, B, days, 1.25), 1e-9)   # same trades: no added value
        F = B.assign(net=B["net"] + 3.0)
        self.assertGreater(sm.paired_boot_low(F, B, days, 1.25), 0)


class Guards(unittest.TestCase):
    def _days(self, root: Path, names):
        for d in names:
            p = root / d
            p.mkdir(parents=True)
            (p / "_complete").write_text("")
            ix = pd.date_range(f"{d} 09:15:00", f"{d} 15:29:59", freq="1s")
            pd.DataFrame({"datetime": ix.strftime("%Y-%m-%d %H:%M:%S"), "close": 25000.0}).to_csv(
                p / f"FUT_{d}.csv.gz", index=False)

    def test_refuses_below_130(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(L, "BREEZE_DIR", Path(tmp)), \
                mock.patch.object(sm, "REPORT", Path(tmp) / "r.json"):
            self._days(Path(tmp), ["2026-11-27", "2026-11-30", "2026-12-01"])
            days, _ = sm.usable_days()
            self.assertEqual(days, ["2026-11-27", "2026-11-30"])           # oldest first, <= 30 Nov only
            r = sm.run(candles_fn=lambda d: None)
            self.assertEqual(r["status"], "NOT_ENOUGH_DAYS")
            self.assertEqual((r["usable_days"], r["needed"]), (2, 130))
            self.assertFalse((Path(tmp) / "r.json").exists())

    def test_market_hours_and_paths(self):
        self.assertTrue(sm._market_hours(datetime(2026, 12, 8, 10, 0)))
        self.assertFalse(sm._market_hours(datetime(2026, 12, 8, 16, 0)))
        self.assertNotEqual(sm.REPORT.resolve(), of.REPORT.resolve())
        self.assertNotIn(of.FEAT_DIR.resolve(), sm.REPORT.resolve().parents)


if __name__ == "__main__":
    unittest.main()
