import json
import unittest
from datetime import datetime, timedelta, timezone

from benchmarks.segment_report import summarize


class SegmentEvidence(unittest.TestCase):
    def setUp(self):
        jobs = []
        self.logs = []
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        worker = dict(pid=1, start=10, stop=14410, cycles=3, peak_growth_kib=42)
        for i in range(12):
            name = f"segment ({i+1})"
            end = start+timedelta(hours=4)
            jobs.append(dict(name=name, conclusion="success",
                             startedAt=start.isoformat(), completedAt=end.isoformat()))
            self.logs.append(name+"\tverify\t"+end.isoformat()+" "+json.dumps(
                dict(workers=[worker, dict(worker, pid=2)], overlap=14400)))
            start = end+timedelta(seconds=2)
        self.run_info = dict(attempt=1, headSha="abc", jobs=jobs, conclusion="success")

    def test_distinct_segments_and_gaps(self):
        data = summarize(self.run_info, "\n".join(reversed(self.logs)), "abc")
        self.assertEqual(data["outcomes"], 216)
        self.assertEqual(data["segments"][-1]["job_gap_s"], 2)

    def test_incomplete_or_inconsistent(self):
        logs = "\n".join(self.logs)
        for changed in ("\n".join(self.logs[:-1]), logs+"\n"+self.logs[0],
                        logs.replace("14410", "14409"), logs.replace("14400", "100"),
                        logs.replace('"pid": 2', '"pid": 1')):
            with self.assertRaises(ValueError):
                summarize(self.run_info, changed, "abc")
        for change in (dict(headSha="def"), dict(attempt=2), dict(conclusion="cancelled")):
            with self.assertRaises(ValueError):
                summarize(dict(self.run_info, **change), logs, "abc")
