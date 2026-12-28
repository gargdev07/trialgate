"""Check saved study traces independently. No TrialGate or ONNX imports."""
import argparse
from decimal import Decimal, getcontext
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from mpmath import mp


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def reference_attention(rows):
    """Recompute attention without the exported mask or package implementation."""
    mp.dps = 90
    q, k, v = [mp.matrix(48, 16) for _ in range(3)]
    for name, matrix in zip(("query", "key", "value"), (q, k, v)):
        for i, value in enumerate(rows[name]):
            matrix[i//16, i%16] = mp.mpf(value)
    scores = q*k.T/4
    tiny = mp.mpf("1e-53")
    masks = {"scores": "", "attention": "", "context": ""}
    for i in range(48):
        batch, position = divmod(i, 12)
        start = 4 if batch in (1, 3) else 0
        if batch >= 2:
            start = max(start, position-3)
        visible = list(range(batch*12+start, i+1))
        weights = {j: mp.exp(scores[i, j]) for j in visible}
        denom = mp.fsum(weights.values())
        for j in range(batch*12, (batch+1)*12):
            offset = 12*i + j%12
            score = rows["scores"][offset]
            active = j in visible
            masks["scores"] += str(int(active))
            if active:
                require(abs(mp.mpf(score)-scores[i, j]) < tiny, "Score discrepancy")
            else:
                require(score == "-Infinity", "Masked key leaked")
            actual = mp.mpf(rows["attention"][offset])
            expected = weights[j]/denom if active else 0
            require(abs(actual-expected) < tiny, "Probability discrepancy")
        for axis in range(16):
            expected = mp.fsum(weights[j]*v[j, axis] for j in visible)/denom if visible else 0
            require(abs(mp.mpf(rows["context"][16*i+axis])-expected) < tiny, "Context discrepancy")
            masks["context"] += str(int(bool(visible)))
    masks["attention"] = masks["scores"]
    return masks


def validate(folder, record, device):
    policy, reference, candidate, report = [
        json.loads((folder/f"{key}.json").read_text())
        for key in ("policy", "reference", "candidate", "report")]
    require(fingerprint(policy) == record["policy"] == report["policy_sha256"], "Policy mismatch")
    for side, trace in (("reference", reference), ("candidate", candidate)):
        require(fingerprint(trace) == report[side+"_sha256"], "Trace mismatch")
        require(trace["artifacts"] == policy["artifacts"] and trace["runtime"] == policy[side],
                "Identity mismatch")
    require(report.pop("sha256") == record["report"] == fingerprint(report), "Report mismatch")
    require(record["providers"].get("CPUExecutionProvider" if device == "cpu"
                                   else "DmlExecutionProvider", 0) > 0, "Provider missing")
    tensors = {row["name"]: row["values"] for row in reference["tensors"]}
    masks = reference_attention(tensors) if "context" in tensors else {}
    count = failed = 0
    for spec, ref, cand, measured in zip(policy["checks"], reference["tensors"],
                                         candidate["tensors"], report["checks"], strict=True):
        name = spec["name"]
        require(name == ref["name"] == cand["name"] == measured["name"], "Name mismatch")
        require(spec["shape"] == ref["shape"] == cand["shape"], "Shape mismatch")
        require(masks.get(name) == spec.get("mask"), "Mask definition mismatch")
        absolute = []
        relative = []
        errors = 0
        for i, (x, y) in enumerate(zip(ref["values"], cand["values"], strict=True)):
            count += 1
            masked = name in masks and masks[name][i] == "0"
            if name == "scores" and masked:
                errors += x != "-Infinity" or y != "-Infinity"
                continue
            a, b = Decimal(x), Decimal(y)
            require(a.is_finite() and b.is_finite(), "Unexpected nonfinite")
            error = abs(a-b)
            absolute.append(error)
            if a:
                relative.append(error/abs(a))
            if masked:
                errors += a != 0 or b != 0
            elif name in ("tokens", "choices"):
                errors += x != y
            else:
                atol = Decimal("3e-6" if name in ("attention", "probabilities") else "2e-5")
                errors += error > atol + Decimal("2e-5")*abs(a)
        maximum = max(absolute)
        require(Fraction(maximum) == Fraction(measured["max_absolute"]), "Absolute maximum")
        require(float(maximum) == record["max_absolute"][name], "Frozen maximum")
        if relative:
            require(float(max(relative)) == float(Fraction(measured["max_relative"])), "Relative maximum")
        require(errors == measured["mismatches"], "Mismatch count")
        failed += errors
    require(count == report["compared"] == record["compared"], "Count mismatch")
    require(failed == report["mismatches"] == record["mismatches"], "Error mismatch")
    print(folder.name, count, "comparisons,", failed, "outside policy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--dml", action="store_true")
    args = parser.parse_args()
    getcontext().prec = 200
    results = json.loads(Path(__file__).with_name("numeric-v1.json").read_text())
    for model in ("digits", "decoder"):
        print(model)
        for device in (("cpu", "dml0") if args.dml else ("cpu",)):
            validate(args.directory/model/device, results[model][device], device)
