"""Consumer-side validation of CLI JSON, JUnit counts and gate exit codes."""
import json
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

import jsonschema
from junitparser import JUnitXml

ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify(folder):
    schema = json.loads((ROOT / "docs/ci-report.schema.json").read_text(encoding="utf8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    original = json.loads((ROOT / "examples/original.json").read_text())
    (folder / "policy.json").write_text(json.dumps(original))
    scores = (ROOT / "examples/original.csv").read_text()
    cases = [
        ("FAIL", scores, 1, (1, 0)),
        ("UNKNOWN", scores.splitlines()[0]+"\n", 2, (0, 1)),
        ("ERROR", scores, 3, (0, 1)),
    ]
    plan = dict(schema="ci/v1", checks={"fixed": dict(
        kind="paired", inputs=dict(policy="policy.json", scores="scores.csv"), pins=dict(policy=digest(original)))})
    (folder / "ci.json").write_text(json.dumps(plan))
    for gate, data, exit_code, counts in cases:
        (folder / "scores.csv").write_text(data)
        target = folder / gate
        pin = digest(plan) if gate != "ERROR" else "0"*64
        result = subprocess.run([sys.executable, "-m", "trialgate", "ci", str(folder/"ci.json"),
                                 "--expect-plan", pin, "-o", str(target)], timeout=60)
        obj = json.loads((target / "report.json").read_text())
        jsonschema.validate(obj, schema)
        stamp = obj.pop("sha256")
        xml = JUnitXml.fromfile(str(target / "junit.xml"))
        if (result.returncode != exit_code or obj["gate"] != gate or digest(obj) != stamp
                or xml.tests != 1 or (xml.failures, xml.errors) != counts):
            raise ValueError(f"Inconsistent consumer output for {gate}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        verify(Path(directory))
    print("Consumer checks matched")
