"""Synthetic participation and history checks, without external player records."""
import unittest

from trialgate import sdk
from trialgate.retrospective import player_gameweek


def review(rows):
    header = "player_id,gameweek,prediction,actual,baseline,minutes,played\n"
    return player_gameweek((header + rows).encode(), rolling_five=True)


class Gameweeks(unittest.TestCase):
    def test_reversal_and_clipping(self):
        result = review("a,2,1,0,0,0,0\na,1,0,-1,0,50,1\nb,3,3,3,0,30,1")
        self.assertEqual(result.gate, "UNKNOWN")
        info = result.report["diagnostics"]
        self.assertEqual(info["rolling_five"]["zero_reasons"],
                         dict(week_one=1, first_observation=1, clipped_negative=1))
        self.assertGreater(float(info["participation"]["played"]["advantage"]), 0)
        self.assertLess(float(info["participation"]["did_not_play"]["advantage"]), 0)
        self.assertEqual(result.report["complete_cases"]["rmse"]["baseline_naive"],
                         "1.825741858351")

    def test_missing_history_and_incorrect_zero(self):
        review_data = review("a,1,0,1,0,0,0\na,2,0,,0,0,0\na,3,0,0,0,,")
        result = review_data.report["diagnostics"]["rolling_five"]
        self.assertEqual(result["mismatched_records"], [3])
        self.assertEqual(result["unresolved_records"], [4])
        self.assertEqual(result["zero_reasons"]["unexplained"], 1)

    def test_window_drops_sixth_prior(self):
        rows = ["a,1,1,60,0,10,1"] + [
            f"a,{week},1,0,{60 // (week-1)},20,1" for week in range(2, 7)]
        rows.append("a,7,0,0,0,0,0")
        info = review("\n".join(rows)).report["diagnostics"]["rolling_five"]
        self.assertEqual(info["mismatched_records"], [])
        self.assertEqual(info["zero_reasons"]["zero_mean"], 1)

    def test_reject_bad_metadata(self):
        for row in ("a,1,1,1,0,0,1", "a,01,1,1,0,10,1", "a,1,1,1,0,-1,0",
                    "a,1,1,1,0,1,yes", "a,1,1,1,0,1,1,2"):
            with self.subTest(row=row), self.assertRaises(sdk.InputError):
                review(row)
