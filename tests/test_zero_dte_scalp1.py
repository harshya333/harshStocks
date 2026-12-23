"""0DTE-R1 checks on made-up prices only (no real data is read)."""
import math
import unittest

import numpy as np
import pandas as pd

from ml_pipeline import costs
from ml_pipeline.research import zero_dte_scalp1 as z

DAY = z.DAYS[0]


def book(ce, pe, K=25000):
    f = lambda a: {"high": a.copy(), "low": a.copy(), "close": a.copy()}
    return {(K, "CE"): f(ce), (K, "PE"): f(pe)}


def v(**k):
    return {**dict(L=5, side="FOLLOW", gate="NONE", hold=10), **k}


class T(unittest.TestCase):
    def setUp(self):
        self.flat = np.full(z.N_SEC, 50.0)
        self.px = np.full(z.N_MIN + 1, 25000.0)

    def test_24_versions(self):
        self.assertEqual(len({z.name(x) for x in z.VERSIONS}), 24)

    def test_fill_costs(self):
        o = book(self.flat, self.flat)[(25000, "CE")]
        want = 49.9 - 50.1 - float(costs.charges_per_unit(50.1, 49.9, DAY))
        self.assertAlmostEqual(z.fill(o, 100, 700, DAY, 0.10), want)
        self.assertTrue(math.isnan(z.fill(o, 100, z.N_SEC, DAY, 0.10)))
        self.assertTrue(math.isnan(z.fill(None, 100, 700, DAY, 0.10)))

    def test_implied_matches_known_volatility(self):
        st = z.states(self.px, book(self.flat, self.flat))
        s = st[60]
        self.assertAlmostEqual(s["iv"], 100 / 0.7979 / math.sqrt(22500 - 3600), delta=0.01)

    def test_flat_market_never_trades(self):
        b = book(self.flat, self.flat)
        st = z.states(self.px, b)
        self.assertEqual(sum(len(z.trade_day(DAY, x, st, b)) for x in z.VERSIONS), 0)

    def test_sides_spacing_and_cap(self):
        px = 24976 + 0.0 * self.px
        px[100:] = 25020.0
        b = book(self.flat, self.flat)
        st = z.states(px, b)
        a = z.trade_day(DAY, v(), st, b)
        self.assertEqual((a[0]["m"], a[0]["side"]), (100, "CE"))
        self.assertEqual(z.trade_day(DAY, v(side="FADE"), st, b)[0]["side"], "PE")
        for i in range(30, 336):                                   # a strong move at every minute
            st[i] = {"K": 25000, "iv": 0.01, "ratio": 2.0, "mv5": 20.0, "mv15": 20.0, "mv30": 20.0}
        r = z.trade_day(DAY, v(), st, b)
        self.assertEqual(len(r), 4)
        self.assertTrue(all(y["m"] - x["m"] >= 11 for x, y in zip(r, r[1:])))

    def test_gate(self):
        b = book(self.flat, self.flat)
        st = {40: {"K": 25000, "iv": 0.01, "ratio": 1.2, "mv5": 9.0}, 60: {"K": 25000, "iv": 0.01, "ratio": 1.3, "mv5": 9.0}}
        self.assertEqual([r["m"] for r in z.trade_day(DAY, v(gate="FAST"), st, b)], [60])

    def test_no_future_information(self):
        rng = np.random.default_rng(1)
        px = 25000 + np.cumsum(rng.normal(0, 1, z.N_MIN + 1))
        ce = 50 + np.cumsum(rng.normal(0, .02, z.N_SEC))
        a = z.states(px, book(ce, self.flat))
        px2, ce2 = px.copy(), ce.copy()
        px2[201:] += 500
        ce2[200 * 60:] += 30
        c = z.states(px2, book(ce2, self.flat))
        self.assertEqual({m: a[m] for m in a if m <= 200}, {m: c[m] for m in c if m <= 200})

    def planted(self, edge, seed=0):
        rng, rows = np.random.default_rng(seed), []
        for x in z.VERSIONS:
            for d in z.DAYS:
                for m in (40, 80, 120):
                    e = rng.normal(0, 3)
                    good = edge if x["side"] == "FOLLOW" else -edge
                    rows.append({"version": z.name(x), "day": d, "m": m, "side": "CE", "net": e + good - 1,
                                 "other": -e - good - 1, "stress": e + good - 1.3})
        return pd.DataFrame(rows)

    def test_finds_a_planted_edge_and_rejects_none(self):
        T1 = self.planted(6.0)
        r = z.verdict(z.summarise(T1), z.luck_p(T1))
        self.assertEqual(r["verdict"], "LEAD")
        self.assertTrue(r["lead"].startswith("FOLLOW"))
        got = [z.verdict(z.summarise(t), z.luck_p(t))["verdict"] for t in (self.planted(0.0, s) for s in range(20))]
        self.assertLessEqual(got.count("LEAD"), 3)

    def test_too_few_trades_is_no_lead(self):
        t = self.planted(6.0).groupby("version").head(10)
        self.assertEqual(z.verdict(z.summarise(t), z.luck_p(t))["verdict"], "NO LEAD")


if __name__ == "__main__":
    unittest.main()
