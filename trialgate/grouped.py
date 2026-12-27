"""One categorical field and binary outcome per independent group."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, log, sqrt

from .diagnostics import majority


def upper_tail(n, positives, predicted, aligned):
    """Exact probability of at least this many matches in the positive cell."""
    ways = sum(comb(positives, x) * comb(n - positives, predicted - x)
               for x in range(aligned, min(positives, predicted) + 1))
    return Fraction(ways, comb(n, predicted))


def collapse(rows, reasons):
    groups = {}
    owners = {"entity": {}, "sha256": {}}
    for row in rows.values():
        key = row["group"]
        for field, seen in owners.items():
            if seen.setdefault(row[field], key) != key:
                reasons.add("cross_group_" + field)
        pair = row["metadata"], row["target"]
        category, target = groups.setdefault(key, pair)
        if category != pair[0]:
            reasons.add("mixed_metadata")
        if target != pair[1]:
            reasons.add("mixed_targets")
    return groups


def evaluate(splits, report):
    reasons = set()
    train = collapse(splits["train"], reasons)
    test = collapse(splits["test"], reasons)
    n = len(test)
    result = dict(method="group-fisher/v1", status="UNKNOWN", train_groups=len(train),
                  test_groups=n, alpha="1/20", alternative="greater",
                  assumption="independent groups with exchangeable null labels",
                  scope="one categorical field, one binary outcome per group, exploratory",
                  practical_warning="metadata_lift" in report["warnings"],
                  practical_limit=report["policy"]["metadata_lift"],
                  row_lift=report["metadata"]["lift"])
    if report["overlaps"]:
        reasons.add("overlap")
    if "missing" in report:
        reasons.add("incomplete_predictions")
    if len(train) < 10:
        reasons.add("small_train")
    if n < 10:
        reasons.add("small_test")
    if n > 2000:
        reasons.add("work_limit")
    classes = [{row["target"] for row in rows.values()} for rows in splits.values()]
    if len(classes[0]) != 2 or classes[0] != classes[1]:
        reasons.add("binary_classes_required")
    if reasons:
        return dict(result, reasons=sorted(reasons))

    counts = Counter()
    bins = defaultdict(Counter)
    for category, label in train.values():
        counts[label] += 1
        bins[category][label] += 1
    fallback = majority(counts)
    mapping = {key: majority(values) for key, values in bins.items() if sum(values.values()) >= 2}
    unseen = sum(key not in bins for key, _ in test.values())
    missing = sum(key not in mapping for key, _ in test.values())
    result.update(unseen_groups=unseen, rare_groups=missing-unseen, fallback_groups=missing,
                  supported_groups=n-missing, coverage=str(Fraction(n-missing, n)))
    if n - missing < 10:
        return dict(result, reasons=["low_support"])

    # Orient the table around the non-majority class. Each aligned positive
    # gains one correct prediction and each false positive loses one.
    table = [[0, 0], [0, 0]]
    for key, label in test.values():
        pred = mapping.get(key, fallback)
        table[int(label != fallback)][int(pred != fallback)] += 1
    (tn, fp), (fn, tp) = table
    lift = Fraction(tp - fp, n)
    p = upper_tail(n, tp + fn, tp + fp, tp)
    radius = sqrt(2 * log(40) / n)
    return dict(result, status="ESTIMATED", reasons=[], table=table, lift=str(lift),
                accuracy=str(Fraction(tn + tp, n)), majority_accuracy=str(Fraction(tn + fp, n)),
                p=str(p), signal=lift > 0 and p <= Fraction(1, 20),
                hoeffding_95=[max(-1, float(lift)-radius), min(1, float(lift)+radius)])
