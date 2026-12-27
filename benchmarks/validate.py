"""Reproducible classification checks on public feature vectors with seeded faults."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from urllib.request import urlopen

from trialgate.diagnostics import inspect_splits
from trialgate.stress import half_resolution

REV = "f159b78dc59f250cdde8fe391a21f0bc871960ad"
FILES = {
    "iris.csv": "f13ffa8fdd56fd8e6c8d16d4081a3fbd3114bcd0aae4256c43205169cd9d1449",
    "digits.csv.gz": "09f66e6debdee2cd2b5ae59e0d6abbb73fc2b0e0185d2e1957e9ebb51e23aa22",
}
POLICY = Path(__file__).resolve().parents[1] / "examples" / "diagnostics.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(folder, filename, download=False):
    path = folder / filename
    if not path.exists() and download:
        url = f"https://raw.githubusercontent.com/scikit-learn/scikit-learn/{REV}/sklearn/datasets/data/{filename}"
        with urlopen(url, timeout=30) as response:
            data = response.read(100_000)
        if sha(data) != FILES[filename]:
            raise ValueError("Download checksum mismatch")
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    data = path.read_bytes()
    if sha(data) != FILES[filename]:
        raise ValueError(f"Unexpected dataset bytes in {path}")
    digits = filename.endswith(".gz")
    rows = csv.reader((gzip.decompress(data) if digits else data).decode().splitlines())
    if not digits:
        next(rows)
    return [(tuple(int(x.replace(".", "")) for x in row[:-1]), row[-1]) for row in rows]


def fit(training):
    """Nearest class centroid with integer distances and lexical ties."""
    groups = defaultdict(list)
    for features, label in training:
        groups[label].append(features)
    centers = [(label, len(xs), tuple(map(sum, zip(*xs)))) for label, xs in groups.items()]

    def predict(x):
        return min((Fraction(sum((v * n - s) ** 2 for v, s in zip(x, sums)), n * n), label)
                   for label, n, sums in centers)[1]
    return predict


def degrade(x):
    if len(x) == 64:
        return tuple(v for row in half_resolution([x[i:i+8] for i in range(0, 64, 8)]) for v in row)
    return x[:2] + (0, 0)


def partition(data, seed):
    # All identical vectors, regardless of label, go to the same partition.
    return ["test" if int(sha(bytes([seed]) + bytes(x)), 16) % 4 == 0 else "train"
            for x, _ in data]


def trial(data, seed):
    split = partition(data, seed)
    predict = fit([row for row, part in zip(data, split) if part == "train"])
    inventory, clean, stressed = [], [], []
    classes = len({label for _, label in data})
    for i, ((x, label), part) in enumerate(zip(data, split)):
        token = sha(f"control/{seed}/{i}".encode())
        inventory.append([part, str(i), str(i), str(i), sha(bytes(x)), str(int(token[0], 16) % 2),
                          str(int(token[1:9], 16) % classes), label])
        if part == "test":
            before = predict(x)
            clean.append([str(i), before, before])
            stressed.append([str(i), before, predict(degrade(x))])

    policy = json.loads(POLICY.read_text())
    header = "split,sample,entity,group,sha256,subgroup,metadata,target\n"

    def inspect(cases, outputs, stress="identity", vectors=None):
        body = header + "".join(",".join(row) + "\n" for row in cases)
        scores = "sample,clean,degraded\n" + "".join(",".join(row) + "\n" for row in outputs)
        return inspect_splits(body, scores, json.dumps(dict(policy, stress=stress)), vectors)

    def encoded(replacement=None):
        rows = ["split,sample,hex"]
        for i, (x, _) in enumerate(data):
            if replacement and i == replacement[0]:
                x = replacement[1]
            rows.append(f"{split[i]},{i},{bytes(x).hex()}")
        return "\n".join(rows) + "\n"

    control = inspect(inventory, clean)
    stress = inspect(inventory, stressed, "half_resolution" if classes == 10 else "mask_petals")
    flags = control["warnings"]
    result = dict(seed=seed, n=len(clean), clean=stress["overall"]["clean"],
                  degraded=stress["overall"]["degraded"], control_status=control["status"],
                  control_flags=flags, control_overlap=bool(control["overlaps"]),
                  stress_flag="accuracy_drop" in stress["warnings"])
    for strength in (100, 15):
        cases = [row.copy() for row in inventory]
        for row in cases:
            if int(sha(f"proxy/{seed}/{row[1]}".encode()), 16) % 100 < strength:
                row[6] = row[7]
        report = inspect(cases, clean)
        result[f"proxy_{strength}"] = "metadata_lift" in report["warnings"]

    train = next(row for row in inventory if row[0] == "train")
    test = next(row for row in inventory if row[0] == "test")
    if seed >= 10:
        natural = inspect(inventory, clean, vectors=encoded())
        result["natural_neighbors"] = len(natural["neighbors"])
    for key in ("exact", "near"):
        cases = [row.copy() for row in inventory]
        vector = list(data[int(train[1])][0])
        if key == "near":
            vector[0] += 1
        cases[int(test[1])][4] = sha(bytes(vector))
        result[key] = "sha256" in inspect(cases, clean)["overlaps"]
        if seed >= 10 and key == "near":
            injected = encoded((int(test[1]), vector))
            extra = inspect(cases, clean, vectors=injected)
            result["neighbor_detected"] = test[1] in extra["neighbors"]
    return result


def summarize(runs):
    def counts(signal, control):
        tp = sum(bool(r[signal]) for r in runs)
        fp = sum(bool(control(r)) for r in runs)
        return dict(tp=tp, fn=len(runs)-tp, fp=fp, tn=len(runs)-fp)

    return {
        "exact": counts("exact", lambda row: row["control_overlap"]),
        "near": counts("near", lambda row: row["control_overlap"]),
        "proxy_100": counts("proxy_100", lambda row: "metadata_lift" in row["control_flags"]),
        "proxy_15": counts("proxy_15", lambda row: "metadata_lift" in row["control_flags"]),
        "stress": counts("stress_flag", lambda row: "accuracy_drop" in row["control_flags"]),
        "control_status": dict(Counter(r["control_status"] for r in runs)),
        "mean_accuracy": {key: round(float(sum(Fraction(r[key]) for r in runs) / len(runs)), 6)
                          for key in ("clean", "degraded")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs/validation"))
    parser.add_argument("--download", action="store_true", help="Fetch missing pinned public files")
    parser.add_argument("--check", action="store_true", help="Compare with committed results")
    args = parser.parse_args()
    results = {}
    for filename in FILES:
        data = load(args.data, filename, args.download)
        results[filename] = {}
        for phase, start in (("initial", 0), ("followup", 10)):
            runs = [trial(data, seed) for seed in range(start, start + 10)]
            summary = summarize(runs)
            if start:
                summary["neighbor_hits"] = sum(r["neighbor_detected"] for r in runs)
                summary["natural_alert_runs"] = sum(r["natural_neighbors"] > 0 for r in runs)
                summary["natural_neighbors"] = sum(r["natural_neighbors"] for r in runs)
                summary["total_test"] = sum(r["n"] for r in runs)
            results[filename][phase] = dict(summary=summary, runs=runs)
    if args.check:
        if results != json.loads(Path(__file__).with_name("results.json").read_text()):
            raise SystemExit("Benchmark drift: inspect per-split results")
        print("Matched all benchmark runs")
    else:
        print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
