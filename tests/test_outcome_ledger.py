"""Part Z (outcome ledger) on synthetic data only: four classes, exits and fills, the forward label, loading without
futures rows, causal baselines, the bootstrap, break-even, the decision helper and isolation."""
import io
import unittest
from datetime import datetime

import numpy as np
import pandas as pd

from ml_pipeline import orderflow_features as of
from ml_pipeline import outcome_ledger as ol


def _flat(n=1000, v=25000.0):
    return np.full(n, v)


class Outcome(unittest.TestCase):
    def test_clean_up(self):
        x = _flat()
        x[120:] = 25040.0                         # reference = x[100]; +40 at second 120 (offset 120 - 101 = 19)
        o = ol.outcome(x, 100)
        self.assertEqual(o["cls"], "clean_up")
        self.assertEqual(o["tu"], 19)

    def test_clean_down(self):
        x = _flat()
        x[150:] = 24960.0
        self.assertEqual(ol.outcome(x, 100)["cls"], "clean_down")

    def test_against_first_then_40_is_two_sided(self):
        x = _flat()
        x[105:] = 24985.0                         # -15 first
        x[200:] = 25045.0                         # then +45
        self.assertEqual(ol.outcome(x, 100)["cls"], "two_sided")

    def test_small_moves_are_none(self):
        x = _flat()
        x[150:] = 25039.0
        self.assertEqual(ol.outcome(x, 100)["cls"], "none")

    def test_reference_is_the_given_second(self):
        x = _flat()
        x[100:] = 25040.0                         # already in the reference → no further 40 points
        self.assertEqual(ol.outcome(x, 100)["cls"], "none")

    def test_horizon_is_300_s(self):
        x = _flat()
        x[100 + 300] = 25040.0                    # last second of the path counts
        self.assertEqual(ol.outcome(x, 100)["cls"], "clean_up")
        x = _flat()
        x[100 + 301:] = 25040.0                   # after the path does not
        self.assertEqual(ol.outcome(x, 100)["cls"], "none")

    def test_missing_value_means_unlabelled(self):
        x = _flat()
        x[150] = np.nan
        self.assertIsNone(ol.outcome(x, 100))
        self.assertIsNone(ol.outcome(_flat(350), 100))     # path runs past the end


class ExitsAndFills(unittest.TestCase):
    def test_exit_seconds(self):
        out = {"tu": 19, "su": ol.NEVER, "td": ol.NEVER, "sd": 5}
        self.assertEqual(ol.exit_plan(out, "CE", 100), ("win", 100 + 1 + 19 + 1))
        self.assertEqual(ol.exit_plan(out, "PE", 100), ("stop", 100 + 1 + 5 + 1))
        none = {"tu": ol.NEVER, "su": ol.NEVER, "td": ol.NEVER, "sd": ol.NEVER}
        self.assertEqual(ol.exit_plan(none, "CE", 100), ("timeout", 100 + 301))

    def test_fill_at_ask_and_bid_with_charges(self):
        o = {"bid": np.full(500, 99.5), "ask": np.full(500, 100.0)}
        st, entry, px, net = ol.fill(o, 10, 50, stop=False)
        self.assertEqual((st, entry, px), ("ok", 100.0, 99.5))
        self.assertAlmostEqual(net, 99.5 - 100.0 - float(of.charges_per_unit(100.0, 99.5)))

    def test_stop_slippage_and_floor(self):
        o = {"bid": np.full(500, 50.0), "ask": np.full(500, 51.0)}
        self.assertEqual(ol.fill(o, 10, 50, stop=True)[2], 49.5)
        o = {"bid": np.full(500, 0.3), "ask": np.full(500, 0.4)}
        self.assertEqual(ol.fill(o, 10, 50, stop=True)[2], 0.05)

    def test_first_valid_bid_within_11_seconds(self):
        bid = np.full(500, np.nan)
        bid[60] = 101.0
        o = {"bid": bid, "ask": np.full(500, 100.0)}
        self.assertEqual(ol.fill(o, 10, 50, stop=False)[2], 101.0)       # 50 + 10 = 60 is the last second searched
        bid[60] = np.nan
        bid[61] = 101.0
        self.assertEqual(ol.fill(o, 10, 50, stop=False)[0], "unresolved")

    def test_no_entry_and_no_contract(self):
        ask = np.full(500, 100.0)
        ask[10] = np.nan
        self.assertEqual(ol.fill({"bid": np.full(500, 99.0), "ask": ask}, 10, 50, False)[0], "no_entry")
        self.assertEqual(ol.fill(None, 10, 50, False)[0], "no_contract")


