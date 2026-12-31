import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.routing_demo import audit, fixture, write
from trialgate import ci, routing, sdk
from trialgate.__main__ import main
from trialgate.core import digest


class Routing(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.e = self.data["evidence"]
        self.run = self.e["calibration"]["a"]

    def test_rate_boundaries(self):
        for rate, n in ((0, 0), (1, 1), (5000, 1), (10000, 2)):
            result = audit(fixture(rate))
            self.assertEqual(result.gate, "PASS")
            self.assertEqual(result.report["reasons"].get("sampled", 0), n)
            self.assertEqual(result.report["plans"]["missing"]["reason"], "unresolved")
            self.assertEqual(result.report["plans"]["priority"]["reason"], "high")

    def test_cost_missing_is_not_free(self):
        report = audit(self.data).report
        self.assertIsNone(report["cost_per_closure_usd_micros"])
        self.assertEqual(report["sampled_completed"], 1)
        self.assertEqual(report["assigned"], 4)
        all_routed = fixture(0)
        monitor = all_routed["evidence"]["checks"]["first"]["monitor"]
        from trialgate.outcomes import binding
        run = all_routed["evidence"]["executions"]["missing"]
        item = all_routed["policy"]["items"]["missing"]
        all_routed["evidence"]["checks"]["missing"] = {"monitor": dict(
            monitor, binding=binding(all_routed["policy"], "missing", run),
            observation=dict(subject=item["goal"]["subject"], data={"shipped": True}))}
        all_routed["evidence"]["dispatch"]["missing"] = dict(all_routed["evidence"]["dispatch"]["first"])
        self.assertEqual(audit(all_routed).report["cost_per_closure_usd_micros"], "125")

    def test_replay(self):
        result = audit(self.data)
        self.assertEqual(result.report["workload"]["panel"]["submitted"], 6)
        self.assertEqual(result.report["workload"]["readback"]["latency_ms"]["missing"], 1)
        self.e["checks"] = dict(reversed(list(self.e["checks"].items())))
        self.assertEqual(audit(self.data).sha256, result.sha256)
        self.e["nonce"] = digest("other")
        with self.assertRaises(sdk.InputError):
            audit(self.data)

    def test_calibration(self):
        for case, value in (("UNKNOWN", "TIMEOUT"), ("UNKNOWN", "CONFIRMED"),
                            ("CONFIRMED", "UNKNOWN"), ("REFUTED", "CONFIRMED")):
            self.run["votes"][case] = value
            self.assertEqual(audit(self.data).gate, "UNKNOWN")
            self.run["votes"][case] = case
        del self.run["votes"]["UNKNOWN"]
        self.assertEqual(audit(self.data).gate, "UNKNOWN")

    def test_time_and_profile(self):
        self.run["expires"] = "2026-01-01T12:04:00Z"
        self.assertEqual(audit(self.data).gate, "UNKNOWN")
        self.run["expires"] = "2026-01-02T00:00:00Z"
        self.e["checks"]["priority"]["a"]["config_sha256"] = digest("changed prompt")
        self.assertEqual(audit(self.data).gate, "UNKNOWN")

    def test_panel_conflict_and_partial(self):
        pair = self.e["checks"]["priority"]
        pair["a"]["observation"]["data"]["shipped"] = False
        result = audit(self.data)
        self.assertEqual(result.report["disagreements"], 1)
        self.assertEqual(result.gate, "UNKNOWN")
        pair["b"]["observation"]["data"]["shipped"] = False
        self.assertEqual(audit(self.data).gate, "FAIL")
        del pair["b"]
        self.assertEqual(audit(self.data).gate, "UNKNOWN")

    def test_wrong_route_and_missing_dispatch(self):
        self.e["dispatch"]["priority"]["tier"] = "readback"
        self.assertEqual(audit(self.data).gate, "UNKNOWN")
        del self.e["dispatch"]["priority"]
        result = audit(self.data)
        self.assertEqual(result.report["coverage"], "3/4")
        self.assertEqual(result.report["unrouted"], ["priority"])

    def test_sampled_absence_and_malformed_rate(self):
        reviewed = audit(self.data).report
        key = next(k for k, v in reviewed["plans"].items() if v["reason"] == "sampled")
        del self.e["checks"][key]["b"]
        self.assertEqual(audit(self.data).report["sampled_unresolved"], 1)
        for invalid in (-1, 10001, True):
            with self.assertRaises(sdk.InputError):
                fixture(invalid)

    def test_contradiction_survives_missing_route(self):
        self.e["checks"]["first"]["monitor"]["observation"]["data"]["shipped"] = False
        self.e["dispatch"].pop("first")
        self.assertEqual(audit(self.data).gate, "FAIL")

    def test_overridden_risk(self):
        self.data["policy"]["items"]["priority"]["risk"] = "routine"
        with self.assertRaises(sdk.InputError):
            audit(self.data)

    def test_cli_and_ci(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/"demo"
            write(root)
            plan = root/"plan.json"
            self.assertEqual(ci.audit(plan, digest(json.loads(plan.read_text())))["gate"], "PASS")
            args = ["routing", *(str(root/(k+".json")) for k in self.data)]
            for k, v in self.data.items():
                args.extend(["--expect-"+k, digest(v)])
            self.assertEqual(main([*args, "-o", str(root/"report.json")]), 0)
            (root/"evidence.json").write_text("{}")
            self.assertEqual(ci.audit(plan, digest(json.loads(plan.read_text())))["gate"], "ERROR")
