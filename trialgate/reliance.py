"""Joint permutation evidence. Only trusted Python callers supply callbacks."""
import csv
import hashlib
import io
from fractions import Fraction
from random import Random

from .core import canonical, ident, parse, require
from .features import parse_features, validate_joint

SCHEMA = "joint-permutation/v1"
SEED = 505
REPEATS = 30


def plan(samples):
    rng = Random(SEED)
    yield samples.copy()
    for _ in range(REPEATS):
        donors = samples.copy()
        rng.shuffle(donors)
        yield donors


def export(features, joint, model, predict):
    """Call predict on fresh sample -> selected raw feature strings mappings."""
    require(ident(model), "Invalid model identifier")
    reader = csv.reader(io.StringIO(features, newline=""), strict=True)
    header = next(reader, [])
    splits = {"train": {}, "test": {}}
    for row in reader:
        require(len(row) >= 2 and row[0] in splits and ident(row[1]), "Invalid feature key")
        splits[row[0]][row[1]] = row[2:]
    schema, _ = parse_features(features, splits)

    fields = validate_joint(joint, schema)
    samples = sorted(splits["test"])
    require(10 <= len(samples) <= 2000, "Expected 10-2000 test samples")
    names = [column.split(":")[1] for column in header[2:]]
    positions = {name: names.index(name) for name in fields}
    runs = []
    for donors in plan(samples):
        batch = {key: {name: splits["test"][donor][i] for name, i in positions.items()}
                 for key, donor in zip(samples, donors)}
        outputs = predict(batch)
        require(isinstance(outputs, dict) and outputs.keys() == splits["test"].keys()
                and all(ident(v) for v in outputs.values()), "Invalid model outputs")
        runs.append(dict(donors=donors, predictions=[outputs[key] for key in samples]))
    text = canonical(dict(schema=SCHEMA, fields=fields, model=model, runs=runs,
                          features_sha256=hashlib.sha256(features.encode()).hexdigest()))
    require(len(text) <= 16_000_000, "Reliance export exceeds 16 MB")
    return text


def evaluate(text, features, joint, test, outputs, report):
    evidence = parse(text)
    require(isinstance(evidence, dict) and set(evidence) ==
            {"schema", "model", "fields", "features_sha256", "runs"}
            and evidence["schema"] == SCHEMA and ident(evidence["model"])
            and evidence["fields"] == list(joint)
            and evidence["features_sha256"] == report["inputs"]["features"],
            "Reliance evidence binding mismatch")
    runs = evidence["runs"]
    require(isinstance(runs, list) and len(runs) == REPEATS+1, "Expected identity and 30 repeats")
    n = len(test)
    result = dict(method=SCHEMA, model=evidence["model"], fields=list(joint), seed=SEED,
                  scope="descriptive hard-label sensitivity, submitted predictions")
    reasons = list(report["feature_tests"]["reasons"])
    if len({r["group"] for r in test.values()}) != n:
        reasons.append("repeated_test_group")
    if reasons:
        return dict(result, status="UNKNOWN", reasons=reasons)

    keys = sorted(test)
    clean = [outputs[k]["clean"] for k in keys]
    target = [test[k]["target"] for k in keys]
    correct = sum(x == y for x, y in zip(clean, target))
    # An unchanged input must not change a deterministic model's output.
    rows = csv.DictReader(io.StringIO(features, newline=""), strict=True)
    columns = [key for key in rows.fieldnames[2:] if key.split(":")[1] in joint]
    tuples = {r["sample"]: tuple(r[k] for k in columns) for r in rows if r["split"] == "test"}
    changed = 0
    inconsistent = False
    stats = []
    for i, (run, donors) in enumerate(zip(runs, plan(keys))):
        require(isinstance(run, dict) and set(run) == {"donors", "predictions"}
                and run["donors"] == donors, "Invalid joint permutation plan")
        values = run["predictions"]
        require(isinstance(values, list) and len(values) == n and all(ident(v) for v in values),
                "Invalid permutation predictions")
        if i == 0:
            if values != clean:
                reasons.append("identity_mismatch")
            continue
        flips = lost = recovered = 0
        for key, donor, a, b, label in zip(keys, donors, clean, values, target):
            different = tuples[key] != tuples[donor]
            changed += different
            inconsistent |= not different and a != b
            flips += a != b
            lost += a == label and b != label
            recovered += a != label and b == label
        stats.append(dict(flips=flips, lost=lost, recovered=recovered))
    if not changed:
        reasons.append("no_changed_inputs")
    if inconsistent:
        reasons.append("unchanged_input_mismatch")
    if reasons:
        return dict(result, status="UNKNOWN", reasons=reasons)
    drops = [Fraction(r["lost"]-r["recovered"], n) for r in stats]
    return dict(result, status="ESTIMATED", reasons=[], repeats=stats,
                changed_input_rate=str(Fraction(changed, n*REPEATS)),
                clean_accuracy=str(Fraction(correct, n)), mean_drop=str(sum(drops)/REPEATS),
                drop_range=[str(min(drops)), str(max(drops))],
                flip_rate=str(Fraction(sum(r["flips"] for r in stats), n*REPEATS)))
