"""Run from a repository checkout with the RC1 commit available."""
import importlib.util
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from benchmarks.endurance import POLICY, fixture
from trialgate import streaming


def compare(folder):
    previous = folder / "baseline.py"
    previous.write_bytes(subprocess.check_output(
        ["git", "show", "2ef0c60a07ae6728d57a939d8b201fe06ed15fdb:trialgate/streaming.py"]))
    spec = importlib.util.spec_from_file_location("trialgate.rc1_stream", previous)
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    left, right = fixture(folder, 100000)
    pin = baseline.paired_pin(POLICY, left)
    methods = [baseline.paired, streaming.paired]
    times = [[], []]
    reference = methods[0](POLICY, left, right, expect_policy=pin)
    if reference.report["scores"].splitlines()[1:] != [
            "load,home,daily,2.000000000000", "load,home,previous,1.000000000000"]:
        raise ValueError("Unexpected scores")
    for i in range(5):
        for j in (i % 2, 1 - i % 2):
            start = time.perf_counter()
            result = methods[j](POLICY, left, right, expect_policy=pin)
            times[j].append(time.perf_counter()-start)
            if reference != result:
                raise ValueError("Changed result")
    a, b = map(statistics.median, times)
    print(times, a, b, 100*(a-b)/a, reference.sha256)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        compare(Path(directory))
