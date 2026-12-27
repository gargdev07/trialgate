"""Joint screening and fitted-model sensitivity study. See joint-results.md."""
import argparse
import csv
import json
from pathlib import Path
from random import Random
from urllib.request import urlopen

from trialgate.diagnostics import inspect_splits
from trialgate.reliance import export
from .features import inputs
from .metadata import wilson
from .validate import POLICY, sha

FILES = {
    17: "3487b754ff02c93cdc8a18afafe223961d9cfbfdb932e57483e52581042767d7",
    109: "70ba539f750faef04eb4859f68cf67f13676d42fafce8e4f85982705953c219a",
}
RESULTS = Path(__file__).with_name("joint-v1.json")
PAIR = ("a", "b")


def screen(rows, header="cat:a,cat:b", pair=PAIR, models=None):
    cases, outputs, fields = inputs(header, rows)
    policy = json.dumps(dict(json.loads(POLICY.read_text()), stress="identity"))
    if models is None:
        return inspect_splits(cases, outputs, policy, features=fields, joint=pair)["feature_tests"]
    results = {}
    for name, (clean, callback) in models.items():
        predictions = ["sample,clean,degraded"] + [f"{i},{v},{v}" for i, v in clean.items()]
        evidence = export(fields, pair, name, callback)
        report = inspect_splits(cases, "\n".join(predictions), policy, features=fields,
                                joint=pair, reliance=evidence)
        results[name] = dict(report["reliance"], export_sha256=sha(evidence.encode()))
    return dict(screen=report["feature_tests"], models=results)


def synthetic(seed, strength):
    rng = Random(seed)
    for i in range(224):
        y, a, b = (rng.randrange(2) for _ in range(3))
        if rng.randrange(100) < strength:
            b = a ^ y
        yield i < 128, i, y, sha(f"{seed}/{i}".encode()), (a, b)


def simulate(strength):
    runs = {}
    for seed in range(505000, 505300):
        result = screen(synthetic(seed, strength))
        if result["status"] != "ESTIMATED":
            runs[str(seed)] = None
            continue
        fields = result["fields"]
        runs[str(seed)] = [fields[k]["signal"] for k in ("a", "b", "a+b")]
    valid = [row for row in runs.values() if row is not None]
    k = sum(row[2] for row in valid)
    n = len(valid)
    return dict(joint=k, quiet=n-k, unknown=len(runs)-n, singles=sum(any(r[:2]) for r in valid),
                wilson95=wilson(k, n) if n else None, runs=runs)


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
        raise ValueError("UCI data drift")
    header, *rows = csv.reader(raw.decode().splitlines())
    start = int(dataset == 17)
    return header[start:-1], [r[start:-1] for r in rows], [r[-1] for r in rows]


def adapter(model, matrix, columns, test):
    clean = dict(zip(map(str, test), model.predict([matrix[i] for i in test]).tolist()))

    def predict(batch):
        changed = []
        for sample, values in batch.items():
            row = matrix[int(sample)].copy()
            for name, index in columns.items():
                row[index] = float(values[name])
            changed.append(row)
        return dict(zip(batch, model.predict(changed).tolist()))
    return clean, predict


def real(folder, dataset, download=False):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.tree import DecisionTreeClassifier

    header, raw, y = load(folder, dataset, download)
    pair = ("radius1", "texture1") if dataset == 17 else ("Alcohol", "Flavanoids")
    columns = {name: header.index(name) for name in pair}
    indices = list(range(len(y)))
    Random(505).shuffle(indices)
    train = set(indices[:2*len(y)//3])
    test = sorted(set(indices)-train)
    full = [list(map(float, row)) for row in raw]
    blind = [[x for j, x in enumerate(row) if j not in columns.values()] for row in full]
    classes = sorted(set(y))
    rng = Random(505+dataset)
    codes = []
    for label in y:
        a = rng.randrange(len(classes))
        codes.append([a, (classes.index(label)-a) % len(classes)])

    def fit(matrix, forest=False):
        estimator = (RandomForestClassifier(n_estimators=51, random_state=505) if forest
                     else DecisionTreeClassifier(random_state=505))
        return estimator.fit([matrix[i] for i in sorted(train)], [y[i] for i in sorted(train)])

    def rows(planted):
        for i, row in enumerate(raw):
            values = codes[i] if planted else [row[j] for j in columns.values()]
            yield i in train, i, y[i], sha(json.dumps(row).encode()), values

    tree = fit(full)
    recorded = screen(rows(False), ",".join("num:"+k for k in pair), pair, {
        "tree": adapter(tree, full, columns, test),
        "forest": adapter(fit(full, True), full, columns, test),
        "omitted": adapter(fit(blind), blind, {}, test)})
    planted = screen(rows(True), models={
        "codes": adapter(fit(codes), codes, {"a": 0, "b": 1}, test),
        "ignored": adapter(tree, full, {}, test)})
    return dict(train=len(train), test=len(test), recorded=recorded, planted=planted)


def study(folder, download=False):
    result = {str(i): real(folder, i, download) for i in FILES}
    result["synthetic"] = {str(s): simulate(s) for s in (0, 50, 100)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs/joint"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = study(args.data, args.download)
    if args.check:
        if results != json.loads(RESULTS.read_text()):
            raise SystemExit("Joint study drift")
        print("Matched joint study")
    else:
        print(json.dumps(results, sort_keys=True, indent=2))
