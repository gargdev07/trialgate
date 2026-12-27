"""Prespecified feature families with equal group weights and exact sign tests."""
import csv
import io
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, log, sqrt

from .core import ident, require
from .diagnostics import CASES, majority


def parse_features(text, splits):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    require(header[:2] == ["split", "sample"] and 3 <= len(header) <= 18,
            "Expected split,sample and 1-16 typed fields")
    schema = {}
    for column in header[2:]:
        kind, _, name = column.partition(":")
        require(kind in {"num", "cat"} and ident(name) and name.lower() not in CASES + ["id"],
                "Expected num:name or cat:name without reserved identifiers")
        require(name.lower() not in {key.lower() for key in schema}, "Duplicate feature name")
        schema[name] = kind
    n = sum(map(len, splits.values()))
    require(n <= 30000 and n * len(schema) <= 200000, "Feature work limit exceeded")
    values = {}
    for i, row in enumerate(reader, 2):
        require(len(row) == len(header), f"Wrong feature width at record {i}")
        split, sample = key = tuple(row[:2])
        require(sample in splits.get(split, {}) and key not in values,
                f"Unexpected or duplicate feature key at record {i}")
        fields = values[key] = {}
        for (name, kind), value in zip(schema.items(), row[2:]):
            if kind == "num":
                require(re.fullmatch(r"-?[0-9]{1,20}(?:\.[0-9]{1,20})?", value),
                        f"Invalid decimal in {name} at record {i}")
                fields[name] = Fraction(value)
            else:
                require(ident(value), f"Invalid category in {name} at record {i}")
                fields[name] = value
    require(len(values) == n, "Incomplete feature inventory")
    return schema, values


def quartiles(weighted):
    total = sum(weight for _, weight in weighted)
    cumulative = 0
    edges = []
    q = 1
    maximum = max(value for value, _ in weighted)
    for value, weight in sorted(weighted):
        cumulative += weight
        while q <= 3 and 4*cumulative >= q*total:
            if value < maximum and (not edges or value != edges[-1]):
                edges.append(value)
            q += 1
    return edges


def sign_tail(wins, losses):
    n = wins + losses
    term = total = comb(n, wins)
    for k in range(wins, n):
        term = term * (n-k) // (k+1)
        total += term
    return Fraction(total, 2**n)


def holm(probabilities):
    adjusted = [None]*len(probabilities)
    highest = 0
    for rank, i in enumerate(sorted(range(len(probabilities)), key=probabilities.__getitem__)):
        highest = max(highest, min(1, probabilities[i]*(len(probabilities)-rank)))
        adjusted[i] = highest
    return adjusted


def validate_joint(joint, schema):
    require(isinstance(joint, (list, tuple)) and 2 <= len(joint) <= 4
            and all(isinstance(k, str) and k in schema for k in joint)
            and len(set(joint)) == len(joint), "Expected 2-4 distinct declared joint fields")
    return list(joint)


def compare(predicted, reference, test, sizes):
    differences = Counter()
    for pred, base, (group, label, _, _) in zip(predicted, reference, test):
        differences[group] += (pred == label) - (base == label)
    n = len(sizes)
    lift = sum(Fraction(differences[g], size) for g, size in sizes.items()) / n
    wins = sum(x > 0 for x in differences.values())
    losses = sum(x < 0 for x in differences.values())
    radius = sqrt(2*log(40)/n)
    return dict(lift=str(lift), wins=wins, losses=losses, ties=n-wins-losses,
                p=str(sign_tail(wins, losses)),
                hoeffding_95=[max(-1, float(lift)-radius), min(1, float(lift)+radius)])


