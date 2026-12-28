"""No task may disappear or qualify via missing verification."""
import json
import unittest
from copy import deepcopy

from examples.closure_demo import calibration, timed
from tests.test_outcomes import audit
from trialgate import outcomes
from trialgate.calibration import assess
from trialgate.core import digest

EARLY = "2026-01-01T12:30:00Z"
DUE = "2026-01-01T13:00:00Z"
LATE = "2026-01-02T00:00:00Z"


class Closure(unittest.TestCase):
    def setUp(self):
        self.policy, self.executions, self.reviews = timed()
        self.item = self.policy["items"]["order"]
        self.check = self.reviews["order"]["monitor"]

    def result(self, at=EARLY):
        self.check["binding"] = outcomes.binding(self.policy, "order", self.executions["order"])
        return audit(self.policy, self.executions, self.reviews, as_of=at)

    def test_expiry_boundaries(self):
        early = self.result()
        self.assertEqual(early["summary"]["coverage"], "1/2")
        self.assertEqual(early["summary"]["closure"], {"closed": 1, "pending": 1})
        for at in (DUE, LATE):
            late = self.result(at)
            self.assertEqual(late["status"], "UNKNOWN")
            self.assertEqual(late["receipts"]["second"]["closure"], "expired")
            self.assertEqual(late["receipts"]["second"]["decision"], "UNKNOWN")
            self.assertEqual(late["summary"]["coverage"], "1/2")
        self.assertEqual(early, self.result())

    def test_exact_deadline_then_late(self):
        self.check["verified"] = DUE
        self.assertEqual(self.result(DUE)["receipts"]["order"]["decision"], "CONFIRMED")
        self.assertIn("future_review", self.result()["receipts"]["order"]["unresolved"])
        self.check["verified"] = "2026-01-01T13:00:01Z"
        row = self.result(LATE)["receipts"]["order"]
        self.assertEqual(row["decision"], "UNKNOWN")
        self.assertIn("late_review", row["unresolved"])

    def test_backdating(self):
        self.executions["order"]["executed"] = "2026-01-01T10:59:59Z"
        self.assertIn("execution_outside_snapshot", self.result()["receipts"]["order"]["unresolved"])

    def test_invalid_schedule(self):
        for at in (None, "2026-02-30T11:00:00Z", "2025-12-31T00:00:00Z"):
            with self.assertRaises(ValueError):
                self.result(at)
        self.item["opened"] = DUE
        with self.assertRaises(ValueError):
            self.result()

    def test_accounting(self):
        stats = self.result()["summary"]
        self.assertEqual(stats["cost_usd_micros"]["total"], 100)
        self.assertEqual(stats["latency_ms"]["mean"], "55")
        del self.check["latency_ms"]
        self.check["cost_usd_micros"] = 0
        stats = self.result()["summary"]
        self.assertIsNone(stats["latency_ms"]["total"])
        self.assertEqual(stats["latency_ms"]["missing"], 1)
        self.assertEqual(stats["cost_usd_micros"]["total"], 0)
        for bad in (-1, True, 0.5):
            self.check["cost_usd_micros"] = bad
            with self.assertRaises(ValueError):
                self.result()

    def test_unassigned_remains_visible(self):
        other = self.policy["items"]["second"]
        other.update(risk="low", graders=[])
        self.policy["risks"]["low"] = dict(level="code_checked", min_graders=0)
        report = self.result()
        self.assertEqual(report["receipts"]["second"]["closure"], "unassigned")
        self.assertEqual(report["by_risk"]["low"]["coverage"], "0")
        self.assertEqual(report["by_risk"]["high"]["coverage"], "1")
        self.assertEqual(report["summary"]["coverage"], "1/2")
        self.assertEqual(report["status"], "UNKNOWN")

    def test_risk_requirements(self):
        self.policy["risks"]["high"]["min_graders"] = 2
        self.assertIn("insufficient_graders", self.result()["receipts"]["order"]["unresolved"])
        self.item["goal"].update(adapter="tests", expected=["passed"])
        self.check["observation"]["data"] = {"passed": "pass"}
        self.assertIn("insufficient_level", self.result()["receipts"]["order"]["unresolved"])

    def test_disagreement_and_shared_family(self):
        grader = self.item["graders"][0]
        grader.update(family="other", model_version="1")
        other = deepcopy(self.check)
        other["grader"]["id"] = "backup"
        self.item["graders"].append(other["grader"])
        other["binding"] = outcomes.binding(self.policy, "order", self.executions["order"])
        self.reviews["order"]["backup"] = other
        self.assertIn("shared_grader_family", self.result()["receipts"]["order"]["unresolved"])
        other["observation"]["data"]["shipped"] = False
        report = self.result()
        self.assertEqual(report["summary"]["disagreements"], 1)
        self.assertEqual(report["receipts"]["order"]["closure"], "unresolved")
        self.assertEqual(report["summary"]["coverage"], "0")

    def test_closed_is_not_success(self):
        self.check["observation"]["data"]["shipped"] = False
        report = self.result()
        self.assertEqual(report["status"], "REFUTED")
        self.assertEqual(report["summary"]["closure"]["closed"], 1)
        self.assertEqual(report["summary"]["outcomes"], {"REFUTED": 1, "UNKNOWN": 1})

    def test_snapshot_replay(self):
        report = self.result()
        args = list(map(json.dumps, (self.policy, self.executions, self.reviews, report)))
        options = dict(expect_policy=digest(self.policy), expect_checks=digest(self.reviews))
        self.assertEqual(outcomes.replay(*args, as_of=EARLY, **options), report)
        with self.assertRaises(ValueError):
            outcomes.replay(*args, as_of=LATE, **options)


