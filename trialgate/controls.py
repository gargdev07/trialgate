"""Offline classification study. Caller supplies a trusted fresh-fit callback."""
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from random import Random

from .classification import metrics
from .uncertainty import paired_drop
from .core import digest, ident, require
from .outcomes import sha


def _winner(counts, labels):
    return max(labels, key=lambda label: counts[label])


def _summary(rows, outputs, labels, arm, minimum):
    result = metrics(rows, outputs, labels, arm, True)
    result["accuracy"] = str(Fraction(sum(outputs[k][arm] == v["target"] for k, v in rows.items()),
                                      len(rows)))
    f1 = []
    for i, label in enumerate(labels):
        item = result["classes"][label]
        denom = item["support"]+item["predicted"]
        f1.append(Fraction(2*result["matrix"][i][i], denom) if denom else Fraction(0))
    result["macro_f1"] = str(sum(f1)/len(labels))
    result["underpowered"] = [label for label in labels if len({
        r["group"] for r in rows.values() if r["target"] == label}) < minimum]
    return result


def study(train, test, *, labels, fit_predict, config_sha256, seed, minimum, draws=99, bootstrap_draws=None):
    """Refit at each permutation. One label and exchangeability stratum per training group."""
    require(sha(config_sha256) and type(seed) is int and type(draws) is int and 99 <= draws <= 9999
            and type(minimum) is int and minimum > 0, "Invalid study configuration")
    require(type(labels) is list and 2 <= len(labels) <= 32 and all(ident(k) for k in labels)
            and len(set(labels)) == len(labels), "Declare ordered classes")
    require(type(train) is dict and type(test) is dict and train and test
            and train.keys().isdisjoint(test), "Invalid or overlapping sample IDs")
    groups, strata, counts = {}, defaultdict(list), defaultdict(Counter)
    for data in (train, test):
        for key, row in data.items():
            require(ident(key) and type(row) is dict and set(row) == {
                "target", "group", "stratum", "metadata", "views"} and row["target"] in labels
                and all(ident(row[k]) for k in ("group", "stratum", "metadata"))
                and type(row["views"]) is dict and "clean" in row["views"],
                "Invalid classification sample")
    for row in train.values():
        group = row["group"]
        pair = row["stratum"], row["target"]
        require(groups.setdefault(group, pair) == pair, "Inconsistent training group")
        counts[row["metadata"]][row["target"]] += 1
    require({v[1] for v in groups.values()} == set(labels), "Missing training class")
    for group, (s, _) in sorted(groups.items()):
        strata[s].append(group)
    require(any(len({groups[k][1] for k in pool}) > 1 for pool in strata.values()),
            "No exchangeable labels")
    arms = sorted(next(iter(test.values()))["views"])
    require(all(ident(a) and a not in ("metadata", "majority") for a in arms)
            and len(arms) > 1 and all(set(v["views"]) == set(arms) and v["group"] not in groups
                                     for v in test.values()), "Unpaired views or shared group")
    settings = dict(config_sha256=config_sha256, labels=labels, seed=seed, minimum=minimum,
                    draws=draws, train_sha256=digest(train), test_sha256=digest(test))
    train_x = {k: train[k]["views"]["clean"] for k in sorted(train)}
    test_x = {k: test[k]["views"] for k in sorted(test)}

    def fit(targets):
        y = {k: targets[train[k]["group"]] for k in train_x}
        out = fit_predict(deepcopy(train_x), y, deepcopy(test_x), seed)
        require(type(out) is dict and out.keys() == test.keys() and all(
            type(row) is dict and set(row) == set(arms) and all(v in labels for v in row.values())
            for row in out.values()), "Incomplete model outputs")
        return {k: dict(v) for k, v in out.items()}

    targets = {g: v[1] for g, v in groups.items()}
    out = fit(targets)
    majority = _winner(Counter(r["target"] for r in train.values()), labels)
    for key, row in test.items():
        bucket = counts.get(row["metadata"])
        out[key].update(majority=majority, metadata=_winner(bucket, labels) if bucket else majority)
    rng = Random(seed)
    scores, permutations = [], []
    for _ in range(draws):
        shuffled = {}
        for pool in strata.values():
            values = [targets[k] for k in pool]
            rng.shuffle(values)
            shuffled.update(zip(pool, values))
        null = fit(shuffled)
        permutations.append(digest(shuffled))
        scores.append(sum(null[k]["clean"] == v["target"] for k, v in test.items()))
    hits = sum(out[k]["clean"] == v["target"] for k, v in test.items())
    slices = defaultdict(dict)
    for k, row in test.items():
        slices[row["stratum"]][k] = row

    def describe(rows):
        return {arm: _summary(rows, out, labels, arm, minimum) for arm in [*arms, "metadata", "majority"]}

    shifts = {}
    for arm in arms:
        if arm == "clean":
            continue
        lost = gained = 0
        for k, row in test.items():
            before, after = out[k]["clean"] == row["target"], out[k][arm] == row["target"]
            lost += before and not after
            gained += after and not before
        shifts[arm] = dict(lost=lost, gained=gained, accuracy_drop=str(Fraction(lost-gained, len(test))))
        if bootstrap_draws is not None:
            summary = paired_drop(
                {k: out[k]["clean"] == v["target"] for k, v in test.items()},
                {k: out[k][arm] == v["target"] for k, v in test.items()},
                {k: v["group"] for k, v in test.items()}, minimum=max(2, minimum),
                seed=seed, draws=bootstrap_draws)
            shifts[arm]["cluster_bootstrap"] = summary
    report = dict(schema="training-controls/v1", eligible=False, settings=settings,
                  overall=describe(test), by_stratum={k: describe(v) for k, v in slices.items()},
                  paired=shifts, predictions=out, null_hits=scores, observations=len(test),
                  permutations=permutations, unique_permutations=len(set(permutations)),
                  upper_tail=str(Fraction(1+sum(n >= hits for n in scores), draws+1)))
    report["sha256"] = digest(report)
    return report
