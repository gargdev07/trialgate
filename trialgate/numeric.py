"""Offline ordered tensor comparison. No model or plug-in execution."""
from fractions import Fraction
from math import prod
import re

from .core import canonical, digest, ident, parse, require

FLOATS = {"float16", "bfloat16", "float32", "float64", "decimal"}
INTEGERS = {"int8": (-128, 127), "uint8": (0, 255), "int32": (-2**31, 2**31-1),
            "int64": (-2**63, 2**63-1)}
# Round-to-nearest overflow threshold and half the minimum subnormal.
RANGES = {name: (Fraction(1, 2**(-small+1)), 2**large - 2**(large-precision-1))
          for name, small, large, precision in (("float16", -24, 16, 11),
                                                ("bfloat16", -133, 128, 8),
                                                ("float32", -149, 128, 24),
                                                ("float64", -1074, 1024, 53))}
SPECIAL = ("NaN", "Infinity", "-Infinity")
MAX_ELEMENTS = 250_000
MAX_TENSORS = 512
MAX_BYTES = 16_000_000


def load(text):
    require(isinstance(text, str) and len(text.encode()) <= MAX_BYTES, "Invalid or oversized input")
    return parse(text)


def fields(record, required, optional=()):
    require(type(record) is dict and set(required) <= record.keys() <= set(required) | set(optional),
            "Unexpected or missing numerical fields")


def number(value):
    require(isinstance(value, str) and len(value) <= 100 and
            re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?", value),
            "Expected a bounded decimal string")
    return Fraction(value)


def metadata(record):
    artifacts = record["artifacts"]
    fields(artifacts, ("weights", "inputs", "tokenizer"))
    require(all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                for v in artifacts.values()), "Invalid artifact hash")
    for key in (("runtime",) if "runtime" in record else ("reference", "candidate")):
        runtime = record[key]
        fields(runtime, ("engine", "version", "device", "hardware", "driver", "precision"))
        require(all(ident(v) for v in runtime.values()), "Invalid runtime identifier")


def tensor(record):
    require(ident(record["name"]) and ident(record["op"]), "Invalid tensor name or operation")
    shape = record["shape"]
    require(type(shape) is list and len(shape) <= 8 and
            all(type(n) is int and 0 < n <= MAX_ELEMENTS for n in shape), "Invalid shape")
    dtype = record["dtype"]
    require(ident(dtype) and dtype in FLOATS | INTEGERS.keys(), "Unsupported dtype")
    return prod(shape)


def validate_policy(policy):
    fields(policy, ("schema", "artifacts", "reference", "candidate", "checks", "profiles"))
    require(policy["schema"] == "numeric/v1", "Unsupported numerical policy")
    metadata(policy)
    require(policy["reference"] != policy["candidate"], "Declare distinct paths")
    checks = policy["checks"]
    require(type(checks) is list and 1 <= len(checks) <= MAX_TENSORS, "Invalid check count")
    total, names = 0, set()
    for spec in checks:
        fields(spec, ("name", "op", "shape", "dtype", "reference_dtype"), ("token_axis", "mask"))
        size = tensor(spec)
        total += size
        require(total <= MAX_ELEMENTS and spec["name"] not in names, "Duplicate or oversized inventory")
        names.add(spec["name"])
        dtype, ref = spec["dtype"], spec["reference_dtype"]
        require(ident(ref) and (ref == dtype or (dtype in FLOATS and ref in FLOATS)),
                "Incompatible reference type")
        if "token_axis" in spec:
            axis = spec["token_axis"]
            require(type(axis) is int and 0 <= axis < len(spec["shape"]), "Invalid token axis")
        if spec["op"] in ("scores", "attention", "context"):
            mask = spec.get("mask")
            require(dtype in FLOATS and isinstance(mask, str) and len(mask) == size and
                    set(mask) <= {"0", "1"}, "Expected one mask bit per element")
        else:
            require("mask" not in spec, "Unexpected mask")
    profiles = {}
    require(type(policy["profiles"]) is list and len(policy["profiles"]) <= MAX_TENSORS,
            "Invalid profiles")
    for p in policy["profiles"]:
        fields(p, ("op", "hardware", "dtype", "atol", "rtol"))
        key = p["op"], p["hardware"], p["dtype"]
        require(all(ident(k) for k in key) and p["dtype"] in FLOATS and key not in profiles,
                "Invalid or repeated tolerance profile")
        limits = number(p["atol"]), number(p["rtol"])
        require(min(limits) >= 0, "Negative tolerance")
        profiles[key] = limits
    return profiles


def trace(text):
    obj = load(text)
    fields(obj, ("schema", "artifacts", "runtime", "tensors"))
    require(obj["schema"] == "trace/v1", "Unsupported trace")
    metadata(obj)
    rows = obj["tensors"]
    require(type(rows) is list and len(rows) <= MAX_TENSORS, "Invalid tensor count")
    total, collected = 0, {}
    for row in rows:
        fields(row, ("name", "op", "shape", "dtype", "values"))
        size = tensor(row)
        total += size
        require(total <= MAX_ELEMENTS and row["name"] not in collected, "Duplicate or oversized trace")
        values = row["values"]
        require(type(values) is list and len(values) == size, "Shape and value count differ")
        if row["dtype"] in INTEGERS:
            low, high = INTEGERS[row["dtype"]]
            require(all(type(v) is int and low <= v <= high for v in values), "Invalid integer")
        else:
            for value in values:
                if value not in SPECIAL:
                    magnitude = abs(number(value))
                    if magnitude and row["dtype"] in RANGES:
                        low, high = RANGES[row["dtype"]]
                        require(low < magnitude < high, "Outside declared floating range")
        collected[row["name"]] = row
    return obj, collected