def _book(n, ce_after, pe_after, at):
    def series(before, after):
        b = np.full(n, before[0])
        a = np.full(n, before[1])
        b[at:], a[at:] = after
        return {"bid": b, "ask": a, "mid": ol.mid(b, a)}
    return {(25000.0, "CE"): series((99.5, 100.0), ce_after), (25000.0, "PE"): series((89.5, 90.0), pe_after)}


class Session(unittest.TestCase):
    def setUp(self):
        self.day = "2026-12-08"
        n = len(ol.second_grid(self.day))
        self.ix = np.full(n, 25000.0)
        self.ix[400:] = 25040.0
        self.book = _book(n, (125.0, 125.5), (70.0, 70.5), 400)
        self.T = ol.build_session(self.day, self.ix, self.book, first=300, last=310)

    def test_row_at_0920(self):
        r = self.T[self.T["i"] == 300].iloc[0]
        self.assertEqual(r["t"], "09:20:00")
        self.assertEqual(r["bucket"], "09:20-09:45")
        self.assertEqual(r["K"], 25000.0)
        self.assertEqual(r["cls_index"], "clean_up")
        self.assertEqual(r["cls_fwd"], "clean_up")            # F: 25010 -> 25055
        self.assertEqual((r["ce_exit"], r["pe_exit"]), ("win", "stop"))
        self.assertAlmostEqual(r["ce_net"], 125.0 - 100.0 - float(of.charges_per_unit(100.0, 125.0)))
        self.assertAlmostEqual(r["pe_net"], 69.5 - 90.0 - float(of.charges_per_unit(90.0, 69.5)))

    def test_decision_rows_every_5_s(self):
        self.assertEqual(self.T.loc[self.T["decision"], "i"].tolist(), [300, 305, 310])

    def test_mid_rules(self):
        m = ol.mid(np.array([0.0, 10.0, 10.0]), np.array([1.0, 9.0, 11.0]))
        self.assertTrue(np.isnan(m[0]) and np.isnan(m[1]))
        self.assertEqual(m[2], 10.5)


def _csv(day, with_fut=True):
    lines = ["ts,token,kind,symbol,strike,expiry,ltp,best_bid,best_ask,volume"]
    for s, ix in ((0, 25000), (1, 25001)):
        ts = f"{day} 09:15:0{s}"
        lines.append(f"{ts},1,IDX,NIFTY,,,{ix},,,")
        if with_fut:
            lines.append(f"{ts},2,FUT,NIFTYFUT,,2026-12-29,{ix + 500},{ix + 499},{ix + 501},10")
            lines.append(f"{ts},9,EQ,HDFCBANK,,,1700,1699,1701,5")
        for tok, kind, exp, px in ((3, "CE", "2026-12-08", 100), (4, "PE", "2026-12-08", 90),
                                   (5, "CE", "2026-12-15", 150), (6, "PE", "2026-12-15", 140)):
            lines.append(f"{ts},{tok},{kind},X,25000,{exp},{px + s},{px + s - 0.5},{px + s + 0.5},1")
    return "\n".join(lines) + "\n"


