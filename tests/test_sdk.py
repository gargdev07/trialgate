"""The SDK preserves native reports while requiring trusted pins for a passing gate."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from examples import closure_demo, forecast_demo, numeric_demo, outcome_demo, stress_demo
from trialgate import assess, lock, sdk
from trialgate.integrations import log_mlflow, sklearn_predictions, tracker_tags

DATA = Path(__file__).resolve().parents[1] / "examples"


def example(name):
    return (DATA / name).read_text(encoding="utf8")


class SDK(unittest.TestCase):
    def test_native_equivalence(self):
        policy = json.loads(example("original.json"))
        scores = example("original.csv")
        result = sdk.paired(policy, scores, expect_policy=sdk.paired_pin(policy))
        self.assertEqual(result.report, assess(lock(policy), scores))
        self.assertEqual(result.gate, "FAIL")
        self.assertEqual(sdk.replay(result.report, expect_bundle=result.sha256).gate, "FAIL")
        policy.clear()
        result.report["decision"]["eligible"] = True
        self.assertFalse(result.report["decision"]["eligible"])
        with self.assertRaises(sdk.GateError):
            result.require_pass()
        with self.assertRaises(TypeError):
            bool(result)

    def test_target_lock(self):
        policy = example("mae.json")
        targets = example("targets.csv")
        args = dict(targets=targets, predictions=example("predictions.csv"))
        untrusted = sdk.paired(policy, **args)
        self.assertEqual(untrusted.status, "VERIFIED")
        self.assertEqual(untrusted.gate, "UNKNOWN")
        trusted = sdk.paired(policy, expect_policy=sdk.paired_pin(policy, targets), **args)
        trusted.require_pass()
        self.assertEqual(sdk.replay(trusted.report).gate, "UNKNOWN")
        self.assertEqual(trusted.sha256, untrusted.sha256)
        self.assertNotIn("predictions", repr(trusted))
        with self.assertRaises(sdk.InputError):
            sdk.paired(policy, expect_policy=sdk.fingerprint(policy), **args)
        with self.assertRaises(sdk.InputError):
            sdk.paired(policy, targets=targets)

    def test_invalid_documents(self):
        for doc in ("[]", '{"a": 1,"a":2}', '{"bad": NaN}'):
            with self.assertRaises(sdk.InputError):
                sdk.fingerprint(doc)
        self.assertEqual(sdk.fingerprint('{"a":2,"b":1}'), sdk.fingerprint({"b": 1, "a": 2}))

    def test_other_families(self):
        p, a, f = forecast_demo.temporal()
        self.assertEqual(sdk.forecast(p, a, f).gate, "UNKNOWN")
        sdk.forecast(p, a, f, expect_policy=sdk.fingerprint(p)).require_pass()
        p, e, c = outcome_demo.generate()
        self.assertEqual(sdk.outcome(p, e, c).gate, "UNKNOWN")
        sdk.outcome(p, e, c, expect_policy=sdk.fingerprint(p), expect_checks=sdk.fingerprint(c)).require_pass()
        suite, runs = closure_demo.calibration()
        sdk.calibrate(suite, runs, expect_suite=sdk.fingerprint(suite),
                      expect_runs=sdk.fingerprint(runs)).require_pass()

    def test_numeric_and_inspection(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "trace"
            pin = numeric_demo.generate(folder)
            def read(name):
                return (folder/name).read_text(encoding="utf8")
            p, ref = read("policy.json"), read("reference.json")
            self.assertEqual(sdk.numeric(p, ref, read("correct.json")).gate, "UNKNOWN")
            sdk.numeric(p, ref, read("correct.json"), expect_policy=pin).require_pass()
            self.assertEqual(sdk.numeric(p, ref, read("faulty.json"), expect_policy=pin).gate, "FAIL")
            folder = Path(tmp) / "stress"
            stress_demo.generate(folder)
            result = sdk.inspect(example("diagnostics.json"), read("cases.csv"), read("predictions.csv"))
            self.assertEqual((result.status, result.gate), ("REVIEW", "ADVISORY"))

    def test_tracker(self):
        result = sdk.paired(example("original.json"), example("original.csv"))
        client = Mock()
        log_mlflow(result, client=client, run_id="existing")
        self.assertEqual(client.set_tag.call_count, 4)
        self.assertEqual(set(tracker_tags(result).values()), {"paired", "FAILED", "FAIL", result.sha256})
        client.set_tag.side_effect = OSError("tracking offline")
        with self.assertRaises(OSError):
            log_mlflow(result, client=client, run_id="existing")
        self.assertEqual(result.gate, "FAIL")


class RegressionAdapter(unittest.TestCase):
    def setUp(self):
        self.targets = "task,unit,sample,target\nt,u,a,1\nt,u,b,-2\n"
        self.keys = [("t", "u", "b"), ("t", "u", "a")]

    def predict(self, values):
        return sklearn_predictions(self.targets, self.keys, [[1], [2]],
                                   Mock(predict=lambda x: [0, 2]), Mock(predict=lambda x: values))

    def test_reordered_ids(self):
        rows = list(csv.DictReader(io.StringIO(self.predict([-1.5, 1e-7]))))
        self.assertEqual(rows[0]["target"], "-2")
        self.assertEqual(rows[1]["candidate"], "0.0000001")

    def test_wrong_predictions(self):
        for values in ([0], [0, 1, 2], [float("inf"), 1], [[1], [2]], [True, False], [1e-30, 1]):
            with self.assertRaises(sdk.InputError):
                self.predict(values)
        self.keys[0] = self.keys[1]
        with self.assertRaises(sdk.InputError):
            self.predict([0, 1])
