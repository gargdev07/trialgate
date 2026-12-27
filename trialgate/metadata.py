"""Experimental single-feature inference conditional on frozen training fits."""
from collections import Counter
from fractions import Fraction
from math import log, sqrt
from random import Random

from .core import require

DRAWS = 499
MAX_WORK = 5_000_000


def permutations(labels, seed):
    rng = Random(seed)
    for _ in range(DRAWS):
        shuffled = labels.copy()
        rng.shuffle(shuffled)
        yield shuffled


def permutation_tail(predicted, labels, draws):
    # The global majority's correct count is fixed by the label histogram.
    def hits(values):
        return sum(x == y for x, y in zip(predicted, values))

    observed = hits(labels)
    return sum(hits(draw) >= observed for draw in draws)


def evaluate(seed, test, bins, mapping, fallback, train_labels, report):
    require(type(seed) is int and 0 <= seed < 2**32, "Expected unsigned 32-bit metadata seed")
    rows = [test[key] for key in sorted(test)]
    n = len(rows)
    labels = [row["target"] for row in rows]
    predicted = [mapping.get(row["metadata"], fallback) for row in rows]
    support = {key: sum(counts.values()) for key, counts in bins.items()}
    rare = sum(support.get(row["metadata"]) == 1 for row in rows)
    unseen = report["metadata"]["unseen"]
    supported = n - unseen - rare
    reasons = []
    if report["overlaps"]:
        reasons.append("overlap")
    for field in ("entity", "group", "sha256"):
        if len({row[field] for row in rows}) != n:
            reasons.append("repeated_" + field)
    if "missing" in report:
        reasons.append("incomplete_predictions")
    if min(len(train_labels), len(set(labels))) < 2:
        reasons.append("single_class")
    if n < 10:
        reasons.append("small_test")
    if supported < 10:
        reasons.append("low_support")
    if len(set(predicted)) == 1:
        reasons.append("constant_predictions")
    if n * DRAWS > MAX_WORK:
        reasons.append("work_limit")

    lift = Fraction(report["metadata"]["lift"])
    result = dict(method="iid-permutation/v1", seed=seed, planned_draws=DRAWS,
                  alpha="1/20", alternative="greater", reasons=reasons,
                  lift=str(lift), practical_limit=report["policy"]["metadata_lift"],
                  practical_warning="metadata_lift" in report["warnings"],
                  test_rows=n, train_classes=len(train_labels), test_classes=len(set(labels)),
                  train_categories=len(bins), rare_rows=rare, fallback=unseen,
                  supported_rows=supported, coverage=str(Fraction(n - unseen, n)),
                  assumption="iid test rows and exchangeable labels under the null",
                  scope="one prespecified field, fixed predictors, exploratory only")
    if reasons:
        return dict(result, status="UNKNOWN", draws=0)

    extreme = permutation_tail(predicted, labels, permutations(labels, seed))
    p = Fraction(extreme + 1, DRAWS + 1)
    # Paired correctness differences lie in [-1, 1].
    radius = sqrt(2 * log(40) / n)
    interval = [max(-1, float(lift) - radius), min(1, float(lift) + radius)]
    return dict(result, status="ESTIMATED", independent_units_assumed=n,
                draws=DRAWS, extreme=extreme, p=str(p), signal=lift > 0 and p <= Fraction(1, 20),
                hoeffding_95=interval)
