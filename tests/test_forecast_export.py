import hashlib
import unittest
from pathlib import Path

from examples.forecast_export import reconcile
from trialgate import sdk


class ExportTest(unittest.TestCase):
    raw = (Path(__file__).resolve().parents[1]/"examples/gameweeks.csv").read_bytes()

    def test_bytes_and_coverage(self):
        for data in (self.raw, b"\xef\xbb\xbf"+self.raw.replace(b"\r\n", b"\n")):
            result = reconcile(data, reported=["1", "1.333333333333"])
            self.assertEqual(result["source_sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(result["coverage"], "0.750000000000")
            self.assertEqual(result["reconstructed_minus_reported"]["candidate"], "0.333333333333")
            self.assertEqual(result["historical"]["zeros"]["actual"], 2)
            self.assertEqual(result["above_average_missing"], ["2"])
            self.assertEqual((result["best"], result["worst"]), (["1"], ["2"]))
            self.assertFalse(result["eligible"])
            self.assertEqual(result["status"], "UNKNOWN")

    def test_alternate_and_incomplete(self):
        data = b"gameweek,player,actual,baseline,prediction\n1,p,,0,1\n"
        result = reconcile(data, "player")
        self.assertEqual(result["best"], [])
        self.assertEqual(result["weeks"]["1"]["missing_actual"], 1)
        with self.assertRaises(ValueError):
            reconcile(data)
        with self.assertRaises(ValueError):
            reconcile(data, "player", ["0", "1"])

    def test_invalid(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            reconcile(self.raw+b"p1,1,1,1,1\n")
        with self.assertRaises(sdk.InputError):
            reconcile(self.raw.replace(b"p1,1,3", b"p1,1,NaN"))
        with self.assertRaises(ValueError):
            reconcile(self.raw.replace(b"baseline", b"prediction"))
