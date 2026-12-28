"""Task-specific evidence must be pinned, complete and independently attributed."""
import hashlib
import json
import unittest
from copy import deepcopy

from examples.outcome_demo import generate
from trialgate.core import digest
from trialgate.outcomes import assess, binding, replay


def audit(p, runs, checks, **options):
    return assess(*map(json.dumps, (p, runs, checks)), expect_policy=digest(p),
                  expect_checks=digest(checks), **options)


class Outcomes(unittest.TestCase):
    def setUp(self):
        self.p, self.runs, self.checks = generate()
        self.item = self.p["items"]["order"]
        self.run_record = self.runs["order"]
        self.check = self.checks["order"]["monitor"]

    def receipt(self):
        self.check["binding"] = binding(self.p, "order", self.run_record)
        return audit(self.p, self.runs, self.checks)["receipts"]["order"]

    def test_state(self):
        self.assertEqual(self.receipt()["decision"], "CONFIRMED")
        self.check["observation"]["data"] = {"shipped": False}
        self.assertEqual(self.receipt()["decision"], "REFUTED")
        self.check["observation"]["data"] = {"shipped": 1}
        self.assertEqual(self.receipt()["decision"], "REFUTED")
        self.check["observation"]["data"] = {"ok": True}
        self.assertEqual(self.receipt()["decision"], "UNKNOWN")

    def test_artifact(self):
        self.item["goal"].update(adapter="json", expected={"n": 1})
        for doc, expected in [('{"n":1}', "CONFIRMED"), ('{"n":2}', "REFUTED"),
                              ('{"n":2,"n":1}', "REFUTED"), ("bad", "REFUTED")]:
            self.run_record["artifact_sha256"] = hashlib.sha256(doc.encode()).hexdigest()
            self.check["observation"]["data"] = doc
            self.assertEqual(self.receipt()["decision"], expected)
        self.check["observation"]["data"] = '{"n":1}'
        self.assertIn("artifact_mismatch", self.receipt()["unresolved"])

    def test_runtime(self):
        self.item["goal"].update(adapter="tests", expected=["parse", "run"])
        for status, expected in [("pass", "CONFIRMED"), ("fail", "REFUTED"), ("timeout", "UNKNOWN")]:
            self.check["observation"]["data"] = {"parse": "pass", "run": status}
            self.assertEqual(self.receipt()["decision"], expected)

    def test_external(self):
        goal = dict(status=200, body_sha256="a"*64)
        self.item["goal"].update(adapter="http", expected=goal)
        self.check["observation"]["data"] = dict(goal)
        self.assertEqual(self.receipt()["level"], "externally_checked")
        self.check["observation"]["data"]["status"] = 404
        self.assertEqual(self.receipt()["decision"], "REFUTED")
        self.check["observation"]["subject"] = "other"
        self.assertEqual(self.receipt()["decision"], "UNKNOWN")

    def test_self_and_family(self):
        grader = self.item["graders"][0]
        grader.update(family="demo", model_version="2")
        self.check["grader"] = grader
        self.assertIn("shared_model_family", self.receipt()["unresolved"])
        self.item["executor"]["id"] = "monitor"
        self.assertIn("self_verification", self.receipt()["unresolved"])

    def test_pins_and_replay(self):
        args = list(map(json.dumps, (self.p, self.runs, self.checks)))
        self.assertEqual(assess(*args)["status"], "UNKNOWN")
        with self.assertRaises(ValueError):
            assess(*args, expect_checks="wrong")
        result = audit(self.p, self.runs, self.checks)
        options = dict(expect_policy=digest(self.p), expect_checks=digest(self.checks))
        self.assertEqual(replay(*args, json.dumps(result), **options), result)
        with self.assertRaises(ValueError):
            replay(*args, json.dumps(dict(result, status="REFUTED")), **options)

    def test_cross_run_and_missing(self):
        self.run_record["run"] = "other"
        self.assertEqual(audit(self.p, self.runs, self.checks)["status"], "UNKNOWN")
        self.assertEqual(audit(self.p, {}, self.checks)["status"], "UNKNOWN")
        self.assertEqual(audit(self.p, self.runs, {})["status"], "UNKNOWN")
        self.check["verified"] = "2020-01-01T00:00:00Z"
        self.assertIn("invalid_verification_time", self.receipt()["unresolved"])

    def test_disagreement(self):
        other = deepcopy(self.check)
        other["grader"]["id"] = "independent"
        self.item["graders"].append(other["grader"])
        other["binding"] = binding(self.p, "order", self.run_record)
        other["observation"]["data"]["shipped"] = False
        self.checks["order"]["independent"] = other
        self.assertEqual(self.receipt()["decision"], "UNKNOWN")
        self.assertIn("grader_disagreement", self.receipt()["unresolved"])
