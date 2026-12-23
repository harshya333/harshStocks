"""Part AH (Day memory) — synthetic tests only. No recorded session is read."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import day_memory as dm
from ml_pipeline import outcome_ledger as ol

N = 20761
BASE = 25000.0


def build(pushes, n=N, base=BASE):
    """Piecewise-linear index. Each push (s0, dir, after): flat until s0, 20 points in dir over 30 s, then `after`
    more points in dir over the next 60 s (after > 0: went on; after = -40: came back), then flat."""
    knots_t, knots_v, v = [0], [base], base
    for s0, d, after in pushes:
        knots_t += [s0, s0 + 30, s0 + 90]
        knots_v += [v, v + d * 20, v + d * 20 + d * after]
        v = v + d * 20 + d * after
    knots_t.append(n - 1)
    knots_v.append(v)
    return np.interp(np.arange(n), knots_t, knots_v)


def table_for(x, nets_by_i=None, cls_by_i=None):
    i = np.arange(ol.FIRST_S, ol.LAST_S + 1)
    T = pd.DataFrame({"i": i, "t": i, "bucket": "09:45-11:30", "decision": (i - ol.FIRST_S) % 5 == 0,
                      "cls_index": "none", "ce_net": -2.0, "pe_net": -2.0})
    for k, (ce, pe) in (nets_by_i or {}).items():
        T.loc[T["i"] == k, ["ce_net", "pe_net"]] = [ce, pe]
    for k, c in (cls_by_i or {}).items():
        T.loc[T["i"] == k, "cls_index"] = c
    return T


class TestConstants(unittest.TestCase):
    def test_fixed_by_preregistration(self):
        self.assertEqual((dm.STEP_S, dm.PUSH_LAG_S, dm.PUSH_PTS), (5, 60, 15.0))
        self.assertEqual((dm.FIRST_PUSH_S, dm.LAST_S, dm.SPACING_S), (60, 20700, 300))
        self.assertEqual((dm.OUT_PTS, dm.OUT_H_S), (15.0, 300))
        self.assertEqual((dm.MEM_K, dm.MEM_MIN, dm.PRIOR, dm.FOLLOW_Q, dm.FADE_Q), (8, 3, 2.0, 0.60, 0.40))
        self.assertEqual(dm.FIRST_CALL_S, 300)
        self.assertEqual((dm.LOOKS, dm.MIN_TRADES), ((10, 20), 60))
        self.assertAlmostEqual(dm.GATE_Q, 0.00625)
        self.assertEqual((dm.N_BOOT, dm.SEED, dm.COUNT_MIN_SHARE), (2000, 7, 0.75))
        self.assertEqual(dm.FIRST_TEST_DAY, "2026-12-09")
        self.assertEqual(len(dm.OLD_DAYS), 10)
        self.assertTrue(all(d < dm.FIRST_TEST_DAY for d in dm.OLD_DAYS))


class TestPushes(unittest.TestCase):
    def test_push_detected_and_spaced(self):
        x = build([(1000, 1, 20), (1100, 1, 20), (1500, -1, 0)])
        ev = dm.push_events(x)
        self.assertEqual([e["dir"] for e in ev], [1, -1])
        self.assertEqual(ev[0]["i"] % 5, 0)
        self.assertTrue(1000 < ev[0]["i"] <= 1030)
        self.assertGreaterEqual(ev[1]["i"] - ev[0]["i"], dm.SPACING_S)
        self.assertGreaterEqual(abs(ev[0]["d"]), 15)

    def test_small_move_is_not_a_push(self):
        x = BASE + np.minimum(np.arange(N), 3000) * (14.0 / 60)   # 14 points a minute
        self.assertEqual(dm.push_events(x), [])

    def test_missing_values_skipped(self):
        x = build([(1000, 1, 20)])
        x[900:1100] = np.nan
        self.assertEqual(dm.push_events(x), [])


class TestOutcome(unittest.TestCase):
    def test_went_on_came_back_neither(self):
        x = np.full(2000, BASE)
        x[1000:] = BASE + np.arange(1000) * 0.5
        self.assertEqual(dm.outcome(x, 1000, 1)[0], 1)
        self.assertEqual(dm.outcome(x, 1000, 1)[1], 1030)
        self.assertEqual(dm.outcome(x, 1000, -1), (-1, 1030))
        y = np.full(2000, BASE)
        self.assertEqual(dm.outcome(y, 1000, 1), (0, None))

    def test_beyond_300s_is_neither(self):
        x = np.full(2000, BASE)
        x[1301:] = BASE + 30
        self.assertEqual(dm.outcome(x, 1000, 1), (0, None))
        x[1300] = BASE + 30
        self.assertEqual(dm.outcome(x, 1000, 1), (1, 1300))

    def test_nan_start(self):
        x = np.full(2000, BASE)
        x[1000] = np.nan
        self.assertEqual(dm.outcome(x, 1000, 1), (0, None))


class TestMemoryState(unittest.TestCase):
    def test_states(self):
        self.assertEqual(dm.memory_state(2, 2)[1], "too_little")
        q, s = dm.memory_state(3, 3)
        self.assertAlmostEqual(q, 5 / 7)
        self.assertEqual(s, "follow")
        self.assertEqual(dm.memory_state(3, 2)[1], "undecided")
        self.assertEqual(dm.memory_state(3, 0)[1], "fade")
        self.assertEqual(dm.memory_state(4, 1)[1], "fade")         # 3/8 = 0.375
        self.assertEqual(dm.memory_state(5, 3)[1], "undecided")    # 5/9
        self.assertEqual(dm.memory_state(4, 3)[1], "follow")       # 5/8 = 0.625
        self.assertEqual(dm.memory_state(6, 2)[1], "fade")         # 4/10 = 0.40 (bound included)


class TestDayEvents(unittest.TestCase):
    def test_follow_after_pushes_that_went_on(self):
        x = build([(400 + 600 * k, 1, 20) for k in range(5)])
        E = dm.day_events(x)
        self.assertEqual(len(E), 5)
        self.assertTrue((E["outcome"] == 1).all())
        self.assertEqual(list(E["state"][:3]), ["too_little"] * 3)
        self.assertEqual(E["state"].iloc[3], "follow")
        self.assertEqual(int(E["call"].iloc[4]), 1)
        self.assertEqual((int(E["n"].iloc[4]), int(E["f"].iloc[4])), (4, 4))

    def test_fade_after_pushes_that_came_back(self):
        x = build([(400 + 600 * k, 1, -40) for k in range(5)])
        E = dm.day_events(x)
        E = E[E["dir"] == 1].reset_index(drop=True)
        self.assertTrue((E["outcome"] == -1).all())
        self.assertEqual(E["state"].iloc[4], "fade")
        self.assertEqual(int(E["call"].iloc[4]), -1)

    def test_directions_have_separate_memory(self):
        x = build([(400 + 600 * k, 1, 20) for k in range(4)] + [(2800, -1, 20)])
        E = dm.day_events(x)
        last = E.iloc[-1]
        self.assertEqual(int(last["dir"]), -1)
        self.assertEqual(last["state"], "too_little")
        self.assertEqual(int(last["call"]), 0)

    def test_memory_keeps_last_eight(self):
        pushes = [(400 + 600 * k, 1, -40) for k in range(5)] + [(3400 + 600 * k, 1, 20) for k in range(9)]
        E = dm.day_events(build(pushes))
        last = E[E["dir"] == 1].iloc[-1]
        self.assertEqual((int(last["n"]), int(last["f"])), (8, 8))
        self.assertEqual(last["state"], "follow")

    def test_no_call_before_0920(self):
        x = build([(60 + 300 * k, 1, 20) for k in range(1)] + [(400 + 600 * k, 1, 20) for k in range(4)])
        E = dm.day_events(x)
        self.assertTrue((E.loc[E["i"] < dm.FIRST_CALL_S, "call"] == 0).all())

    def test_call_is_causal(self):
        rng = np.random.default_rng(3)
        x = BASE + np.cumsum(rng.normal(0, 1.2, N))
        E = dm.day_events(x)
        self.assertGreater(len(E), 5)
        for k in range(0, len(E), max(1, len(E) // 6)):
            e = int(E["i"].iloc[k])
            y = x.copy()
            y[e + 1:] = BASE + np.cumsum(rng.normal(0, 3.0, N - e - 1))
            F = dm.day_events(y)
            F = F[F["i"] <= e].reset_index(drop=True)
            G = E[E["i"] <= e].reset_index(drop=True)
            pd.testing.assert_series_equal(F["call"], G["call"])
            pd.testing.assert_series_equal(F["state"], G["state"])


def frame(rows):
    E = pd.DataFrame(rows)
    for c, v in (("decision", True), ("bucket", "09:45-11:30"), ("expiry_day", False), ("dir", 1),
                 ("state", "follow"), ("cls_index", "none")):
        if c not in E:
            E[c] = v
    return E


class TestEvaluate(unittest.TestCase):
    def rows(self, n_days, per_day, ce, pe, call=1):
        return [{"day": f"2026-12-{10 + d:02d}", "i": 1000 + 400 * k, "call": call, "ce_net": ce, "pe_net": pe}
                for d in range(n_days) for k in range(per_day)]

    def test_edge_and_skips(self):
        rows = self.rows(2, 3, 5.0, -3.0)
        rows.append({"day": "2026-12-10", "i": 9000, "call": 1, "ce_net": np.nan, "pe_net": 1.0})
        rows.append({"day": "2026-12-10", "i": 9500, "call": 0, "ce_net": 9.0, "pe_net": 1.0})
        ev = dm.evaluate(frame(rows), n_boot=200)
        pr = ev["primary"]
        self.assertEqual((ev["calls"], pr["trades"], ev["calls_without_nets"]), (7, 6, 1))
        self.assertAlmostEqual(pr["mean_net"], 5.0)
        self.assertAlmostEqual(pr["mean_edge"], 4.0)
        self.assertAlmostEqual(ev["same_events"]["RANDOM"]["net"]["mean_net"], 1.0)
        self.assertAlmostEqual(ev["same_events"]["PERFECT"]["net"]["mean_net"], 5.0)
        self.assertAlmostEqual(ev["same_events"]["ALWAYS_FADE"]["net"]["mean_net"], -3.0)

    def test_down_call_uses_pe(self):
        ev = dm.evaluate(frame(self.rows(2, 2, 5.0, -3.0, call=-1)), n_boot=200)
        self.assertAlmostEqual(ev["primary"]["mean_net"], -3.0)
        self.assertAlmostEqual(ev["primary"]["mean_edge"], -4.0)

    def test_off_decision_rows_and_early_rows_never_trade(self):
        rows = self.rows(1, 2, 5.0, -3.0)
        rows.append({"day": "2026-12-10", "i": 200, "call": 1, "ce_net": 5.0, "pe_net": -3.0})
        rows.append({"day": "2026-12-10", "i": 7000, "call": 1, "ce_net": 5.0, "pe_net": -3.0, "decision": False})
        E = frame(rows)
        E["decision"] = E["decision"].ne(False)
        self.assertEqual(dm.evaluate(E, n_boot=200)["primary"]["trades"], 2)

    def test_accuracy_on_clean_rows_only(self):
        rows = [{"day": "2026-12-10", "i": 1000, "call": 1, "ce_net": 1.0, "pe_net": 0.0, "cls_index": "clean_up"},
                {"day": "2026-12-10", "i": 1400, "call": -1, "ce_net": 1.0, "pe_net": 0.0, "cls_index": "clean_up"},
                {"day": "2026-12-11", "i": 1000, "call": -1, "ce_net": 1.0, "pe_net": 0.0, "cls_index": "clean_down"},
                {"day": "2026-12-11", "i": 1400, "call": 1, "ce_net": 1.0, "pe_net": 0.0, "cls_index": "two_sided"}]
        acc = dm.evaluate(frame(rows), n_boot=200)["accuracy_clean_called"]
        self.assertEqual(acc["n"], 3)
        self.assertAlmostEqual(acc["accuracy"], 2 / 3)

    def test_verdicts(self):
        good = dm.evaluate(frame(self.rows(10, 7, 5.0, -3.0)), n_boot=200)
        self.assertEqual(dm.look_verdict(10, good)[0], "PASS")
        few = dm.evaluate(frame(self.rows(10, 5, 5.0, -3.0)), n_boot=200)
        self.assertEqual(dm.look_verdict(10, few)[0], "CONTINUE")
        self.assertEqual(dm.look_verdict(20, few)[0], "TOO_FEW")
        bad = dm.evaluate(frame(self.rows(20, 4, -3.0, 5.0)), n_boot=200)
        self.assertEqual(dm.look_verdict(20, bad)[0], "FAIL")
        # positive edge but a losing side: mean net must be > 0 too
        cheap = dm.evaluate(frame(self.rows(10, 7, -1.0, -5.0)), n_boot=200)
        v, checks = dm.look_verdict(20, cheap)
        self.assertEqual(v, "FAIL")
        self.assertFalse(checks["mean_net_above_0"])
        self.assertTrue(checks["edge_0.625pct_point_above_0"])

    def test_halves_must_both_be_positive(self):
        rows = self.rows(5, 7, 5.0, -3.0) + [
            {"day": f"2026-12-{20 + d:02d}", "i": 1000 + 400 * k, "call": 1, "ce_net": -1.0, "pe_net": 1.0}
            for d in range(5) for k in range(7)]
        ev = dm.evaluate(frame(rows), n_boot=200)
        v, checks = dm.look_verdict(10, ev)
        self.assertFalse(checks["edge_above_0_in_both_halves"])
        self.assertEqual(v, "CONTINUE")


class TestScore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.out, self.rep = root / "out", root / "rep"
        self.guard = root / "other_model.pkl"
        self.guard.write_bytes(b"frozen")
        self.days = [f"2026-12-{9 + k:02d}" for k in range(11)]
        x = build([(400 + 600 * k, 1, 20) for k in range(12)])
        E = dm.day_events(x)
        nets = {int(i): ((5.0, -3.0) if c > 0 else (-3.0, 5.0)) for i, c in zip(E["i"], E["call"]) if c != 0}
        self.x, self.T, self.calls = x, table_for(x, nets), len(nets)

    def tearDown(self):
        self.tmp.cleanup()

    def fake_session(self, day, flow_dir=None, out_dir=None):
        share = 0.5 if day == "2026-12-10" else 0.9
        return self.x, self.T, {"day": day, "expiry_day": False, "labelled_share": share,
                                "counted": share >= dm.COUNT_MIN_SHARE}

    def run_score(self):
        with mock.patch.object(dm, "test_days", return_value=self.days), \
                mock.patch.object(dm, "session_data", side_effect=self.fake_session):
            return dm.score(out_dir=self.out, report_dir=self.rep, n_boot=200, files=[self.guard])

    def test_counted_sessions_and_look_written_once(self):
        self.assertGreaterEqual(self.calls, 6)
        rep = self.run_score()
        self.assertEqual(len(rep["counted_sessions"]), 10)
        self.assertEqual(rep["partial_sessions"], ["2026-12-10"])
        self.assertEqual(rep["looks"], {"10": "PASS"})
        self.assertEqual(rep["status"], "PASS")
        self.assertTrue(rep["fingerprints_unchanged"])
        look = self.rep / "look10_report.json"
        first = look.read_text(encoding="utf-8")
        self.assertEqual(json.loads(first)["verdict"], "PASS")
        self.assertEqual(json.loads(first)["primary"]["trades"], 10 * self.calls)
        rep2 = self.run_score()
        self.assertEqual(look.read_text(encoding="utf-8"), first)
        self.assertEqual(rep2["looks"], {"10": "PASS"})
        self.assertTrue((self.out / "running.json").exists())
        self.assertFalse((self.rep / "look20_report.json").exists())

    def test_no_sessions(self):
        with mock.patch.object(dm, "test_days", return_value=[]):
            rep = dm.score(out_dir=self.out, report_dir=self.rep, n_boot=200, files=[self.guard])
        self.assertEqual(rep["status"], "RUNNING")
        self.assertEqual(rep["looks"], {})


class TestCountsAndCli(unittest.TestCase):
    def test_counts_use_index_only(self):
        x = build([(400 + 600 * k, 1, 20) for k in range(5)])
        with mock.patch.object(dm, "session_index", return_value=x) as si, \
                mock.patch.object(dm, "session_data") as sd:
            res = dm.counts(days=("2026-11-25",))
        self.assertEqual(res["2026-11-25"], {"events": 5, "events_with_outcome": 5, "calls": 2})
        self.assertEqual(set(res["2026-11-25"]), {"events", "events_with_outcome", "calls"})
        si.assert_called_once()
        sd.assert_not_called()

    def test_refuses_in_market_hours(self):
        with mock.patch.object(dm, "_market_hours", return_value=True):
            self.assertEqual(dm.main(["x", "score"]), 2)
            self.assertEqual(dm.main(["x", "counts"]), 2)


class TestIsolation(unittest.TestCase):
    def test_nothing_imports_it(self):
        root = Path(dm.__file__).resolve().parent
        pat = re.compile(r"\bday_memory\b")
        users = [p.name for p in root.glob("*.py") if p.name != "day_memory.py" and pat.search(p.read_text("utf-8"))]
        # Part AI imports the rule read-only (06b1d76); the live P2 practice display imports it read-only (10 Dec 2026)
        self.assertEqual(users, ["history_bench.py", "scalp_engine.py"])

    def test_imports_only_part_z_and_config(self):
        src = Path(dm.__file__).read_text(encoding="utf-8")
        rel = set(re.findall(r"^from \.(\w*) import", src, re.M)) | set(re.findall(r"^from \. import (\w+)", src, re.M))
        self.assertEqual(rel - {""}, {"outcome_ledger", "config"})

    def test_fingerprints_cover_other_parts_not_its_own(self):
        with tempfile.TemporaryDirectory() as t:
            m = Path(t)
            (m / "frozen_part").mkdir()
            (m / "frozen_part" / "frozen_model.pkl").write_bytes(b"a")
            (m / "day_memory").mkdir()
            (m / "day_memory" / "look10_report.json").write_text("{}")
            (m / "top.json").write_text("{}")
            names = {p.name for p in dm.fingerprint_files(m)}
        self.assertIn("frozen_model.pkl", names)
        self.assertIn("top.json", names)
        self.assertNotIn("look10_report.json", names)

    def test_writes_only_its_own_folders(self):
        self.assertEqual(dm.OUT_DIR.name, "day_memory")
        self.assertEqual(dm.REPORT_DIR.name, "day_memory")


if __name__ == "__main__":
    unittest.main()