def coordinates(offset, shape):
    result = []
    for size in reversed(shape):
        offset, index = divmod(offset, size)
        result.append(index)
    return result[::-1]


def compare(spec, reference, candidate, limits):
    """Compare finite exports as exact rationals. Never round before a decision."""
    name = spec["name"]
    worst = relative = Fraction(0)
    worst_index = None
    failed = zero_refs = 0
    first = None
    finite = nonzero = 0
    for i, (x, y) in enumerate(zip(reference, candidate)):
        masked = "mask" in spec and spec["mask"][i] == "0"
        diff = ratio = bound = None
        if masked and spec["op"] == "scores":
            if x == y == "-Infinity":
                continue
            issue = "expected_negative_infinity"
        elif x in SPECIAL or y in SPECIAL:
            issue = "unexpected_nonfinite"
        else:
            a, b = Fraction(x), Fraction(y)
            diff = abs(a-b)
            finite += 1
            if worst_index is None or diff > worst:
                worst, worst_index = diff, i
            if a:
                nonzero += 1
                ratio = diff/abs(a)
                relative = max(relative, ratio)
            else:
                zero_refs += 1
            bound = Fraction(0) if masked else limits[0] + limits[1]*abs(a)
            if masked:
                if a == b == 0:
                    continue
                issue = "expected_zero"
            elif diff <= bound:
                continue
            else:
                issue = "integer_mismatch" if spec["dtype"] in INTEGERS else "outside_tolerance"
        failed += 1
        if first is None:
            index = coordinates(i, spec["shape"])
            first = dict(name=name, op=spec["op"], index=index, issue=issue,
                         reference=x, candidate=y, absolute=None if diff is None else str(diff),
                         relative=None if ratio is None else str(ratio),
                         allowed=None if bound is None else str(bound))
            if "token_axis" in spec:
                first["token"] = index[spec["token_axis"]]
    return dict(name=name, op=spec["op"], count=len(reference), mismatches=failed,
                status="FAILED" if failed else "MATCH", first_mismatch=first,
                max_absolute=str(worst) if finite else None, zero_references=zero_refs,
                max_relative=str(relative) if nonzero else None,
                max_absolute_index=coordinates(worst_index, spec["shape"]) if finite else None)


def assess(policy, reference, candidate, *, expect_policy=None):
    p = load(policy)
    profiles = validate_policy(p)
    pin = digest(p)
    require(expect_policy is None or expect_policy == pin, "Numerical policy digest mismatch")
    paths = {"reference": trace(reference), "candidate": trace(candidate)}
    reasons = []
    names = {s["name"] for s in p["checks"]}
    aligned = True
    for side, (artifact, rows) in paths.items():
        for key in p["artifacts"]:
            if p["artifacts"][key] != artifact["artifacts"][key]:
                reasons.append(f"{side}/{key}_mismatch")
                aligned = False
        if artifact["runtime"] != p[side]:
            reasons.append(f"{side}/runtime_mismatch")
            aligned = False
        reasons.extend(f"{side}/unexpected/{k}" for k in sorted(rows.keys()-names))

    results = []
    for spec in p["checks"]:
        name = spec["name"]
        issues = []
        for side, (_, rows) in paths.items():
            dtype = spec["reference_dtype"] if side == "reference" else spec["dtype"]
            if name not in rows:
                issues.append(f"{side}/missing")
            elif (rows[name]["dtype"] != dtype or
                  any(rows[name][k] != spec[k] for k in ("op", "shape"))):
                issues.append(f"{side}/unaligned")
        limits = (0, 0)
        if spec["dtype"] in FLOATS:
            limits = profiles.get((spec["op"], p["candidate"]["hardware"], spec["dtype"]))
            if limits is None:
                issues.append("missing_profile")
        if issues or not aligned:
            reasons.extend(f"{name}/{issue}" for issue in issues)
            results.append(dict(name=name, op=spec["op"], status="UNKNOWN"))
            continue
        results.append(compare(spec, paths["reference"][1][name]["values"],
                               paths["candidate"][1][name]["values"], limits))
    failed = sum(r.get("mismatches", 0) for r in results)
    status = "UNKNOWN" if reasons else "FAILED" if failed else "MATCH"
    report = dict(schema="numeric-report/v1", policy_sha256=pin, reference_sha256=digest(paths["reference"][0]),
                  candidate_sha256=digest(paths["candidate"][0]), status=status, reasons=reasons,
                  compared=sum(r.get("count", 0) for r in results), mismatches=failed,
                  first_mismatch=next((r["first_mismatch"] for r in results if r.get("mismatches")), None),
                  checks=results)
    report["sha256"] = digest(report)
    return report


def replay(policy, reference, candidate, report, *, expect_policy=None):
    rebuilt = assess(policy, reference, candidate, expect_policy=expect_policy)
    require(canonical(load(report)) == canonical(rebuilt), "Numerical replay mismatch")
    return rebuilt
