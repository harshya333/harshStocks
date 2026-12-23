"""Part AE (frozen LightGBM, forward shadow test) on synthetic data only: the freeze runs once and leaves Part AC's
caches and Part Z's tables untouched, a changed model file is refused, test sessions start on the pre-registered day,
Part Z labels are built in memory (nothing written into Part Z's folder), partial sessions are scored but not
counted, each look uses the first N counted sessions and is written once, the look rule, the CLI and isolation."""
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import direction_engine as de
from ml_pipeline import lgb_shadow as ls
from ml_pipeline import outcome_ledger as ol

try:                                            # discover -s tests puts tests/ on the path; -m tests.x does not
    from test_direction_engine import _ledger, _raw_day, _short_grid, _write_flow
except ImportError:                             # pragma: no cover
    from tests.test_direction_engine import _ledger, _raw_day, _short_grid, _write_flow

TRAIN = ("2026-12-01", "2026-12-02", "2026-12-03")
TEST = ("2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")


def _snapshot(paths):
    return {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime) for p in paths}


class World:
    """Synthetic training sessions (Part Z tables given) and test sessions (labels from Part Z's code)."""

    def __init__(self, tmp, partial=("2026-12-10",)):
        t = Path(tmp)
        self.flow, self.ledger, self.ac_cache = t / "flow", t / "ledger", t / "ac_cache"
        self.out, self.model, self.models = t / "out", t / "models" / "lgb_shadow", t / "models"
        for p in (self.flow, self.ledger, self.ac_cache):
            p.mkdir(parents=True)
        for k, d in enumerate(TRAIN):
            _write_flow(self.flow / f"{d}.csv.gz", _raw_day(d, side="CE" if k % 2 else "PE", seed=k))
            pd.to_pickle(_ledger(d, k), self.ledger / f"{d}.pkl")
        _write_flow(self.flow / "2026-12-08.csv.gz", _raw_day("2026-12-08", seed=50))      # never used
        for k, d in enumerate(TEST):
            raw = _raw_day(d, side="CE" if k % 2 else "PE", seed=10 + k, drift=0.25 if k % 2 else -0.25)
            if d in partial:                    # recorder stopped at 09:28: almost nothing labelled
                raw = raw[raw["ts"] < pd.Timestamp(f"{d} 09:28:00")]
            _write_flow(self.flow / f"{d}.csv.gz", raw)

    def freeze(self):
        return ls.freeze(self.model, self.flow, self.ledger, self.ac_cache)

    def score(self, n_boot=100):
        return ls.score(self.model, self.flow, self.ledger, self.out, n_boot=n_boot,
                        fingerprint_files=sorted(self.ledger.glob("*.pkl")), models_dir=self.models)


def _patches():
    return [mock.patch.object(de, "second_grid", _short_grid), mock.patch.object(ol, "second_grid", _short_grid),
            mock.patch.object(ls, "COUNT_MIN_SHARE", 0.40), mock.patch.object(ls, "LOOKS", (2, 3)),
            mock.patch.object(ls, "MIN_EPISODES", 1)]


