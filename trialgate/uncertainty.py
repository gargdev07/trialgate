"""Offline group bootstrap diagnostics. All estimates are advisory."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite
from random import Random

from .core import digest, ident, require


def _interval(values):
    values.sort()
    return [str(values[(len(values)-1)//40]), str(values[(39*len(values)-1)//40])]


def _auc(counts):
    positive = sum(n for (_, y), n in counts.items() if y == 1)
    negative = sum(counts.values()) - positive
    if not positive or not negative:
        return None
    below = twice = 0
    for score in sorted({s for s, _ in counts}):
        ties = counts[score, 0]
        twice += counts[score, 1]*(2*below+ties)
        below += ties
    return Fraction(twice, 2*positive*negative)


def _groups(groups, minimum, seed, draws):
    require(type(groups) is dict and groups and all(ident(k) and ident(v) for k, v in groups.items()),
            "Invalid sample or group IDs")
    require(type(minimum) is int and minimum >= 2 and type(seed) is int and
            type(draws) is int and 200 <= draws <= 10000, "Invalid bootstrap settings")
    return sorted(set(groups.values()))


def binary_auc(targets, scores, groups, *, minimum, seed, draws=1000):
    """Higher scores predict class one. Resample whole subjects, including repeated eyes."""
    names = _groups(groups, minimum, seed, draws)
    require(type(targets) is dict and type(scores) is dict and
            groups.keys() == targets.keys() == scores.keys(), "Unmatched scores")
    buckets = defaultdict(Counter)
    support = {0: set(), 1: set()}
    for k, g in groups.items():
        score, y = scores[k], targets[k]
        require(type(score) in (int, float) and isfinite(score) and
                type(y) is int and y in (0, 1), "Invalid score or target")
        buckets[g][score, y] += 1
        support[y].add(g)
    all_rows = Counter()
    for counts in buckets.values():
        all_rows.update(counts)
    point = _auc(all_rows)
    report = dict(eligible=False, auc=str(point) if point is not None else None,
                  groups_per_class=[len(support[y]) for y in (0, 1)], interval=None,
                  input_sha256=digest([targets, scores, groups]), seed=seed, draws=draws,
                  valid_draws=0, reason="insufficient_class_support")
    if min(report["groups_per_class"]) >= minimum:
        rng = Random(seed)
        values = []
        for _ in range(draws):
            rows = Counter()
            for _ in names:
                rows.update(buckets[rng.choice(names)])
            value = _auc(rows)
            if value is not None:
                values.append(value)
        report.update(valid_draws=len(values), reason="degenerate_resamples")
        if 20*len(values) >= 19*draws:
            report.update(interval=_interval(values), reason=None)
    return report


def paired_drop(clean, degraded, groups, *, minimum, seed, draws=1000):
    """Inputs are per-observation correctness flags on an identical cohort."""
    names = _groups(groups, minimum, seed, draws)
    require(type(clean) is dict and type(degraded) is dict and
            groups.keys() == clean.keys() == degraded.keys(), "Unmatched predictions")
    totals, deltas = Counter(), Counter()
    for k, g in groups.items():
        require(type(clean[k]) is bool and type(degraded[k]) is bool, "Expected correctness flags")
        totals[g] += 1
        deltas[g] += int(clean[k])-int(degraded[k])
    report = dict(eligible=False, groups=len(names), seed=seed, draws=draws,
                  input_sha256=digest([clean, degraded, groups]),
                  drop=str(Fraction(sum(deltas.values()), len(groups))), interval=None)
    if len(names) >= minimum:
        rng = Random(seed)
        values = []
        pairs = [(deltas[g], totals[g]) for g in names]
        choose = rng.choice
        for _ in range(draws):
            change = count = 0
            for _ in pairs:
                d, n = choose(pairs)
                change += d
                count += n
            values.append(Fraction(change, count))
        report["interval"] = _interval(values)
    return report
