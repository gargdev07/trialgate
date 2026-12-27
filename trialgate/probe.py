"""Matched and global probability probes on a shared held-out cohort."""
import hashlib
from bisect import bisect_left
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite
from random import Random

from .core import canonical, ident, parse, require
from .diagnostics import inventory_splits
from .features import parse_features, quartiles

SCHEMA = "context-probe/v1"
SCALE = 1_000_000
REPEATS = 30
SEED = 506


def quantize(values):
    """Largest remainder, breaking ties by class index."""
    require(all(type(v) in (float, int) and 0 <= v <= 1 and isfinite(v) for v in values),
            "Invalid probability")
    total = sum(values)
    require(abs(total-1) <= 1e-9, "Probabilities must sum to one")
    raw = [v*SCALE/total for v in values]
    units = list(map(int, raw))
    order = sorted(range(len(raw)), key=lambda i: units[i]-raw[i])
    for i in order[:SCALE-sum(units)]:
        units[i] += 1
    return units


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Design:
    def __init__(self, inventory, features, fields, context, model):
        splits = inventory_splits(inventory)
        schema, data = parse_features(features, splits)
        for names in (fields, context):
            require(type(names) in (list, tuple) and 1 <= len(names) <= 4
                    and all(ident(k) and k in schema for k in names)
                    and len(set(names)) == len(names), "Expected 1-4 distinct declared fields")
        require(not set(fields).intersection(context) and ident(model), "Invalid context or model")
        self.fields = list(fields)
        train, test = splits["train"], splits["test"]
        self.keys = sorted(test)
        self.classes = sorted({row["target"] for row in train.values()})
        require(2 <= len(self.classes) <= 16 and len(test) <= 2000
                and len(test)*len(self.classes) <= 12000, "Probe class or work limit")
        self.binding = dict(schema=SCHEMA, fields=self.fields, context=list(context), model=model,
                            classes=self.classes, inventory_sha256=sha(inventory),
                            features_sha256=sha(features))
        sizes = Counter(row["group"] for row in train.values())
        edges = {k: quartiles([(data["train", i][k], Fraction(1, sizes[row["group"]]))
                              for i, row in train.items()]) for k in self.fields + list(context)
                 if schema[k] == "num"}

        def bucket(names, row):
            return tuple(bisect_left(edges[k], row[k]) if k in edges else row[k] for k in names)

        owners = defaultdict(set)
        for i, row in train.items():
            values = data["train", i]
            owners[bucket(context, values), bucket(fields, values)].add(row["group"])
        self.support = {pair for pair, groups in owners.items() if len(groups) >= 2}
        self.inputs = [{k: data["test", i][k] for k in fields} for i in self.keys]
        self.selected = [bucket(fields, data["test", i]) for i in self.keys]
        self.contexts = [bucket(context, data["test", i]) for i in self.keys]
        blocks = defaultdict(list)
        for i, pair in enumerate(zip(self.contexts, self.selected)):
            if pair in self.support:
                blocks[pair[0]].append(i)
        self.blocks = [ids for _, ids in sorted(blocks.items())
                       if any(self.inputs[j] != self.inputs[ids[0]] for j in ids)]
        self.eligible = sorted(i for block in self.blocks for i in block)
        self.reasons = []
        if len(self.eligible) < max(10, (len(test)+1)//2):
            self.reasons.append("low_matched_coverage")
        if len(set(row["group"] for row in test.values())) != len(test):
            self.reasons.append("repeated_test_group")
        self.summary = dict(method=SCHEMA, model=model, fields=self.fields, context=list(context),
                            classes=self.classes, seed=SEED, repeats=REPEATS, rows=len(test),
                            eligible=len(self.eligible), blocks=len(self.blocks),
                            unsupported=len(test)-sum(map(len, blocks.values())),
                            coverage=len(self.eligible)/len(test))

    def plans(self):
        for _ in range(2):
            yield "identity", list(range(len(self.keys)))
        if self.reasons:
            return
        for name, blocks in (("global", [self.eligible]), ("matched", self.blocks)):
            rng = Random(SEED)
            for _ in range(REPEATS):
                donors = list(range(len(self.keys)))
                for block in blocks:
                    shuffled = block.copy()
                    rng.shuffle(shuffled)
                    for i, donor in zip(block, shuffled):
                        donors[i] = donor
                yield name, donors


def export(inventory, features, fields, context, model, predict):
    """Run trusted callback with selected overrides only. Numeric inputs are Fractions."""
    design = Design(inventory, features, fields, context, model)
    runs = []
    for _, donors in design.plans():
        batch = {key: design.inputs[j].copy() for key, j in zip(design.keys, donors)}
        result = predict(batch)
        require(isinstance(result, dict) and set(result) == set(design.keys), "Invalid prediction IDs")
        predictions = []
        for key in design.keys:
            row = result[key]
            require(isinstance(row, dict) and set(row) == set(design.classes), "Class mismatch")
            predictions.append(quantize([row[c] for c in design.classes]))
        runs.append(dict(donors=donors, predictions=predictions))
    text = canonical(dict(design.binding, runs=runs))
    require(len(text) <= 16_000_000, "Probe exceeds 16 MB")
    return text


def winner(row):
    return row.index(max(row))


def loss(row, target):
    return sum(v*v for v in row) - 2*SCALE*row[target] + SCALE*SCALE


def measure(design, donors, clean, changed, targets):
    flips = tv = shift = unsupported = delta = brier = 0
    for i in design.eligible:
        j = donors[i]
        a, b, y = clean[i], changed[i], targets[i]
        before, after = winner(a), winner(b)
        shift += design.inputs[i] != design.inputs[j]
        unsupported += (design.contexts[i], design.selected[j]) not in design.support
        flips += before != after
        delta += (before == y) - (after == y)
        tv += sum(abs(x-z) for x, z in zip(a, b))
        brier += loss(b, y) - loss(a, y)
    n = len(design.eligible)
    return dict(drop=delta/n, flip_rate=flips/n, mean_tv=tv/(2*n*SCALE),
                brier_increase=brier/(n*SCALE*SCALE), changed_rate=shift/n,
                unsupported_rate=unsupported/n)


def summarize(rows):
    result = {"ranges": {}}
    for key in rows[0]:
        values = [r[key] for r in rows]
        result[key] = round(sum(values)/len(rows), 12)
        result["ranges"][key] = [min(values), max(values)]
    return result


def evaluate(inventory, features, text, test, outputs, report):
    evidence = parse(text)
    require(type(evidence) is dict and {"fields", "context", "model", "runs"} <= evidence.keys(),
            "Malformed probe")
    runs = evidence.pop("runs")
    design = Design(inventory, features, evidence["fields"], evidence["context"], evidence["model"])
    require(evidence == design.binding, "Probe binding mismatch")
    require(type(runs) is list and len(runs) == (2 if design.reasons else 2+2*REPEATS),
            "Incomplete probe")
    reasons = set(design.reasons + report["feature_tests"]["reasons"])
    keys = design.keys
    targets = [design.classes.index(test[i]["target"]) for i in keys] if not reasons else []
    stats = defaultdict(list)
    seen = {}
    for index, ((mode, donors), run) in enumerate(zip(design.plans(), runs)):
        require(type(run) is dict and set(run) == {"donors", "predictions"}
                and run["donors"] == donors and all(type(j) is int for j in run["donors"]),
                "Probe donor mismatch")
        values = run["predictions"]
        require(type(values) is list and len(values) == len(keys), "Missing probability rows")
        for i, row in enumerate(values):
            require(type(row) is list and len(row) == len(design.classes)
                    and all(type(x) is int and x >= 0 for x in row) and sum(row) == SCALE,
                    "Invalid probability units")
            key = (i, tuple(design.inputs[donors[i]].values()))
            if seen.setdefault(key, row) != row:
                reasons.add("unstable_identity" if index == 1 else "inconsistent_prediction")
        if index == 0:
            clean = values
            if any(i not in outputs or outputs[i]["clean"] != design.classes[winner(row)]
                   for i, row in zip(keys, clean)):
                reasons.add("identity_mismatch")
        elif mode != "identity" and not reasons:
            stats[mode].append(measure(design, donors, clean, values, targets))
    if reasons:
        return dict(design.summary, status="UNKNOWN", reasons=sorted(reasons))
    n = len(design.eligible)
    return dict(design.summary, status="ESTIMATED", reasons=[],
                clean_accuracy=sum(winner(clean[i]) == targets[i] for i in design.eligible)/n,
                clean_brier=sum(loss(clean[i], targets[i]) for i in design.eligible)/(n*SCALE*SCALE),
                **{mode: summarize(rows) for mode, rows in stats.items()})
