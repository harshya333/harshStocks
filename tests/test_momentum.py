"""MOM-1 on made-up markets only."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline.research import big_stocks as bs
from ml_pipeline.research import long_history as lh
from ml_pipeline.research import momentum as mo
from ml_pipeline.research import move_reversal as mr
from ml_pipeline.research import zero_dte_scalp1 as r1
from tests.test_big_stocks import weekdays

N = lh.NMIN
NAMES = ["HDFCBANK", "ICICIBANK", "AXISBANK", "SBIN", "A", "B", "C", "D", "E", "F"]


def market(days, seed=0):
    """(stocks, index) with random prices and volumes."""
    r, G, ix = np.random.default_rng(seed), {n: {} for n in NAMES}, {}
    for d in days:
        z = np.concatenate([[0], np.cumsum(r.normal(0, 3e-4, N))])
        ix[d] = {"c": 20000 * np.exp(z), "vix": 15.0, "L": 2}
        for n in NAMES:
            v = r.integers(100, 1000, N + 1).astype(float)
            v[0] = 0
            G[n][d] = (500 * np.exp(z + np.concatenate([[0], np.cumsum(r.normal(0, 2e-4, N))])), v)
    return G, ix


def table(days, gain, seed=0):
    """Random minutes; when most stocks go with a move, going with it earns `gain` more."""
    r, m = np.random.default_rng(seed), np.arange(30, 336, 6)
    k = len(days) * len(m)
    T = pd.DataFrame({c: r.normal(0, 1, k) for c in mo.INDEX + mo.STOCK})
    T["day"], T["m"], T["L"], T["vix"], T["sp15"] = np.repeat(days, len(m)), np.tile(m, len(days)), 2, 15.0, r.uniform(0.5, 1.6, k)
    T["r15"] = T["r5"] * 0.5 + r.normal(0, 0.5, k)
    up = ((T["br5"] > 1) & (T["r5"] > 0)).astype(int) - ((T["br5"] < -1) & (T["r5"] < 0)).astype(int)
    for n, s in (("ce", 1), ("pe", -1)):
        for key in ("10", "lim"):
            T[n + key] = r.normal(-150, 600, k) + gain * (up == s)
            T[f"{n}{key}s"] = T[n + key] - 20
        T[f"{n}limx"] = T["m"] + 20
    return T


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = weekdays("2022-03-01", 9)
        cls.G, cls.ix = market(cls.days)
        cls.S = mo.stock_table(cls.G, cls.ix)

    def test_values_by_hand(self):
        d, m = self.days[7], 100
        x = self.S[(self.S["day"] == d) & (self.S["m"] == m)].iloc[0]
        c, v = np.stack([self.G[n][d][0] for n in NAMES]), np.stack([self.G[n][d][1] for n in NAMES])
        q = np.log(c[:, m] / c[:, m - 5])
        u = 0.15 / np.sqrt(252 * lh.DAY_SEC) * lh.KV[2] * np.sqrt(300)
        i = self.ix[d]["c"]
        self.assertAlmostEqual(x["br5"], np.sign(q).mean())
        self.assertAlmostEqual(x["ld5"], (q.mean() - np.log(i[m] / i[m - 5])) / u)
        self.assertAlmostEqual(x["bk5"], (q[:4].mean() - q[4:].mean()) / u)
        now = lambda e: sum((self.G[n][e][0] * self.G[n][e][1])[m - 4:m + 1].sum() for n in NAMES)
        base = np.mean([now(e) for e in self.days[:7]])
        self.assertAlmostEqual(x["vr5"], now(d) / base)
        flow = sum(np.sign(c[j, t] - c[j, t - 1]) * c[j, t] * v[j, t] for j in range(10) for t in range(m - 4, m + 1))
        self.assertAlmostEqual(x["fl5"], flow / base)

    def test_first_days_have_no_base(self):
        self.assertEqual(self.S["day"].min(), self.days[bs.BASE_MIN])
        self.assertFalse(self.S[mo.STOCK].isna().any().any())

    def test_the_future_does_not_change_an_input(self):
        G = {n: {d: (c.copy(), v.copy()) for d, (c, v) in x.items()} for n, x in self.G.items()}
        ix = {d: {**x, "c": x["c"].copy()} for d, x in self.ix.items()}
        for n in NAMES:
            G[n][self.days[7]][0][151:] *= 1.05
            G[n][self.days[7]][1][151:] *= 9
            G[n][self.days[8]][0][:] *= 2
        ix[self.days[7]]["c"][151:] *= 0.9
        a, b = (x[(x["day"] < self.days[7]) | ((x["day"] == self.days[7]) & (x["m"] <= 150))] for x in (self.S, mo.stock_table(G, ix)))
        pd.testing.assert_frame_equal(a, b)

    def test_mirrored_market_gives_mirrored_inputs(self):
        G = {n: {d: (500 ** 2 / c, v) for d, (c, v) in x.items()} for n, x in self.G.items()}
        S = mo.stock_table(G, {d: {**x, "c": 20000 ** 2 / x["c"]} for d, x in self.ix.items()})
        price = [c for c in mo.S_SIGNED if not c.startswith("fl")]
        np.testing.assert_allclose(S[price], -self.S[price], atol=1e-9)
        np.testing.assert_allclose(S[mo.S_EVEN[-1]], self.S[mo.S_EVEN[-1]], atol=1e-9)
        self.assertLess(np.corrcoef(S["fl15"], self.S["fl15"])[0, 1], -0.99)

    def test_old_dates(self):
        self.assertEqual([mo.old_ok(d) for d in ("2018-12-14", "2019-05-02", "2021-12-15", "2024-08-01")], [False, True, False, False])
        with self.assertRaises(AssertionError):
            bs.read("1", date(2024, 8, 1), date(2024, 8, 2), ok=mo.old_ok)


class Learning(unittest.TestCase):
    def test_mirror_twice_is_the_same(self):
        T = table(weekdays("2022-01-03", 3), 0)[mo.INDEX + mo.STOCK]
        pd.testing.assert_frame_equal(mo.mirror(mo.mirror(T)), T)

    def test_only_earlier_days_are_learned(self):
        T, seen = table(weekdays("2019-01-01", 1200), 0), []
        T = T[T["m"] % 60 == 30].reset_index(drop=True)
        fake = lambda S, *a: seen.append((S["day"].min(), S["day"].max())) or (lambda A: np.zeros(len(A)) + A["r5"].to_numpy())
        with mock.patch.object(mo, "fit", fake):
            mo.walk(T, dict(kind="R", side="free", exit="10"), mo.DEV, mo.INDEX)
        self.assertEqual(len(seen), 6)
        for (a0, a1), (b0, b1), t in zip(seen[::2], seen[1::2], mo.DEV):
            self.assertTrue(a1 < b1 < t and b0 >= f"{int(t[:4]) - 3}{t[4:]}")

    def test_with_never_goes_against_the_move(self):
        T = table(weekdays("2022-01-03", 20), 0)
        best, s = mo.score(lambda A: np.random.default_rng(0).normal(size=len(A)), T, "with", mo.INDEX)
        on = np.isfinite(best)
        self.assertTrue(((np.sign(T["r5"]) == s) & (np.sign(T["r15"]) == s))[on].all())
        self.assertTrue(0.2 < on.mean() < 0.95)

    def test_level_gives_three_trades_a_day(self):
        T = table(weekdays("2022-01-03", 60), 0)
        best = np.random.default_rng(1).normal(size=len(T))
        lev = mo.level_for(T, best, np.ones(len(T), int), "10")
        n = len(lh.play(T, np.where(best >= lev, 1, 0), "10")) / 60
        self.assertTrue(3.0 <= n <= 3.4, n)

    def test_real_fills_are_the_mr1_fills(self):
        r, c = np.random.default_rng(3), None
        mk = lambda: (lambda c: {"close": c, "high": c + 0.1, "low": c - 0.1})(120 + np.cumsum(r.normal(0, 0.1, r1.N_SEC)))
        book, D = {(26000, "CE"): mk(), (26000, "PE"): mk()}, {"c": np.full(N + 1, 26000.0), "L": 2}
        with mock.patch.object(mo.bf.nd, "load_book", lambda d: (book, None)):
            out = mo.real_play("2026-06-01", D, np.array([40, 45, 200]), np.array([1, 1, -1]), "lim")
        self.assertEqual(out[0]["rs"], mr.trade(book[(26000, "CE")], 40 * 60 + r1.DELAY_S, mr.SLIP[False][0], mr.LOSS_RS)[0])
        self.assertEqual((out[-1]["m"], out[-1]["side"]), (200, -1))

    def run_all(self, g1, g2):
        tmp = Path(tempfile.mkdtemp())
        D = weekdays("2019-01-01", 1430)
        T = pd.concat([table([d for d in D if d < "2023-07-01"], g1, 1), table([d for d in D if "2023-07-01" <= d < "2024-07-01"], g2, 2)], ignore_index=True)
        B = table(weekdays("2026-05-20", 118), g2, 3)

        def part_b(T, v, cols):
            f, lev = mo.learn(T, "2024-07-01", v, cols)
            best, s = mo.score(f, B, v["side"], cols)
            return lh.play(B, np.where(best >= lev, s, 0), v["exit"]), 118
        with mock.patch.object(mo, "FROZEN", tmp / "f.json"), mock.patch.object(mo, "OUT", tmp), mock.patch("builtins.print"), \
                mock.patch.object(mo, "table", lambda: T), mock.patch.object(mo, "part_b", part_b), \
                mock.patch.object(mo, "FAMILY", [v for v in mo.FAMILY if v["exit"] == "lim" and v["side"] == "with"]):
            self.assertEqual((mo.dev(), mo.dev()), (0, 3))
            w = json.loads((tmp / "f.json").read_text())["winner"]
            return w, None if mo.final() == 3 else json.loads((tmp / "final_report.json").read_text())

    def test_a_real_momentum_effect_is_learned(self):
        w, rep = self.run_all(700, 700)
        self.assertEqual((w["side"], rep["verdict"]), ("with", "PASS"))
        self.assertGreaterEqual(rep["together"]["per_day"], 2)

    def test_an_effect_that_stops_fails(self):
        self.assertEqual(self.run_all(700, 0)[1]["verdict"], "FAIL")

    def test_noise_does_not_pass(self):
        w, rep = self.run_all(0, 0)
        self.assertTrue(rep is None or rep["verdict"] == "FAIL")


if __name__ == "__main__":
    unittest.main()
