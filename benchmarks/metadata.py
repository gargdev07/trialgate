"""Run the prespecified metadata-v1 study offline."""
import argparse
import json
from fractions import Fraction
from math import sqrt
from pathlib import Path
from random import Random
import sys
from time import perf_counter

from trialgate.diagnostics import CASES, inspect_splits
from .validate import FILES, POLICY, fit, load, partition, sha

STRENGTHS = (0, 15, 100)
RESULTS = Path(__file__).with_name("metadata-v1.json")


def synthetic(seed):
    rng = Random(seed)
    for i in range(384):
        yield ("train" if i < 256 else "test", sha(f"{seed}/{i}".encode()),
               i % 2, rng.randrange(4), rng.randrange(4), rng.randrange(100), 0)


def public(data, seed):
    parts = partition(data, seed)
    predict = fit([row for row, part in zip(data, parts) if part == "train"])
    classes = len({label for _, label in data})
    for i, ((x, label), part) in enumerate(zip(data, parts)):
        token = sha(f"control/{seed}/{i}".encode())
        yield (part, sha(bytes(x)), int(token[0], 16) % 2, label,
               int(token[1:9], 16) % classes,
               int(sha(f"proxy/{seed}/{i}".encode()), 16) % 100,
               predict(x) if part == "test" else None)


def evaluate(rows, seed, strength, policy):
    cases, outputs = [",".join(CASES)], ["sample,clean,degraded"]
    for i, (part, digest, group, label, key, draw, pred) in enumerate(rows):
        category = label if draw < strength else key
        cases.append(f"{part},{i},{i},{i},{digest},{group},{category},{label}")
        if part == "test":
            outputs.append(f"{i},{pred},{pred}")
    report = inspect_splits("\n".join(cases), "\n".join(outputs), policy, metadata_iid=seed)
    test = report["metadata_test"]
    return dict(n=test["test_rows"], lift=test["lift"], legacy=test["practical_warning"],
                experimental=test.get("signal"), extreme=test.get("extreme"), reasons=test["reasons"])


def wilson(k, n):
    z = 1.95996398454
    center = (k + z*z/2) / (n + z*z)
    radius = z * sqrt(k*(n-k)/n + z*z/4) / (n + z*z)
    return [round(center - radius, 6), round(center + radius, 6)]


def summarize(runs, independent):
    summary = {}
    for strength in STRENGTHS:
        rows = [run[str(strength)] for run in runs.values()]
        arm = summary[str(strength)] = dict(
            mean_lift=round(float(sum(Fraction(row["lift"]) for row in rows) / len(rows)), 6))
        for method in ("legacy", "experimental"):
            n = sum(row[method] is not None for row in rows)
            k = sum(row[method] is True for row in rows)
            yes, no = ("tp", "fn") if strength else ("fp", "tn")
            stats = arm[method] = {yes: k, no: n-k, "unknown": len(rows)-n,
                                   "coverage": n/len(rows), "rate": k/n if n else None}
            if strength:
                stats["also_null"] = sum(bool(row[method] and run["0"][method])
                                         for row, run in zip(rows, runs.values()))
            if independent and n:
                stats["wilson95"] = wilson(k, n)
    return summary


def study(folder):
    policy = json.dumps(dict(json.loads(POLICY.read_text()), stress="identity"))
    results = {}
    for name in ("synthetic", *FILES):
        independent = name == "synthetic"
        data = None if independent else load(folder, name)
        runs = {}
        elapsed = dict.fromkeys(STRENGTHS, 0.0)
        for seed in range(502000, 502400) if independent else range(20, 30):
            rows = list(synthetic(seed) if independent else public(data, seed))
            rng_seed = seed + (1000000 if independent else 502)
            run = runs[str(seed)] = {}
            for strength in STRENGTHS:
                start = perf_counter()
                run[str(strength)] = evaluate(rows, rng_seed, strength, policy)
                elapsed[strength] += perf_counter() - start
        print(name, "seconds by strength", elapsed, file=sys.stderr)
        results[name] = dict(summary=summarize(runs, independent), runs=runs)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs/validation"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = study(args.data)
    if args.check:
        if result != json.loads(RESULTS.read_text()):
            raise SystemExit("Metadata study drift")
        print("Matched metadata study")
    else:
        print(json.dumps(result, sort_keys=True, indent=2))
