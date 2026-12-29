"""Check internal navigation, CLI discovery and release identifiers."""
import contextlib
import io
import re
import unittest
from pathlib import Path

from trialgate.__main__ import main
from trialgate.core import VERSION

ROOT = Path(__file__).resolve().parents[1]


class Documentation(unittest.TestCase):
    def test_relative_links(self):
        for folder in (ROOT, ROOT / "docs", ROOT / "benchmarks"):
            for page in folder.glob("*.md"):
                text = page.read_text(encoding="utf8")
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    if "://" in link or link.startswith("mailto:"):
                        continue
                    with self.subTest(page=page.name, link=link):
                        path, _, anchor = link.partition("#")
                        target = (page.parent / path).resolve() if path else page
                        self.assertTrue(target.exists())
                        if anchor:
                            headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf8"), re.M)
                            self.assertIn(anchor, [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                                   for h in headings])

    def test_version_and_commands(self):
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn("Version " + VERSION + " |", readme)
        self.assertIn('version = "' + VERSION + '"', (ROOT / "pyproject.toml").read_text())
        self.assertIn("## " + VERSION + "\n", (ROOT / "CHANGELOG.md").read_text(encoding="utf8"))
        for command in "lock verify rescore explore amend confirm replay inspect numeric forecast outcome calibrate ci stream retrospective".split():
            self.assertIn(f"`{command}`", readme)
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream), self.assertRaises(SystemExit) as exit_status:
                main([command, "--help"])
            self.assertEqual(exit_status.exception.code, 0)
            self.assertIn("trialgate " + command, stream.getvalue())

    def test_workflow_matches_template_when_installed(self):
        from trialgate.sdk import fingerprint

        pin = fingerprint((ROOT / "examples/ci.json").read_text(encoding="utf8"))
        self.assertIn(pin, (ROOT / "ci/tests.yml").read_text(encoding="utf8"))
        active = ROOT / ".github/workflows/tests.yml"
        if active.exists():
            self.assertEqual(active.read_bytes(), (ROOT / "ci/tests.yml").read_bytes())
