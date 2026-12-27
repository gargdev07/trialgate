"""Pinned distribution-aware study. See probe-results.md for environment and limitations."""
import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from random import Random
from urllib.request import urlopen

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.naive_bayes import GaussianNB

from trialgate.diagnostics import inspect_splits
from trialgate.neighbors import adjacent_vectors
from trialgate.probe import export
from . import validate
from .features import inputs
from .validate import sha

FILES = {
    45: "868cd646a53ffbc55611192bae7496911a163937c185710f6b8aa11549b88df1",
    267: "0787e50299c198e919276660edf98dd5dcb94951ad81435b3ab61afb666936c9",
}
RESULTS = Path(__file__).with_name("probe-v1.json")


def load(folder, dataset, download):
    path = folder / f"{dataset}.csv"
    if download and not path.exists():
        with urlopen(f"https://archive.ics.uci.edu/static/public/{dataset}/data.csv", timeout=30) as f:
            raw = f.read(1_000_000)
        if sha(raw) != FILES[dataset]:
            raise ValueError("Download drift")
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    raw = path.read_bytes()
    if sha(raw) != FILES[dataset]:
        raise ValueError("UCI input drift")
    reader = csv.reader(raw.decode().splitlines())
    next(reader)
    unique = {}
    for row in reader:
        x = tuple(Decimal(v) for v in (row[:11] if dataset == 45 else row[:-1]))
        label = str(int(int(row[-1]) > 0))
        if unique.setdefault(x, label) != label:
            raise ValueError("Conflicting duplicate")
    return [[format(v, "f") for v in row] for row in unique], list(unique.values())


def evaluator(model, matrix, column):
    def callback(batch):
        changed = matrix[[int(key) for key in batch]].copy()
        if column is not None:
            changed[:, column] = [float(next(iter(row.values()))) for row in batch.values()]
        probabilities = model.predict_proba(changed)
        return {key: dict(zip(model.classes_.tolist(), row.tolist()))
                for key, row in zip(batch, probabilities)}
    return callback


def real(folder, dataset, download):
    raw, labels = load(folder, dataset, download)
    order = list(range(len(raw)))
    Random(506).shuffle(order)
    train = sorted(order[:2*len(order)//3])
    test = sorted(order[len(train):])
    if dataset == 45:
        header, cols = "num:age,num:thalach,cat:sex", [0, 7, 1]
    else:
        header, cols = "num:skewness,num:curtosis", [1, 2]
    fields = [k.split(":")[1] for k in header.split(",")]
    train_set = set(train)
    cases, _, features = inputs(header, (
        (i in train_set, i, labels[i], sha(json.dumps(row).encode()), [row[j] for j in cols])
        for i, row in enumerate(raw)))
    x = np.array(raw, dtype=float)
    y = np.array(labels)
    policy = json.dumps(dict(json.loads(validate.POLICY.read_text()), stress="identity"))
    result = dict(train=len(train), test=len(test), models={})
    for name in ("forest", "gaussian", "blind"):
        matrix = np.delete(x, cols[0], axis=1) if name == "blind" else x
        model = (GaussianNB() if name == "gaussian"
                 else RandomForestClassifier(n_estimators=51, random_state=506))
        model.fit(matrix[train], y[train])
        clean = model.predict(matrix[test])
        outputs = ["sample,clean,degraded"] + [f"{i},{v},{v}" for i, v in zip(test, clean)]
        callback = evaluator(model, matrix, None if name == "blind" else cols[0])
        evidence = export(cases, features, fields[:1], fields[1:], name, callback)
        report = inspect_splits(cases, "\n".join(outputs), policy, features=features,
                                probe=evidence, class_report=True)
        result["models"][name] = dict(probe=report["probe"], export_sha256=sha(evidence.encode()),
                                     classes=report["classification"]["clean"])
    return result


def vectors(folder, filename, download):
    data = validate.load(folder, filename, download)
    runs = {}
    for seed in range(40, 45):
        split = validate.partition(data, seed)
        parts = {"train": {}, "test": {}}
        rows = ["split,sample,hex"]
        training = set()
        for i, ((x, _), part) in enumerate(zip(data, split)):
            vector = bytes(x)
            if part == "train":
                training.add(vector)
            parts[part][str(i)] = {"sha256": sha(vector)}
            rows.append(f"{part},{i},{vector.hex()}")
        variant = next(bytes([v[0]+2])+v[1:] for v in sorted(training)
                       if v[0] <= 253 and bytes([v[0]+2])+v[1:] not in training)
        rows.append("test,injected,"+variant.hex())
        parts["test"]["injected"] = {"sha256": sha(variant)}
        hits = adjacent_vectors(parts, "\n".join(rows), radius=2)
        injected = hits.pop("injected", {})
        runs[str(seed)] = dict(rows=len(parts["test"])-1, one=sum(r["distance"] == 1 for r in hits.values()),
                               both=len(hits), injected=injected.get("distance"))
    return runs


def study(folder, download=False):
    result = {str(d): real(folder/"probe", d, download) for d in FILES}
    result["vectors"] = {k: vectors(folder/"validation", k, download) for k in validate.FILES}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = study(args.data, args.download)
    if args.check:
        if results != json.loads(RESULTS.read_text()):
            raise SystemExit("Probability study drift")
        print("Matched probability and vector studies")
    else:
        print(json.dumps(results, sort_keys=True, indent=2))
