"""RC2 stress, handoff and sustained verification. See rc2-plan.md."""
import hashlib
import json
import math
import os
import platform
import shutil
import statistics
import sys
import tempfile
import time
import zipfile
from collections import deque
from pathlib import Path

from benchmarks.scale import POLICY, peak_kib
from trialgate import sdk, streaming

POWER = "5cc3e4fd0237d6f0a3487cebd916777d23a49c0b003104b2329b126c14db1d3a"


def fixture(folder, n, archive=None):
    if shutil.disk_usage(folder).free < 2_000_000_000:
        raise RuntimeError("Insufficient free temporary space")
    left, right = folder / "targets", folder / "predictions"
    with left.open("wb") as a, right.open("wb") as b:
        a.write(b"task,unit,sample,target\n")
        b.write(b"task,unit,sample,target,baseline,candidate\n")
        if archive is None:
            for i in range(n):
                prefix = b"load,home,%08d,10" % i
                a.write(prefix + b"\n")
                b.write(prefix + b",12,11\n")
        else:
            if hashlib.sha256(archive.read_bytes()).hexdigest() != (
                    "9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff"):
                raise ValueError("Archive drift")
            history = deque(maxlen=1440)
            with zipfile.ZipFile(archive) as z, z.open("household_power_consumption.txt") as stream:
                next(stream)
                for i, line in enumerate(stream):
                    y = line.split(b";", 3)[2]
                    if len(history) == 1440 and all(v not in (b"?", b"")
                                                    for v in (history[0], history[-1], y)):
                        prefix = b"load,home,%07d," % i + y
                        a.write(prefix + b"\n")
                        b.write(b",".join((prefix, history[0], history[-1])) + b"\n")
                        n -= 1
                        if not n:
                            break
                    history.append(y)
    return left, right


def one(folder, n):
    left, right = fixture(folder, n)
    start = time.perf_counter()
    pin = streaming.paired_pin(POLICY, left)
    prep = time.perf_counter()-start
    cpu, start = time.process_time(), time.perf_counter()
    result = streaming.paired(POLICY, left, right, expect_policy=pin)
    elapsed, cpu = time.perf_counter()-start, time.process_time()-cpu
    if (result.gate != "PASS" or result.report["scores"].splitlines()[1:] !=
            ["load,home,daily,2.000000000000", "load,home,previous,1.000000000000"]
            or result.report["counts"] != [["load", "home", n]]):
        raise ValueError("Reference mismatch")
    print(json.dumps(dict(rows=n, seconds=elapsed, pin_s=prep, cpu=cpu, cpu_pct=100*cpu/elapsed,
                          rate=n/elapsed, peak_kib=peak_kib(), digest=result.sha256,
                          bytes=left.stat().st_size+right.stat().st_size,
                          output_bytes=len(json.dumps(result.report, separators=(",", ":"))))),
          flush=True)
    return pin, result.sha256


def consume(folder):
    left, right = folder / "targets", folder / "predictions"
    args = dict(expect_policy=os.environ["PIN"], expect_report=os.environ["REPORT"])
    result = streaming.paired(POLICY, left, right, **args)
    result.require_pass()
    with right.open("r+b") as stream:
        stream.seek(-3, 2)
        stream.write(b"10\n")
    try:
        streaming.paired(POLICY, left, right, **args)
    except sdk.InputError as error:
        if str(error) != "Report mismatch":
            raise
        print("Matched original and rejected changed prediction", result.sha256)
        return
    raise RuntimeError("Changed report accepted")


def sustain(folder, seconds):
    left, right = fixture(folder, 100000, Path("power.zip"))
    pin = streaming.paired_pin(POLICY, left)

    def audit():
        streaming.paired(POLICY, left, right, expect_policy=pin, expect_report=POWER).require_pass()

    audit()
    baseline = peak_kib()
    descriptors = len(os.listdir("/proc/self/fd"))
    times = []
    start, cpu = time.perf_counter(), time.process_time()
    while time.perf_counter()-start < seconds:
        tick = time.perf_counter()
        audit()
        times.append(time.perf_counter()-tick)
        if len(times) % 100 == 0:
            print("checkpoint", len(times), peak_kib(), flush=True)
    wall, cpu = time.perf_counter()-start, time.process_time()-cpu
    current = len(os.listdir("/proc/self/fd"))
    count = len(times)
    print(json.dumps(dict(completed=count, seconds=wall, cpu=cpu, cpu_pct=100*cpu/wall,
                          rows_per_second=100000*count/wall, peak_kib=peak_kib(), initial_kib=baseline,
                          fd_before=descriptors, fd_after=current, median=statistics.median(times),
                          p95=sorted(times)[math.ceil(count*.95)-1] if count >= 100 else None,
                          p99=sorted(times)[math.ceil(count*.99)-1] if count >= 500 else None)))
    if current != descriptors or peak_kib()-baseline > 32768:
        raise RuntimeError("Resource growth threshold exceeded")


if __name__ == "__main__":
    print(platform.platform(), platform.python_version(), os.cpu_count())
    command = sys.argv[1]
    if command == "send":
        folder = Path("handoff")
        folder.mkdir()
        (folder / "policy.json").write_text(json.dumps(POLICY), encoding="ascii")
        pin, digest = one(folder, 100000)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as output:
            print("pin=" + pin, "report=" + digest, sep="\n", file=output)
    elif command == "receive":
        consume(Path("handoff"))
    elif command == "stress":
        for size in (100, 1000, 10000, 100000, 1000000, 5000000, 10000000):
            with tempfile.TemporaryDirectory() as root:
                one(Path(root), size)
    elif command == "sustain":
        with tempfile.TemporaryDirectory() as root:
            sustain(Path(root), int(sys.argv[2]))
    else:
        raise ValueError("Unknown task")
