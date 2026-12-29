import unittest

from trialgate import sdk
from trialgate.retrospective import audit


class Retrospective(unittest.TestCase):
    header = "entity,period,actual,candidate,baseline_a"

    def test_common_population(self):
        result = audit(self.header + ",baseline_b\r\nx,1,0,0,1,0\r\nx,2,3,4,1,3\r\ny,2,7,10,,8")
        self.assertEqual(result.gate, "UNKNOWN")
        report = result.report
        self.assertEqual(report["complete_cases"]["count"], 2)
        self.assertEqual(report["complete_cases"]["mae"]["candidate"], "0.500000000000")
        self.assertEqual(report["complete_cases"]["relative_reduction"]["baseline_a"], "0.666666666667")
        self.assertIsNone(report["complete_cases"]["relative_reduction"]["baseline_b"])
        self.assertEqual(report["entity"]["y"]["count"], 0)
        self.assertEqual(report["missing"], {"baseline_a": 1})
        self.assertEqual(len(report["review"]), 1)
        self.assertEqual(report["leave_period_out_advantage"]["baseline_a"], ["1.000000000000"]*2)

    def test_conflicts(self):
        report = audit(self.header + ",missing,predicted_at,available_at,deadline\n"
                       "x,1,0,0,0,1,2020-01-02T00:00:00Z,2020-01-03T00:00:00Z,2020-01-01T00:00:00Z").report
        self.assertEqual(report["review"][0]["reasons"],
                         ["late_prediction", "future_feature", "missing_without_imputation_record"])
        self.assertEqual(report["zeros"]["actual"], 1)

    def test_no_fabricated_values(self):
        self.assertEqual(audit(self.header + "\nx,1,,,").report["complete_cases"], {"count": 0})
        for row in ("x,1,1,2,3\nx,1,1,2,3", "x,2,1,NaN,2", "x,1,1,2,3,4", "", "x,1,1,2"):
            with self.assertRaises(sdk.InputError):
                audit(self.header + "\n" + row)
        with self.assertRaises(sdk.InputError):
            audit(self.header + ",actual\nx,1,1,2,3,1")
