"""Regression cases for the optional classification reports."""
import json
import unittest

from tests.test_joint import fixture, POLICY
from trialgate.diagnostics import inspect_splits
from trialgate.probe import export, quantize


def soft(batch):
    return {key: {"0": .6 if row["a"] == "0" else .9,
                  "1": .4 if row["a"] == "0" else .1} for key, row in batch.items()}


class Closeout(unittest.TestCase):
    def setUp(self):
        self.cases, self.preds, self.fields = fixture()
        self.preds = self.preds.replace(",1,1", ",0,0")

    def evidence(self, callback=soft):
        return export(self.cases, self.fields, ["a"], ["b"], "fixture", callback)

    def report(self, evidence):
        return inspect_splits(self.cases, self.preds, POLICY, features=self.fields,
                              probe=evidence)["probe"]

    def test_probability_only(self):
        r = self.report(self.evidence())
        self.assertEqual(r["status"], "ESTIMATED")
        self.assertEqual(r["matched"]["flip_rate"], 0)
        self.assertGreater(r["matched"]["mean_tv"], 0)
        self.assertEqual(r["matched"]["unsupported_rate"], 0)
        self.assertEqual(r["eligible"], 64)

    def test_bad_config(self):
        for names in (["a"], ["x"], [], "b"):
            with self.assertRaises(ValueError):
                export(self.cases, self.fields, ["a"], names, "fixture", soft)
        for v in ([-.1, 1.1], [1, 1], [0, float("nan")], [False, True], [.5, .4]):
            with self.assertRaises(ValueError):
                quantize(v)
        self.assertEqual(quantize([1/3]*3), [333334, 333333, 333333])

    def test_replay_guardrails(self):
        evidence = self.evidence()
        for key in ("inventory_sha256", "features_sha256"):
            obj = json.loads(evidence)
            obj[key] = "wrong"
            with self.assertRaises(ValueError):
                self.report(json.dumps(obj))
        obj = json.loads(evidence)
        obj["runs"][2]["predictions"][0][0] += 1
        with self.assertRaises(ValueError):
            self.report(json.dumps(obj))
        obj = json.loads(evidence)
        obj["runs"][2]["donors"].reverse()
        with self.assertRaises(ValueError):
            self.report(json.dumps(obj))
        self.preds = self.preds.replace("64,0,0", "64,1,1")
        self.assertIn("identity_mismatch", self.report(evidence)["reasons"])

    def test_repeat_identity(self):
        obj = json.loads(self.evidence())
        obj["runs"][1]["predictions"][0] = [700000, 300000]
        self.assertIn("unstable_identity", self.report(json.dumps(obj))["reasons"])

    def test_no_overlap_in_context(self):
        self.fields = "\n".join([self.fields.splitlines()[0]] +
                                [row[:-1]+row[-3] for row in self.fields.splitlines()[1:]])
        result = self.report(self.evidence())
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["eligible"], 0)
        self.assertNotIn("matched", result)

    def test_class_metrics(self):
        r = inspect_splits(self.cases, self.preds, POLICY, ordinal=["0", "1"])["classification"]
        self.assertEqual(r["clean"]["balanced_accuracy"], "1/2")
        self.assertEqual(r["clean"]["qwk"], "0")
        self.assertEqual(r["clean"]["matrix"], [[32, 0], [32, 0]])
        self.assertIsNone(r["clean"]["classes"]["1"]["precision"])
        with self.assertRaises(ValueError):
            inspect_splits(self.cases, self.preds, POLICY, ordinal=["0","0"])

    def test_incomplete(self):
        r = inspect_splits(self.cases, self.preds.rsplit("\n", 1)[0], POLICY, class_report=True)
        self.assertEqual(r["classification"]["status"], "UNKNOWN")

    def test_sparse_unseen_context_and_duplicate_groups(self):
        lines = self.fields.splitlines()
        self.fields = "\n".join(lines[:69]+[r[:-1]+"new" for r in lines[69:]])
        result = self.report(self.evidence())
        self.assertEqual(result["unsupported"], 60)
        self.assertEqual(result["status"], "UNKNOWN")
        self.cases, _, self.fields = fixture()
        self.cases = self.cases.replace("test,65,65,65,", "test,65,65,64,")
        self.assertIn("repeated_test_group", self.report(self.evidence())["reasons"])

    def test_qwk_and_group_interval(self):
        preds = self.preds.replace(",0,0", ",0,1")
        r = inspect_splits(self.cases, preds, POLICY, ordinal=["0", "1"])["classification"]
        self.assertEqual(r["degraded"]["qwk"], "0")
        self.assertIn("hoeffding_95", r["subgroups"]["0"])
        original = fixture()[1]
        r = inspect_splits(self.cases, original, POLICY, ordinal=["1", "0"])["classification"]
        self.assertEqual(r["clean"]["qwk"], "1")
        swapped = original.replace(",0,0", ",0,1").replace(",1,1", ",1,0")
        r = inspect_splits(self.cases, swapped, POLICY, ordinal=["0", "1"])["classification"]
        self.assertEqual(r["degraded"]["qwk"], "-1")

    def test_multiclass(self):
        lines = self.cases.splitlines()
        for i in range(0, 128, 5):
            lines[i+1] = lines[i+1][:-1]+"2"
        self.cases = "\n".join(lines)
        def model(batch):
            return {k: {"0": .5, "1": .25, "2": .25} for k in batch}
        r = self.report(self.evidence(model))
        self.assertEqual(r["classes"], ["0", "1", "2"])
        self.assertEqual(r["matched"]["mean_tv"], 0)
        self.assertAlmostEqual(r["clean_brier"], .375+.5*(32+6)/64)

    def test_radius_two(self):
        from tests.test_neighbors import Neighbors
        from trialgate.neighbors import adjacent_vectors
        vectors = Neighbors()
        vectors.setUp()
        for key, raw in (("near", "01ff"), ("double", "02ff"), ("split", "01fe"), ("far", "03ff")):
            vectors.add("test", key, raw)
        result = adjacent_vectors(vectors.splits, "\n".join(vectors.rows), radius=2)
        self.assertEqual(result["near"]["distance"], 1)
        self.assertEqual(result["double"]["coordinates"], [0])
        self.assertEqual(result["split"]["coordinates"], [0, 1])
        self.assertNotIn("far", result)

    def test_cli(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from examples.probe_demo import generate
        from trialgate.__main__ import main
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "demo"
            generate(folder)
            report = folder / "report.json"
            policy = Path(__file__).resolve().parents[1] / "examples" / "diagnostics.json"
            args = ["inspect", str(folder/"cases.csv"), str(folder/"predictions.csv"),
                    str(policy), "--ordinal", "0,1", "--probe", str(folder/"probe.json"),
                    "-o", str(report)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 3)
                self.assertFalse(report.exists())
                args += ["--features", str(folder/"features.csv")]
                self.assertEqual(main(args), 0)
                self.assertEqual(main(args), 3)
            result = json.loads(report.read_text())
            self.assertEqual(result["classification"]["clean"]["qwk"], "0")
            r = result["probe"]
            self.assertGreater(r["global"]["unsupported_rate"], .3)
            self.assertEqual(r["matched"]["unsupported_rate"], 0)
            self.assertGreater(r["global"]["mean_tv"], r["matched"]["mean_tv"])

    def test_frozen_ordinal_examples(self):
        from pathlib import Path
        from trialgate.classification import metrics
        path = Path(__file__).resolve().parents[1] / "benchmarks" / "ordinal-v1.json"
        for example in json.loads(path.read_text()):
            rows = {i: {"target": v} for i, v in enumerate(example["labels"])}
            pred = {i: {"clean": v} for i, v in enumerate(example["predictions"])}
            result = metrics(rows, pred, example["order"], "clean", example["order"])
            self.assertEqual(result["qwk"], example["qwk"])
