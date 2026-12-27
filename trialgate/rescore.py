"""Reconstruct paired per-unit errors from observation-level predictions."""
import csv
import io
from collections import defaultdict
from fractions import Fraction

from .core import HEADER, ident, lock, number, require


def signed(value):
    if value.startswith("-"):
        return -number(value[1:])
    return number(value)


def rounded_string(value):
    """Round a nonnegative fraction half to even, to 12 decimal places."""
    factor = 10**12
    ticks = round(value * factor)
    return f"{ticks // factor}.{ticks % factor:012d}"


def inventory(protocol, targets):
    """Validate the independent answer key before any predictions are scored."""
    require(protocol["metric"] in ("mae", "mse"), "Target locks require mae or mse")
    rows = csv.reader(io.StringIO(targets, newline=""), strict=True)
    require(next(rows, None) == ["task", "unit", "sample", "target"],
            "Expected task,unit,sample,target")
    expected = {(t, u) for t, spec in protocol["tasks"].items() for u in spec["units"]}
    answers = {}
    for row in rows:
        require(len(row) == 4, "Malformed target row")
        task, unit, sample, target = row
        key = task, unit, sample
        require(key[:2] in expected and ident(sample), "Unexpected target")
        require(key not in answers, f"Duplicate target {key}")
        answers[key] = signed(target)
    require({key[:2] for key in answers} == expected, "Missing target unit")
    return answers


def audit_predictions(locked, observations, records):
    """Check the score claims for both arms against the prediction export."""
    from .core import read_scores

    try:
        scores = rescore(locked, observations["predictions"], observations["targets"])
    except (ValueError, csv.Error) as error:
        return [f"Prediction evidence invalid: {error}"]
    computed, problems = read_scores(locked["protocol"], scores)
    for key, value in computed.items():
        if key in records and records[key] != value:
            problems.append(f"Score mismatch {key}: reported {records[key]}, recomputed {value}")
    return problems


def rescore(locked, predictions, targets=None):
    require(type(locked) is dict and "protocol" in locked, "Expected a locked policy")
    p = locked["protocol"]
    require(lock(p, targets) == locked, "Policy or target inventory mismatch")
    answers = inventory(p, targets) if targets is not None else None
    require(p["metric"] in ("mae", "mse"), "Rescoring supports mae and mse")
    rows = csv.reader(io.StringIO(predictions, newline=""), strict=True)
    header = ["task", "unit", "sample", "target", "baseline", "candidate"]
    require(next(rows, None) == header, "Expected " + ",".join(header))
    expected = {(t, u) for t, spec in p["tasks"].items() for u in spec["units"]}
    sums = defaultdict(Fraction)
    ids = defaultdict(set)
    power = 1 if p["metric"] == "mae" else 2
    for row in rows:
        require(len(row) == len(header), "Malformed prediction row")
        task, unit, sample, target, baseline, candidate = row
        pair = task, unit
        require(pair in expected and ident(sample), "Unexpected observation")
        require(sample not in ids[pair], "Duplicate observation")
        ids[pair].add(sample)
        y = signed(target)
        if answers is not None:
            key = task, unit, sample
            require(key in answers, f"Unexpected sample {key}")
            require(y == answers.pop(key), f"Target mismatch {key}")
        for arm, value in (("baseline", baseline), ("candidate", candidate)):
            sums[pair, arm] += abs(signed(value) - y) ** power
    if answers:
        raise ValueError(f"Missing {len(answers)} sample(s), first {next(iter(answers))}")
    require(set(ids) == expected, "Missing prediction unit")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER)
    for pair in sorted(ids):
        for arm in ("baseline", "candidate"):
            result = rounded_string(sums[pair, arm] / len(ids[pair]))
            number(result)
            writer.writerow([*pair, p[arm], result])
    return stream.getvalue()
