"""Compare bounded readers under the same CI job and monitor Python socket access."""
import importlib.util
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

from trialgate import ci, sdk


def measure(method):
    plan = Path("examples/ci.json")
    pin = sdk.fingerprint(plan.read_text())
    start = time.perf_counter()
    for _ in range(10):
        result = method(plan, pin)
    return (time.perf_counter()-start)/10, result


def main():
    with tempfile.TemporaryDirectory() as root:
        old = Path(root) / "old.py"
        old.write_bytes(subprocess.check_output(
            ["git", "show", "2ef0c60a07ae6728d57a939d8b201fe06ed15fdb:trialgate/ci.py"]))
        spec = importlib.util.spec_from_file_location("trialgate.old_ci", old)
        original = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(original)
        times = [[], []]
        methods = (original.audit, ci.audit)
        for i in range(5):
            for j in (i%2, 1-i%2):
                elapsed, result = measure(methods[j])
                times[j].append(elapsed)
                if i == j == 0:
                    reference = result
                if result != reference or result["gate"] != "PASS":
                    raise RuntimeError("Changed verdict")
        for method, samples in zip(methods, times):
            tracemalloc.start()
            measure(method)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            print(method.__module__, statistics.median(samples), peak)

    # Observe all documented CLI invocations under isolated Python.
    import runpy
    import shutil
    examples = runpy.run_path("tests/test_cli.py")["EXAMPLES"]
    with tempfile.TemporaryDirectory() as root:
        shutil.copytree("examples", Path(root)/"examples")
        program = """
import runpy,sys
def monitor(event, args):
    if event.startswith("socket."):
        print("SOCKET_EVENT", event, file=sys.stderr)
sys.addaudithook(monitor)
sys.path.insert(0, sys.argv.pop(1))
sys.path.insert(1, ".")
runpy.run_module(sys.argv.pop(1),run_name="__main__")
"""
        count = 0
        for page, expected in examples.items():
            commands = [line.split()[2:] for line in Path(page).read_text(encoding="utf8").splitlines()
                        if line.startswith("    python -m ")]
            for command, code in zip(commands, expected, strict=True):
                run = subprocess.run([sys.executable, "-I", "-c", program, str(Path.cwd()), *command],
                                     cwd=root, capture_output=True, timeout=120)
                if run.returncode != code or b"SOCKET_EVENT" in run.stderr:
                    raise RuntimeError((command, run.returncode, run.stderr[:500]))
                count += 1
        print("No Python socket events", count)


if __name__ == "__main__":
    main()
