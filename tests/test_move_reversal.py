"""MR-1 checks on made-up prices (only the calendar and VIX dates are real; no real option price is read)."""
import unittest

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research import move_reversal as z
from ml_pipeline.research import zero_dte_scalp1 as r1


def opt(a):
    return {c: np.array(a, float) for c in ("high", "low", "close")}


def rows(edge=0.0, fast_only=True, days=81, per=3, seed=0, noise=1500.0):
    """Made-up sharp moves. edge = Rs a fade earns when fast >= 1 (follow loses the same)."""
    g, out = np.random.default_rng(seed), []
    for i in range(days):
        for j in range(per):
            f, e = g.uniform(0.4, 1.8), g.normal(0, noise)
            k = edge if (f >= 1 or not fast_only) else 0.0
            r = {"day": f"d{i:03d}", "m": 40 + 30 * j, "K": 1, "expiry": i % 6 == 0, "up": True, "size": g.uniform(1, 2.5),
                 "fast": f, "fade_side": "PE", "follow_side": "CE", "fade_lim_x": 0, "follow_lim_x": 0}
            for t, s in (("fade", 1), ("follow", -1)):
                r[f"{t}_net"] = s * (k + e) - 80
                r[f"{t}_stress"] = r[f"{t}_net"] - 20
                r[f"{t}_lim"] = max(r[f"{t}_net"], -1560.0)
                r[f"{t}_lim_stress"] = r[f"{t}_lim"] - 20
            out.append(r)
    return pd.DataFrame(out)


class Trade(unittest.TestCase):
    def test_plain_trade_and_charges(self):
        a = np.full(r1.N_SEC, 100.0)
        a[1300:] = 120.0
        net, x = z.trade(opt(a), 500, 0.25)
        want = 65 * (119.75 - 100.25 - float(costs.charges_per_unit(100.25, 119.75, z.CHARGE_DAY)))
        self.assertAlmostEqual(net, want)
        self.assertEqual(x, 1700)

    def test_loss_limit(self):
        a = np.full(r1.N_SEC, 100.0)
        a[900:] = 70.0
        a[902:] = 68.0                                               # falls further before the sale 2 s later
        net, x = z.trade(opt(a), 500, 0.25, 1500.0)
        self.assertEqual(x, 902)
        self.assertAlmostEqual(net, 65 * (67.75 - 100.25 - float(costs.charges_per_unit(100.25, 67.75, z.CHARGE_DAY))))
        self.assertEqual(z.trade(opt(np.full(r1.N_SEC, 100.0)), 500, 0.25, 1500.0)[1], 1700)

    def test_missing_prices(self):
        a = np.full(r1.N_SEC, 100.0)
        a[1700:1710] = np.nan
        a[1710:] = 90.0
        self.assertLess(z.trade(opt(a), 500, 0.25)[0], -600)         # sold at the next real price, not skipped
        a[1700:] = np.nan
        self.assertTrue(np.isfinite(z.trade(opt(a), 500, 0.25)[0]))
        a[500] = np.nan
        self.assertTrue(np.isnan(z.trade(opt(a), 500, 0.25)[0]))


class Day(unittest.TestCase):
    def setUp(self):
        g = np.random.default_rng(3)
        self.px = 25000 + np.cumsum(g.normal(0, 4, 376)).clip(-20, 20)
        f = np.interp(np.arange(r1.N_SEC), np.arange(376) * 60, self.px)
        t = 12 + 0 * f
        self.book = {(25000, "CE"): opt(t + np.maximum(f - 25000, 0)), (25000, "PE"): opt(t + np.maximum(25000 - f, 0))}

    def test_decisions_do_not_see_the_future(self):
        a = z.day_rows("2026-06-01", self.px, self.book, 1)
        px, book = self.px.copy(), {k: {c: v.copy() for c, v in b.items()} for k, b in self.book.items()}
        px[201:] = 25010.0
        for b in book.values():
            for c in b.values():
                c[200 * 60 + 2 + 1:] += 7.0                          # after the entry second of minute 200
        b = z.day_rows("2026-06-01", px, book, 1)
        key = lambda R: [(r["m"], r["K"], r["up"], r["size"], r["fast"], r["fade_side"]) for r in R if r["m"] <= 200]
        self.assertGreater(len(key(a)), 3)
        self.assertEqual(key(a), key(b))

    def test_clock_check(self):
        self.assertTrue(z.aligned(self.px, self.book))
        self.assertFalse(z.aligned(np.roll(self.px, 1), self.book))


