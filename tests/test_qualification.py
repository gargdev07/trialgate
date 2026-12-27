import copy
import json
import unittest
from fractions import Fraction
from pathlib import Path

from trialgate.core import assess, lock, replay
from trialgate.rescore import rescore, rounded_string
from trialgate.statistics import mean_delta_interval

EX = Path(__file__).resolve().parents[1] / "examples"


class Rescoring(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((EX / "mae.json").read_text())
        self.data = (EX / "predictions.csv").read_text()

    def test_mae(self):
        scores = rescore(lock(self.p), self.data)
        self.assertIn("forecast,a,control,1.500000000000", scores)
        self.assertIn("forecast,a,trial,0.500000000000", scores)
        self.assertTrue(assess(lock(self.p), scores)["decision"]["eligible"])

    def test_mse(self):
        self.p["metric"] = "mse"
        self.assertIn("forecast,b,control,2.500000000000", rescore(lock(self.p), self.data))

    def test_ties_round_even(self):
        self.assertEqual(rounded_string(Fraction("0.0000000000005")), "0.000000000000")
        self.assertEqual(rounded_string(Fraction("0.0000000000015")), "0.000000000002")

    def test_bad_observations(self):
        rows = self.data.splitlines()
        for data in ("\n".join(rows[:3]), "\n".join(rows + rows[1:2]),
                     self.data.replace("10,", "NaN,"), self.data.replace("forecast", "wrong")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                rescore(lock(self.p), data)

    def test_wrong_metric(self):
        self.p["metric"] = "nrmse"
        with self.assertRaises(ValueError):
            rescore(lock(self.p), self.data)


class Amendment(unittest.TestCase):
    def setUp(self):
        p = json.loads((EX / "mae.json").read_text())
        self.original = lock(p)
        self.invalid = ("task,unit,arm,score\nforecast,a,control,NaN\nforecast,a,trial,NaN\n"
                        "forecast,b,control,2\nforecast,b,trial,1\n")
        self.parent = assess(self.original, self.invalid)
        self.updated = self.invalid.replace(",a,", ",c,").replace("NaN", "1")
        p["tasks"]["forecast"]["units"] = ["c", "b"]
        self.new = lock(p)
        self.change = dict(task="forecast", exclude="a", replace="c", reason="invalid targets",
                           reviewer="reviewer-1", evidence_sha256="a" * 64)

    def amend(self):
        return assess(self.new, self.updated, "amend", self.parent, amendment=self.change)

    def test_frozen_parent(self):
        b = replay(self.amend())
        self.assertEqual(b["parent"]["decision"]["status"], "UNKNOWN")
        self.assertEqual(b["decision"]["status"], "VERIFIED")
        self.assertFalse(b["decision"]["eligible"])
        self.assertEqual(b["decision"]["exposed_units"], ["a", "b", "c"])

    def test_no_candidate_only_exclusion(self):
        self.parent = assess(self.original, self.invalid.replace("NaN", "1", 1))
        with self.assertRaises(ValueError):
            self.amend()

    def test_malformed_numbers_are_not_excludable(self):
        self.parent = assess(self.original, self.invalid.replace("NaN", "typo"))
        with self.assertRaisesRegex(ValueError, "non-finite"):
            self.amend()

    def test_confirmation_cannot_silently_change_rules(self):
        p = copy.deepcopy(self.new["protocol"])
        p["tasks"]["forecast"]["rules"]["mean"] = "2"
        with self.assertRaisesRegex(ValueError, "retain parent rules"):
            assess(lock(p), self.updated, "confirm", self.amend())

    def test_no_retained_edits(self):
        self.updated = self.updated.replace(",2\n", ",3\n")
        with self.assertRaises(ValueError):
            self.amend()

    def test_no_changed_threshold(self):
        p = copy.deepcopy(self.new["protocol"])
        p["tasks"]["forecast"]["rules"]["mean"] = "2"
        self.new = lock(p)
        with self.assertRaises(ValueError):
            self.amend()

    def test_no_invalid_proof(self):
        self.change["evidence_sha256"] = "unknown"
        with self.assertRaises(ValueError):
            self.amend()

    def test_no_regrade(self):
        self.parent = assess(self.original, self.invalid.replace("NaN", "2"))
        with self.assertRaises(ValueError):
            self.amend()


class Uncertainty(unittest.TestCase):
    def test_constant(self):
        rows = [dict(unit=str(i), delta="-1/3") for i in range(5)]
        ci = mean_delta_interval(rows)
        self.assertEqual((ci["lower"], ci["upper"]), ("-1/3", "-1/3"))

    def test_order(self):
        rows = [dict(unit=str(i), delta=str(i)) for i in range(8)]
        self.assertEqual(mean_delta_interval(rows), mean_delta_interval(rows[::-1]))

    def test_single_pair(self):
        self.assertIsNone(mean_delta_interval([dict(unit="x", delta="0")]))
