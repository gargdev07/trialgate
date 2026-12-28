"""Regression tests for mixed fields and varying outcomes."""
import json
import unittest
from fractions import Fraction

from tests.test_metadata import POLICY
from trialgate.diagnostics import CASES, inspect_splits
from trialgate.features import holm, quartiles, sign_tail


def fixture():
    cases = [",".join(CASES)]
    outputs = ["sample,clean,degraded"]
    fields = ["split,sample,num:level,cat:kind"]
    for i in range(80):
        split = "train" if i < 40 else "test"
        label = i % 2
        group = i // 2
        cases.append(f"{split},s{i},g{group},g{group},{i:064x},{label},base,{label}")
        fields.append(f"{split},s{i},{2*label-1}.25,k{label}")
        if split == "test":
            outputs.append(f"s{i},0,0")
    return tuple("\n".join(rows) for rows in (cases, outputs, fields))


def audit(cases, outputs, features):
    return inspect_splits(cases, outputs, POLICY, features=features)["feature_tests"]


class Features(unittest.TestCase):
    def test_varying_outcomes(self):
        cases, outputs, fields = fixture()
        old = inspect_splits(cases, outputs, POLICY)
        new = inspect_splits(cases, outputs, POLICY, features=fields)
        for key in old.keys() - {"inputs", "sha256", "interpretation"}:
            self.assertEqual(old[key], new[key])
        self.assertIn("features", new["inputs"])
        test = new["feature_tests"]
        self.assertEqual(test["varying_test_groups"], 20)
        for result in test["fields"].values():
            self.assertEqual(result["lift"], "1/2")
            self.assertEqual(result["p"], "1/1048576")
            self.assertEqual(result["adjusted_p"], "1/524288")
            self.assertTrue(result["signal"])
        self.assertNotIn("-1.25", json.dumps(test))
        lines = fields.splitlines()
        reverse = "\n".join(lines[:1]+lines[:0:-1])
        self.assertEqual(audit(cases, outputs, reverse), test)

    def test_holm_and_exact_tail(self):
        p = [Fraction(x, 100) for x in [4, 1, 1, 100]]
        self.assertEqual(holm(p), [Fraction(x, 100) for x in [8, 4, 4, 100]])
        self.assertEqual(sign_tail(3, 1), Fraction(5, 16))
        self.assertEqual(sign_tail(0, 0), 1)

    def test_weighted_edges(self):
        self.assertEqual(quartiles([(0, 1), (1, 1), (2, 1), (3, 1)]), [0, 1, 2])
        self.assertEqual(quartiles([(0, 1)] + [(1, Fraction(1, 10))]*10), [0])
        self.assertEqual(quartiles([(1, 1)]), [])

    def test_strict_fields(self):
        cases, outputs, fields = fixture()
        for bad in ("NaN", "+Inf", "1e5", "", " 2", "1.2.3"):
            with self.assertRaises(ValueError):
                audit(cases, outputs, fields.replace("-1.25", bad))
        for bad in (fields+"\n"+fields.splitlines()[1], fields.rsplit("\n", 1)[0],
                    fields.replace("s1,", "other,"), fields.replace("kind", "target"),
                    fields.replace("kind", "level"), fields.replace("num:", "text:")):
            with self.assertRaises(ValueError):
                audit(cases, outputs, bad)
        with self.assertRaises(ValueError):
            inspect_splits(cases, outputs, POLICY, features=fields, metadata_groups=True)

    def test_unknown_stays_in_family(self):
        cases, outputs, fields = fixture()
        fields = "\n".join(s.replace(",k", ",u") if s.startswith("test") else s
                           for s in fields.splitlines())
        result = audit(cases, outputs, fields)
        self.assertEqual(result["fields"]["kind"]["status"], "UNKNOWN")
        self.assertEqual(result["fields"]["level"]["adjusted_p"], "1/524288")
        self.assertEqual(result["status"], "PARTIAL")

    def test_invalid_groups(self):
        cases, outputs, fields = fixture()
        for key, value in ((",g21,g21,", ",g20,g21,"), (",g21,g21,", ",g21,g0,"),
                           (f"{42:064x}", f"{41:064x}")):
            result = audit(cases.replace(key, value), outputs, fields)
            self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(audit(cases, outputs.rsplit("\n", 1)[0], fields)["status"], "UNKNOWN")


    def test_constant_numeric_and_extreme_test_values(self):
        cases, outputs, fields = fixture()
        constant = fields.replace("-1.25", "0").replace("1.25", "0")
        rows = [r.replace(",0,k", ",99999999999,k") if r.startswith("test") else r
                for r in constant.splitlines()]
        result = audit(cases, outputs, "\n".join(rows))["fields"]["level"]
        self.assertEqual(result["bins"], 1)
        self.assertEqual(result["ties"], 20)
        self.assertEqual(result["p"], "1")
        self.assertFalse(result["signal"])

    def test_sign_tail_boundaries(self):
        self.assertEqual(sign_tail(2000, 0), Fraction(1, 2**2000))
        self.assertEqual(sign_tail(0, 2000), 1)
        self.assertEqual(sign_tail(10, 9), Fraction(1, 2))

    def test_cli_demo(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from examples.feature_demo import generate
        from trialgate.__main__ import main

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "inputs"
            generate(folder)
            policy = Path(__file__).resolve().parents[1] / "examples" / "diagnostics.json"
            out = folder / "report.json"
            args = ["inspect", str(folder/"cases.csv"), str(folder/"predictions.csv"),
                    str(policy), "--features", str(folder/"features.csv"), "-o", str(out)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main(args+["--metadata-groups"])
                self.assertEqual(main(args), 0)
                self.assertEqual(main(args), 3)
            result = json.loads(out.read_text())["feature_tests"]
            self.assertTrue(result["fields"]["duration"]["signal"])
            self.assertEqual(result["varying_test_groups"], 24)