def score(names, schema, train, test, sizes, fallback):
    edges = {key: quartiles([(fields[key], weight) for _, _, fields, weight in train])
             for key in names if schema[key] == "num"}

    def bucket(fields):
        return tuple(bisect_left(edges[k], fields[k]) if k in edges else fields[k] for k in names)

    counts, owners = defaultdict(Counter), defaultdict(set)
    for group, label, fields, weight in train:
        key = bucket(fields)
        counts[key][label] += weight
        owners[key].add(group)
    fitted = {key: majority(labels) for key, labels in counts.items() if len(owners[key]) >= 2}
    support = set()
    predicted = []
    unseen = rare = 0
    for group, label, fields, _ in test:
        key = bucket(fields)
        if key in fitted:
            support.add(group)
        elif key in counts:
            rare += 1
        else:
            unseen += 1
        predicted.append(fitted.get(key, fallback))
    kind = schema[names[0]] if len(names) == 1 else "joint"
    result = dict(kind=kind, bins=len(counts), supported_groups=len(support),
                  unseen_rows=unseen, rare_rows=rare, fallback_rows=rare+unseen,
                  coverage=str(Fraction(len(test)-rare-unseen, len(test))))
    if len(support) < 10:
        return dict(result, status="UNKNOWN", reasons=["low_support"]), predicted
    stats = compare(predicted, [fallback]*len(test), test, sizes)
    return dict(result, status="ESTIMATED", reasons=[], **stats), predicted


def evaluate(text, splits, report, joint=None):
    schema, values = parse_features(text, splits)
    if joint is not None:
        joint = validate_joint(joint, schema)
    reasons = set()
    if report["overlaps"]:
        reasons.add("overlap")
    if "missing" in report:
        reasons.add("incomplete_predictions")
    sizes, data, classes = {}, {}, {}
    for split, rows in splits.items():
        sizes[split] = Counter(row["group"] for row in rows.values())
        if len(sizes[split]) < 10:
            reasons.add("small_" + split)
        if len({r["sha256"] for r in rows.values()}) != len(rows):
            reasons.add("duplicate_content")
        classes[split] = set()
        data[split] = []
        owners = {}
        for sample, row in rows.items():
            group = row["group"]
            if owners.setdefault(row["entity"], group) != group:
                reasons.add("cross_group_entity")
            classes[split].add(row["target"])
            data[split].append((group, row["target"], values[split, sample],
                                Fraction(1, sizes[split][group])))
    if classes["train"] != classes["test"] or len(classes["train"]) < 2:
        reasons.add("class_support")
    if len(sizes["test"]) > 2000:
        reasons.add("work_limit")
    labels = defaultdict(set)
    for group, label, _, _ in data["test"]:
        labels[group].add(label)
    results = {}
    family = dict(method="group-sign/v1", correction="Holm", alpha="1/20",
                  assumption="independent group signs conditional on training and non-ties",
                  train_groups=len(sizes["train"]), test_groups=len(sizes["test"]),
                  varying_test_groups=sum(len(s) > 1 for s in labels.values()),
                  family_size=len(schema), fields=results, reasons=sorted(reasons))
    if joint:
        family.update(method="group-sign-joint/v1", joint=joint, family_size=len(schema)+1)
    if reasons:
        return dict(family, status="UNKNOWN")

    counts = Counter()
    for _, label, _, weight in data["train"]:
        counts[label] += weight
    fallback = majority(counts)
    args = schema, data["train"], data["test"], sizes["test"], fallback
    predictions = {}
    for name in schema:
        results[name], predictions[name] = score([name], *args)
    if joint:
        result, fitted = score(joint, *args)
        results["+".join(joint)] = result
        if any("p" not in results[k] for k in joint):
            result = results["+".join(joint)] = dict(kind="joint", status="UNKNOWN",
                                                     reasons=["unsupported_constituent"])
        if "p" in result:
            contrasts = {k: compare(fitted, predictions[k], data["test"], sizes["test"])
                         for k in joint}
            result["against"] = contrasts
            result["majority_p"] = result["p"]
            result["p"] = str(max(Fraction(r["p"]) for r in [result, *contrasts.values()]))
    # Unavailable hypotheses retain their place in the prespecified family.
    adjusted = holm([Fraction(r.get("p", 1)) for r in results.values()])
    available = 0
    for result, p in zip(results.values(), adjusted):
        if "p" in result:
            positive = all(Fraction(r["lift"]) > 0
                           for r in [result, *result.get("against", {}).values()])
            result.update(adjusted_p=str(p), signal=p <= Fraction(1, 20) and positive)
            available += 1
    status = "ESTIMATED" if available == len(results) else "PARTIAL" if available else "UNKNOWN"
    return dict(family, status=status)
