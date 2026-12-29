"""Time automated first use of a trusted wheel away from the checkout."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from benchmarks.scale import POLICY


def run(wheel, root):
    python = root / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def step(label, args, code=0):
        start = time.perf_counter()
        proc = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=180)
        if proc.returncode != code:
            raise RuntimeError(label, proc.returncode, proc.stderr)
        print(label, round(time.perf_counter()-start, 4), flush=True)
        return proc.stdout.strip()

    step("venv", [sys.executable, "-m", "venv", "env"])
    step("install", [python, "-I", "-m", "pip", "install", "--no-deps", "--no-index", wheel])
    cli = [python, "-I", "-m", "trialgate"]
    print(step("version", [*cli, "--version"]))
    t = time.perf_counter()
    (root / "policy.json").write_text(json.dumps(POLICY))
    (root / "targets").write_text("task,unit,sample,target\nload,home,x,10\n")
    (root / "predictions").write_text("task,unit,sample,target,baseline,candidate\nload,home,x,10,11,13\n")
    print("generate", time.perf_counter()-t)
    pin = step("pin", [*cli, "stream", "policy.json", "targets"])
    verdict = step("decision", [*cli, "stream", "policy.json", "targets", "predictions",
                                "--expect-policy", pin, "-o", "report.json"], 1)
    if "FAIL" not in verdict or json.loads((root / "report.json").read_text())["decision"]["eligible"]:
        raise RuntimeError("Failed comparison escaped")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(Path(sys.argv[1]).resolve(strict=True), Path(directory))
