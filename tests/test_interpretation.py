"""Regression cases for the distinction between policy and optional evidence."""
import unittest

from tests.test_features import fixture as mixed
from tests.test_metadata import POLICY, fixture
from trialgate.diagnostics import inspect_splits


class Interpretation(unittest.TestCase):
    def test_unrequested_checks_and_coverage(self):
        result = inspect_splits(*fixture(), POLICY)["interpretation"]
        self.assertEqual(result["policy_verdict"], "CLEAR")
        self.assertEqual(result["optional_checks"], {})
        self.assertEqual(result["unavailable"], {})
        self.assertEqual(result["coverage"]["supported_subgroups"], [2, 2])
        self.assertEqual(result["coverage"]["seen_metadata"], [100, 100])

    def test_partial_family_and_signal(self):
        cases, predictions, fields = mixed()
        fields = "\n".join(row.replace(",k", ",u") if row.startswith("test") else row
                           for row in fields.splitlines())
        result = inspect_splits(cases, predictions, POLICY, features=fields)["interpretation"]
        self.assertEqual(result["policy_verdict"], "CLEAR")
        self.assertEqual(result["coverage"]["feature_tests"], [1, 2])
        self.assertEqual(result["exploratory_signals"], ["feature/level"])
        self.assertEqual(result["unavailable"], {"feature/kind": ["low_support"]})
        self.assertTrue(result["investigations"])

    def test_overlap_does_not_hide_prediction_gaps(self):
        cases, outputs = fixture()
        cases = cases.replace(",e20,", ",e1,")
        outputs = outputs.replace("s21,", "extra,")
        result = inspect_splits(cases, outputs, POLICY, class_report=True)["interpretation"]
        self.assertEqual(result["policy_verdict"], "OVERLAP")
        self.assertEqual(result["shared_values"], {"entity": 1})
        self.assertTrue(result["missing_evidence"])
        self.assertEqual(result["coverage"]["predictions"], [99, 100])
        self.assertEqual(result["coverage"]["unexpected_predictions"], 1)
        self.assertNotIn("supported_subgroups", result["coverage"])
        self.assertEqual(result["unavailable"]["classification"], ["incomplete_predictions"])

    def test_subgroup_interval_support_differs_from_row_support(self):
        result = inspect_splits(*fixture(12, 6), POLICY, class_report=True)["interpretation"]
        self.assertEqual(result["policy_verdict"], "CLEAR")
        self.assertEqual(result["coverage"]["supported_subgroups"], [2, 2])
        self.assertEqual(result["coverage"]["subgroup_intervals"], [0, 2])
        self.assertEqual(result["unavailable"]["interval/0"], ["low_group_support"])
