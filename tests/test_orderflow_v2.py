"""Part Y + amendment A (order-flow model v2) on synthetic data only: book measures, labels, the trade, the signal rule,
the threshold search, mirror symmetry of the model, no look-ahead in the session table, the stage rules and the
isolation guards. No recorded session is read."""
import tempfile
import unittest
import warnings
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import orderflow_v2 as v2
from ml_pipeline import orderflow_features as of

DAY = "2026-12-09"


def _grid():
    return pd.date_range(f"{DAY} 09:15:00", f"{DAY} 15:30:00", freq="1s")


def _book(grid, token, kind, mid, spread, strike=None, expiry=None, q=100.0, vol_step=10.0, levels=True):
    n = len(grid)
    bid, ask = mid - spread / 2, mid + spread / 2
    d = {"ts": grid, "token": token, "kind": kind, "symbol": token, "strike": strike, "expiry": expiry,
         "ltp": np.where(np.arange(n) % 2 == 0, ask, bid), "best_bid": bid, "best_ask": ask,
         "bid_qty1": q, "ask_qty1": q, "bid_orders1": 2.0, "ask_orders1": 2.0, "bid_qty5": 5 * q, "ask_qty5": 5 * q,
         "volume": vol_step * np.arange(n, dtype=float)}
    if levels:
        for k in range(2, 6):
            d.update({f"bid_px{k}": bid - 0.05 * (k - 1), f"bid_q{k}": q, f"bid_n{k}": 1.0,
                      f"ask_px{k}": ask + 0.05 * (k - 1), f"ask_q{k}": q, f"ask_n{k}": 1.0})
    return pd.DataFrame(d)


def _index(n, seed=3):
    """Bounded synthetic index (slow wave + 1-s noise, no ±20 move in 5 min) with one planted +30 jump."""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    ix = 25000 + 12 * np.sin(2 * np.pi * t / 2400) + rng.normal(0, 0.3, n)
    ix[6320:] += 30.0                           # 11:00:20: a +30 jump just after the 11:00:00 decision
    return ix


def _day_raw(levels=True):
    g = _grid()
    ix = _index(len(g))
    parts = [pd.DataFrame({"ts": g, "token": "99926000", "kind": "IDX", "symbol": "NIFTY", "ltp": ix}),
             _book(g, "FUT1", "FUT", ix + 50.0, 1.0, q=650.0, levels=levels)]
    for s in range(5):
        parts.append(_book(g, f"EQ{s}", "EQ", 1000.0 * ix / 25000 * (1 + 0.1 * s), 0.1, q=500.0))
    for K in (24950.0, 25000.0, 25050.0, 25100.0):
        parts.append(_book(g, f"CE{K:.0f}", "CE", np.maximum(100 + 0.5 * (ix - K), 0.5), 0.2, K, "2026-12-15"))
        parts.append(_book(g, f"PE{K:.0f}", "PE", np.maximum(100 - 0.5 * (ix - K), 0.5), 0.2, K, "2026-12-15"))
        parts.append(_book(g, f"CEX{K:.0f}", "CE", np.full(len(g), 150.0), 0.2, K, "2026-12-22"))   # later expiry
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=FutureWarning)
        return pd.concat(parts, ignore_index=True), ix


class Lists(unittest.TestCase):
    def test_feature_sets(self):
        self.assertEqual((len(v2.FEATURES), len(v2.DIRECTIONAL), len(v2.NONDIRECTIONAL)), (22, 17, 5))
        self.assertFalse(set(v2.DIRECTIONAL) & set(v2.NONDIRECTIONAL))
        for banned in ("secs_open", "dte", "iv_atm", "prem", "side", "day_move", "day_range", "v_d60", "fut_micro",
                       "fut_imb1", "lead15"):
            self.assertNotIn(banned, v2.FEATURES)


