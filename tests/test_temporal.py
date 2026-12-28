"""Temporal ordering, state lineage, imputation and evidence scope."""
import json
import unittest

from examples.forecast_demo import temporal, stamp
from tests.test_forecast import run
from trialgate.core import digest
from trialgate.forecast import replay


def witness(policy, actuals, forecasts):
    return dict(mode=policy["mode"], verifier="reviewer", policy_sha256=digest(policy),
                actuals_sha256=digest(actuals), predictions_sha256=digest(forecasts),
                events={k: dict(sealed=policy["samples"][k]["origin"], deployment="service")
                        for k in actuals})


def audited(p, a, f, receipt):
    return run(p, a, f, receipt=json.dumps(receipt), expect_receipt=digest(receipt))


class Temporal(unittest.TestCase):
    def setUp(self):
        self.p, self.a, self.f = temporal()
        self.row = self.f["model"]["rows"]["h1"]
        self.feature = self.row["features"]["reading"]
        self.design = self.p["designs"]["model"]

    def result(self):
        return run(self.p, self.a, self.f)

    def unresolved(self, reason):
        result = self.result()
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertFalse(result["eligible"])
        self.assertFalse(result["comparisons"])
        self.assertIn(reason, result["temporal"]["unresolved"]["model"]["h1"])

    def test_replay_and_history(self):
        for mode in ("historical_backtest", "retrospective_replay"):
            self.p["mode"] = mode
            result = self.result()
            self.assertEqual(result["evidence"], mode)
            self.assertTrue(result["eligible"])
            self.assertEqual(result, replay(*map(json.dumps, (self.p, self.a, self.f, result)),
                                            expect_policy=digest(self.p)))
            with self.assertRaises(ValueError):
                audited(self.p, self.a, self.f, witness(self.p, self.a, self.f))

    def test_future_and_missing_evidence(self):
        for record, field, reason in (
            (self.row, "issued", "late_prediction"),
            (self.feature, "available", "reading/future_feature"),
            (self.row["state"], "training_cutoff", "future_training"),
        ):
            original = record[field]
            record[field] = stamp(2)
            self.unresolved(reason)
            del record[field]
            self.unresolved(reason.split("future")[0] + "missing_or_invalid_" + field
                            if reason.startswith("reading/") else "missing_or_invalid_" + field)
            record[field] = original
        self.a["h1"]["observed"] = stamp(1)
        self.unresolved("premature_actual")
        del self.a["h1"]["observed"]
        self.unresolved("missing_or_invalid_observed")

    def test_fitted_transform(self):
        self.feature["operation"] = "standardize"
        self.design["features"]["reading"]["operation"] = "standardize"
        self.unresolved("reading/missing_fit_cutoff")
        self.feature["fitted_through"] = stamp(3)
        self.unresolved("reading/future_transform")
        del self.row["features"]
        self.unresolved("feature_inventory")

    def test_zero_is_not_a_missing_value(self):
        self.feature.update(source=None, used="0")
        self.unresolved("reading/undeclared_replacement")
        self.design["features"]["reading"]["replacement"] = "0"
        result = self.result()
        self.assertTrue(result["eligible"])
        counts = result["temporal"]["arms"]["model"]
        self.assertEqual([counts[k] for k in ("missing", "zero_fills", "imputed")], [1, 1, 1])
        self.feature["source"] = "0"
        self.assertEqual(self.result()["temporal"]["arms"]["model"]["zero_fills"], 0)
        self.feature["source"] = "2"
        self.unresolved("reading/raw_value_changed")

    def test_training_identity(self):
        self.row["state"]["observations"] = {"h2": stamp(0)}
        self.unresolved("inconsistent_training_release")
        self.row["state"]["observations"] = {"h2": stamp(3)}
        self.unresolved("training_after_cutoff")
        del self.row["state"]
        self.unresolved("missing_state")

    def test_rolling_exposure_and_lineage(self):
        self.design["learning"] = "persistent"
        self.assertEqual(self.result()["status"], "UNKNOWN")
        previous = None
        for row in self.f["model"]["rows"].values():
            state = row["state"]
            state.update(parent=previous, observations={"first": stamp(0)})
            previous = state["sha256"]
        result = self.result()
        self.assertTrue(result["eligible"])
        counts = result["temporal"]["arms"]["model"]
        self.assertEqual(counts["overlapping_windows"], 2)
        self.assertEqual(counts["repeated_observations"], 2)
        self.design["learning"] = "cold"
        self.assertFalse(self.result()["eligible"])

    def test_persistent_state_cannot_travel_backwards(self):
        self.design["learning"] = "persistent"
        previous = None
        for row in self.f["model"]["rows"].values():
            row["state"]["parent"] = previous
            previous = row["state"]["sha256"]
        second = self.f["model"]["rows"]["h2"]
        second["issued"] = stamp(0)
        second["state"]["training_cutoff"] = stamp(0)
        second["features"]["reading"]["available"] = stamp(0)
        self.assertEqual(self.result()["temporal"]["unresolved"]["model"]["h2"],
                         ["state_time_reversal"])

    def test_live_requires_external_evidence(self):
        for mode in ("prospective_shadow", "verified_live"):
            self.p["mode"] = mode
            self.assertEqual(self.result()["evidence"], "unresolved")
            rec = witness(self.p, self.a, self.f)
            result = audited(self.p, self.a, self.f, rec)
            self.assertEqual(result["evidence"], mode)
            self.assertTrue(result["eligible"])
            rec["events"]["h1"]["sealed"] = stamp(2)
            self.assertFalse(audited(self.p, self.a, self.f, rec)["eligible"])
            with self.assertRaises(ValueError):
                run(self.p, self.a, self.f, receipt=json.dumps(rec), expect_receipt="wrong")

    def test_live_receipt_binding(self):
        self.p["mode"] = "verified_live"
        for field in ("verifier", "policy_sha256", "predictions_sha256", "actuals_sha256", "mode"):
            rec = witness(self.p, self.a, self.f)
            rec[field] = self.p["executor"]
            self.assertEqual(audited(self.p, self.a, self.f, rec)["status"], "UNKNOWN")
        rec = witness(self.p, self.a, self.f)
        del rec["events"]["h1"]["deployment"]
        self.assertFalse(audited(self.p, self.a, self.f, rec)["eligible"])

    def test_brier_calibration(self):
        self.p["metric"] = "brier"
        self.p["baselines"] = dict(last="1", seasonal="1")
        for i, key in enumerate(self.a):
            self.a[key]["value"] = ["0", "1", "1"][i]
            for arm in self.f.values():
                arm["rows"][key]["value"] = ["0", "0.15", "1"][i]
        result = self.result()
        self.assertTrue(result["eligible"])
        bins = result["temporal"]["arms"]["model"]["calibration"]
        self.assertEqual(bins[1], dict(n=1, probability="3/20", frequency="1"))
        self.assertEqual(bins[-1]["n"], 1)
        self.assertIsNone(bins[2]["frequency"])
        self.assertEqual(result["estimates"]["model"]["score"], "0.240833333333")
        self.row["value"] = "1.1"
        with self.assertRaises(ValueError):
            self.result()

    def test_malformed_timestamp_and_policy(self):
        self.row["issued"] = "2024-02-30T00:00:00Z"
        self.unresolved("missing_or_invalid_issued")
        self.p["horizon"] = 1
        with self.assertRaises(ValueError):
            self.result()