class Calibration(unittest.TestCase):
    def setUp(self):
        self.suite, self.runs = calibration()
        self.active = self.runs["current"]

    def result(self):
        return assess(json.dumps(self.suite), json.dumps(self.runs),
                      expect_suite=digest(self.suite), expect_runs=digest(self.runs))

    def test_drift(self):
        result = self.result()
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(result["reference"]["false_acceptance"]["rate_all"], "1/2")
        self.assertEqual(result["reference"]["false_acceptance"]["rate_decided"], "1")
        self.assertEqual(result["drift"]["disagreement_rate"], "1/2")
        self.assertEqual(result["drift"]["profile_changes"], ["version"])
        self.assertEqual(result["drift"]["changed"], ["absent", "bad"])
        self.assertEqual(result["drift"]["conflicts"], ["bad"])
        self.assertEqual(result["drift"]["recoveries"], ["absent", "bad"])

    def test_abstentions(self):
        self.active["votes"] = {}
        result = self.result()
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["current"]["coverage"], "0")
        self.assertIsNone(result["current"]["false_acceptance"]["rate_decided"])
        self.assertIsNone(result["drift"]["disagreement_rate"])
        self.assertEqual(len(result["current"]["missing"]), 3)

    def test_errors(self):
        self.active["votes"] = {"good": "REFUTED", "absent": "CONFIRMED"}
        report = self.result()
        self.assertEqual(report["status"], "ERRORS")
        self.assertEqual(report["current"]["false_rejection"]["rate_decided"], "1")
        self.assertEqual(report["current"]["false_acceptance"]["wrong"], 1)
        self.assertEqual(report["drift"]["regressions"], ["good"])

    def test_invalid_runs(self):
        self.active["votes"]["extra"] = "UNKNOWN"
        with self.assertRaises(ValueError):
            self.result()
        del self.active["votes"]["extra"]
        self.active["inventory_sha256"] = "a"*64
        with self.assertRaises(ValueError):
            self.result()

    def test_fixed_version_can_still_drift(self):
        self.active["grader"]["version"] = "1"
        drift = self.result()["drift"]
        self.assertEqual(drift["profile_changes"], [])
        self.assertEqual(len(drift["changed"]), 2)

    def test_exhaustive_two_case_transitions(self):
        from itertools import product

        del self.suite["cases"]["absent"]
        inventory = digest({k: case["sha256"] for k, case in self.suite["cases"].items()})
        for slot in self.runs.values():
            slot["inventory_sha256"] = inventory
        for a, b, c, d in product(("CONFIRMED", "REFUTED", "UNKNOWN"), repeat=4):
            self.runs["reference"]["votes"] = dict(good=a, bad=b)
            self.active["votes"] = dict(good=c, bad=d)
            report = self.result()
            conflicts = sum({x, y} == {"CONFIRMED", "REFUTED"} for x, y in ((a, c), (b, d)))
            self.assertEqual(len(report["drift"]["conflicts"]), conflicts)
            self.assertEqual(report["current"]["false_acceptance"]["wrong"], int(d == "CONFIRMED"))
            self.assertEqual(report["current"]["false_rejection"]["wrong"], int(c == "REFUTED"))
            self.assertEqual(sum(report["drift"]["transitions"].values()), 2)

    def test_changed_input_or_truth(self):
        self.suite["cases"]["good"]["truth"] = "REFUTED"
        with self.assertRaises(ValueError):
            self.result()
        self.suite["cases"]["good"]["truth"] = "CONFIRMED"
        self.suite["cases"]["good"]["sha256"] = self.suite["cases"]["bad"]["sha256"]
        with self.assertRaises(ValueError):
            self.result()
