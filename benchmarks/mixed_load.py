"""Two Linux workers sharing immutable inputs. See resilience-plan.md."""
import json
import math
import os
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

from benchmarks.endurance import POLICY, POWER, fixture, peak_kib
from trialgate import sdk, streaming


def prepare(root, archive):
    left, right = fixture(root, 100000, archive)
    swapped = root / "swapped"
    totals = [Decimal(0), Decimal(0)]
    with right.open("rb") as source, swapped.open("wb") as dest:
        dest.write(next(source))
        for count, line in enumerate(source, 1):
            prefix, target, a, b = line.rstrip().rsplit(b",", 3)
            for j, value in enumerate((a, b)):
                totals[j] += abs(Decimal(value.decode()) - Decimal(target.decode()))
            dest.write(b",".join((prefix, target, b, a)) + b"\n")
    if count != 100000 or totals[0] <= totals[1]:
        raise ValueError("Unexpected fixture")
    return left, right, swapped, streaming.paired_pin(POLICY, left), [
        format(x/count, ".12f") for x in totals]


def cycle(inputs):
    left, right, swapped, pin, scores = inputs
    for path, gate, expected, digest in ((right, "PASS", scores, POWER),
                                         (swapped, "FAIL", scores[::-1], None)):
        result = streaming.paired(POLICY, left, path, expect_policy=pin, expect_report=digest)
        observed = [row.split(",")[-1] for row in result.report["scores"].splitlines()[1:]]
        if result.gate != gate or observed != expected:
            raise ValueError("Decision or Decimal MAE disagreement")
    try:
        streaming.paired(POLICY, left, swapped, expect_policy=pin, expect_report=POWER)
    except sdk.InputError as exc:
        if str(exc) != "Report mismatch":
            raise
    else:
        raise ValueError("Swapped report accepted against original digest")


def worker(inputs, seconds):
    cycle(inputs)
    peak, descriptors = peak_kib(), len(os.listdir("/proc/self/fd"))
    times = []
    start, cpu = time.perf_counter(), time.process_time()
    while time.perf_counter() - start < seconds:
        begin = time.perf_counter()
        cycle(inputs)
        times.append(time.perf_counter() - begin)
    stop = time.perf_counter()
    growth = peak_kib() - peak
    if growth > 32768 or descriptors != len(os.listdir("/proc/self/fd")):
        raise ValueError("Worker resource growth")
    return dict(pid=os.getpid(), start=start, stop=stop, cycles=len(times),
                cpu=time.process_time()-cpu, peak_growth_kib=growth, fd=descriptors,
                median=statistics.median(times), p95=sorted(times)[math.ceil(len(times)*.95)-1])


def main(seconds, archive):
    if not 1 <= seconds <= 14400:
        raise ValueError("Expected 1 to 14400 seconds")
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(2) as pool:
        inputs = prepare(Path(folder), archive)
        print("Independent decimal scores", inputs[-1], flush=True)
        jobs = [pool.submit(worker, inputs, seconds) for _ in range(2)]
        results = [job.result() for job in jobs]
        overlap = min(r["stop"] for r in results) - max(r["start"] for r in results)
        if overlap < .95*seconds or len({r["pid"] for r in results}) != 2:
            raise ValueError("Insufficient concurrent execution")
        print(json.dumps(dict(workers=results, overlap=overlap)))


if __name__ == "__main__":
    main(int(sys.argv[1]), Path("power.zip"))
