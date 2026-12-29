"""Differential checks against the original fraction-based rescorer."""
import json
import random
import tempfile
import unittest
from pathlib import Path

from trialgate import ci, sdk, streaming
from trialgate.__main__ import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class Streaming(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.left, self.right = self.root / "targets.csv", self.root / "predictions.csv"
        self.policy = json.loads((EXAMPLES / "mae.json").read_text())
        self.targets = (EXAMPLES / self.left.name).read_text()
        self.predictions = (EXAMPLES / self.right.name).read_text()
        self.pin = sdk.paired_pin(self.policy, self.targets)
        self.write(self.targets, self.predictions)

    def write(self, targets, predictions):
        self.left.write_bytes(targets.encode())
        self.right.write_bytes(predictions.encode())

    def check(self, **options):
        return streaming.paired(self.policy, self.left, self.right, expect_policy=self.pin, **options)

    def test_exact(self):
        rng = random.Random(7)
        for metric in ("mae", "mse"):
            self.policy["metric"] = metric
            for digits in (0, 3, 13, 20):
                targets = ["task,unit,sample,target"]
                predictions = [targets[0] + ",baseline,candidate"]
                for unit in "ab":
                    for i in range(51):
                        values = [str(rng.randrange(-9, 9)) + ("." + "5"*digits if digits else "")
                                  for _ in range(3)]
                        targets.append(f"forecast,{unit},{i:02},{values[0]}")
                        predictions.append(",".join([targets[-1], *values[1:]]))
                left, right = ("\r\n".join(rows) for rows in (targets, predictions))
                self.write(left, right)
                self.pin = sdk.paired_pin(self.policy, left)
                self.assertEqual(streaming.paired_pin(self.policy, self.left), self.pin)
                expected = sdk.paired(self.policy, targets=left, predictions=right, expect_policy=self.pin)
                actual = self.check()
                self.assertEqual(expected.gate, actual.gate)
                for key in ("scores", "decision"):
                    self.assertEqual(expected.report[key], actual.report[key])

    def test_integrity(self):
        report = self.check().sha256
        self.assertEqual(self.check(expect_report=report).gate, "PASS")
        for bad in ("", self.predictions[:-6], self.predictions + self.predictions,
                    self.predictions.replace("a,x", "a,y"), self.predictions.replace("10,", "11,"),
                    self.predictions.replace("12,", "NaN,"), self.predictions + "0"*4097):
            self.write(self.targets, bad)
            with self.assertRaises(sdk.InputError):
                self.check()
        self.write(self.targets, self.predictions.replace("12,11", "12,999"))
        self.assertEqual(self.check().gate, "FAIL")
        with self.assertRaises(sdk.InputError):
            self.check(expect_report=report)
        self.write(self.targets.replace("10", "10.0"), self.predictions)
        with self.assertRaises(sdk.InputError):
            self.check()

    def test_target_coverage(self):
        rows = self.targets.splitlines()
        for bad in (rows[:3], rows + rows[1:], [rows[0], *reversed(rows[1:])], [], rows + ["x"*5000]):
            self.write("\n".join(bad), self.predictions)
            with self.assertRaises(sdk.InputError):
                streaming.paired_pin(self.policy, self.left)

    def test_cli_never_materializes_targets(self):
        from unittest.mock import patch

        policy = self.root / "mae.json"
        policy.write_text(json.dumps(self.policy))
        args = ["stream", str(policy), str(self.left)]
        with patch("trialgate.__main__.read", side_effect=AssertionError("bounded reader invoked")):
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args + [str(self.right), "--expect-policy", self.pin]), 0)

    def test_cli_and_plan(self):
        plan = json.loads((EXAMPLES / "ci.json").read_text())
        check = plan["checks"]["forecast-errors"]
        check["kind"] = "stream"
        path = self.root / "plan.json"
        policy = self.root / "mae.json"
        policy.write_text(json.dumps(self.policy))
        path.write_text(json.dumps(plan))
        self.assertEqual(ci.audit(path, sdk.fingerprint(plan))["gate"], "PASS")
        check["pins"]["report"] = "1a9e1bc21ca305758fbfae4b525b5edf339f9cc43e0a090d2340fc52372fcc77"
        path.write_text(json.dumps(plan))
        self.assertEqual(ci.audit(path, sdk.fingerprint(plan))["gate"], "PASS")
        check["pins"]["report"] = "0" * 64
        path.write_text(json.dumps(plan))
        self.assertEqual(ci.audit(path, sdk.fingerprint(plan))["gate"], "ERROR")
        check["pins"].pop("report")
        check["inputs"]["targets"] = "../targets.csv"
        path.write_text(json.dumps(plan))
        self.assertEqual(ci.audit(path, sdk.fingerprint(plan))["gate"], "ERROR")
        args = ["stream", str(policy), str(self.left)]
        self.assertEqual(main(args), 0)
        args.append(str(self.right))
        self.assertEqual(main(args), 3)
        dest = self.root / "review.json"
        args.extend(["--expect-policy", self.pin, "-o", str(dest)])
        self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(dest.read_text()), self.check().report)
        self.assertEqual(main(args), 3)
