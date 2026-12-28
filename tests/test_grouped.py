"""Exact clustered metadata inference and guardrails."""
import itertools
import unittest
from fractions import Fraction

from trialgate.diagnostics import inspect_splits
from trialgate.grouped import upper_tail
from tests.test_metadata import POLICY


def fixture(n=12):
    cases = ["split,sample,entity,group,sha256,subgroup,metadata,target"]
    outputs = ["sample,clean,degraded"]
    for i in range(12 + n):
        part = "train" if i < 12 else "test"
        cases.append(f"{part},s{i},e{i},g{i},{i:064x},{i%2},m{i%2},{i%2}")
        if i >= 12:
            outputs.append(f"s{i},0,0")
    return cases, outputs


def run(cases, outputs, **options):
    return inspect_splits("\n".join(cases), "\n".join(outputs), POLICY, **options)


def group_result(cases, outputs):
    return run(cases, outputs, metadata_groups=True)["metadata_test"]


class Grouped(unittest.TestCase):
    def test_exact_against_all_assignments(self):
        for n in range(2, 9):
            for k in range(1, n):
                for m in range(n+1):
                    hits = [sum(i < m for i in subset)
                            for subset in itertools.combinations(range(n), k)]
                    for x in set(hits):
                        expected = Fraction(sum(h >= x for h in hits), len(hits))
                        self.assertEqual(upper_tail(n, k, m, x), expected)

    def test_weight_and_order_invariance(self):
        cases, outputs = fixture()
        expected = group_result(cases, outputs)
        self.assertEqual(expected["p"], "1/924")
        self.assertEqual(expected["lift"], "1/2")
        for i in range(50):
            cases.append(cases[1].replace("s0,", f"copy{i},"))
            cases.append(cases[13].replace("s12,", f"extra{i},"))
            outputs.append(f"extra{i},0,0")
        cases[1:] = reversed(cases[1:])
        observed = group_result(cases, outputs)
        for key in expected.keys() - {"row_lift", "practical_warning"}:
            self.assertEqual(observed[key], expected[key])
        self.assertEqual(run(cases, outputs, metadata_iid=0)["metadata_test"]["status"], "UNKNOWN")
        old = run(cases, outputs)
        new = run(cases, outputs, metadata_groups=True)
        for key in old.keys() - {"sha256", "interpretation"}:
            self.assertEqual(old[key], new[key])
        self.assertNotEqual(new["metadata"]["lift"], expected["lift"])

    def test_conflicts(self):
        for index, value, reason in [(2, "e13", "cross_group_entity"),
                                      (4, f"{13:064x}", "cross_group_sha256"),
                                      (3, "g0", "overlap"), (3, "g13", "mixed_targets"),
                                      (7, "x", "binary_classes_required")]:
            cases, outputs = fixture()
            row = cases[13].split(",")
            row[index] = value
            cases[13] = ",".join(row)
            result = group_result(cases, outputs)
            self.assertIn(reason, result["reasons"])
            self.assertNotIn("p", result)
        cases, outputs = fixture()
        cases.append(cases[2].replace("s1,", "extra,").replace("m1", "other"))
        self.assertIn("mixed_metadata", group_result(cases, outputs)["reasons"])

    def test_support(self):
        cases, outputs = fixture()
        self.assertIn("incomplete_predictions", group_result(cases, outputs[:-1])["reasons"])
        self.assertIn("small_test", group_result(*fixture(9))["reasons"])
        self.assertIn("work_limit", group_result(*fixture(2001))["reasons"])
        cases[13:] = [row.replace(",m", ",z") for row in cases[13:]]
        result = group_result(cases, outputs)
        self.assertIn("low_support", result["reasons"])
        self.assertEqual(result["fallback_groups"], 12)

    def test_constant_and_rare(self):
        cases, outputs = fixture()
        cases = [row.replace(",m1,", ",m0,") for row in cases]
        cases[2] = cases[2].replace("m0", "rare")
        cases[13] = cases[13].replace("m0", "rare")
        result = group_result(cases, outputs)
        self.assertEqual(result["rare_groups"], 1)
        self.assertEqual(result["p"], "1")
        self.assertFalse(result["signal"])

    def test_exclusive(self):
        for mode in [1, "yes", True]:
            with self.assertRaises(ValueError):
                run(*fixture(), metadata_iid=1, metadata_groups=mode)

    def test_cli_modes(self):
        import contextlib
        import io
        import json
        import tempfile
        from pathlib import Path
        from trialgate.__main__ import main

        cases, outputs = fixture()
        with tempfile.TemporaryDirectory() as folder:
            args = ["inspect"]
            for name, data in (("cases", "\n".join(cases)), ("outputs", "\n".join(outputs)),
                               ("policy", POLICY)):
                path = Path(folder) / name
                path.write_text(data)
                args.append(str(path))
            out = Path(folder) / "report.json"
            args += ["-o", str(out), "--metadata-groups"]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(args + ["--metadata-iid", "502"])
                self.assertEqual(error.exception.code, 2)
                self.assertFalse(out.exists())
                self.assertEqual(main(args), 1)
                self.assertEqual(main(args), 3)
            self.assertEqual(json.loads(out.read_text())["metadata_test"], group_result(cases, outputs))

    def test_negative_alignment_and_sparse_training(self):
        cases, outputs = fixture()
        for i in range(13, len(cases)):
            cases[i] = cases[i][:-1] + str(1-int(cases[i][-1]))
        result = group_result(cases, outputs)
        self.assertEqual(result["lift"], "-1/2")
        self.assertEqual(result["p"], "1")
        self.assertFalse(result["signal"])
        self.assertIn("small_train", group_result(cases[:1]+cases[5:], outputs)["reasons"])
