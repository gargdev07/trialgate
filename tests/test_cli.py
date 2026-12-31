"""Exercise published commands in isolation, optionally against an installed wheel."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {
    "README.md": [0, 1, 0, 2, 0, 0, 0],
    "docs/integration.md": [0, 0],
    "docs/streaming.md": [0, 0, 0],
    "docs/historical.md": [2, 2],
    "docs/closure.md": [0, 2, 0, 2],
    "docs/outcomes.md": [0, 0, 0],
    "docs/temporal.md": [0, 0],
    "docs/forecast.md": [0, 0, 0],
    "docs/paired.md": [0] * 6,
    "docs/diagnostics.md": [0, 1],
    "docs/features.md": [0, 0],
    "docs/joint.md": [0, 1],
    "docs/probe.md": [0, 0],
    "docs/numeric.md": [0, 0, 1, 1],
}


class Quickstart(unittest.TestCase):
    def command(self, work, args, code):
        result = subprocess.run([sys.executable, "-m", *args], cwd=work,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, code, f"{args}: {result.stdout} {result.stderr}")
        return result.stdout

    def test_documented_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            if __name__ != "__main__":
                shutil.copytree(ROOT / "trialgate", work / "trialgate", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "examples", work / "examples")
            for page, expected in EXAMPLES.items():
                text = (ROOT / page).read_text(encoding="utf8")
                commands = [line.split()[2:] for line in text.splitlines()
                            if line.startswith("    python -m ")]
                self.assertEqual(len(commands), len(expected), page)
                for args, code in zip(commands, expected):
                    if args[:2] == ["trialgate", "coverage"]:
                        for name in ("source", "routes"):
                            path = work / "examples" / f"work-{name}.json"
                            value = json.loads(path.read_text(encoding="utf8"))
                            raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
                            args[args.index(name.upper())] = hashlib.sha256(raw).hexdigest()
                    stdout = self.command(work, args, code)
                    if args[:2] == ["trialgate", "coverage"]:
                        self.assertIn("UNKNOWN Verdict pass 1/1 100.00% Verified 1/3 33.33% Unrouted 1", stdout)
                    if page == "docs/integration.md":
                        self.assertIn("PASS", stdout)
                    if page == "docs/closure.md" and args[:2] == ["trialgate", "outcome"]:
                        self.assertIn("expired", stdout)
                        self.assertIn("coverage 1/2", stdout)
                    if page == "docs/closure.md" and args[:2] == ["trialgate", "calibrate"]:
                        self.assertIn("Calibration MATCH", stdout)
                    if page == "README.md" and code == 1:
                        self.assertIn(text.split("```text\n")[1].split("```")[0], stdout)
                    if page == "docs/features.md" and args[0] == "trialgate":
                        self.assertIn("INSPECT CLEAR", stdout)
                        self.assertIn("Exploratory signal", stdout)
                        self.assertIn("Coverage feature_tests", stdout)
            report = (work / "review-one/report.html").read_text(encoding="utf8")
            for term in ("TrialGate", "0.000605", "bootstrap"):
                self.assertIn(term, report)
            audit = (work / "audited/report.html").read_text(encoding="utf8")
            self.assertIn("Recomputed from predictions", audit)
            old = ROOT / "tests/fixtures/v040-failed.json"
            pin = "b6e687b038a154afdb94bcad94930c62e933d6696ec6e1e5b5c43661cc2f3883"
            stdout = self.command(work, ["trialgate", "replay", str(old), "--expect", pin], 1)
            self.assertIn("Replay matched " + pin, stdout)
            self.assertIn("forecast max missed by 0.000605", stdout)


if __name__ == "__main__":
    unittest.main()