class Loading(unittest.TestCase):
    def test_futures_and_stock_rows_change_nothing(self):
        day = "2026-12-08"
        ix1, b1, e1 = ol.read_session(io.StringIO(_csv(day, True)), day)
        ix2, b2, e2 = ol.read_session(io.StringIO(_csv(day, False)), day)
        np.testing.assert_array_equal(ix1, ix2)
        self.assertEqual(sorted(b1), sorted(b2))
        for k in b1:
            np.testing.assert_array_equal(b1[k]["ask"], b2[k]["ask"])
        self.assertEqual(e1, e2)

    def test_nearest_expiry_including_expiry_day_and_ffill(self):
        day = "2026-12-08"
        ix, book, exp = ol.read_session(io.StringIO(_csv(day)), day)
        self.assertEqual(exp, "2026-12-08")
        self.assertEqual(book[(25000.0, "CE")]["ask"][0], 100.5)
        self.assertEqual(ix[1], 25001.0)
        self.assertEqual(ix[11], 25001.0)            # forward fill at most 10 s
        self.assertTrue(np.isnan(ix[12]))

    def test_next_expiry_after_expiry_day(self):
        day = "2026-12-09"
        _, _, exp = ol.read_session(io.StringIO(_csv(day)), day)
        self.assertEqual(exp, "2026-12-15")


def _table(day, rv, cls):
    k = len(rv)
    return pd.DataFrame({"day": day, "i": 300 + 5 * np.arange(k), "decision": True, "rv300": rv, "cls_index": cls})


class Baselines(unittest.TestCase):
    def test_context_uses_earlier_sessions_only(self):
        cls1 = ["clean_up"] * 3 + [None, None, "clean_up", None, None, "clean_down", "clean_down"] + [None] * 10
        t1 = _table("2026-12-01", np.arange(1.0, 21.0), cls1)
        t2 = _table("2026-12-02", np.full(20, 5.0), [None] * 20)
        ctx = ol.causal_context({"2026-12-01": t1, "2026-12-02": t2})
        self.assertEqual(ctx["2026-12-01"], {"rv_thr": None, "majority": None})
        self.assertAlmostEqual(ctx["2026-12-02"]["rv_thr"], float(np.quantile(np.arange(1.0, 21.0), 0.90)))
        self.assertEqual(ctx["2026-12-02"]["majority"], "CE")     # 2 up episodes vs 1 down
        self.assertEqual(ol.episodes(t1), {"clean_up": 2, "clean_down": 1})

    def test_side_rules(self):
        D = pd.DataFrame({"day": "d", "ce_net": [1.0, 2.0, 3.0, 4.0], "pe_net": [-1.0, -2.0, -3.0, -4.0],
                          "m30": [5.0, -5.0, 0.0, np.nan], "cls_index": ["clean_up", "clean_down", "none", "none"]})
        D["random"] = (D.ce_net + D.pe_net) / 2
        ctx = {"d": {"rv_thr": None, "majority": "PE"}}
        np.testing.assert_array_equal(ol.side_net(D, "MOM30", ctx), [1.0, -2.0, np.nan, np.nan])
        np.testing.assert_array_equal(ol.side_net(D, "REV30", ctx), [-1.0, 2.0, np.nan, np.nan])
        np.testing.assert_array_equal(ol.side_net(D, "PERFECT", ctx), [1.0, -2.0, 0.0, 0.0])
        np.testing.assert_array_equal(ol.side_net(D, "MAJORITY", ctx), [-1.0, -2.0, -3.0, -4.0])

    def test_bootstrap(self):
        days = np.array(["a"] * 5 + ["b"] * 5 + ["c"] * 5)
        vals = np.arange(15.0)
        self.assertEqual(ol.boot_ci(days, vals), ol.boot_ci(days, vals))
        lo, hi = ol.boot_ci(days, vals)
        self.assertLessEqual(lo, vals.mean())
        self.assertGreaterEqual(hi, vals.mean())
        self.assertEqual(ol.boot_ci(np.array(["a"] * 3), np.array([1.0, 2.0, 3.0])), (2.0, 2.0))

    def test_breakeven_math(self):
        cls = ["clean_up", "clean_down"] + ["none"] * 8
        S = pd.DataFrame({"cls_index": cls, "ce_net": [24.0, -11.0] + [-2.0] * 8, "pe_net": [-11.0, 24.0] + [-2.0] * 8})
        S["clean"] = S.cls_index.isin(ol.CLEAN)
        S["random"] = (S.ce_net + S.pe_net) / 2
        b = ol.breakeven(S)
        self.assertAlmostEqual(b["share_needed_by_accuracy"]["1.00"], 2.0 / 26.0)
        self.assertAlmostEqual(b["share_needed_by_accuracy"]["0.50"], 2.0 / 8.5)
        self.assertAlmostEqual(b["accuracy_needed_at_actual_share"], (0.8 * 2.0 / 0.2 + 11.0) / 35.0)
        self.assertTrue(b["achievable"])


