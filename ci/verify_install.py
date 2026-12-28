"""Check the sdist, its derived wheel and installed CLI outside the source tree."""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(work):
    # By default build creates the wheel from the sdist in isolated environments.
    subprocess.run([sys.executable, "-m", "build", "--outdir", str(work)], cwd=ROOT, check=True)
    archive, = work.glob("*.tar.gz")
    wheel, = work.glob("*.whl")
    expected = {"LICENSE", "pyproject.toml", "MANIFEST.in", "action.yml", "trialgate/py.typed"}
    expected.update(p.name for p in ROOT.glob("*.md"))
    for directory in ("examples", "docs", "ci", "benchmarks", "trialgate", "tests"):
        for path in (ROOT / directory).rglob("*"):
            if path.suffix in {".md", ".py", ".yml", ".csv", ".json"}:
                expected.add(path.relative_to(ROOT).as_posix())
    with tarfile.open(archive) as src:
        files = {item.name.split("/", 1)[1] for item in src if item.isfile()}
        check(expected <= files, f"Missing sources: {expected - files}")
        extras = {p for p in files - expected - {"PKG-INFO", "setup.cfg"}
                  if not p.startswith("trialgate_ml.egg-info/")}
        check(not extras, f"Unexpected sources: {extras}")
    with zipfile.ZipFile(wheel) as package:
        files = set(package.namelist())
        metadata, = (p for p in files if p.endswith(".dist-info/METADATA"))
        info = BytesParser().parsebytes(package.read(metadata))
        check(info["Name"] == "trialgate-ml" and not info["Requires-Dist"], "Unexpected dependencies or name")
        check(info["License-Expression"] == "MIT", "Incorrect license metadata")
        check(any(p.endswith("/LICENSE") and package.read(p) == (ROOT / "LICENSE").read_bytes()
                  for p in files), "Missing MIT license")
        runtime = {p for p in files if not p.startswith(metadata.rsplit("/", 1)[0] + "/")}
        check(runtime == {p for p in expected if p.startswith("trialgate/")}, "Unexpected wheel contents")
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env["PYTHONNOUSERSITE"] = "1"

    def run(*args):
        return subprocess.check_output(args, cwd=work, text=True, env=env).strip()

    run(sys.executable, "-m", "venv", "env")
    scripts = work / "env" / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    cli = scripts / ("trialgate.exe" if os.name == "nt" else "trialgate")
    run(python, "-m", "pip", "install", "--no-index", "--no-deps", wheel)
    run(python, "-m", "pip", "check")
    for args in [(cli,), (python, "-m", "trialgate")]:
        check(run(*args, "--version") == "TrialGate " + info["Version"], "Version mismatch")
        run(*args, "--help")
    run(python, ROOT / "tests/test_cli.py")
    if os.environ.get("TRIALGATE_REPEAT_BUILD") == "1":
        run(sys.executable, "-m", "twine", "check", "--strict", archive, wheel)
        repeat = work / "repeat"
        subprocess.run([sys.executable, "-m", "build", "--outdir", str(repeat)],
                       cwd=ROOT, check=True)
        check(wheel.read_bytes() == (repeat / wheel.name).read_bytes(), "Wheel drift")
        checksums = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
                            for path in (wheel, archive))
        print(checksums, end="")
        if output := os.environ.get("TRIALGATE_PACKAGE_DIR"):
            directory = Path(output)
            directory.mkdir(exist_ok=False)
            for path in (wheel, archive):
                shutil.copyfile(path, directory / path.name)
            (directory / "SHA256SUMS").write_text(checksums, encoding="ascii", newline="\n")
    print("Verified distributions, clean installation, CLI examples and historical replay")


if __name__ == "__main__":
    if os.environ.get("TRIALGATE_REPEAT_BUILD") == "1":
        os.environ["SOURCE_DATE_EPOCH"] = "1704067200"
    with tempfile.TemporaryDirectory() as directory:
        verify(Path(directory))
