"""Paired subgroup diagnostics. Even a pinned plan cannot establish prospective use."""
import csv
import hashlib
import io
from collections import Counter
from fractions import Fraction
from decimal import Decimal, localcontext
from math import fsum, sqrt
from random import Random

from . import sdk
from .core import digest, ident, require
from .forecast import amount, display


def _axis(names):
    return (type(names) is list and 1 <= len(names) <= 4 and all(map(ident, names))
            and len(names) == len(set(names)))


def _validate(plan, header):
    require(set(plan) == {"schema", "key", "target", "candidate", "baseline", "metric",
                          "partitions", "minimum_rows", "minimum_units", "sampling",
                          "draws", "seed", "test"} and plan["schema"] == "subgroups/v1",
            "Invalid subgroup plan")
    require(len(header) == len(set(header)) and all(map(ident, header)) and _axis(plan["key"]),
            "Invalid header or key")
    arms = [plan[k] for k in ("target", "candidate", "baseline")]
    require(_axis(arms) and plan["metric"] in ("mae", "rmse", "accuracy"),
            "Expected distinct paired columns and a supported metric")
    require(type(plan["minimum_rows"]) is int and plan["minimum_rows"] > 0
            and type(plan["minimum_units"]) is int and plan["minimum_units"] >= 2
            and type(plan["draws"]) is int and 200 <= plan["draws"] <= 10000
            and type(plan["seed"]) is int, "Invalid sampling limits")
    sampling = plan["sampling"]
    require(type(sampling) is dict and sampling.get("kind") in ("paired", "cluster", "block"),
            "Unknown resampling unit")
    kind = sampling["kind"]
    fields = {"kind"} if kind == "paired" else {"kind", "column"}
    if kind == "block":
        fields.add("length")
        require(type(sampling.get("length")) is int and 1 <= sampling["length"] <= 10000,
                "Invalid block length")
    require(set(sampling) == fields and (kind == "paired" or sampling["column"] in header),
            "Invalid unit column")
    require(plan["test"] in ("none", "holm_sign_flip") and
            (kind != "block" or plan["test"] == "none"), "Invalid test for dependence structure")
    partitions = plan["partitions"]
    require(type(partitions) is list and 1 <= len(partitions) <= 12, "Expected 1 through 12 partitions")
    seen = set()
    for part in partitions:
        require(type(part) is dict and set(part) == {"columns", "purpose"}
                and part["purpose"] in ("declared", "exploratory") and _axis(part["columns"])
                and set(part["columns"]) <= set(header), "Invalid partition")
        key = frozenset(part["columns"])
        require(key not in seen, "Duplicate partition")
        seen.add(key)
    require(set(arms + plan["key"]) <= set(header), "Missing scoring columns")
    return arms


def _loss(metric, target, prediction):
    if metric == "accuracy":
        require(ident(target) and ident(prediction), "Invalid class label")
        return Fraction(target != prediction)
    error = abs(amount(target) - amount(prediction))
    return error**2 if metric == "rmse" else error


