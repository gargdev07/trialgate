"""A pinned plan is the trust boundary. No raw input reaches CI logs."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from examples import closure_demo, forecast_demo, numeric_demo, stress_demo
from trialgate import ci, sdk

ROOT = Path(__file__).resolve().parents[1]


class Integration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root/"job"
        self.folder.mkdir()
        for name in ("mae.json", "targets.csv", "predictions.csv"):
            shutil.copyfile(ROOT/"examples"/name, self.folder/name)
        self.plan = json.loads((ROOT/"examples/ci.json").read_text())
        self.checks = self.plan["checks"]
        self.check = self.checks["forecast-errors"]
        self.path = self.folder/"plan.json"

    def write(self):
        self.path.write_text(json.dumps(self.plan))
        return sdk.fingerprint(self.plan)

    def test_size_change_and_limit(self):
        from types import SimpleNamespace

        self.write()
        for invalid in (1, self.path.stat().st_size + 1, sdk.MAX_BYTES + 1):
            with patch.object(ci.os, "fstat", return_value=SimpleNamespace(st_size=invalid)):
                with self.assertRaises(ValueError):
                    ci.read_file(self.path)
        self.path.write_bytes(b"\xef\xbb\xbf{}")
        self.assertEqual(ci.read_file(self.path), "{}")

    def test_incomplete_publication(self):
        pin = self.write()
        target = self.root / "incomplete"
        with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(self.folder), GITHUB_OUTPUT=""):
            self.assertEqual(ci.run(self.path, pin, target, True), 3)
        self.assertFalse((target / "report.json").exists())

    def test_output_failures(self):
        pin = self.write()
        for error in (OSError(28, "No space"), PermissionError(), MemoryError()):
            with self.subTest(error=type(error)), patch.object(ci, "junit", side_effect=error):
                target = self.root / type(error).__name__
                self.assertEqual(ci.run(self.path, pin, target), 3)
                self.assertFalse((target / "report.json").exists())
        with patch.object(ci, "audit", side_effect=MemoryError()):
            self.assertEqual(ci.run(self.path, pin), 3)

    def test_private_review(self):
        from examples.review_runs import review

        pin = self.write()
        first = self.path, pin, ci.audit(self.path, pin)["sha256"]
        with self.assertRaises(ValueError):
            review(first, first, "forecast-errors")
        other = self.root / "other"
        shutil.copytree(self.folder, other)
        path = other / "plan.json"
        predictions = other / "predictions.csv"
        predictions.write_text(predictions.read_text().replace("10,12,11", "10,12,999"))
        second = path, pin, ci.audit(path, pin)["sha256"]
        self.assertEqual(review(first, second, "forecast-errors"), ("PASS", "FAIL"))
        with self.assertRaises(ValueError):
            review(first, (path, pin, first[2]), "forecast-errors")
        predictions.write_text("")
        with self.assertRaises(ValueError):
            review(first, (path, pin, ci.audit(path, pin)["sha256"]), "forecast-errors")

    def run_plan(self, pin=None, github=False, code=0):
        new_pin = self.write()
        stdout = io.StringIO()
        out = self.folder/"reports"
        with contextlib.redirect_stdout(stdout):
            status = ci.run(self.path, pin or new_pin, out, github)
        self.assertEqual(status, code, stdout.getvalue())
        self.log = stdout.getvalue()
        self.xml = ElementTree.parse(out/"junit.xml").getroot()
        self.summary = (out/"summary.md").read_text(encoding="utf8")
        return json.loads((out/"report.json").read_text())

    def test_github_summary_and_outputs(self):
        summary, outputs = self.root/"summary", self.root/"outputs"
        summary.write_text("prior\n")
        with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(outputs)):
            result = self.run_plan(github=True)
        self.assertEqual(result["gate"], "PASS")
        self.assertEqual(self.xml.get("tests"), "1")
        self.assertEqual(summary.read_text(encoding="utf8"), "prior\n"+self.summary)
        self.assertEqual(outputs.read_text(), "gate=PASS\nreport_sha256="+result["sha256"]+"\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ci.run(self.path, self.write(), self.folder/"reports"), 3)

    def test_rejected_plan_is_redacted(self):
        pin = self.write()
        self.checks["::error::SECRET"] = self.check
        result = self.run_plan(pin, code=3)
        self.assertNotIn("SECRET", self.summary+self.log+json.dumps(result))
        self.assertEqual(result["checks"]["plan"]["status"], "INVALID_PLAN")

    def test_redacted_file_errors_and_missing_pin(self):
        (self.folder/"predictions.csv").write_text("::error::SECRET")
        self.checks["missing"] = dict(self.check, pins={})
        result = self.run_plan(code=3)
        self.assertEqual(self.xml.get("errors"), "2")
        self.assertNotIn("SECRET", self.log+self.summary+json.dumps(result)+ElementTree.tostring(self.xml).decode())

    def test_pinned_failure_and_unknown(self):
        shutil.copyfile(ROOT/"examples/original.csv", self.folder/"scores.csv")
        policy = (ROOT/"examples/original.json").read_text()
        (self.folder/"policy.json").write_text(policy)
        self.checks["ordinary"] = dict(kind="paired", inputs=dict(policy="policy.json", scores="scores.csv"),
                                       pins=dict(policy=sdk.paired_pin(policy)))
        (self.folder/"short.csv").write_text("task,unit,arm,score\n")
        self.checks["missing"] = dict(self.checks["ordinary"], inputs=dict(policy="policy.json", scores="short.csv"))
        report = self.run_plan(code=1)
        self.assertEqual(report["checks"]["missing"]["gate"], "UNKNOWN")
        self.assertEqual(self.xml.get("tests"), "3")
        self.assertEqual(self.xml.get("errors"), "1")
        self.assertEqual(self.xml.get("failures"), "1")

    def test_diagnostics_alone_never_pass(self):
        self.checks.clear()
        stress_demo.generate(self.folder/"data")
        p = (ROOT/"examples/diagnostics.json").read_text()
        (self.folder/"inspect.json").write_text(p)
        self.checks["stress"] = dict(kind="inspect", pins=dict(policy=sdk.fingerprint(p)),
                                     inputs=dict(policy="inspect.json", inventory="data/cases.csv",
                                                 predictions="data/predictions.csv"))
        report = self.run_plan(code=2)
        self.assertEqual(report["gate"], "UNKNOWN")
        self.assertEqual(self.xml.get("skipped"), "1")
        self.assertEqual(self.xml.get("errors"), "1")

    def test_safe_paths_and_schema(self):
        for i, name in enumerate(("../outside", "/absolute", "C:/other", "a\\b", "")):
            self.checks[f"bad{i}"] = dict(self.check, inputs=dict(policy=name))
        self.checks["badkind"] = dict(self.check, kind="exec")
        self.checks["wrong"] = dict(self.check, options=dict(expect_policy=None))
        self.checks["badrole"] = dict(self.check, optional=True)
        self.assertEqual(self.run_plan(code=3)["gate"], "ERROR")
        self.assertEqual(self.xml.get("errors"), "8")

    def test_symlink_escape(self):
        outside = self.root/"outside"
        shutil.copyfile(self.folder/"mae.json", outside)
        try:
            (self.folder/"link").symlink_to(outside)
        except OSError:
            # Some Windows accounts cannot create symlinks. Simulate the resolved target.
            with patch.object(Path, "resolve", return_value=outside):
                with self.assertRaises(ValueError):
                    ci.load_input(self.folder, "link")
            return
        self.check["inputs"]["policy"] = "link"
        self.run_plan(code=3)

    def test_all_json_families(self):
        def add(kind, names, data, pins, options):
            paths = {}
            for name, value in zip(names.split(), data):
                paths[name] = kind + name + ".json"
                (self.folder/paths[name]).write_text(json.dumps(value))
            self.checks[kind] = dict(kind=kind, inputs=paths, pins=pins, options=options)
        p, a, f = forecast_demo.temporal()
        add("forecast", "policy actuals predictions", [p, a, f], dict(policy=sdk.fingerprint(p)), {})
        p, e, c = closure_demo.timed()
        add("outcome", "policy executions checks", [p, e, c],
            dict(policy=sdk.fingerprint(p), checks=sdk.fingerprint(c)), dict(as_of="2026-01-02T00:00:00Z"))
        s, r = closure_demo.calibration()
        add("calibrate", "suite runs", [s, r], dict(suite=sdk.fingerprint(s), runs=sdk.fingerprint(r)), {})
        pin = numeric_demo.generate(self.folder/"n")
        self.checks["tensor"] = dict(kind="numeric", pins=dict(policy=pin), inputs=dict(
            policy="n/policy.json", reference="n/reference.json", candidate="n/correct.json"))
        paired = sdk.paired((self.folder/"mae.json").read_text(), targets=(self.folder/"targets.csv").read_text(),
                            predictions=(self.folder/"predictions.csv").read_text())
        add("replay", "bundle", [paired.report], dict(bundle=paired.sha256), {})
        result = self.run_plan(code=2)
        self.assertEqual(result["checks"]["outcome"]["gate"], "UNKNOWN")
        self.assertEqual(sum(c["gate"] == "PASS" for c in result["checks"].values()), 5)
