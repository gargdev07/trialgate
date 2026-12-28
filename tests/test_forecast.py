"""All named arms must use exactly the independent schedule."""
import json
import unittest
from datetime import datetime, timedelta

from trialgate.core import digest
from trialgate.forecast import assess, replay


def stamp(i):
    return (datetime(2022, 1, 1) + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ")


def fixture(n=3):
    samples, actuals = {}, {}
    arms = {a: dict(rows={}, count=n) for a in ("model", "last", "season")}
    for i in range(n):
        key = str(i)
        row = dict(series="load", origin=stamp(i), target=stamp(i+1))
        samples[key] = dict(row, exclude=None)
        actuals[key] = dict(series="load", target=stamp(i+1), value="-1")
        for j, arm in enumerate(arms.values()):
            arm["rows"][key] = dict(row, horizon=3600, value=str(j))
    p = dict(schema="forecast/v1", candidate="model", baselines={"last": "0.5", "season": "1"},
             metric="rmse", horizon=3600, samples=samples)
    return p, actuals, arms


def run(p, a, f, **kwargs):
    return assess(*map(json.dumps, (p, a, f)), expect_policy=digest(p), **kwargs)


class Alignment(unittest.TestCase):
    def test_shorter_candidate_window(self):
        p, a, f = fixture(167)
        f["model"] = dict(count=95, rows={k: v for k, v in f["model"]["rows"].items() if int(k) >= 72})
        report = run(p, a, f)
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertEqual(len(report["coverage"]["model"]["missing"]), 72)
        self.assertEqual(report["coverage"]["last"]["matched"], 167)
        self.assertFalse(report["eligible"])
        self.assertEqual(report["comparisons"], {})

    def test_each_baseline_is_mandatory(self):
        p, a, f = fixture()
        self.assertTrue(run(p, a, f)["eligible"])
        p["baselines"]["season"] = "0.3"
        result = run(p, a, f)
        self.assertEqual(result["status"], "FAILED")
        self.assertTrue(result["comparisons"]["last"]["meets_bound"])
        del f["season"]
        self.assertEqual(run(p, a, f)["status"], "UNKNOWN")

    def test_same_count_wrong_window(self):
        for field, value in (("series", "other"), ("origin", stamp(-1)), ("target", stamp(3)),
                             ("horizon", 1), ("value", None)):
            p, a, f = fixture()
            f["last"]["rows"]["0"][field] = value
            self.assertEqual(run(p, a, f)["status"], "UNKNOWN")
        p, a, f = fixture()
        a["extra"] = a.pop("0")
        self.assertFalse(run(p, a, f)["comparisons"])

    def test_claims_and_pin(self):
        p, a, f = fixture()
        for key, val in (("count", True), ("count", 2), ("score", "0.000000000000")):
            f["last"][key] = val
            self.assertEqual(run(p, a, f)["status"], "UNKNOWN")
            f = fixture()[2]
        inputs = list(map(json.dumps, (p, a, f)))
        result = assess(*inputs)
        self.assertFalse(result["eligible"])
        self.assertEqual(result, replay(*inputs, json.dumps(result)))
        with self.assertRaises(ValueError):
            replay(*inputs, json.dumps(dict(result, eligible=True)))
        with self.assertRaises(ValueError):
            assess(*inputs, expect_policy="wrong")

    def test_exclusions_and_duplicates(self):
        p, a, f = fixture()
        p["samples"]["warm"] = dict(series="load", origin=stamp(-1), target=stamp(0), exclude="warmup")
        self.assertEqual(run(p, a, f)["exclusions"], {"warm": "warmup"})
        p["samples"]["warm"] = p["samples"]["0"]
        with self.assertRaises(ValueError):
            run(p, a, f)
        with self.assertRaises(ValueError):
            assess('{"samples": {}, "samples": {}}', '{}', '{}')

    def test_rmse_ratio_display_and_exact_square(self):
        p, a, f = fixture(2)
        f["model"]["rows"]["1"]["value"] = "0.4"
        p["baselines"]["last"] = "0.6"
        result = run(p, a, f)
        self.assertEqual(result["estimates"]["model"]["loss_sum"], "74/25")
        self.assertEqual(result["estimates"]["model"]["score"], "1.216552506060")
        self.assertEqual(result["comparisons"]["last"]["relative_reduction"], "0.391723746970")
        self.assertEqual(result["status"], "FAILED")

    def test_exact_boundary_and_zero_baseline(self):
        p, a, f = fixture()
        f["model"]["rows"]["0"]["value"] = "0.00000000000000001"
        self.assertEqual(run(p, a, f)["status"], "FAILED")
        p["metric"] = "mae"
        for row in f["last"]["rows"].values():
            row["value"] = "-1"
        result = run(p, a, f)
        self.assertIsNone(result["comparisons"]["last"]["relative_reduction"])
        self.assertEqual(result["status"], "FAILED")
