"""Regression tests for split contamination and paired stress diagnostics."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from examples.stress_demo import generate
from trialgate.__main__ import main
from trialgate.diagnostics import inspect_splits
from trialgate.stress import half_resolution, paired_predictions


class Diagnostics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "fixture"
        generate(self.folder)
        self.cases = (self.folder / "cases.csv").read_text()
        self.outputs = (self.folder / "predictions.csv").read_text()
        self.config = Path(__file__).resolve().parents[1] / "examples" / "diagnostics.json"
        self.policy = self.config.read_text()

    def audit(self):
        return inspect_splits(self.cases, self.outputs, self.policy)

    def test_actual_degradation(self):
        report = self.audit()
        self.assertEqual(report["status"], "REVIEW")
        self.assertFalse(report["overlaps"])
        self.assertEqual(report["metadata"]["lift"], "1/2")
        self.assertEqual(report["overall"]["lost"], 6)
        self.assertEqual(report["overall"]["degraded"], "1/2")
        self.assertIn("high_accuracy", report["warnings"])

    def test_clean_control(self):
        self.cases = self.cases.replace("camB", "camA")
        self.outputs = self.outputs.replace("stripe,plain", "plain,plain")
        self.assertEqual(self.audit()["status"], "CLEAR")

    def test_four_overlap_checks(self):
        original = self.cases.splitlines()
        for index, key in enumerate(("sample", "entity", "group", "sha256"), 1):
            with self.subTest(key=key):
                lines = original.copy()
                row = lines[1].split(",")
                row[index] = lines[13].split(",")[index]
                lines[1] = ",".join(row)
                self.cases = "\n".join(lines)
                result = self.audit()
                self.assertEqual(result["status"], "OVERLAP")
                self.assertEqual(result["overlaps"], {key: [row[index]]})

    def test_unseen_metadata(self):
        self.cases = "\n".join(line.replace("cam", "other") if line.startswith("test,") else line
                               for line in self.cases.splitlines())
        report = self.audit()
        self.assertEqual(report["metadata"]["unseen"], 12)
        self.assertEqual(report["status"], "UNKNOWN")

    def test_no_test_label_training(self):
        self.cases = self.cases.replace("camA,stripe", "camA,plain", 6)
        self.assertEqual(self.audit()["metadata"]["accuracy"], "1/2")

    def test_subgroup_failure_hidden_by_recoveries(self):
        for sample in (15, 19, 23):
            self.outputs = self.outputs.replace(f"img{sample},stripe,plain",
                                                f"img{sample},plain,stripe")
        result = self.audit()
        self.assertEqual(result["overall"]["drop"], "0")
        self.assertEqual(result["overall"]["recovered"], 3)
        self.assertIn("accuracy_drop/site0", result["warnings"])
        self.assertIn("subgroup_gap", result["warnings"])
        self.assertNotIn("accuracy_drop", result["warnings"])

    def test_small_groups(self):
        self.policy = self.policy.replace('": 4', '": 7')
        self.assertEqual(self.audit()["status"], "UNKNOWN")

    def test_exact_threshold(self):
        self.policy = self.policy.replace("0.10", "0.50").replace("0.20", "0.50")
        self.assertEqual(self.audit()["warnings"], ["high_accuracy"])

    def test_incomplete_pairing(self):
        self.outputs = self.outputs.replace("img12", "img99")
        result = self.audit()
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["missing"], ["img12"])
        self.assertEqual(result["unexpected"], ["img99"])
        self.assertNotIn("overall", result)

    def test_duplicate(self):
        self.outputs += self.outputs.splitlines()[1] + "\n"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.audit()

    def test_malformed_inventory(self):
        self.cases = self.cases.replace("img1,", "img0,")
        with self.assertRaisesRegex(ValueError, "Repeated"):
            self.audit()

    def test_threshold_range(self):
        self.policy = self.policy.replace("0.99", "1.2")
        with self.assertRaises(ValueError):
            self.audit()

    def test_cli_preserves_existing_report(self):
        path = self.folder / "report.json"
        args = ["inspect", str(self.folder / "cases.csv"), str(self.folder / "predictions.csv"),
                str(self.config), "-o", str(path)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 1)
            self.assertEqual(main(args), 3)
        self.assertEqual(json.loads(path.read_text()), self.audit())


class Stress(unittest.TestCase):
    def test_half_resolution(self):
        image = [[0, 4, 8, 12], [4, 8, 12, 16]]
        self.assertEqual(half_resolution(image), [[4, 4, 12, 12]] * 2)

    def test_invalid_pixels(self):
        for image in ([], [[1]], [[0, 1], [1]], [[0, 0], [1, 256]]):
            with self.subTest(image=image), self.assertRaises(ValueError):
                half_resolution(image)

    def test_mutating_transform(self):
        images = {"a": [[1]]}

        def invert(image):
            image[0][0] = 0
            return image

        result = paired_predictions(images, lambda img: str(img[0][0]), invert)
        self.assertIn("a,1,0", result)
        self.assertEqual(images["a"], [[1]])
