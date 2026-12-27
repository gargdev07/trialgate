"""Optional independent reference for the v1 feature study (SciPy)."""
import csv
import json
import math
import random
from collections import Counter
from datetime import date
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from scipy.stats import binomtest


@lru_cache(None)
def tail(w, loss):
    return binomtest(w, w + loss, alternative="greater").pvalue if w + loss else 1.0


def real(dataset, planted):
    with Path(f"runs/advanced/{dataset}.csv").open(newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream)):
            if dataset == "189":
                group = int(row["subject#"])
                training = bool(group % 2)
                label = int(Decimal(row["motor_UPDRS"]) >= 20)
                values = dict(age=Decimal(row["age"]), time=Decimal(row["test_time"]), sex=row["sex"])
            else:
                day = date.fromisoformat(row["dteday"])
                group = (day.toordinal()-date(2011, 1, 1).toordinal())//7
                training = group <= 51
                label = int(int(row["cnt"]) >= 150)
                values = dict(hour=int(row["hr"]), humidity=Decimal(row["hum"]),
                              temp=Decimal(row["temp"]), working=row["workingday"],
                              weather=row["weathersit"])
            if planted:
                values["proxy"] = label*1000 + index%100
            yield training, group, label, values


def simulated(seed, strength):
    rng = random.Random(seed)
    for group in range(64):
        y = rng.randint(0, 1)
        for _ in range(3):
            label = 1-y if rng.randint(0, 3) == 0 else y
            x, z, c = rng.randint(0, 999), rng.randint(0, 999), rng.randint(0, 1)
            if rng.randint(0, 99) < strength:
                x = x%500 + label*500
            yield group < 32, group, label, dict(x=x, z=z, c=str(c), q=str(z//250))


def refit(rows, name):
    # Scale group weights to exact integers, then invert a weighted histogram.
    sizes = Counter(g for _, g, _, _ in rows)
    scale = math.lcm(*sizes.values())
    train = [(v[name], y, scale//sizes[g], g) for t, g, y, v in rows if t]
    cuts = set()
    if not isinstance(train[0][0], str):
        hist = Counter()
        for value, _, weight, _ in train:
            hist[value] += weight
        for q in range(1, 4):
            remaining = q*sum(hist.values())
            for value in sorted(hist):
                remaining -= 4*hist[value]
                if remaining <= 0:
                    if value < max(hist):
                        cuts.add(value)
                    break

    def key(value):
        return sum(value > edge for edge in cuts) if cuts else value

    votes = Counter()
    owners = {}
    for value, y, weight, g in train:
        votes[key(value)] += (2*y-1)*weight
        owners.setdefault(key(value), set()).add(g)
    base = int(sum(votes.values()) > 0)
    margins = Counter()
    for training, group, label, values in rows:
        if not training:
            k = key(values[name])
            pred = int(votes[k] > 0) if len(owners.get(k, ())) >= 2 else base
            margins[group] += (pred-base)*(2*label-1)
    delta = sum(Fraction(v, sizes[g]) for g, v in margins.items()) / len(margins)
    return sum(x > 0 for x in margins.values()), sum(x < 0 for x in margins.values()), delta


def verify(rows, expected, recorded):
    scores = {name: refit(rows, name) for name in expected}
    ps = {name: tail(w, loss) for name, (w, loss, _) in scores.items()}
    for name, (w, loss, lift) in scores.items():
        # Closed-form Holm adjustment across all distinct ordered thresholds.
        adjusted = min(1, max(p*sum(x >= p for x in ps.values())
                              for p in ps.values() if p <= ps[name]))
        result = expected[name]
        if recorded:
            if not (math.isclose(ps[name], float(Fraction(result["p"]))) and
                    math.isclose(adjusted, float(Fraction(result["adjusted_p"])))):
                raise ValueError(f"Probability mismatch in {name}")
            result = [result[key] for key in ("wins", "losses", "lift", "signal")]
        if result != [w, loss, str(lift), bool(lift > 0 and adjusted <= .05)]:
            raise ValueError(f"Score mismatch in {name}")
    return any(p <= .05 and scores[k][2] > 0 for k, p in ps.items())


def main():
    data = json.loads(Path(__file__).with_name("features-v1.json").read_text())
    for dataset in ("189", "275"):
        for arm, report in data[dataset].items():
            verify(list(real(dataset, arm == "planted")), report["fields"], True)
    for strength, report in data["synthetic"].items():
        counts = Counter()
        for seed, expected in report["runs"].items():
            counts["raw"] += verify(list(simulated(int(seed), int(strength))), expected, False)
            counts["adjusted"] += any(r[-1] for r in expected.values())
            counts["x"] += expected["x"][-1]
            counts["other"] += any(r[-1] for k, r in expected.items() if k != "x")
        if counts != report["counts"]:
            raise ValueError("Summary mismatch")
        for key, count in counts.items():
            bounds = binomtest(count, 300).proportion_ci(method="wilson")
            if [round(x, 6) for x in bounds] != report["intervals"][key]:
                raise ValueError("Wilson interval mismatch")
    print("Independent real and synthetic checks passed")


if __name__ == "__main__":
    main()
