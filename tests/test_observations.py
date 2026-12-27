"""Adversarial fixtures for target-bound score verification."""
import json
import unittest
from pathlib import Path

from trialgate import assess, lock, replay
from trialgate.rescore import rescore

EX = Path(__file__).resolve().parents[1] / "examples"


class ObservationAudit(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads((EX / "mae.json").read_text())
        self.targets = (EX / "targets.csv").read_text()
        self.predictions = (EX / "predictions.csv").read_text()
        self.key = lock(self.policy, self.targets)
        self.scores = rescore(self.key, self.predictions, self.targets)
        self.inputs = {"targets": self.targets, "predictions": self.predictions}

    def audit(self):
        return assess(self.key, self.scores, observations=self.inputs)

    def check_unknown(self, reason):
        decision = replay(self.audit())["decision"]
        self.assertFalse(decision["eligible"])
        self.assertEqual(decision["status"], "UNKNOWN")
        self.assertIn(reason, decision["issues"][0])

    def test_complete_and_reordered(self):
        rows = self.predictions.splitlines()
        self.inputs["predictions"] = "\n".join(rows[:1] + rows[:0:-1])
        result = replay(self.audit())["decision"]
        self.assertTrue(result["eligible"])
        self.assertEqual(result["evidence"], "Recomputed from predictions")

    def test_missing_within_unit(self):
        self.inputs["predictions"] = self.predictions.replace("forecast,a,x,10,12,11\n", "")
        self.check_unknown("Missing 1 sample")

    def test_extra_sample(self):
        self.inputs["predictions"] += "forecast,b,z,1,2,3\n"
        self.check_unknown("Unexpected sample")

    def test_changed_label(self):
        self.inputs["predictions"] = self.predictions.replace("10,12", "11,12")
        self.check_unknown("Target mismatch")

    def test_forged_scores_both_arms(self):
        original = self.scores
        for arm, score in [("control", "1.5"), ("trial", "0.5")]:
            with self.subTest(arm=arm):
                self.scores = original.replace(f"{arm},{score}", f"{arm},0.1", 1)
                self.check_unknown(f"Score mismatch ('forecast', 'a', '{arm}')")

    def test_inventory_invalid(self):
        for data in (self.targets + "forecast,a,x,10\n", self.targets.split("forecast,b")[0],
                     self.targets.replace("10", "NaN")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                lock(self.policy, data)

    def test_modified_answer_key(self):
        self.inputs["targets"] = self.targets.replace("10", "11")
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            self.audit()

    def test_cannot_drop_inputs(self):
        with self.assertRaises(ValueError):
            assess(self.key, self.scores)
        with self.assertRaises(ValueError):
            rescore(self.key, self.predictions)

    def test_confirmation_cannot_downgrade(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            assess(lock(self.policy), self.scores, "confirm", self.audit())

    def test_exploration_cannot_replace_predictions(self):
        changed = dict(self.inputs, predictions=self.predictions + "\n")
        with self.assertRaisesRegex(ValueError, "changed observations"):
            assess(self.key, self.scores, "explore", self.audit(), observations=changed)

    def test_replay_recomputes(self):
        result = self.audit()
        result["observations"]["predictions"] = self.predictions.replace("12,11", "12,999")
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            replay(result)

    def test_confirm_fresh_targets(self):
        self.policy["tasks"]["forecast"]["units"] = ["c", "d"]
        fresh = {k: v.replace(",a,", ",c,").replace(",b,", ",d,") for k, v in self.inputs.items()}
        key = lock(self.policy, fresh["targets"])
        scores = rescore(key, fresh["predictions"], fresh["targets"])
        result = assess(key, scores, "confirm", self.audit(), observations=fresh)
        self.assertTrue(replay(result)["decision"]["eligible"])