def _bootstrap(totals, length, draws, seed, root):
    # Units hold paired loss sums and row counts. Whole clusters stay together.
    rng = Random(seed)
    n = len(totals)
    values = []
    rows = [(float(a), float(b), float(b-a), m) for a, b, m in totals]
    for _ in range(draws):
        if length == 1:
            # Same integer draws and order as the block path, without n tiny slices.
            sample = [rows[rng.randrange(n)] for _ in range(n)]
        else:
            sample = []
            while len(sample) < n:
                start = rng.randrange(n-length+1)
                sample.extend(rows[start:start+min(length, n-len(sample))])
        count = sum(k for _, _, _, k in sample)
        if count:
            if root:
                a = fsum(x for x, _, _, _ in sample)/count
                b = fsum(y for _, y, _, _ in sample)/count
                denom = sqrt(b)+sqrt(a)
                delta = fsum(d for _, _, d, _ in sample)/count/denom if denom else 0.0
            else:
                delta = fsum(d for _, _, d, _ in sample)/count
            values.append(delta)
    if len(values)*20 < 19*draws:
        return None, len(values)
    values.sort()
    return [format(values[i], ".12f") for i in ((len(values)-1)//40, (39*len(values)-1)//40)], len(values)


def _sign_flip(totals, seed, draws):
    """One-sided deterioration under exchangeable arm labels within independent units."""
    differences = [b-a for a, b, _ in totals if a != b]
    if not differences:
        return Fraction(1)
    # Decimal losses have denominators dividing the largest power of ten.
    scale = 10**40
    scores = [int(x*scale) for x in differences]
    observed = sum(scores)
    rng = Random(seed)
    hits = sum(sum(x if rng.getrandbits(1) else -x for x in scores) <= observed
               for _ in range(draws))
    return Fraction(hits+1, draws+1)


def _adjust(family):
    floor = Fraction(0)
    for i, (p, item) in enumerate(sorted(family, key=lambda pair: pair[0])):
        floor = max(floor, min(Fraction(1), (len(family)-i)*p))
        if "p" in item:
            item["holm_p"] = str(floor)


@sdk._validated
def audit(raw, plan, *, expect_plan):
    """Read UTF-8 CSV without imputing values or filtering the overall denominator."""
    plan = sdk._object(plan)
    require(digest(plan) == expect_plan, "Subgroup plan mismatch")
    require(type(raw) is bytes and len(raw) <= sdk.MAX_BYTES, "Expected CSV up to 16 MB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    columns = _validate(plan, header)
    metric, sampling = plan["metric"], plan["sampling"]
    root = metric == "rmse"
    kind, length = sampling["kind"], sampling.get("length", 1)
    cells = {(-1, ()): [0, {}]}
    keys, timeline = set(), set()
    missing = Counter()
    for line, values in enumerate(reader, 2):
        require(len(values) == len(header), f"Malformed record {line}")
        row = dict(zip(header, values))
        key = tuple(row[c] for c in plan["key"])
        require(all(map(ident, key)) and key not in keys, f"Missing or duplicate key at record {line}")
        keys.add(key)
        require(len(keys)*(len(plan["partitions"])+1) <= 1_000_000, "Subgroup row budget exceeded")
        unit = key if kind == "paired" else row[sampling["column"]]
        if kind == "block":
            require(unit.isascii() and unit.isdigit() and len(unit) <= 10 and str(int(unit)) == unit,
                    "Expected consecutive integer period IDs")
            unit = int(unit)
            timeline.add(unit)
        elif kind == "cluster":
            require(ident(unit), "Missing cluster ID")
        absent = [c for c in columns if not row[c]]
        missing.update(absent)
        target, model, baseline = (row[c] for c in columns)
        if absent:
            for value in (target, model, baseline):
                if value:
                    _loss(metric, value, value)
        else:
            a, b = _loss(metric, target, model), _loss(metric, target, baseline)
        indexes = [(-1, ())]
        for i, part in enumerate(plan["partitions"]):
            labels = tuple(row[c] or None for c in part["columns"])
            require(all(x is None or ident(x) for x in labels), "Invalid subgroup value")
            indexes.append((i, labels))
        for index in indexes:
            cell = cells.setdefault(index, [0, {}])
            require(len(cells) <= 1001, "More than 1000 observed groups")
            cell[0] += 1
            if not absent:
                sums = cell[1].setdefault(unit, [0, 0, 0])
                sums[0] += a
                sums[1] += b
                sums[2] += 1
    require(keys, "Empty subgroup export")
    if timeline:
        require(len(timeline) == max(timeline)-min(timeline)+1, "Missing time period")
    periods = sorted(timeline)
    family, groups = [], []
    workload = 0
    overall_sign = 0
    for (axis, labels), (submitted, sums) in sorted(cells.items(), key=lambda pair: (
            pair[0][0], tuple(v or "" for v in pair[0][1]))):
        part = plan["partitions"][axis] if axis >= 0 else {"columns": [], "purpose": "overall"}
        complete = sum(v[2] for v in sums.values())
        active = len(sums)
        if periods:
            # Use occupied, aligned blocks for support. Resampling preserves gaps.
            active = len({(i-periods[0])//length for i in sums if i < periods[0]+len(periods)//length*length})
        item = dict(group=dict(zip(part["columns"], labels)), purpose=part["purpose"],
                    submitted=submitted, complete=complete, missing=submitted-complete,
                    units=active, interval=None, reversal=False, result="INSUFFICIENT")
        groups.append(item)
        tested = part["purpose"] == "declared" and plan["test"] == "holm_sign_flip"
        sign = 0
        if complete:
            left = sum(v[0] for v in sums.values())/complete
            right = sum(v[1] for v in sums.values())/complete
            sign = (right > left)-(right < left)
            if axis < 0:
                overall_sign = sign
            if metric == "accuracy":
                item.update(candidate=display(1-left), baseline=display(1-right))
            else:
                item.update(candidate=display(left, root), baseline=display(right, root))
            if root:
                with localcontext() as ctx:
                    ctx.prec = 80
                    x, y = (Decimal(v.numerator)/v.denominator for v in (left, right))
                    item["advantage"] = format(y.sqrt()-x.sqrt(), ".12f")
            else:
                item["advantage"] = display(right-left)
        if complete < plan["minimum_rows"] or active < plan["minimum_units"]:
            if tested:
                family.append((Fraction(1), item))
            continue
        workload += (len(periods) or len(sums))*plan["draws"]
        require(workload <= 50_000_000, "Resampling budget exceeded")
        totals = [sums.get(u, (0, 0, 0)) for u in (periods or sorted(sums))]
        interval, valid = _bootstrap(totals, length, plan["draws"], plan["seed"], root)
        item.update(interval=interval, valid_draws=valid)
        if interval is not None:
            item.update(result={1: "IMPROVEMENT", -1: "REGRESSION", 0: "TIE"}[sign],
                        reversal=axis >= 0 and overall_sign*sign < 0 and groups[0]["result"] != "INSUFFICIENT")
        if tested:
            p = _sign_flip(totals, plan["seed"], plan["draws"])
            item["p"] = str(p)
            family.append((p, item))
    _adjust(family)
    report = dict(schema="subgroups-report/v1", status="UNKNOWN", eligible=False,
                  evidence="submitted_rows_only", declaration_timing="unverified",
                  source_sha256=hashlib.sha256(raw).hexdigest(), plan_sha256=expect_plan,
                  metric=metric, sampling=sampling, missing=dict(missing), overall=groups[0],
                  groups=groups[1:], family_size=len(family), reversals=sum(r["reversal"] for r in groups))
    report["sha256"] = digest(report)
    return sdk._result("subgroups", report)
