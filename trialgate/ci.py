"""Portable offline CI runner. Only fixed vocabulary and trusted check IDs leave the job."""
import json
import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from . import coverage, routing, sdk, sources, stages, streaming
from .core import VERSION, digest, ident, parse, require

# Function, allowed file arguments, mandatory trust anchors, optional parameters.
CHECKS = {
    "stages": (stages.audit, "policy trace", "policy trace", ""),
    "source_paired": (sources.paired, "policy targets predictions manifest", "policy source", ""),
    "source_forecast": (sources.forecast, "policy actuals predictions receipt", "policy source", ""),
    "routing": (routing.audit, "policy source rules evidence", "policy source rules evidence", ""),
    "stream": (streaming.paired, "policy targets predictions", "policy", ""),
    "paired": (sdk.paired, "policy scores targets predictions manifest", "policy", ""),
    "replay": (sdk.replay, "bundle", "bundle", ""),
    "inspect": (sdk.inspect, "policy inventory predictions vectors features reliance probe", "policy",
                "metadata_iid metadata_groups joint class_report ordinal radius"),
    "numeric": (sdk.numeric, "policy reference candidate", "policy", ""),
    "forecast": (sdk.forecast, "policy actuals predictions receipt", "policy", ""),
    "coverage": (coverage.audit, "policy executions checks source routes",
                 "policy checks source routes", "as_of"),
    "outcome": (sdk.outcome, "policy executions checks", "policy checks", "as_of"),
    "calibrate": (sdk.calibrate, "suite runs", "suite runs", ""),
}
CODES = {"PASS": 0, "FAIL": 1, "UNKNOWN": 2, "ERROR": 3}


def read_file(path):
    require(path.is_file(), "Expected a regular file")
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        require(size <= sdk.MAX_BYTES, "File exceeds 16 MB")
        data = stream.read(size + 1)
        require(len(data) == size, "Input changed during read")
    return data.decode("utf-8-sig")


def load_input(root, relative, *, file_backed=False):
    require(isinstance(relative, str) and re.fullmatch(r"[a-zA-Z0-9_./ -]+", relative)
            and all(part not in ("", ".", "..") for part in relative.split("/")), "Invalid input path")
    path = (root / relative).resolve(strict=True)
    require(path.is_relative_to(root), "Input outside plan directory")
    return path if file_backed else read_file(path)


def evaluate(root, check):
    require(type(check) is dict and {"kind", "inputs", "pins"} <= check.keys()
            <= {"kind", "inputs", "pins", "options"}, "Invalid check")
    kind = check["kind"]
    require(isinstance(kind, str) and kind in CHECKS, "Unknown kind")
    function, files, trust, parameters = CHECKS[kind]
    inputs, pins, options = check["inputs"], check["pins"], check.get("options", {})
    require(type(inputs) is dict and inputs.keys() <= set(files.split()), "Unknown file argument")
    require(type(options) is dict and options.keys() <= set(parameters.split()), "Unknown option")
    expected = set(trust.split())
    if kind == "stream" and isinstance(pins, dict) and "report" in pins:
        expected.add("report")
    if kind in ("forecast", "source_forecast") and "receipt" in inputs:
        expected.add("receipt")
    require(type(pins) is dict and pins.keys() == expected and all(
        isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in pins.values()), "Invalid pins")
    arguments = {name: load_input(root, path, file_backed=kind == "stream" and name != "policy")
                 for name, path in inputs.items()}
    anchors = {"expect_" + name: value for name, value in pins.items()}
    return function(**arguments, **anchors, **options).summary()


def aggregate(rows):
    states = {row["gate"] for row in rows.values()}
    for gate in ("ERROR", "FAIL", "UNKNOWN", "PASS"):
        if gate in states:
            return gate
    return "UNKNOWN"  # Diagnostics alone cannot qualify a build.


