"""Grouped metadata study v1. Use --download once or supply pinned CSVs."""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from random import Random
from time import perf_counter
from urllib.request import urlopen

from trialgate.diagnostics import CASES, inspect_splits
from trialgate.grouped import upper_tail
from .metadata import wilson
from .validate import POLICY, sha

FILES = {
    342: "86dc3961c391df56c98d86757f779ae04e19229f12d9835ca084d01de22a10e5",
    174: "fe8112d21cb03471d467181cbfe4ab09a0a5b3a9f17cd2e0c9ebe3ef538ce413",
}
RESULTS = Path(__file__).with_name("groups-v1.json")


def load(folder, dataset, download):
    path = folder / f"{dataset}.csv"
    if download and not path.exists():
        url = f"https://archive.ics.uci.edu/static/public/{dataset}/data.csv"
        with urlopen(url, timeout=30) as response:
            raw = response.read(2_000_000)
        if sha(raw) != FILES[dataset]:
            raise ValueError("UCI download drift")
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    raw = path.read_bytes()
    if sha(raw) != FILES[dataset]:
        raise ValueError("UCI data drift")
    groups = defaultdict(list)
    reader = csv.reader(raw.decode().splitlines())
    next(reader)
    for row in reader:
        key = row[0].rsplit("_", 1)[0]
        if dataset == 342:
            features, y, treatment = row[1:78], int(row[78] == "Ts65Dn"), row[79]
        else:
            features, y, treatment = row[1:17]+row[18:], int(row[17]), None
        groups[key].append((sha(json.dumps(features).encode()), y, treatment))
    return groups


def sample(seed, data):
    rng = Random(seed)
    if data is None:
        for i in range(192):
            y, key, draw = rng.randrange(2), rng.randrange(2), rng.randrange(100)
            rows = [(sha(f"{seed}/{i}/{j}".encode()), y, None) for j in range(rng.randint(1, 5))]
            yield i < 128, key, draw, rows
    else:
        keys = sorted(data)
        rng.shuffle(keys)
        for i, group in enumerate(keys):
            yield i < len(keys)//2, rng.randrange(2), rng.randrange(100), data[group]


def evaluate(groups, arm, policy, check_iid):
    cases, outputs = [",".join(CASES)], ["sample,clean,degraded"]
    votes = defaultdict(Counter)
    held = []
    for i, (train, key, draw, rows) in enumerate(groups):
        part = "train" if train else "test"
        for digest, y, treatment in rows:
            category = treatment if arm == "recorded" else (y if draw < arm else key)
            idx = len(cases)
            cases.append(f"{part},{idx},{i},{i},{digest},{i%2},{category},{y}")
            if not train:
                outputs.append(f"{idx},0,0")
        if train:
            votes[category][y] += 1
        else:
            held.append((category, y, len(rows)))
    args = "\n".join(cases), "\n".join(outputs), policy
    report = inspect_splits(*args, metadata_groups=True)
    if check_iid:
        iid = inspect_splits(*args, metadata_iid=502)["metadata_test"]
        if "repeated_group" not in iid["reasons"]:
            raise ValueError("iid inference should abstain")
    test = report["metadata_test"]
    result = dict(practical=test["practical_warning"], grouped=test.get("signal"),
                  lift=test.get("lift"), row_lift=test["row_lift"], reasons=test["reasons"],
                  table=test.get("table"), p=test.get("p"), naive=None)
    if test["reasons"]:
        return result

    # Deliberately invalid comparison: count each repeat as independent.
    total = sum(votes.values(), Counter())
    base = int(total[1] > total[0])
    table = [[0, 0], [0, 0]]
    for key, y, repeats in held:
        v = votes[key]
        pred = int(v[1] > v[0]) if sum(v.values()) >= 2 else base
        table[y != base][pred != base] += repeats
    (tn, fp), (fn, tp) = table
    p = upper_tail(tn+fp+fn+tp, fn+tp, fp+tp, tp)
    result["naive"] = tp > fp and p <= Fraction(1, 20)
    return result


def summarize(rows, independent):
    summary = {"reasons": dict(Counter(r for row in rows for r in row["reasons"]))}
    for key in ("lift", "row_lift"):
        values = [Fraction(row[key]) for row in rows if row[key] is not None]
        summary[key] = round(float(sum(values)/len(values)), 6) if values else None
    for method in ("practical", "grouped", "naive"):
        n = sum(row[method] is not None for row in rows)
        k = sum(row[method] is True for row in rows)
        stats = summary[method] = dict(alerts=k, quiet=n-k, unknown=len(rows)-n)
        if independent and n:
            stats["wilson95"] = wilson(k, n)
    return summary


def study(folder, download=False):
    policy = json.dumps(dict(json.loads(POLICY.read_text()), stress="identity"))
    result = {}
    for dataset in (None, *FILES):
        data = load(folder, dataset, download) if dataset else None
        seeds = range(503, 513) if dataset else range(503000, 503400)
        arms = [0, 35, 100] + (["recorded"] if dataset == 342 else [])
        start = perf_counter()
        runs = {}
        for seed in seeds:
            groups = list(sample(seed, data))
            runs[str(seed)] = {str(a): evaluate(groups, a, policy, bool(dataset)) for a in arms}
        summary = {str(a): summarize([r[str(a)] for r in runs.values()], not dataset) for a in arms}
        result[str(dataset or "synthetic")] = dict(summary=summary, runs=runs)
        print(dataset or "synthetic", perf_counter()-start, file=sys.stderr)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs/group503"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = study(args.data, args.download)
    if args.check:
        if results != json.loads(RESULTS.read_text()):
            raise SystemExit("Grouped study drift")
        print("Matched grouped study")
    else:
        print(json.dumps(results, sort_keys=True, indent=2))
