"""Part BE (AE-money) on synthetic data only: the pipeline selection matches direction_engine.pipeline, nets are
restated at the dated charges, the look rule (>= 100 trades and bootstrap 2.5 % > 0; FAIL only at look 30), the
pre-registered constants, folder isolation and the market-hours refusal."""
import unittest
from datetime import datetime
from unittest import mock

import numpy as np
import pandas as pd

from ml_pipeline import ae_money as am
from ml_pipeline import costs
from ml_pipeline import direction_engine as de
from ml_pipeline import lgb_shadow as ls
from ml_pipeline import orderflow_features as of


def _frame(n_days=3, per_day=400, seed=0):
    rng = np.random.default_rng(seed)
    parts = []
    for k in range(n_days):
        d = f"2026-12-{15 + k:02d}"
        i = np.arange(per_day) * 5 + 300
        ce_e, pe_e = rng.uniform(80, 200, per_day), rng.uniform(80, 200, per_day)
        ce_s, pe_s = np.maximum(ce_e + rng.normal(0, 10, per_day), 0.05), np.maximum(pe_e + rng.normal(0, 10, per_day), 0.05)
        parts.append(pd.DataFrame({
            "day": d, "i": i, "rv_high": rng.random(per_day) < 0.3, "clean": rng.random(per_day) < 0.3,
            "ce_entry": ce_e, "pe_entry": pe_e,
            "ce_net": ce_s - ce_e - of.charges_per_unit(ce_e, ce_s), "pe_net": pe_s - pe_e - of.charges_per_unit(pe_e, pe_s)}))
    return pd.concat(parts, ignore_index=True)


class TestAeMoney(unittest.TestCase):
    def test_constants_fixed_by_registration(self):
        self.assertEqual(am.FIRST_DAY, "2026-12-15")
        self.assertEqual(am.LOOKS, (10, 20, 30))
        self.assertEqual(am.MIN_TRADES, 100)
        self.assertEqual((am.MARGIN, am.SPACING_S), (0.05, 300))
        self.assertEqual((am.N_BOOT, am.SEED), (2000, 7))

    def test_selection_matches_direction_engine(self):
        D = _frame()
        p = np.random.default_rng(3).uniform(0.3, 0.7, len(D))
        T = am.select_trades(D, p)
        ref = de.pipeline(D.assign(mom60=0.0), p)
        self.assertEqual(len(T), ref["trades"])
        days = T["day"].to_numpy()
        for d in np.unique(days):                       # spacing >= 300 s within a day
            self.assertTrue((np.diff(T.loc[T["day"] == d, "i"].to_numpy()) >= 300).all())
        self.assertTrue((np.abs(T["p"] - 0.5) >= 0.05).all())
        self.assertTrue(((T["p"] > 0.5) == (T["side"] == "CE")).all())

    def test_restated_nets_cost_more_by_stt_difference(self):
        D = _frame()
        T = am.restated_nets(am.select_trades(D, np.random.default_rng(4).uniform(0.3, 0.7, len(D))))
        exitp = np.where(T["side"] == "CE", costs.exit_from_legacy_net(T["ce_entry"], T["ce_net"]),
                         costs.exit_from_legacy_net(T["pe_entry"], T["pe_net"]))
        self.assertTrue(np.allclose(T["net_legacy"] - T["net"], 0.0005 * exitp, atol=1e-9))

    def test_look_rule(self):
        ev = lambda n, lo: {"primary": {"n": n, "ci95": [lo, None]}}
        self.assertEqual(am.look_verdict(10, ev(120, 0.1))[0], "PASS")
        self.assertEqual(am.look_verdict(10, ev(99, 0.5))[0], "CONTINUE")
        self.assertEqual(am.look_verdict(20, ev(150, -0.1))[0], "CONTINUE")
        self.assertEqual(am.look_verdict(30, ev(150, 0.0))[0], "FAIL")      # strictly above 0
        self.assertEqual(am.look_verdict(30, ev(150, None))[0], "FAIL")

    def test_evaluate_runs(self):
        D = _frame()
        T = am.restated_nets(am.select_trades(D, np.random.default_rng(5).uniform(0.3, 0.7, len(D))))
        ev = am.evaluate(T, D[D["rv_high"]])
        self.assertEqual(ev["primary"]["n"], int(np.isfinite(T["net"]).sum()))
        self.assertIn("ALWAYS_CE", ev["description"])

    def test_isolation(self):
        for p in (am.OUT_DIR, am.REPORT_DIR):
            self.assertNotEqual(p.resolve(), ls.OUT_DIR.resolve())
            self.assertNotEqual(p.resolve(), ls.MODEL_DIR.resolve())

    def test_refuses_in_market_hours(self):
        with mock.patch.object(am, "datetime") as dt:
            dt.now.return_value = datetime(2026, 12, 15, 11, 0)
            with mock.patch.object(am, "score") as sc:
                self.assertEqual(am.main(["x", "score"]), 2)
                sc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