class Versions(unittest.TestCase):
    def test_simulate_cap_and_spacing(self):
        R = pd.concat([rows(days=1, per=1).assign(m=m, fast=1.5) for m in range(40, 240)], ignore_index=True)
        T = z.simulate(R, z.fade_if(1.3))
        self.assertEqual(T["m"].tolist(), [40, 61, 82, 103])

    def test_score_learns_a_planted_edge_and_its_place(self):
        f = z.score_with(z.fit(rows(1500.0, days=200)))
        self.assertEqual(f({"size": 1.5, "fast": 1.7, "expiry": False}), "fade")
        self.assertEqual(z.score_with(z.fit(rows(-1500.0, days=200)))({"size": 1.5, "fast": 1.7, "expiry": False}), "follow")

    def test_no_edge_means_mostly_no_trade_or_no_win(self):
        won = 0
        for s in range(12):
            R = rows(0.0, seed=s)
            d = sorted(R["day"].unique())
            E = R[R["day"].isin(d[z.WARMUP:])]
            M = {}
            for lim in (False, True):
                q = "+limit" if lim else ""
                M["V0" + q] = z.measure(z.simulate(E, z.fade_if(1.3), lim), d[z.WARMUP:])
                M["V1" + q] = z.measure(z.simulate(E, z.fade_if(1.0), lim), d[z.WARMUP:])
                M["V2" + q] = z.measure(z.walk_forward(R, d, lim), d[z.WARMUP:])
            z.choose_winner(M)
            T = z.simulate(rows(0.0, days=178, per=1, seed=100 + s), z.fade_if(1.0))
            won += z.exam_verdict(T, sorted(T["day"].unique()))["verdict"] == "PASS"
        self.assertLessEqual(won, 1)

    def test_walk_forward_uses_only_the_past(self):
        R = rows(800.0)
        d = sorted(R["day"].unique())
        a = z.walk_forward(R, d)
        R2 = R.copy()
        late = R2["day"] >= d[60]
        R2.loc[late, ["fade_net", "follow_net"]] = R2.loc[late, ["follow_net", "fade_net"]].to_numpy() * 9
        b = z.walk_forward(R2, d)
        cut = lambda T: T[T["day"] < d[60]].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut(a), cut(b))

    def test_choice_rule(self):
        ok = dict(n=30, mean=300.0, half1=1.0, half2=1.0, stress=1.0, score=5000.0, worst=-2000.0)
        M = {k + q: dict(ok) for k in ("V0", "V1", "V2") for q in ("", "+limit")}
        M["V1"]["score"], M["V2"]["score"] = 7000.0, 9000.0
        M["V2+limit"].update(score=8200.0, worst=-1600.0)
        self.assertEqual(z.choose_winner(M), "V2+limit")
        M["V2+limit"]["score"] = 8000.0
        self.assertEqual(z.choose_winner(M), "V2")
        M["V2"]["half2"] = -1.0
        self.assertEqual(z.choose_winner(M)[:2], "V1")
        M["V1"]["n"] = 24
        self.assertEqual(z.choose_winner(M)[:2], "V0")

    def test_exam_verdicts(self):
        d = [f"d{i:03d}" for i in range(178)]
        good = z.simulate(rows(1200.0, days=178, per=1), z.fade_if(1.0))
        self.assertEqual(z.exam_verdict(good, d)["verdict"], "PASS")
        self.assertEqual(z.exam_verdict(good.head(39), d)["verdict"], "INCONCLUSIVE")
        self.assertEqual(z.exam_verdict(good.assign(rs=-good["rs"]), d)["verdict"], "FAIL")


class Days(unittest.TestCase):
    def test_exam_and_build_days_never_mix(self):
        x, b, v = z.exam_days(), z.build_days(), z.vix_before()
        self.assertFalse(set(x) & set(b))
        self.assertFalse(set(x) & set(r1.DAYS))
        self.assertTrue(all(v(d) >= 13 for d in x))
        self.assertFalse([d for d in x if "2026-01-01" <= d <= "2026-03-31"])
        self.assertEqual(len(b), 123)


if __name__ == "__main__":
    unittest.main()
