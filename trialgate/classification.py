"""Optional hard-label diagnostics. No qualification rules."""
from collections import Counter
from fractions import Fraction
from math import log, sqrt

from .core import ident, require


def metrics(test, outputs, labels, arm, ordinal):
    index = {label: i for i, label in enumerate(labels)}
    matrix = [[0]*len(labels) for _ in labels]
    for key, row in test.items():
        matrix[index[row["target"]]][index[outputs[key][arm]]] += 1
    actual = list(map(sum, matrix))
    predicted = list(map(sum, zip(*matrix)))
    classes = {}
    recalls = []
    for i, label in enumerate(labels):
        hits = matrix[i][i]
        recall = Fraction(hits, actual[i]) if actual[i] else None
        if recall is not None:
            recalls.append(recall)
        classes[label] = dict(support=actual[i], predicted=predicted[i],
                              precision=str(Fraction(hits, predicted[i])) if predicted[i] else None,
                              recall=str(recall) if recall is not None else None)
    result = dict(matrix=matrix, classes=classes, balanced_accuracy=str(sum(recalls)/len(recalls)))
    if ordinal:
        observed = expected = 0
        for i, row in enumerate(matrix):
            for j, value in enumerate(row):
                observed += value*(i-j)**2
                expected += actual[i]*predicted[j]*(i-j)**2
        result["qwk"] = str(1-Fraction(observed*len(test), expected)) if expected else None
    return result


def evaluate(test, outputs, ordinal, report):
    labels = {row["target"] for row in test.values()}
    labels.update(row[key] for row in outputs.values() for key in ("clean", "degraded"))
    if ordinal is not None:
        require(type(ordinal) in (list, tuple) and 2 <= len(ordinal) <= 128
                and all(ident(label) for label in ordinal)
                and len(set(ordinal)) == len(ordinal) and labels <= set(ordinal),
                "Expected an ordered, unique list covering labels")
    require(len(labels) <= 128, "Class report supports at most 128 labels")
    if "missing" in report:
        return dict(status="UNKNOWN", reasons=["incomplete_predictions"])
    order = list(ordinal) if ordinal else sorted(labels)
    result = dict(status="DESCRIPTIVE", labels=order)
    for arm in ("clean", "degraded"):
        result[arm] = metrics(test, outputs, order, arm, ordinal)

    # Equal weight per group within each reporting slice.
    counts, differences = Counter(), Counter()
    owners, reasons = {}, set()
    if report["overlaps"]:
        reasons.add("overlap")
    hashes = set()
    for key, row in test.items():
        group, label = row["group"], row["target"]
        if owners.setdefault(row["entity"], group) != group:
            reasons.add("cross_group_entity")
        if row["sha256"] in hashes:
            reasons.add("repeated_content")
        hashes.add(row["sha256"])
        unit = row["subgroup"], group
        counts[unit] += 1
        differences[unit] += (outputs[key]["clean"] == label) - (outputs[key]["degraded"] == label)
    sums, sizes = Counter(), Counter()
    for unit, count in counts.items():
        sums[unit[0]] += Fraction(differences[unit], count)
        sizes[unit[0]] += 1
    slices = result["subgroups"] = {}
    for name, n in sizes.items():
        drop = sums[name]/n
        issues = sorted(reasons)
        if n < max(10, report["policy"]["min_subgroup"]):
            issues.append("low_group_support")
        entry = slices[name] = dict(groups=n, mean_group_drop=str(drop), reasons=issues)
        if not issues:
            radius = sqrt(2*log(40)/n)
            entry["hoeffding_95"] = [max(-1, float(drop)-radius), min(1, float(drop)+radius)]
    return result