def audit(plan, expect_plan):
    """Validate the plan before resolving evidence, then run every declared check."""
    path = Path(plan).resolve(strict=True)
    data = parse(read_file(path))
    require(digest(data) == expect_plan, "Plan digest mismatch")
    require(type(data) is dict and set(data) == {"schema", "checks"} and data["schema"] == "ci/v1",
            "Invalid plan schema")
    checks = data["checks"]
    require(type(checks) is dict and 1 <= len(checks) <= 64 and all(ident(k) for k in checks),
            "Expected 1 to 64 named checks")
    rows = {}
    for name, check in sorted(checks.items()):
        try:
            rows[name] = evaluate(path.parent, check)
        except (ValueError, TypeError, OSError, RuntimeError):
            # Never forward exception messages containing data or workflow commands.
            rows[name] = dict(kind="invalid", status="INVALID_INPUT", gate="ERROR", sha256=None)
    return build(rows, expect_plan)


def build(rows, pin):
    report = dict(schema="ci-report/v1", version=VERSION, plan_sha256=pin, checks=rows,
                  gate=aggregate(rows))
    report["sha256"] = digest(report)
    return report


def markdown(report):
    lines = ["## TrialGate · " + report["gate"], "",
             "| Check | Audit | Native status | Gate |", "|---|---|---|---|"]
    for name, row in report["checks"].items():
        lines.append(f"| `{name}` | {row['kind']} | {row['status']} | {row['gate']} |")
    guidance = {
        "ERROR": "Check plan pins, file paths and input schemas before rerunning.",
        "FAIL": "Inspect the failed comparison in the private native report. Keep the original policy.",
        "UNKNOWN": "Resolve missing evidence or add a qualifying check before promotion.",
        "PASS": "Only the pinned checks qualify. Verify collection provenance separately.",
    }
    lines.extend(["", guidance[report["gate"]], "", "Advisory checks cannot authorize a build. Review raw evidence privately.",
                  "", f"Report `{report['sha256']}`", ""])
    return "\n".join(lines)


def junit(report):
    suite = ET.Element("testsuite", name="TrialGate")
    for name, row in report["checks"].items():
        case = ET.SubElement(suite, "testcase", classname="trialgate." + row["kind"], name=name)
        tag = {"FAIL": "failure", "UNKNOWN": "error", "ERROR": "error", "ADVISORY": "skipped"}.get(row["gate"])
        if tag:
            ET.SubElement(case, tag, message=row["status"])
    if report["gate"] == "UNKNOWN" and not suite.findall("testcase/error"):
        case = ET.SubElement(suite, "testcase", classname="trialgate", name="qualification")
        ET.SubElement(case, "error", message="No qualifying check")
    suite.set("tests", str(len(suite)))
    for node, key in (("failure", "failures"), ("error", "errors"), ("skipped", "skipped")):
        suite.set(key, str(len(suite.findall("testcase/" + node))))
    return ET.tostring(suite, encoding="unicode") + "\n"


def emit(report, out, github):
    summary = markdown(report)
    if out is not None:
        folder = Path(out)
        folder.mkdir(parents=True, exist_ok=False)
        for name, text in (("summary.md", summary), ("junit.xml", junit(report)),
                           ("report.json.partial", json.dumps(report, indent=2, sort_keys=True)+"\n")):
            with (folder / name).open("x", encoding="utf8", newline="\n") as file:
                file.write(text)
    if github:
        variables = f"gate={report['gate']}\nreport_sha256={report['sha256']}\n"
        for key, text in (("GITHUB_STEP_SUMMARY", summary), ("GITHUB_OUTPUT", variables)):
            with Path(os.environ[key]).open("a", encoding="utf8", newline="\n") as file:
                file.write(text)
    if out is not None:
        # Publish the machine-readable report only after other writes have closed.
        (folder / "report.json.partial").rename(folder / "report.json")


def run(plan, expect_plan, out=None, github=False):
    try:
        report = audit(plan, expect_plan)
    except MemoryError:
        print("TrialGate ran out of memory")
        return 3
    except (ValueError, TypeError, OSError, RuntimeError):
        report = build({"plan": dict(kind="invalid", status="INVALID_PLAN", gate="ERROR", sha256=None)}, None)
    try:
        emit(report, out, github)
    except (ValueError, OSError, KeyError, MemoryError):
        print("TrialGate could not write CI outputs")
        return 3
    print("TrialGate", report["gate"], report["sha256"])
    for name, row in report["checks"].items():
        print(name, row["kind"], row["status"], row["gate"])
    return CODES[report["gate"]]
