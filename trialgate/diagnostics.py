"""Independent classification diagnostics using a split inventory and paired predictions."""
import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from fractions import Fraction

from .core import VERSION, digest, ident, number, parse, require

CASES = "split,sample,entity,group,sha256,subgroup,metadata,target".split(",")
OUTPUTS = ["sample", "clean", "degraded"]
LIMITS = {"metadata_lift", "accuracy_drop", "subgroup_gap", "high_accuracy"}


def rows(text, header):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(next(reader, None) == header, "Expected " + ",".join(header))
    for line, values in enumerate(reader, 2):
        require(len(values) == len(header) and all(ident(v) for v in values),
                f"Invalid or empty field in record {line}")
        yield dict(zip(header, values))


def majority(counts):
    """Resolve ties lexically so that row order cannot affect the result."""
    return min(counts, key=lambda label: (-counts[label], label))


def summarize(cases, predictions):
    total = len(cases)
    clean = degraded = lost = recovered = 0
    for sample, case in cases.items():
        pred = predictions[sample]
        before = pred["clean"] == case["target"]
        after = pred["degraded"] == case["target"]
        clean += before
        degraded += after
        lost += before and not after
        recovered += after and not before
    return dict(n=total, clean_correct=clean, degraded_correct=degraded,
                clean=str(Fraction(clean, total)), degraded=str(Fraction(degraded, total)),
                drop=str(Fraction(clean - degraded, total)), lost=lost, recovered=recovered)


def inventory_splits(inventory):
    splits = {"train": {}, "test": {}}
    for case in rows(inventory, CASES):
        name, sample = case["split"], case["sample"]
        require(name in splits, "Expected train or test")
        require(sample not in splits[name], f"Repeated sample in {name}: {sample}")
        require(re.fullmatch("[a-f0-9]{64}", case["sha256"]), "Invalid content SHA-256")
        splits[name][sample] = case
    train, test = splits["train"], splits["test"]
    require(train and test, "Both train and test records are required")
    return splits


