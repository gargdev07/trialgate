"""Sorted, file-backed paired evaluation with exact decimal accumulation."""
from __future__ import annotations

import hashlib
import re
from fractions import Fraction
from pathlib import Path

from . import core, sdk
from .core import require
from .rescore import rounded_string

_SCALE = 10**20
_DECIMAL = re.compile(rb"-?[0-9]{1,20}(?:\.[0-9]{1,20})?")
_TARGET = b"task,unit,sample,target"


def _ticks(value: bytes) -> int:
    if len(value) <= 20 and value.isdigit():
        return int(value) * _SCALE
    require(_DECIMAL.fullmatch(value), "Invalid decimal")
    whole, _, fraction = value.partition(b".")
    return int(whole + fraction.ljust(20, b"0"))


def _rows(path, header, hasher):
    path = Path(path)
    require(path.is_file(), "Expected a regular file")
    with path.open("rb") as source:
        for index, line in enumerate(iter(lambda: source.readline(4097), b"")):
            require(len(line) <= 4096, "Record exceeds 4096 bytes")
            hasher.update(line)
            row = line.removesuffix(b"\r\n").removesuffix(b"\n")
            if index == 0:
                require(row == header, "Unexpected stream header")
            else:
                yield row.split(b",")
        require(source.tell() > 0, "Empty stream")


def _inventory(policy, targets, hasher):
    core.validate(policy)
    require(policy["metric"] in ("mae", "mse"), "Expected mae or mse")
    missing = {(t, u) for t, spec in policy["tasks"].items() for u in spec["units"]}
    previous = ()
    for row in _rows(targets, _TARGET, hasher):
        require(len(row) == 4, "Malformed target")
        key = tuple(row[:3])
        require(key > previous, "Duplicate or unordered target")
        if key[:2] != previous[:2]:
            pair = key[0].decode("ascii"), key[1].decode("ascii")
            require(pair in missing, "Unexpected unit")
            missing.remove(pair)
        require(core.ident(key[2].decode("ascii")), "Invalid sample")
        previous = key
        yield pair, row[:3], row[3], _ticks(row[3])
    require(not missing, "Missing target unit")


@sdk._validated
def paired_pin(policy: sdk.Document, targets: str | Path) -> str:
    """Validate and bind an independent sorted target file before scoring."""
    protocol = sdk._object(policy)
    hasher = hashlib.sha256()
    for _ in _inventory(protocol, targets, hasher):
        pass
    return core.digest(dict(protocol=protocol, targets_sha256=hasher.hexdigest()))


@sdk._validated
def paired(policy: sdk.Document, targets: str | Path, predictions: str | Path, *,
           expect_policy: str, expect_report: str | None = None) -> sdk.Result:
    """Verify sorted files in one pass. Retain both files for replay."""
    for pin in (expect_policy,) if expect_report is None else (expect_policy, expect_report):
        require(isinstance(pin, str) and re.fullmatch("[0-9a-f]{64}", pin), "Invalid stream digest")
    p = sdk._object(policy)
    left, right = hashlib.sha256(), hashlib.sha256()
    power = 1 if p.get("metric") == "mae" else 2
    totals: dict[tuple[str, str], list[int]] = {}
    answers = _inventory(p, targets, left)
    estimates = _rows(predictions, _TARGET + b",baseline,candidate", right)
    try:
        for (pair, key, raw, y), row in zip(answers, estimates, strict=True):
            require(len(row) == 6 and row[:3] == key, "Prediction inventory mismatch")
            require(row[3] == raw or _ticks(row[3]) == y, "Target mismatch")
            values = totals.setdefault(pair, [0, 0, 0])
            values[0] += 1
            values[1] += abs(_ticks(row[4]) - y) ** power
            values[2] += abs(_ticks(row[5]) - y) ** power
    finally:
        answers.close()
        estimates.close()
    binding = dict(protocol=p, targets_sha256=left.hexdigest())
    require(core.digest(binding) == expect_policy, "Policy digest mismatch")
    lines = [",".join(core.HEADER)]
    for (task, unit), (n, a, b) in totals.items():
        for arm, total in ((p["baseline"], a), (p["candidate"], b)):
            score = rounded_string(Fraction(total, n * _SCALE**power))
            core.number(score)
            lines.append(",".join((task, unit, arm, score)))
    scores = sdk._text("\n".join(lines) + "\n")
    decision = core.assess(core.lock(p), scores)["decision"]
    decision["evidence"] = "Recomputed from predictions"
    report = dict(schema="stream/v1", mode="verify", policy_sha256=expect_policy,
                  **binding, predictions_sha256=right.hexdigest(), scores=scores,
                  counts=[[t, u, v[0]] for (t, u), v in totals.items()], decision=decision)
    report["sha256"] = core.digest(report)
    require(expect_report is None or expect_report == report["sha256"], "Report mismatch")
    return sdk._result("stream", report)
