"""Statistical diagnostics must remain independent of qualification."""
import itertools
import json
import unittest
from fractions import Fraction

from trialgate.diagnostics import inspect_splits
from trialgate.metadata import permutation_tail

POLICY = json.dumps(dict(metadata_lift="0.20", high_accuracy="1", subgroup_gap="1",
                         accuracy_drop="1", stress="identity", min_subgroup=1))


def fixture(n=100, hits=60):
    header = "split,sample,entity,group,sha256,subgroup,metadata,target"
    cases, predictions = [header], ["sample,clean,degraded"]
    for i in range(20 + n):
        train = i < 20
        split = "train" if train else "test"
        label = i % 2
        key = label if i < 20 + hits else 1 - label
        cases.append(f"{split},s{i},e{i},g{i},{i:064x},{label},{key},{label}")
        if not train:
            predictions.append(f"s{i},0,0")
    return "\n".join(cases), "\n".join(predictions)


def audit(cases, outputs, seed=502):
    return inspect_splits(cases, outputs, POLICY, metadata_iid=seed)["metadata_test"]


class Metadata(unittest.TestCase):
    def test_exact_tail_with_ties(self):
        # Four of the 24 index permutations give the same perfect labels.
        labels = list("aabb")
        self.assertEqual(permutation_tail(labels, labels, itertools.permutations(labels)), 4)

    def test_separate_decisions(self):
        cases, outputs = fixture(400, 240)
        old = inspect_splits(cases, outputs, POLICY)
        new = inspect_splits(cases, outputs, POLICY, metadata_iid=502)
        self.assertNotIn("metadata_test", old)
        for key in old.keys() - {"sha256", "interpretation"}:
            self.assertEqual(old[key], new[key])
        self.assertEqual(new["status"], "CLEAR")
        test = new["metadata_test"]
        self.assertTrue(test["signal"])
        self.assertEqual(new["interpretation"]["exploratory_signals"], ["metadata_test"])
        self.assertFalse(test["practical_warning"])
        self.assertEqual(Fraction(test["p"]), Fraction(test["extreme"] + 1, 500))
        small = audit(*fixture(10, 8))
        self.assertFalse(small["signal"])
        self.assertTrue(small["practical_warning"])
        self.assertFalse(audit(*fixture(10, 7))["practical_warning"])

    def test_order(self):
        cases, outputs = fixture()
        lines = cases.splitlines()
        self.assertEqual(audit(cases, outputs),
                         audit("\n".join([lines[0]] + lines[:0:-1]), outputs))

    def test_abstentions(self):
        cases, outputs = fixture()
        for key, value, reason in (
                ("e21,", "e20,", "repeated_entity"), ("g21,", "g20,", "repeated_group"),
                ("e21,", "e1,", "overlap"), (f"{21:064x}", f"{20:064x}", "repeated_sha256")):
            test = audit(cases.replace("," + key, "," + value), outputs)
            self.assertIn(reason, test["reasons"])
            self.assertNotIn("p", test)
            self.assertEqual(test["status"], "UNKNOWN")
        self.assertIn("incomplete_predictions", audit(cases, outputs.rsplit("\n", 1)[0])["reasons"])
        self.assertIn("small_test", audit(*fixture(8))["reasons"])
        self.assertIn("work_limit", audit(*fixture(10021))["reasons"])

    def test_sparse_and_constant(self):
        cases, outputs = fixture()
        for mode, reason in (("unique", "low_support"), ("constant", "constant_predictions"),
                             ("one", "single_class")):
            rows = cases.splitlines()
            for i in range(21, len(rows)):
                fields = rows[i].split(",")
                if mode == "one":
                    fields[-1] = "0"
                else:
                    fields[-2] = f"u{i}" if mode == "unique" else "0"
                rows[i] = ",".join(fields)
            test = audit("\n".join(rows), outputs)
            self.assertIn(reason, test["reasons"])
            if mode == "unique":
                self.assertEqual(test["fallback"], 100)

    def test_invalid_seed(self):
        for seed in (True, -1, 2**32, float("nan"), "42"):
            with self.assertRaises(ValueError):
                audit(*fixture(), seed=seed)

    def test_rare_rows_and_minority(self):
        cases, outputs = fixture(20, 20)
        rows = cases.splitlines()
        for i in (1, 21):
            fields = rows[i].split(",")
            fields[-2] = "singleton"
            rows[i] = ",".join(fields)
        rows[-1] = rows[-1].rsplit(",", 2)[0] + ",unseen,1"
        result = audit("\n".join(rows), outputs)
        self.assertEqual(result["rare_rows"], 1)
        self.assertEqual(result["fallback"], 1)
        self.assertEqual(result["supported_rows"], 18)
        self.assertEqual(result["coverage"], "19/20")
        self.assertEqual(result["status"], "ESTIMATED")

    def test_interval_and_negative_lift(self):
        result = audit(*fixture(100, 0))
        self.assertFalse(result["signal"])
        self.assertEqual(result["p"], "1")
        lo, hi = result["hoeffding_95"]
        self.assertAlmostEqual(lo, -0.7716203, places=6)
        self.assertAlmostEqual(hi, -0.2283797, places=6)

    def test_cli(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from trialgate.__main__ import main

        with tempfile.TemporaryDirectory() as folder:
            args = ["inspect"]
            for name, content in zip(("cases", "outputs", "policy"), (*fixture(), POLICY)):
                path = Path(folder) / name
                path.write_text(content)
                args.append(str(path))
            out = Path(folder) / "report.json"
            args.extend(["-o", str(out), "--metadata-iid"])
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args + ["-1"]), 3)
                self.assertFalse(out.exists())
                self.assertEqual(main(args + ["502"]), 0)
                self.assertEqual(main(args + ["502"]), 3)
            self.assertIn("Exploratory metadata p", stdout.getvalue())
            self.assertEqual(json.loads(out.read_text())["metadata_test"], audit(*fixture()))
