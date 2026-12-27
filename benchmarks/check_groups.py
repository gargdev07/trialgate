"""Optional independent audit of the frozen v1 study. Requires SciPy."""
import csv
import json
import math
import random
from fractions import Fraction
from pathlib import Path

from scipy.stats import binomtest, fisher_exact


def records(dataset, seed):
    rng = random.Random(seed)
    if dataset == "synthetic":
        for i in range(192):
            label, proxy = rng.randint(0, 1), rng.randint(0, 1)
            yield i < 128, label, proxy, rng.randint(0, 99), rng.randint(1, 5), None
        return
    data = {}
    with Path(f"runs/group503/{dataset}.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            name = row.get("MouseID", row.get("name")).rpartition("_")[0]
            y = int(row.get("Genotype") == "Ts65Dn" or row.get("status") == "1")
            data.setdefault(name, []).append((y, row.get("Treatment")))
    keys = sorted(data)
    rng.shuffle(keys)
    for i, key in enumerate(keys):
        (label, treatment), = set(data[key])
        yield i < len(keys)//2, label, rng.randint(0, 1), rng.randint(0, 99), len(data[key]), treatment


def audit(rows, arm, expected):
    training, held = [], []
    for train, label, proxy, draw, size, treatment in rows:
        key = treatment if arm == "recorded" else label if draw < int(arm) else proxy
        (training if train else held).append((label, key, size))

    def majority(values):
        return int(sum(values)*2 > len(values))

    def compare(weighted):
        base = majority([y for y, _, n in training for _ in range(n if weighted else 1)])
        table, repeated = [0]*4, [0]*4
        for y, key, size in held:
            labels = [v for v, k, n in training if k == key for _ in range(n if weighted else 1)]
            pred = majority(labels) if len(labels) >= (1 if weighted else 2) else base
            cell = 2*(y != base) + (pred != base)
            table[cell] += size if weighted else 1
            repeated[cell] += size
        return table, repeated

    group, repeated = compare(False)
    practical, _ = compare(True)
    for counts, key in [(group, "grouped"), (repeated, "naive"), (practical, "practical")]:
        table = [counts[:2], counts[2:]]
        lift = Fraction(counts[3] - counts[1], sum(counts))
        if key == "practical":
            if str(lift) != expected["row_lift"]:
                raise ValueError("row lift mismatch")
            signal = lift > Fraction(1, 5)
        else:
            p = fisher_exact(table, alternative="greater").pvalue
            if key == "grouped" and (table != expected["table"] or str(lift) != expected["lift"]
                                     or not math.isclose(p, float(Fraction(expected["p"])))):
                raise ValueError("group statistic mismatch")
            signal = lift > 0 and (p < .05 or math.isclose(p, .05))
        if signal != expected[key]:
            raise ValueError(f"{key} decision mismatch")


def main():
    results = json.loads(Path(__file__).with_name("groups-v1.json").read_text())
    checked = 0
    for dataset, study in results.items():
        for seed, arms in study["runs"].items():
            rows = list(records(dataset, int(seed)))
            for arm, expected in arms.items():
                audit(rows, arm, expected)
                checked += 1
        for arm, stats in study["summary"].items():
            for key in ("grouped", "practical", "naive"):
                alerts = sum(run[arm][key] for run in study["runs"].values())
                if stats[key]["alerts"] != alerts:
                    raise ValueError("summary drift")
                if dataset == "synthetic":
                    ci = binomtest(alerts, 400).proportion_ci(method="wilson")
                    if [round(x, 6) for x in ci] != stats[key]["wilson95"]:
                        raise ValueError("interval mismatch")
    print(f"Independently checked {checked} reports")


if __name__ == "__main__":
    main()
