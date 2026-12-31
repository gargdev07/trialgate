"""Independent inventory regressions and historical player export controls."""
import hashlib
import json
import unittest
from statistics import median
from time import perf_counter
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.fault_matrix import unreviewed
from examples.outcome_demo import generate
from trialgate import ci, coverage, outcomes, sdk
from trialgate.__main__ import main
from trialgate.core import digest
from trialgate.retrospective import player_gameweek

AS_OF = "2026-01-02T00:00:00Z"


def fixture(total=198, selected=20):
    policy, executions, checks = unreviewed(total)
    source = dict(schema="work-source/v1", as_of=AS_OF, items=list(policy["items"]))
    routes = dict(schema="work-routes/v1", as_of=AS_OF, items=source["items"][:selected])
    if selected:
        for key in source["items"][selected:]:
            del policy["items"][key], executions[key]
    for key in routes["items"]:
        record = generate()[2]["order"]
        check = record["monitor"]
        check["binding"] = outcomes.binding(policy, key, executions[key])
        check["observation"]["subject"] = policy["items"][key]["goal"]["subject"]
        checks[key] = record
    return dict(policy=policy, executions=executions, checks=checks, source=source, routes=routes)


def pins(data):
    return {k: digest(v) for k, v in data.items() if k != "executions"}


def audit(data):
    return coverage.audit(**data, as_of=AS_OF, **{"expect_"+k: v for k, v in pins(data).items()})


class Coverage(unittest.TestCase):
    def test_selected_success_hides_unrouted_work(self):
        data = fixture()
        result = audit(data)
        self.assertEqual(result.gate, "UNKNOWN")
        self.assertEqual(result.report["coverage"]["verified"], "10/99")
        self.assertEqual(len(result.report["gaps"]["unrouted"]), 178)
        self.assertEqual(result.sha256, audit(data).sha256)

    def test_no_routes(self):
        result = audit(fixture(198, 0))
        self.assertEqual(result.report["counts"]["verified"], 0)
        self.assertEqual(result.gate, "UNKNOWN")

    def test_complete_refuted_missing_and_unrouted(self):
        data = fixture(2, 2)
        self.assertEqual(audit(data).gate, "PASS")
        data["routes"]["items"].pop()
        self.assertEqual(audit(data).report["gaps"]["checks_without_route"], ["job1"])
        self.assertEqual(audit(data).gate, "UNKNOWN")
        data["routes"]["items"].append("job1")
        del data["checks"]["job1"]
        self.assertEqual(audit(data).report["gaps"]["routed_without_closure"], ["job1"])
        data["checks"]["job0"]["monitor"]["observation"]["data"]["shipped"] = False
        self.assertEqual(audit(data).gate, "FAIL")
        self.assertEqual(audit(data).report["counts"]["verified"], 1)

    def test_invalid_or_unexpected(self):
        data = fixture(1, 1)
        data["routes"]["items"].append("unexpected")
        self.assertEqual(audit(data).gate, "UNKNOWN")
        data["routes"]["items"].append("job0")
        with self.assertRaises(sdk.InputError):
            audit(data)
        data = fixture(1, 1)
        data["source"]["as_of"] = "2025-01-01T00:00:00Z"
        with self.assertRaises(sdk.InputError):
            audit(data)

    def test_ci_and_cli(self):
        data = fixture(3, 2)
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            inputs = {k: k+".json" for k in data}
            for k, v in data.items():
                (root/inputs[k]).write_text(json.dumps(v), encoding="utf8")
            check = dict(kind="coverage", inputs=inputs, pins=pins(data), options=dict(as_of=AS_OF))
            self.assertEqual(ci.evaluate(root, check), audit(data).summary())
            out = root/"result.json"
            args = ["coverage", *(str(root/p) for p in inputs.values()), "--as-of", AS_OF, "-o", str(out)]
            for k, v in pins(data).items():
                args.extend(["--expect-"+k, v])
            self.assertEqual(main(args), 2)
            self.assertEqual(json.loads(out.read_text()), audit(data).report)
            check["pins"]["routes"] = "0"*64
            with self.assertRaises(sdk.InputError):
                ci.evaluate(root, check)


class Historical(unittest.TestCase):
    def test_original_bytes_and_missing(self):
        raw = b"\xef\xbb\xbfplayer_id,gameweek,prediction,actual,baseline\r\na,1,0,1,3\r\nb,1,,0,3\r\n"
        result = player_gameweek(raw)
        self.assertEqual(result.gate, "UNKNOWN")
        self.assertEqual(result.report["source_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result.report["complete_cases"]["count"], 1)
        self.assertEqual(result.report["zeros"]["candidate"], 1)
        self.assertEqual(result.report["missing"]["candidate"], 1)

    def test_ambiguous_header(self):
        with self.assertRaises(sdk.InputError):
            player_gameweek(b"player,player_id,gameweek,prediction,actual,baseline\na,b,1,0,1,1")

class Repeatability(unittest.TestCase):
    def measure(self, name, run):
        reference = run()
        durations = []
        for _ in range(5):
            start = perf_counter()
            result = run()
            durations.append((perf_counter() - start) * 1000)
            self.assertEqual(result.summary(), reference.summary())
        print(f"{name} timing (warm median of 5): {median(durations):.3f} ms")
        return reference

    def test_full_batch(self):
        data = fixture(198, 198)
        result = self.measure("coverage", lambda: audit(data))
        self.assertEqual(result.gate, "PASS")
        self.assertEqual(result.report["counts"]["confirmed"], 198)

    def test_player_periods(self):
        raw = ("player,gameweek,prediction,actual,baseline\n" +
               "".join(f"p{i},{week},1,2,4\n" for week in range(10) for i in range(100))).encode()
        result = self.measure("gameweek", lambda: player_gameweek(raw))
        self.assertEqual(result.report["complete_cases"]["count"], 1000)
        self.assertEqual(result.gate, "UNKNOWN")
        with TemporaryDirectory() as folder:
            csv_path = Path(folder)/"sample.csv"
            out = Path(folder)/"report.json"
            csv_path.write_bytes(raw)
            self.assertEqual(main(["retrospective", str(csv_path), "--player-gameweek",
                                   "-o", str(out)]), 2)
            self.assertEqual(json.loads(out.read_text()), result.report)
