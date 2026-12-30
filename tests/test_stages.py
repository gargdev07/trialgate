import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.stage_demo import example
from trialgate import ci, sdk, stages
from trialgate.core import digest


def check(p, t):
    return stages.audit(p, t, expect_policy=digest(p), expect_trace=digest(t))


class StageChecks(unittest.TestCase):
    def test_correct_result_with_incorrect_intermediate_state(self):
        for case, stage, wrong in [("analysis", "filter", "all"), ("memory", "prompt", "v1")]:
            policy, trace = example(case)
            self.assertEqual(check(policy, trace).gate, "PASS")
            trace["events"][stage]["observed_sha256"] = digest(wrong)
            result = check(policy, trace)
            self.assertEqual(result.gate, "FAIL")
            self.assertEqual(result.report["first_observed_mismatch"], stage)
            self.assertTrue(result.report["last_stage_matches"])

    def test_absent_observation(self):
        p, t = example("memory")
        del t["events"]["retrieval"]
        self.assertEqual(check(p, t).gate, "UNKNOWN")
        t["events"]["prompt"]["observed_sha256"] = digest("v1")
        result = check(p, t)
        self.assertEqual(result.gate, "FAIL")
        self.assertEqual(result.report["missing"], ["retrieval"])

    def test_bad_bindings(self):
        for key in ("observer", "run", "input_sha256", "policy_sha256"):
            p, t = example("analysis")
            t[key] = "changed"
            with self.assertRaises(sdk.InputError):
                check(p, t)
        p, t = example("analysis")
        p["observer"] = t["observer"] = p["executor"]
        t["policy_sha256"] = digest(p)
        with self.assertRaises(sdk.InputError):
            check(p, t)

    def test_order_and_ci(self):
        p, t = example("analysis")
        with TemporaryDirectory() as name:
            root = Path(name).resolve()
            for k, v in (("policy", p), ("trace", t)):
                (root/k).write_text(json.dumps(v), encoding="utf8")
            config = dict(kind="stages", inputs=dict(policy="policy", trace="trace"),
                          pins=dict(policy=digest(p), trace=digest(t)))
            self.assertEqual(ci.evaluate(root, config), check(p, t).summary())
        t["events"]["metric"]["at"] = "2026-01-01T00:00:04Z"
        with self.assertRaises(sdk.InputError):
            check(p, t)