def inspect_splits(inventory, predictions, policy, vectors=None, *,
                   metadata_iid=None, metadata_groups=False, features=None, joint=None, reliance=None,
                   probe=None, class_report=False, ordinal=None, radius=1):
    """Return a deterministic diagnostic report. No models are loaded by this function."""
    require(type(metadata_groups) is bool and not (metadata_groups and metadata_iid is not None),
            "Choose either grouped or iid metadata inference")
    require(features is None or (metadata_iid is None and not metadata_groups),
            "Choose one metadata inference mode")
    require(joint is None or features is not None, "Joint test requires features")
    require(reliance is None or joint is not None, "Reliance requires joint fields")
    require(probe is None or features is not None, "Probe requires features")
    require(type(class_report) is bool, "Expected boolean class_report")
    require(type(radius) is int and radius in (1, 2) and (radius == 1 or vectors is not None),
            "Radius 2 requires vectors")
    config = parse(policy)
    require(type(config) is dict and set(config) == LIMITS | {"min_subgroup", "stress"},
            "Unexpected diagnostic policy fields")
    limits = {key: number(config[key]) for key in LIMITS}
    require(all(value <= 1 for value in limits.values()), "Thresholds must lie in [0,1]")
    minimum = config["min_subgroup"]
    require(type(minimum) is int and minimum > 0 and ident(config["stress"]),
            "Expected positive min_subgroup and named stress")
    splits = inventory_splits(inventory)
    train, test = splits["train"], splits["test"]
    outputs = {}
    for pred in rows(predictions, OUTPUTS):
        sample = pred["sample"]
        require(sample not in outputs, f"Duplicate prediction: {sample}")
        outputs[sample] = pred

    overlaps = {}
    for field in ("sample", "entity", "group", "sha256"):
        common = {c[field] for c in train.values()} & {c[field] for c in test.values()}
        if common:
            overlaps[field] = sorted(common)
    incomplete = []
    flags = []
    report = dict(version=VERSION, policy=config, overlaps=overlaps, warnings=flags,
                  unknown=incomplete, train_size=len(train), test_size=len(test))
    report["inputs"] = {name: hashlib.sha256(data.encode()).hexdigest() for name, data in
                        (("inventory", inventory), ("predictions", predictions), ("policy", policy))}

    if vectors is not None:
        from .neighbors import adjacent_vectors

        report["inputs"]["vectors"] = hashlib.sha256(vectors.encode()).hexdigest()
        report["neighbors"] = adjacent_vectors(splits, vectors, radius)
        if radius == 2:
            report["vector_radius"] = radius
        if report["neighbors"]:
            flags.append("adjacent_vectors")

    # Fit both reference predictors exclusively on training labels.
    labels = Counter()
    bins = defaultdict(Counter)
    for case in train.values():
        labels[case["target"]] += 1
        bins[case["metadata"]][case["target"]] += 1
    fallback = majority(labels)
    mapping = {key: majority(counts) for key, counts in bins.items()}
    correct = base = unseen = 0
    groups = defaultdict(dict)
    for sample, case in test.items():
        groups[case["subgroup"]][sample] = case
        key = case["metadata"]
        unseen += key not in mapping
        correct += mapping.get(key, fallback) == case["target"]
        base += fallback == case["target"]
    n = len(test)
    lift = Fraction(correct - base, n)
    report["metadata"] = dict(accuracy=str(Fraction(correct, n)), unseen=unseen,
                              majority_accuracy=str(Fraction(base, n)), lift=str(lift))
    if unseen == n:
        incomplete.append("No metadata categories shared across splits")
    elif lift > limits["metadata_lift"]:
        flags.append("metadata_lift")
    if len(labels) < 2 or len({c["target"] for c in test.values()}) < 2:
        incomplete.append("Need two or more classes in each split")
    if test.keys() != outputs.keys():
        report["missing"] = sorted(test.keys() - outputs.keys())
        report["unexpected"] = sorted(outputs.keys() - test.keys())
        incomplete.append("Prediction IDs differ from the test inventory")
    else:
        overall = report["overall"] = summarize(test, outputs)
        if Fraction(overall["clean"]) >= limits["high_accuracy"]:
            flags.append("high_accuracy")
        if Fraction(overall["drop"]) > limits["accuracy_drop"]:
            flags.append("accuracy_drop")
        slices = report["subgroups"] = {}
        rates = []
        for name, cases in sorted(groups.items()):
            stats = slices[name] = summarize(cases, outputs)
            if len(cases) < minimum:
                incomplete.append(f"Subgroup {name} below minimum support")
                continue
            rates.append(Fraction(stats["clean"]))
            if Fraction(stats["drop"]) > limits["accuracy_drop"]:
                flags.append(f"accuracy_drop/{name}")
        if len(rates) < 2:
            incomplete.append("Need two supported subgroups for a gap")
        else:
            gap = max(rates) - min(rates)
            report["subgroup_gap"] = str(gap)
            if gap > limits["subgroup_gap"]:
                flags.append("subgroup_gap")
    report["status"] = ("OVERLAP" if overlaps else "UNKNOWN" if incomplete else
                        "REVIEW" if flags else "CLEAR")
    if metadata_iid is not None:
        from .metadata import evaluate

        report["metadata_test"] = evaluate(metadata_iid, test, bins, mapping, fallback, labels, report)
    if metadata_groups:
        from .grouped import evaluate

        report["metadata_test"] = evaluate(splits, report)
    if features is not None:
        from .features import evaluate

        report["inputs"]["features"] = hashlib.sha256(features.encode()).hexdigest()
        report["feature_tests"] = evaluate(features, splits, report, joint)
    if reliance is not None:
        from .reliance import evaluate

        report["inputs"]["reliance"] = hashlib.sha256(reliance.encode()).hexdigest()
        report["reliance"] = evaluate(reliance, features, joint, test, outputs, report)
    if probe is not None:
        from .probe import evaluate

        report["inputs"]["probe"] = hashlib.sha256(probe.encode()).hexdigest()
        report["probe"] = evaluate(inventory, features, probe, test, outputs, report)
    if class_report or ordinal is not None:
        from .classification import evaluate

        report["classification"] = evaluate(test, outputs, ordinal, report)
    from .interpretation import summarize_report

    report["interpretation"] = summarize_report(report)
    report["sha256"] = digest(report)
    return report
