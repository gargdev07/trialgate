"""Execute the published quickstart in an isolated working directory."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Quickstart(unittest.TestCase):
    def test_readme_commands(self):
        lines = (ROOT / "README.md").read_text(encoding="utf8").splitlines()
        commands = [line.split()[1:] for line in lines if line.startswith("    python -m ") and "unittest" not in line]
        expected = [0, 1, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1]
        self.assertEqual(len(commands), len(expected))
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            for name in ("examples", "trialgate"):
                shutil.copytree(ROOT / name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
            for args, code in zip(commands, expected):
                result = subprocess.run(
                    [sys.executable, *args], cwd=work, capture_output=True, text=True, timeout=30
                )
                self.assertEqual(result.returncode, code, f"{args}: {result.stdout} {result.stderr}")
            report = (work / "review-one/report.html").read_text(encoding="utf8")
            self.assertIn("TrialGate", report)
            self.assertIn("0.000605", report)
            self.assertIn("bootstrap", report)
            audit = (work / "audited/report.html").read_text(encoding="utf8")
            self.assertIn("Recomputed from predictions", audit)
