"""Coverage, integrity and boundary tests for optional byte-vector analysis."""
import hashlib
import unittest

from trialgate.diagnostics import inspect_splits
from trialgate.neighbors import adjacent_vectors


class Neighbors(unittest.TestCase):
    def setUp(self):
        self.splits = {"train": {}, "test": {}}
        self.rows = ["split,sample,hex"]
        self.add("train", "a", "00ff")

    def add(self, part, sample, raw):
        self.rows.append(f"{part},{sample},{raw}")
        self.splits[part][sample] = {"sha256": hashlib.sha256(bytes.fromhex(raw)).hexdigest()}

    def check(self):
        return adjacent_vectors(self.splits, "\n".join(self.rows))

    def test_boundary_steps(self):
        self.add("test", "b", "01ff")
        self.add("test", "c", "00fe")
        self.assertEqual(self.check(), {"b": {"train": "a", "coordinate": 0},
                                        "c": {"train": "a", "coordinate": 1}})

    def test_exact_and_distant_do_not_trigger(self):
        for i, raw in enumerate(["00ff", "02ff", "01fe", "ffff", "0000"]):
            self.add("test", str(i), raw)
        self.assertFalse(self.check())

    def test_missing(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.check()

    def test_duplicate(self):
        self.rows.append(self.rows[1])
        with self.assertRaisesRegex(ValueError, "repeated"):
            self.check()

    def test_digest(self):
        self.rows[1] = "train,a,ffff"
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.check()

    def test_width(self):
        self.add("test", "b", "00")
        with self.assertRaisesRegex(ValueError, "width"):
            self.check()

    def test_review_is_separate_from_exact_overlap(self):
        self.add("train", "d", "ffff")
        self.add("test", "b", "00fe")
        self.add("test", "c", "1010")
        lines = ["split,sample,entity,group,sha256,subgroup,metadata,target"]
        for part, cases in self.splits.items():
            for i, (sample, record) in enumerate(cases.items()):
                lines.append(f"{part},{sample},{sample},{sample},{record['sha256']},{i},bin,{i}")
        inventory = "\n".join(lines)
        outputs = "sample,clean,degraded\nb,0,0\nc,0,0"
        policy = ('{"stress":"identity","min_subgroup":1,"accuracy_drop":"1",'
                  '"metadata_lift":"1","high_accuracy":"1","subgroup_gap":"1"}')
        self.assertEqual(inspect_splits(inventory, outputs, policy)["status"], "CLEAR")
        result = inspect_splits(inventory, outputs, policy, "\n".join(self.rows))
        self.assertEqual(result["status"], "REVIEW")
        self.assertEqual(result["warnings"], ["adjacent_vectors"])
        self.assertFalse(result["overlaps"])

    def test_invalid_hex(self):
        self.rows[1] = "train,a,abc"
        with self.assertRaisesRegex(ValueError, "hex"):
            self.check()
