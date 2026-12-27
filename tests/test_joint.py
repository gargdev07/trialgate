"""Interaction-only fixtures and model evidence checks."""
import json
import unittest
from fractions import Fraction

from tests.test_metadata import POLICY
from trialgate.diagnostics import CASES, inspect_splits
from trialgate.reliance import export

PAIR = ("a", "b")


def fixture():
    cases, preds, fields = [",".join(CASES)], ["sample,clean,degraded"], ["split,sample,cat:a,cat:b"]
    for i in range(128):
        part = "train" if i < 64 else "test"
        a, b = (i//2)%2, i%2
        y = a ^ b
        cases.append(f"{part},{i},{i},{i},{i:064x},{a},base,{y}")
        fields.append(f"{part},{i},{a},{b}")
        if i >= 64:
            preds.append(f"{i},{y},{y}")
    return tuple("\n".join(rows) for rows in (cases, preds, fields))


def xor(batch):
    return {key: str(int(row["a"]) ^ int(row["b"])) for key, row in batch.items()}


class Joint(unittest.TestCase):
    def setUp(self):
        self.cases, self.preds, self.fields = fixture()

    def report(self, evidence=None):
        return inspect_splits(self.cases, self.preds, POLICY, features=self.fields,
                              joint=PAIR, reliance=evidence)

    def test_pure_joint(self):
        family = self.report()["feature_tests"]
        self.assertEqual(family["family_size"], 3)
        fields = family["fields"]
        self.assertFalse(fields["a"]["signal"] or fields["b"]["signal"])
        self.assertTrue(fields["a+b"]["signal"])
        self.assertEqual(fields["a+b"]["lift"], "1/2")
        self.assertEqual(fields["a+b"]["adjusted_p"], "3/4294967296")

    def test_mixed_four_way(self):
        rows = self.fields.splitlines()
        fields = "\n".join([rows[0]+",num:c,cat:d"] + [row+",0.5,k" for row in rows[1:]])
        result = inspect_splits(self.cases, self.preds, POLICY, features=fields,
                                joint=("a", "b", "c", "d"))
        family = result["feature_tests"]
        self.assertEqual(family["family_size"], 5)
        self.assertTrue(family["fields"]["a+b+c+d"]["signal"])
        with self.assertRaises(ValueError):
            export(fields, PAIR, 12, xor)

    def test_no_increment(self):
        self.fields = "\n".join([self.fields.splitlines()[0]] + [
            line.rsplit(",", 2)[0] + f",{(i//2)%2 ^ i%2},{i%2}"
            for i, line in enumerate(self.fields.splitlines()[1:])])
        r = self.report()["feature_tests"]["fields"]["a+b"]
        self.assertEqual(r["lift"], "1/2")
        self.assertFalse(r["signal"])
        self.assertEqual(r["p"], "1")

    def test_reliance(self):
        text = export(self.fields, PAIR, "xor", xor)
        self.assertEqual(text, export(self.fields, PAIR, "xor", xor))
        r = self.report(text)["reliance"]
        self.assertGreater(Fraction(r["mean_drop"]), Fraction(2, 5))
        self.assertEqual(r["flip_rate"], r["mean_drop"])
        self.assertEqual(len(r["repeats"]), 30)
        self.assertEqual(r["clean_accuracy"], "1")

    def test_ignored(self):
        def ignore(batch):
            return {i: str((int(i)//2)%2 ^ int(i)%2) for i in batch}
        r = self.report(export(self.fields, PAIR, "blind", ignore))
        self.assertTrue(r["feature_tests"]["fields"]["a+b"]["signal"])
        self.assertEqual(r["reliance"]["flip_rate"], "0")

    def test_invalid(self):
        for pair in ((), ("a",), ("a", "a"), ("a", "other"), "a,b"):
            with self.assertRaises(ValueError):
                inspect_splits(self.cases, self.preds, POLICY, features=self.fields, joint=pair)
        with self.assertRaises(ValueError):
            export(self.fields, PAIR, "broken", lambda batch: {})

    def test_evidence_integrity(self):
        text = export(self.fields, PAIR, "xor", xor)
        for field in ("donors", "predictions"):
            data = json.loads(text)
            data["runs"][1][field].pop()
            with self.assertRaises(ValueError):
                self.report(json.dumps(data))
        data = json.loads(text)
        data["runs"][0]["predictions"][0] = "wrong"
        self.assertIn("identity_mismatch", self.report(json.dumps(data))["reliance"]["reasons"])
        self.fields += "\n"
        with self.assertRaises(ValueError):
            self.report(text)

    def test_preconditions(self):
        for kwargs in ({"joint": PAIR}, {"features": self.fields, "reliance": "{}"}):
            with self.assertRaises(ValueError):
                inspect_splits(self.cases, self.preds, POLICY, **kwargs)
        self.cases = self.cases.replace("test,65,65,65,", "test,65,65,64,")
        result = self.report(export(self.fields, PAIR, "xor", xor))
        self.assertIn("repeated_test_group", result["reliance"]["reasons"])
        self.assertEqual(result["feature_tests"]["status"], "ESTIMATED")

    def test_unchanged_input_mismatch(self):
        data = json.loads(export(self.fields, PAIR, "xor", xor))
        run = data["runs"][1]
        index = next(i for i, key in enumerate(run["donors"])
                     if int(key)%4 == int(data["runs"][0]["donors"][i])%4)
        run["predictions"][index] = "wrong"
        result = self.report(json.dumps(data))["reliance"]
        self.assertIn("unchanged_input_mismatch", result["reasons"])
        self.assertNotIn("mean_drop", result)

    def test_sparse_cross(self):
        rows = self.fields.splitlines()
        self.fields = "\n".join([rows[0]] + [f"{r.rsplit(',', 2)[0]},{i%8},{i//8%8}"
                                              for i, r in enumerate(rows[1:])])
        family = self.report()["feature_tests"]
        self.assertEqual(family["status"], "PARTIAL")
        self.assertEqual(family["fields"]["a+b"]["reasons"], ["low_support"])

    def test_constant_intervention(self):
        self.fields = "\n".join([self.fields.splitlines()[0]] +
                                [row.rsplit(",", 2)[0]+",0,0" for row in self.fields.splitlines()[1:]])
        self.preds = self.preds.replace(",1,1", ",0,0")
        result = self.report(export(self.fields, PAIR, "xor", xor))
        self.assertIn("no_changed_inputs", result["reliance"]["reasons"])

    def test_cli(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from examples.joint_demo import generate
        from trialgate.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "fixture"
            generate(folder)
            policy = Path(__file__).resolve().parents[1] / "examples" / "diagnostics.json"
            report = folder / "report.json"
            args = ["inspect", str(folder/"cases.csv"), str(folder/"predictions.csv"),
                    str(policy), "--features", str(folder/"features.csv"), "-o", str(report),
                    "--reliance", str(folder/"runs.json")]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 3)
                self.assertFalse(report.exists())
                self.assertEqual(main(args+["--joint", "channel,device"]), 1)
                self.assertEqual(main(args+["--joint", "channel,device"]), 3)
            data = json.loads(report.read_text())
            self.assertEqual(data["reliance"]["status"], "ESTIMATED")
            self.assertEqual(data["warnings"], ["high_accuracy"])