class Decide(unittest.TestCase):
    PAY = {"CE": {"clean_up": 24.0, "clean_down": -11.5, "two_sided": -13.0, "none": -2.6},
           "PE": {"clean_up": -10.5, "clean_down": 22.0, "two_sided": -10.5, "none": -2.0}}

    def test_no_trade_at_base_rates(self):
        p = {"clean_up": 0.04, "clean_down": 0.035, "two_sided": 0.007, "none": 0.918}
        self.assertEqual(ol.decide(p, self.PAY), "NO TRADE")

    def test_buy_ce_and_buy_pe(self):
        self.assertEqual(ol.decide({"clean_up": 0.5, "clean_down": 0.05, "two_sided": 0.05, "none": 0.4}, self.PAY),
                         "BUY CE")
        self.assertEqual(ol.decide({"clean_up": 0.05, "clean_down": 0.5, "two_sided": 0.05, "none": 0.4}, self.PAY),
                         "BUY PE")

    def test_margin(self):
        p = {"clean_up": 0.2, "clean_down": 0.05, "two_sided": 0.0, "none": 0.75}     # CE: 4.8 - 0.575 - 1.95 = 2.275
        self.assertEqual(ol.decide(p, self.PAY, margin=2.0), "BUY CE")
        self.assertEqual(ol.decide(p, self.PAY, margin=3.0), "NO TRADE")

    def test_probabilities_must_sum_to_one(self):
        with self.assertRaises(ValueError):
            ol.decide({"clean_up": 0.5, "none": 0.4}, self.PAY)
        with self.assertRaises(ValueError):
            ol.decide({"up": 1.0}, self.PAY)

    def test_missing_payoff_means_no_trade(self):
        pay = {s: dict(v) for s, v in self.PAY.items()}
        pay["CE"]["clean_up"] = float("nan")
        pay["PE"]["clean_down"] = float("nan")
        self.assertEqual(ol.decide({"clean_up": 0.5, "clean_down": 0.05, "two_sided": 0.05, "none": 0.4}, pay),
                         "NO TRADE")


class Isolation(unittest.TestCase):
    def test_no_futures_kind(self):
        self.assertNotIn("FUT", ol.KINDS)
        self.assertEqual(set(ol.KINDS), {"IDX", "CE", "PE"})

    def test_own_folders(self):
        self.assertEqual(ol.OUT_DIR.name, "outcome_ledger")
        self.assertEqual(ol.REPORT_DIR.name, "outcome_ledger")
        self.assertNotEqual(ol.OUT_DIR.resolve(), of.FEAT_DIR.resolve())
        self.assertNotEqual(ol.OUT_DIR.resolve(), of.FLOW_DIR.resolve())

    def test_market_hours_guard(self):
        self.assertTrue(ol._market_hours(datetime(2026, 12, 8, 10, 0)))
        self.assertTrue(ol._market_hours(datetime(2026, 12, 8, 15, 40)))
        self.assertFalse(ol._market_hours(datetime(2026, 12, 8, 15, 50)))
        self.assertFalse(ol._market_hours(datetime(2026, 12, 12, 10, 0)))    # Saturday


if __name__ == "__main__":
    unittest.main()
