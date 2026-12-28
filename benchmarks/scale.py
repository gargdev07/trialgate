"""Process benchmark on the public UCI 235 archive, see scale-v1.md."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from array import array
from collections import deque
from decimal import Decimal
from pathlib import Path

from trialgate import streaming

POLICY = dict(schema="paired/v1", name="power", metric="mae", direction="lower",
              baseline="daily", candidate="previous",
              tasks={"load": dict(units=["home"], rules={"mean": "1"})})


def peak_kib():
    """Peak resident memory of the verifier process, including Python."""
    if sys.platform == "win32":
        import ctypes as ct
        from ctypes import wintypes

        class Counters(ct.Structure):
            _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ct.c_size_t), ("other", ct.c_size_t * 7)]

        counters = Counters()
        current = ct.windll.kernel32.GetCurrentProcess
        current.restype = wintypes.HANDLE
        read = ct.windll.psapi.GetProcessMemoryInfo
        read.argtypes = (wintypes.HANDLE, ct.POINTER(Counters), wintypes.DWORD)
        if not read(current(), ct.byref(counters), ct.sizeof(counters)):
            raise ct.WinError()
        return counters.peak // 1024
    return int(Path("/proc/self/status").read_text().split("VmHWM:")[1].split()[0])


def measure(folder, pin):
    peak_kib()  # Load platform-specific monitoring code before timing.
    start = time.perf_counter()
    result = streaming.paired(POLICY, folder / "targets", folder / "predictions", expect_policy=pin)
    print(json.dumps(dict(seconds=time.perf_counter() - start,
                          peak_kib=peak_kib(),
                          gate=result.gate, report=result.report)))


def reference(archive):
    """Parse again via Decimal, use indexed columns and integer milli-kW."""
    with archive.open("household_power_consumption.txt") as source:
        next(source)
        data = array("i")
        for row in source:
            field = row.decode("ascii").split(";")[2]
            if field in ("", "?"):
                data.append(-1)
            else:
                value = Decimal(field) * 1000
                if value < 0 or int(value) != value:
                    raise ValueError(field)
                data.append(int(value))
    if len(data) != 2075259:
        raise ValueError("Unexpected row count")
    n = a = b = 0
    for i in range(1440, len(data)):
        y, day, last = data[i], data[i-1440], data[i-1]
        if min(y, day, last) >= 0:
            a += abs(day - y)
            b += abs(last - y)
            n += 1
            if n in (10000, 100000, 1000000):
                yield n, a, b
    yield n, a, b


def run(path, folder):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != "9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff":
        raise ValueError("Unexpected UCI archive")
    print(digest, flush=True)
    targets, estimates = folder / "targets", folder / "predictions"
    with zipfile.ZipFile(path) as archive, archive.open("household_power_consumption.txt") as source:
        expected = dict((n, (a, b)) for n, a, b in reference(archive))
        print("Excluded", 2075259 - max(expected), flush=True)
        if next(source).split(b";")[2] != b"Global_active_power":
            raise ValueError("Wrong column")
        history = deque(maxlen=1440)
        count = 0
        with targets.open("wb") as left, estimates.open("wb") as right:
            left.write(b"task,unit,sample,target\n")
            right.write(b"task,unit,sample,target,baseline,candidate\n")
            for i, row in enumerate(source):
                y = row.split(b";", 3)[2]
                if len(history) == 1440:
                    daily, previous = history[0], history[-1]
                    if all(x not in (b"?", b"") for x in (daily, previous, y)):
                        line = b"load,home,%07d," % i + y
                        left.write(line + b"\n")
                        right.write(b",".join((line, daily, previous)) + b"\n")
                        count += 1
                        if count in expected:
                            left.flush()
                            right.flush()
                            verify(folder, count, expected[count])
                history.append(y)
        if count != max(expected) or count != 2037803 or len(expected) != 4:
            raise RuntimeError("Unexpected coverage")


def verify(folder, count, errors):
    pin = streaming.paired_pin(POLICY, folder / "targets")
    raw = subprocess.check_output([sys.executable, "-m", "benchmarks.scale", str(folder), pin])
    metrics = json.loads(raw)
    report = metrics.pop("report")
    scores = [f"{Decimal(e) / (1000 * count):.12f}" for e in errors]
    actual = [line.split(",")[-1] for line in report["scores"].splitlines()[1:]]
    gate = "PASS" if Decimal(scores[1]) <= Decimal(scores[0]) else "FAIL"
    if (actual != scores or gate != metrics["gate"] or
            report["counts"] != [["load", "home", count]]):
        raise RuntimeError("Independent check failed")
    if count == 2037803 and report["sha256"] != (
            "36706f8abad53957dc404ce92df7f53a349b7306c6441ce9abe08db9e6e075a3"):
        raise RuntimeError("Full stream report drift")
    print(json.dumps(dict(n=count, scores=scores, sha256=report["sha256"], **metrics)), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        measure(Path(sys.argv[1]), sys.argv[2])
    else:
        with tempfile.TemporaryDirectory() as directory:
            run(Path(sys.argv[1]), Path(directory))
