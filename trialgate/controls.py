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


def _budget(scores, observed, permutations):
    n = len(scores)
    exceedances = sum(value >= observed for value in scores)
    return dict(draws=n, minimum_p=str(Fraction(1, n+1)),
                upper_tail=str(Fraction(1+exceedances, n+1)), exceedances=exceedances,
                observed_hits=observed, null_hits=scores, unique_permutations=len(set(permutations)),
                permutation_sha256=digest(permutations), metric="accuracy",
                purpose="screen" if n < 99 else "permutation_diagnostic")


def study(train, test, *, labels, fit_predict, config_sha256, seed, minimum, draws=99,
          bootstrap_draws=None, metadata_draws=0, metadata_fit=None,
          metadata_config_sha256=None, permutation_metric="accuracy"):
    """Refit at each permutation. One label and exchangeability stratum per training group."""
    require(permutation_metric in ("accuracy", "macro_f1", "qwk"), "Invalid permutation metric")
    require(sha(config_sha256) and type(seed) is int and type(draws) is int and 1 <= draws <= 9999
            and type(minimum) is int and minimum > 0, "Invalid study configuration")
    require(type(metadata_draws) is int and 0 <= metadata_draws <= 9999,
            "Invalid metadata budget")
    require((metadata_fit is None and metadata_config_sha256 is None) or
            (callable(metadata_fit) and sha(metadata_config_sha256)), "Pin the metadata estimator")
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
            and all(set(v["views"]) == set(arms) and v["group"] not in groups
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
    def metadata_predictions(assignment, buckets=None):
        if metadata_fit is not None:
            result = metadata_fit({k: train[k]["metadata"] for k in train_x},
                                  {k: assignment[train[k]["group"]] for k in train_x},
                                  {k: test[k]["metadata"] for k in test_x}, seed)
            require(type(result) is dict and result.keys() == test.keys()
                    and all(v in labels for v in result.values()), "Incomplete metadata outputs")
            return dict(result)
        if buckets is None:
            buckets = defaultdict(Counter)
            for row in train.values():
                buckets[row["metadata"]][assignment[row["group"]]] += 1
        fallback = _winner(Counter(assignment[r["group"]] for r in train.values()), labels)
        lookup = {k: _winner(v, labels) for k, v in buckets.items()}
        return {k: lookup.get(v["metadata"], fallback) for k, v in test.items()}

    out = fit(targets)
    metadata = metadata_predictions(targets, counts)
    majority = _winner(Counter(r["target"] for r in train.values()), labels)
    for key, row in test.items():
        out[key].update(majority=majority, metadata=metadata[key])
    rng = Random(seed)
    def score(predictions):
        if permutation_metric == "accuracy":
            return sum(predictions[k] == v["target"] for k, v in test.items())
        wrapped = {k: {"prediction": value} for k, value in predictions.items()}
        value = _summary(test, wrapped, labels, "prediction", minimum)[permutation_metric]
        require(value is not None, "Undefined permutation metric")
        return Fraction(value)

    def budget(null, observed, pins):
        result = _budget(null, observed, pins)
        if permutation_metric != "accuracy":
            result.pop("observed_hits")
            result.pop("null_hits")
            result.update(metric=permutation_metric, observed=str(observed),
                          null_scores=list(map(str, null)))
        return result

    scores, permutations = [], []
    meta_scores = []
    for i in range(max(draws, metadata_draws)):
        shuffled = {}
        for pool in strata.values():
            values = [targets[k] for k in pool]
            rng.shuffle(values)
            shuffled.update(zip(pool, values))
        permutations.append(digest(shuffled))
        if i < draws:
            try:
                null = fit(shuffled)
                scores.append(score({k: v["clean"] for k, v in null.items()}))
            except Exception as error:
                raise ValueError(f"Full model refit {i+1} of {draws} failed") from error
        if i < metadata_draws:
            try:
                meta_scores.append(score(metadata_predictions(shuffled)))
            except Exception as error:
                raise ValueError(f"Metadata refit {i+1} of {metadata_draws} failed") from error
    hits = score({k: v["clean"] for k, v in out.items()})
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
                  permutations=permutations[:draws], unique_permutations=len(set(permutations[:draws])),
                  upper_tail=str(Fraction(1+sum(n >= hits for n in scores), draws+1)))
    if permutation_metric != "accuracy" or draws < 99 or metadata_draws or metadata_fit is not None or len(arms) == 1:
        settings.update(metadata_draws=metadata_draws, metadata_config_sha256=metadata_config_sha256,
                        metadata_method="callback" if metadata_fit else "category_lookup")
        report.update(schema="training-controls/v2", evidence="exploratory",
                      budgets={"full": budget(scores, hits, permutations[:draws])})
        if metadata_draws:
            observed = score(metadata)
            report["budgets"]["metadata"] = budget(meta_scores, observed, permutations[:metadata_draws])
    if permutation_metric != "accuracy":
        settings["permutation_metric"] = permutation_metric
        del report["null_hits"]
        report["schema"] = "training-controls/v3"
    report["sha256"] = digest(report)
    return report
