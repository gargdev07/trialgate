"""Downstream consumers must reject incomplete outcome evidence."""
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from benchmarks.fault_matrix import evaluate, unreviewed
from examples.source_review import forecast_gate, paired_gate
from trialgate import ci, sdk
from trialgate.core import digest


class FaultMatrix(unittest.TestCase):
    def test_unreviewed_work(self):
        policy, executions, checks = unreviewed()
        now = "2026-01-02T00:00:00Z"
        pins = dict(policy=digest(policy), checks=digest(checks))
        result = sdk.outcome(policy, executions, checks, expect_policy=pins["policy"],
                             expect_checks=pins["checks"], as_of=now)
        summary = result.report["summary"]
        self.assertEqual(len(executions), 198)
        self.assertEqual(summary["total"], 198)
        self.assertEqual(summary["coverage"], "0")
        self.assertEqual(summary["outcomes"], {"UNKNOWN": 198})
        self.assertEqual(summary["closure"], {"expired": 198})
        with self.assertRaises(sdk.GateError):
            result.require_pass()
        with tempfile.TemporaryDirectory() as folder:
            inputs = {}
            for name, payload in dict(policy=policy, executions=executions, checks=checks).items():
                inputs[name] = name+".json"
                (Path(folder)/inputs[name]).write_text(json.dumps(payload))
            check = dict(kind="outcome", inputs=inputs, pins=pins, options=dict(as_of=now))
            plan = dict(schema="ci/v1", checks=dict(release=check))
            path = Path(folder)/"plan.json"
            path.write_text(json.dumps(plan))
            report = ci.audit(path, digest(plan))
            self.assertEqual(report["gate"], "UNKNOWN")
            self.assertEqual(ci.CODES[report["gate"]], 2)
            self.assertEqual(ElementTree.fromstring(ci.junit(report)).get("errors"), "1")

    def test_missing_authority(self):
        for gate in (forecast_gate, paired_gate):
            self.assertEqual(gate("", "", "", policy_pin="a"*64), "UNKNOWN")
            self.assertEqual(gate("", "", "", policy_pin=None, source_pin="a"*64), "UNKNOWN")

    def test_control_contracts(self):
        for kind, row in evaluate(9127, 2).items():
            with self.subTest(kind=kind):
                if kind.startswith("boundary/"):
                    self.assertEqual(row["tn"], 2)
                    continue
                self.assertEqual(row["matched"], 4)
                self.assertEqual((row["tp"], row["tn"], row["fp"], row["fn"]), (2, 2, 0, 0))