class Shadow(unittest.TestCase):
    """One synthetic world, frozen once and scored twice (building it is the slow part)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._patches = _patches()
        for p in cls._patches:
            p.start()
        cls.w = World(cls._tmp.name)
        cls.inputs_before = _snapshot(sorted(cls.w.ledger.glob("*.pkl")) + sorted(cls.w.flow.glob("*.gz")))
        cls.man = cls.w.freeze()
        cls.frozen = _snapshot(sorted(cls.w.model.glob("*.pkl")))
        cls.rep = cls.w.score()
        cls.look2_mtime = (cls.w.model / "look2_report.json").stat().st_mtime
        cls.again = cls.w.score()

    @classmethod
    def tearDownClass(cls):
        for p in cls._patches:
            p.stop()
        cls._tmp.cleanup()

    def test_freeze_once_with_manifest_and_no_writes_elsewhere(self):
        self.assertEqual(self.man["train_sessions"], list(TRAIN))
        self.assertEqual(sorted(p.name for p in self.w.model.glob("*.pkl")) + [ls.MANIFEST_NAME],
                         sorted([ls.LGB_NAME, ls.ENGINE_NAME]) + [ls.MANIFEST_NAME])
        for name, h in self.man["sha256"].items():
            self.assertEqual(ls.sha256(self.w.model / name), h)
        self.assertEqual(list(self.w.ac_cache.iterdir()), [])                # Part AC's cache never written
        self.assertEqual(self.inputs_before,
                         _snapshot(sorted(self.w.ledger.glob("*.pkl")) + sorted(self.w.flow.glob("*.gz"))))
        with self.assertRaises(FileExistsError):
            self.w.freeze()

    def test_training_rows_are_clean_rows_of_the_training_sessions_only(self):
        D, used = ls.training_rows(self.w.flow, self.w.ledger, self.w.ac_cache, ("2026-12-01", "2026-12-09"))
        self.assertEqual(used, ["2026-12-01"])                               # no Part Z table for a test day
        self.assertTrue(D["cls_index"].isin(ol.CLEAN).all())
        self.assertEqual(list(self.w.ac_cache.iterdir()), [])

    def test_a_changed_model_file_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            md = Path(t) / "m"
            md.mkdir()
            for f in self.w.model.iterdir():
                (md / f.name).write_bytes(f.read_bytes())
            ls.load_frozen(md)                                                   # an exact copy loads
            with open(md / ls.LGB_NAME, "ab") as f:
                f.write(b"x")
            with self.assertRaises(RuntimeError):
                ls.load_frozen(md)

    def test_frozen_model_is_mirror_symmetric(self):
        lgb, eng, _ = ls.load_frozen(self.w.model)
        X = np.random.default_rng(3).normal(size=(50, len(de.INPUTS)))
        np.testing.assert_allclose(de.predict_lgb(lgb, -X), 1.0 - de.predict_lgb(lgb, X), atol=1e-12)
        np.testing.assert_allclose(de.predict_engine(eng, -X), 1.0 - de.predict_engine(eng, X), atol=1e-12)

    def test_sessions_labels_and_isolation(self):
        rep = self.rep
        self.assertEqual(rep["test_sessions_scored"], list(TEST))           # 8 Dec is not a test session
        self.assertEqual(rep["partial_sessions"], ["2026-12-10"])
        self.assertEqual(rep["counted_sessions"], ["2026-12-09", "2026-12-11", "2026-12-14"])
        self.assertTrue(rep["fingerprints_unchanged"])
        self.assertEqual(sorted(p.name for p in self.w.ledger.iterdir()), [f"{d}.pkl" for d in TRAIN])
        self.assertEqual(sorted(p.name for p in (self.w.out / "labels").iterdir()), [f"{d}.pkl" for d in TEST])
        self.assertEqual(self.frozen, _snapshot(sorted(self.w.model.glob("*.pkl"))))
        self.assertTrue((self.w.out / "running.json").exists())
        self.assertIn("running_counted", rep)
        self.assertEqual(set(rep["per_session"]), set(TEST))

    def test_looks_use_the_first_counted_sessions_and_are_written_once(self):
        look2 = json.loads((self.w.model / "look2_report.json").read_text(encoding="utf-8"))
        look3 = json.loads((self.w.model / "look3_report.json").read_text(encoding="utf-8"))
        self.assertEqual(look2["sessions"], ["2026-12-09", "2026-12-11"])
        self.assertEqual(look3["sessions"], ["2026-12-09", "2026-12-11", "2026-12-14"])
        self.assertIn(look2["verdict"], ("PASS", "CONTINUE"))
        self.assertIn(look3["verdict"], ("PASS", "FAIL"))
        self.assertEqual(look2["primary"]["rows"], "all clean decision rows")
        self.assertIn(self.rep["status"], ("PASS", "FAIL"))
        self.assertEqual(self.look2_mtime, (self.w.model / "look2_report.json").stat().st_mtime)
        self.assertEqual(self.again["looks"], self.rep["looks"])

    def test_no_look_before_enough_counted_sessions(self):
        with tempfile.TemporaryDirectory() as t:
            md = Path(t) / "m"
            md.mkdir()
            for name in (ls.LGB_NAME, ls.ENGINE_NAME, ls.MANIFEST_NAME):
                (md / name).write_bytes((self.w.model / name).read_bytes())
            with mock.patch.object(ls, "LOOKS", (5, 6)):
                rep = ls.score(md, self.w.flow, self.w.ledger, self.w.out, n_boot=50,
                               fingerprint_files=[], models_dir=Path(t))
        self.assertEqual(rep["looks"], {})
        self.assertEqual(rep["status"], "RUNNING")

    def test_score_needs_a_frozen_model(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(FileNotFoundError):
                ls.score(Path(t) / "none", self.w.flow, self.w.ledger, Path(t) / "out", n_boot=50,
                         fingerprint_files=[], models_dir=Path(t))


class LookRule(unittest.TestCase):
    def ev(self, episodes=80, acc=0.62, low=0.55, halves=(0.60, 0.63), pipe=1.5):
        return {"episodes": episodes, "primary": {"accuracy": acc, "ci95": [low, 0.7]},
                "halves": {"accuracy": list(halves)}, "pipeline_view": {"FROZEN_LGB": {"mean_net": pipe}}}

    def test_pass_continue_fail(self):
        self.assertEqual(ls.look_verdict(10, self.ev())[0], "PASS")
        for bad in (dict(episodes=59), dict(acc=0.579), dict(low=0.52), dict(halves=(0.54, 0.70)), dict(pipe=0.0),
                    dict(pipe=None), dict(acc=float("nan")), dict(halves=(None, 0.7))):
            self.assertEqual(ls.look_verdict(10, self.ev(**bad))[0], "CONTINUE", bad)
            self.assertEqual(ls.look_verdict(20, self.ev(**bad))[0], "FAIL", bad)

    def test_registered_constants(self):
        self.assertEqual(ls.FIRST_TEST_DAY, "2026-12-09")
        self.assertEqual(ls.TRAIN_DAYS, de.STAGE0_DAYS)
        self.assertEqual(ls.LOOKS, (10, 20))
        self.assertEqual((ls.MIN_EPISODES, ls.PASS_ACC, ls.PASS_LOW, ls.HALF_ACC), (60, 0.58, 0.52, 0.55))
        self.assertEqual((ls.PIPE_MARGIN, ls.PIPE_SPACING_S), (0.05, 300))
        self.assertEqual(ls.COUNT_MIN_SHARE, 0.75)


class Cli(unittest.TestCase):
    def test_refusals(self):
        class Day(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 11, 0)

        class Night(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 9, 21, 0)

        with mock.patch.object(ls, "datetime", Day), mock.patch.object(ls, "freeze") as fr, \
                mock.patch.object(ls, "score") as sc:
            self.assertEqual(ls.main(["x", "freeze"]), 2)
            self.assertEqual(ls.main(["x", "score"]), 2)
            fr.assert_not_called()
            sc.assert_not_called()
        with mock.patch.object(ls, "datetime", Night), mock.patch.object(ls, "freeze",
                                                                         side_effect=FileExistsError("x")):
            self.assertEqual(ls.main(["x", "freeze"]), 3)
        with mock.patch.object(ls, "datetime", Night), mock.patch.object(ls, "score",
                                                                         side_effect=FileNotFoundError("x")):
            self.assertEqual(ls.main(["x", "score"]), 4)
        with mock.patch.object(ls, "datetime", Night), mock.patch.object(ls, "score",
                                                                         side_effect=RuntimeError("changed")):
            self.assertEqual(ls.main(["x", "score"]), 5)


class Isolation(unittest.TestCase):
    def test_writes_only_its_folders(self):
        self.assertEqual(ls.OUT_DIR, ls.PROJECT_ROOT / "data" / "lgb_shadow")
        self.assertEqual(ls.MODEL_DIR, ls.MODELS_DIR / "lgb_shadow")

    def test_nothing_imports_it(self):
        root = Path(ls.__file__).resolve().parent.parent
        for f in list((root / "ml_pipeline").rglob("*.py")) + list(root.glob("*.py")):
            if f.name not in ("lgb_shadow.py", "ae_money.py"):   # Part BE (a93bba7): research-only reader
                self.assertNotIn("lgb_shadow", f.read_text(encoding="utf-8", errors="ignore"), str(f))

    def test_no_futures_in_the_code(self):
        src = Path(ls.__file__).read_text(encoding="utf-8")
        for bad in ("FU" + "T", "fut_", "VI" + "X"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