class BookMeasures(unittest.TestCase):
    def _f(self, rows):
        cols = v2.BOOK_COLS
        return pd.DataFrame([{c: r.get(c, np.nan) for c in cols} for r in rows])

    def test_mlofi_by_hand(self):
        f = self._f([{"best_bid": 100, "bid_qty1": 10, "best_ask": 101, "ask_qty1": 5},
                     {"best_bid": 100, "bid_qty1": 12, "best_ask": 101, "ask_qty1": 5},
                     {"best_bid": 100.5, "bid_qty1": 3, "best_ask": 101, "ask_qty1": 8},
                     {"best_bid": 100.5, "bid_qty1": 3, "best_ask": 100.9, "ask_qty1": 4,
                      "bid_px2": 100, "bid_q2": 7, "ask_px2": 101, "ask_q2": 1}])
        e = v2.mlofi_e(f)
        self.assertTrue(np.isnan(e[0]))
        self.assertEqual(list(e[1:]), [2.0, 0.0, -4.0])        # level 2 has no previous value at row 3: adds nothing
        f2 = self._f([{"best_bid": 100, "bid_qty1": 10, "best_ask": 101, "ask_qty1": 5, "bid_px2": 99.9, "bid_q2": 4,
                       "ask_px2": 101.1, "ask_q2": 6},
                      {"best_bid": 100, "bid_qty1": 10, "best_ask": 101, "ask_qty1": 5, "bid_px2": 99.9, "bid_q2": 9,
                       "ask_px2": 101.1, "ask_q2": 2}])
        self.assertEqual(v2.mlofi_e(f2)[1], (9 - 4) - (2 - 6))   # level 2 adds bid +5 and ask +4

    def test_aggressor_share(self):
        n = 80
        rows = [{"best_bid": 100.0, "best_ask": 100.2, "ltp": 100.2, "volume": float(k)} for k in range(n)]
        self.assertAlmostEqual(v2.aggr(self._f(rows))[-1], 1.0)
        rows = [{"best_bid": 100.0, "best_ask": 100.2, "ltp": 100.0, "volume": float(k)} for k in range(n)]
        self.assertAlmostEqual(v2.aggr(self._f(rows))[-1], -1.0)
        rows = [{"best_bid": 100.0, "best_ask": 100.2, "ltp": 100.2, "volume": float(k // 9)} for k in range(n)]
        self.assertTrue(np.isnan(v2.aggr(self._f(rows))[-1]))     # fewer than 10 seconds with volume in 60 s

    def test_z_uses_the_past_only(self):
        rng = np.random.default_rng(0)
        p = 100 + np.cumsum(rng.normal(size=2000))
        z = v2.zchg(p, v2.sigma(p), 60)
        q = p.copy()
        q[1500:] += 50 * rng.normal(size=500)
        z2 = v2.zchg(q, v2.sigma(q), 60)
        np.testing.assert_array_equal(z[:1500], z2[:1500])
        self.assertTrue(np.isnan(v2.sigma(p)[299]) and np.isfinite(v2.sigma(p)[300]))   # at least 300 s


class LabelAndTrade(unittest.TestCase):
    def test_label(self):
        ix = np.full(1000, 25000.0)
        ix[200:] = 25025.0
        lab = v2.label_at(ix, 100)
        self.assertEqual((lab["move"], lab["up"], lab["hit"], lab["x"]), (1, 1, 200, 201))   # exit 1 s after the hit
        ix2 = np.full(1000, 25000.0)
        ix2[150:] = 24979.0
        self.assertEqual((v2.label_at(ix2, 100)["up"], v2.label_at(ix2, 100)["hit"]), (0, 150))
        flat = v2.label_at(np.full(1000, 25000.0), 100)
        self.assertEqual((flat["move"], flat["x"]), (0, 401))                               # decision + 1 + 300
        ix3 = np.full(1000, 25000.0)
        ix3[300] = np.nan
        self.assertIsNone(v2.label_at(ix3, 100))                                            # gap -> unlabelled
        ix4 = np.full(1000, 25000.0)
        ix4[101] = 24990.0                                                                  # R is the value at i + 1
        ix4[102:] = 25009.9
        self.assertEqual(v2.label_at(ix4, 100)["move"], 0)

    def _o(self, n=500):
        return {"bid": np.full(n, 100.0), "ask": np.full(n, 100.2)}

    def test_trade(self):
        o = self._o()
        o["bid"][201] = 112.0
        st, ent, ex, net = v2.trade_at(o, 101, 201, stop=False)
        self.assertEqual((st, ent, ex), ("ok", 100.2, 112.0))
        self.assertAlmostEqual(net, 112.0 - 100.2 - float(of.charges_per_unit(100.2, 112.0)))
        st, ent, ex, _ = v2.trade_at(o, 101, 201, stop=True)
        self.assertEqual(ex, 111.5)                                                         # -Rs0.50 on a stop
        o = self._o()
        o["bid"][201:205] = np.nan
        self.assertEqual(v2.trade_at(o, 101, 201, False)[2], 100.0)                         # first bid within 10 s
        o["bid"][201:300] = np.nan
        self.assertEqual(v2.trade_at(o, 101, 201, False)[0], "unresolved")
        o = self._o()
        o["ask"][101] = np.nan
        self.assertEqual(v2.trade_at(o, 101, 201, False)[0], "no_entry")
        self.assertEqual(v2.trade_at(None, 101, 201, False)[0], "no_contract")
        o = self._o()
        o["bid"][201] = 0.30
        self.assertEqual(v2.trade_at(o, 101, 201, True)[2], 0.05)                           # sell floored at Rs0.05


def _rows(spec):
    """spec: list of (i, labelled, x, st_CE, st_PE, move, up)."""
    out = []
    for i, lab, x, sc, sp, mv, up in spec:
        out.append({"day": "d", "t": f"{i}", "i": i, "K": 25000.0, "labelled": lab, "x": x, "move": mv, "up": up,
                    "st_CE": sc, "st_PE": sp, "entry_CE": 100.0, "entry_PE": 100.0, "exit_CE": 110.0,
                    "exit_PE": 90.0, "net_CE": 9.0, "net_PE": -11.0})
    return pd.DataFrame(out)


class SignalRule(unittest.TestCase):
    def test_side_cooldown_max_and_skips(self):
        spec = [(0, True, 100, "ok", "ok", 1, 1), (30, True, 130, "ok", "ok", 1, 1),       # busy until 160
                (150, True, 250, "ok", "ok", 0, np.nan), (180, True, 280, "ok", "ok", 1, 0),
                (400, False, -1, "gap", "gap", np.nan, np.nan), (430, True, 600, "no_entry", "ok", 1, 1),
                (460, True, 600, "ok", "ok", 1, 1), (700, True, 800, "ok", "unresolved", 1, 0),
                (900, True, 1000, "ok", "ok", 1, 1), (1100, True, 1200, "ok", "ok", 1, 1),
                (1300, True, 1400, "ok", "ok", 1, 1)]
        T = _rows(spec)
        D = np.array([0.5, 0.9, 0.01, -0.6, 0.7, 0.8, 0.5, -0.5, 0.5, 0.5, 0.5])
        tr, sk = v2.simulate(T, D, 0.3)
        self.assertEqual([t["t"] for t in tr], ["0", "180", "460", "700", "900"])          # max 5
        self.assertEqual([t["side"] for t in tr], ["CE", "PE", "CE", "PE", "CE"])
        self.assertEqual(sk, {"gap": 1, "no_contract": 0, "no_entry": 1})
        self.assertEqual(tr[1]["own_first"], 1)                                             # PE and down first
        self.assertIsNone(tr[3]["net"])                                                     # unresolved: no P&L
        self.assertEqual(v2._count(v2._arrays(T, D), 0.3), 5)

    def test_choose_t(self):
        T = _rows([(k * 1000, True, k * 1000 + 301, "ok", "ok", 1, 1) for k in range(10)])
        D = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05])
        tables, Ds = {"a": T, "b": T.assign(day="b")}, {"a": D, "b": -D}
        t = v2.choose_t(tables, Ds)
        self.assertEqual(v2._count(v2._arrays(T, D), t), 4)
        qs = 1 - 10 ** np.linspace(np.log10(0.5), np.log10(0.0005), v2.N_T_GRID)
        cands = np.unique(np.quantile(np.abs(np.r_[D, D]), qs))
        self.assertEqual(t, max(c for c in cands if v2._count(v2._arrays(T, D), c) == 4))  # ties -> higher t


def _random_rows(n, rng, signal=True):
    X = pd.DataFrame(rng.normal(size=(n, len(v2.FEATURES))), columns=v2.FEATURES)
    X["vol_reach"] = rng.uniform(0.3, 2.0, n)
    move = (rng.uniform(size=n) < 1 / (1 + np.exp(-3 * (X["vol_reach"] - 1)))).astype(int)
    up = ((X["ix_rz60"] + 0.7 * rng.normal(size=n)) > 0).astype(float) if signal else rng.integers(0, 2, n).astype(float)
    X["labelled"], X["move"], X["up"] = True, move, np.where(move == 1, up, np.nan)
    X.loc[rng.uniform(size=n) < 0.05, "ix_rz15"] = np.nan
    return X


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(5)
        cls.tr, cls.te = _random_rows(3000, rng), _random_rows(1500, rng)
        cls.m = v2.V2Model.fit(cls.tr)

    def test_mirror_symmetry(self):
        a, b, d = self.m.predict(self.te)
        am, bm, dm = self.m.predict(v2.mirror(self.te))
        np.testing.assert_allclose(am, a, atol=1e-12)
        np.testing.assert_allclose(bm, 1 - b, atol=1e-12)
        np.testing.assert_allclose(dm, -d, atol=1e-12)
        np.testing.assert_array_equal(v2.mirror(v2.mirror(self.te))[v2.FEATURES].fillna(-9).to_numpy(),
                                      self.te[v2.FEATURES].fillna(-9).to_numpy())
        other = self.te.copy()
        other[v2.NONDIRECTIONAL] = 7.0
        np.testing.assert_allclose(self.m.predict(other)[1], b, atol=1e-12)                # B: directional only

    def test_learns_both_parts(self):
        a, b, d = self.m.predict(self.te)
        mv = self.te["move"] == 1
        acc = float(((b[mv] > 0.5) == (self.te.loc[mv, "up"] == 1)).mean())
        self.assertGreater(acc, 0.7)
        self.assertGreater(v2._auc(self.te["move"], a), 0.6)
        self.assertTrue(np.all(np.abs(d) <= 1))

    def test_no_fit_on_one_class(self):
        tr = self.tr.copy()
        tr["move"] = 0
        self.assertIsNone(v2.V2Model.fit(tr))


class SessionTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.ix = _day_raw()
        cls.T, cls.meta = v2.build_table(DAY, cls.raw)

    def test_rows_and_flags(self):
        T, m = self.T, self.meta
        self.assertEqual(len(T), 661)
        self.assertEqual((T["t"].iloc[0], T["t"].iloc[-1]), ("09:30:00", "15:00:00"))
        self.assertTrue(m["eligible"] and m["trainable"] and m["full"])
        self.assertEqual(m["expiry"], "2026-12-15")
        for k in v2.FEATURES:
            self.assertGreater(T[k].notna().mean(), 0.9, k)
        self.assertTrue((T["vol_reach"].dropna() > 0).all())

    def test_planted_move_and_trade(self):
        T, ix = self.T, self.ix
        r = T[T["t"] == "11:00:00"].iloc[0]
        i = int(r["i"])
        self.assertEqual((r["move"], r["up"], r["hit"], r["x"]), (1, 1, 6320, 6321))
        K = round(ix[i] / 50) * 50
        ask = max(100 + 0.5 * (ix[i + 1] - K), 0.5) + 0.1
        bid = max(100 + 0.5 * (ix[6321] - K), 0.5) - 0.1
        self.assertAlmostEqual(r["entry_CE"], ask, places=9)
        self.assertAlmostEqual(r["net_CE"], bid - ask - float(of.charges_per_unit(ask, bid)), places=9)
        pe_bid = max(100 - 0.5 * (ix[6321] - K), 0.5) - 0.1 - v2.STOP_SLIP                # PE is stopped out
        self.assertAlmostEqual(r["exit_PE"], max(pe_bid, 0.05), places=9)

    def test_no_lookahead(self):
        raw = self.raw.copy()
        late = raw["ts"] > pd.Timestamp(f"{DAY} 12:00:00")
        for c in ["ltp", "best_bid", "best_ask"] + [f"bid_px{k}" for k in range(2, 6)] + [f"ask_px{k}" for k in range(2, 6)]:
            raw.loc[late, c] = raw.loc[late, c] * 1.01
        for c in ["bid_qty1", "ask_qty5", "bid_q3", "volume"]:
            raw.loc[late, c] = raw.loc[late, c] * 3
        T2, _ = v2.build_table(DAY, raw)
        early = self.T["t"] <= "12:00:00"
        a = self.T.loc[early, v2.FEATURES].to_numpy(float)
        b = T2.loc[early, v2.FEATURES].to_numpy(float)
        np.testing.assert_array_equal(np.isnan(a), np.isnan(b))
        np.testing.assert_allclose(np.nan_to_num(a), np.nan_to_num(b), rtol=0, atol=1e-9)
        self.assertFalse(np.allclose(np.nan_to_num(self.T.loc[~early, "ix_rz60"]), np.nan_to_num(T2.loc[~early, "ix_rz60"])))

    def test_not_eligible_without_levels(self):
        raw, _ = _day_raw(levels=False)
        self.assertFalse(v2.build_table(DAY, raw)[1]["eligible"])


class Rules(unittest.TestCase):
    def test_stage0_gate_and_ties(self):
        self.assertEqual(list(v2.direction_accuracy(np.array([1, 0, 1, 0]), np.array([0.6, 0.6, 0.5, 0.4]))),
                         [1.0, 0.0, 0.5, 1.0])
        self.assertEqual(v2.stage0_verdict(0.52), "FAIL")
        self.assertEqual(v2.stage0_verdict(0.5201), "PASS_TO_STAGE1")

    def _m(self, **kw):
        m = {"signals_per_session": 3.0, "direction": 0.6, "direction_boot_low": 0.52, "expectancy_pts": 1.0,
             "expectancy_boot_low": 0.1, "pf": 1.5, "exp_older_half": 0.5, "exp_newer_half": 0.7}
        m.update(kw)
        return m

    def test_look_checks(self):
        self.assertTrue(all(v2.look_checks(self._m()).values()))
        for k, v in [("signals_per_session", 2.4), ("direction", 0.549), ("direction_boot_low", 0.5),
                     ("expectancy_boot_low", -0.01), ("pf", 1.19), ("exp_older_half", -0.1), ("expectancy_pts", None)]:
            self.assertFalse(all(v2.look_checks(self._m(**{k: v})).values()), k)
        self.assertTrue(v2.futile(self._m(expectancy_pts=-0.1, direction=0.52)))
        self.assertFalse(v2.futile(self._m(expectancy_pts=-0.1, direction=0.53)))

    def test_trade_metrics(self):
        tr = [{"day": "a", "t": "1", "side": "CE", "K": 1.0, "D": 0.1, "move": 1, "own_first": 1, "status": "ok",
               "entry": 1.0, "exit": 2.0, "net": 4.0, "hold_s": 10},
              {"day": "b", "t": "1", "side": "PE", "K": 1.0, "D": -0.1, "move": 1, "own_first": 0, "status": "ok",
               "entry": 1.0, "exit": 2.0, "net": -2.0, "hold_s": 10},
              {"day": "b", "t": "2", "side": "PE", "K": 1.0, "D": -0.1, "move": 0, "own_first": None,
               "status": "unresolved", "entry": 1.0, "exit": None, "net": None, "hold_s": 10}]
        m = v2.trade_metrics(tr, ["a", "b"])
        self.assertEqual((m["signals"], m["resolved"], m["barrier_trades"], m["direction"]), (3, 2, 2, 0.5))
        self.assertEqual((m["expectancy_pts"], m["pf"], m["exp_older_half"], m["exp_newer_half"]), (1.0, 2.0, 4.0, -2.0))


class Guards(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(v2.market_hours(datetime(2026, 12, 8, 10, 0)))
        self.assertFalse(v2.market_hours(datetime(2026, 12, 8, 15, 50)))
        self.assertFalse(v2.market_hours(datetime(2026, 12, 12, 10, 0)))                  # Saturday

    def test_isolated_paths(self):
        old = [of.FEAT_DIR.resolve(), (v2.MODELS_DIR / "orderflow_live").resolve(),
               (v2.MODELS_DIR / "moment_start").resolve()]
        for p in (v2.OUT_DIR, v2.MODEL_DIR, v2.STAGE0_REPORT, v2.STAGE1_REPORT, v2.STAGE1_CACHE):
            for o in old:
                self.assertNotEqual(p.resolve(), o)
                self.assertNotIn(o, p.resolve().parents)
        self.assertNotIn(v2.STAGE0_REPORT.resolve(), [p.resolve() for p in v2.FINGERPRINT_FILES])
        self.assertEqual(len(v2.FINGERPRINT_FILES), 7)

    def test_stage0_runs_once_and_stage1_needs_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = Path(tmp) / "s0.json"
            with mock.patch.object(v2, "STAGE0_REPORT", rep):
                self.assertEqual(v2.update()["status"], "REFUSED")
                rep.write_text('{"verdict": "FAIL"}')
                self.assertEqual(v2.stage0()["status"], "REFUSED")
                self.assertEqual(v2.update()["status"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
