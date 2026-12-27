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


def rescore(locked, predictions):
    require(type(locked) is dict and "protocol" in locked, "Expected a locked policy")
    p = locked["protocol"]
    require(lock(p) == locked, "Policy digest mismatch")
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
        for arm, value in (("baseline", baseline), ("candidate", candidate)):
            sums[pair, arm] += abs(signed(value) - y) ** power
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
