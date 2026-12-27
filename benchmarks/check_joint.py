"""Independent real-data reference. Does not import TrialGate or call predict."""
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from random import Random

import numpy as np
from scipy.stats import binomtest
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def walk(model, matrix):
    """Traverse CART arrays directly, averaging leaf probabilities for forests."""
    matrix = np.asarray(matrix, dtype=np.float32)
    scores = np.zeros((len(matrix), len(model.classes_)))
    for estimator in getattr(model, "estimators_", [model]):
        t = estimator.tree_
        node = np.zeros(len(matrix), dtype=int)
        for _ in range(t.max_depth):
            active = np.flatnonzero(t.children_left[node] >= 0)
            parent = node[active]
            left = matrix[active, t.feature[parent]] <= t.threshold[parent]
            node[active] = np.where(left, t.children_left[parent], t.children_right[parent])
        scores += t.value[node, 0]
    return model.classes_[scores.argmax(axis=1)].tolist()


def verify_model(name, x, y, train, test, columns, fields, feature_text, features, expected):
    model = (RandomForestClassifier(random_state=505, n_estimators=51) if name == "forest"
             else DecisionTreeClassifier(random_state=505))
    model.fit(x[train], y[train])
    rng = Random(505)
    runs = []
    stats = []
    changed = 0
    for repeat in range(31):
        donors = list(test)
        if repeat:
            rng.shuffle(donors)
        batch = x[test].copy()
        for j in columns:
            batch[:, j] = x[donors, j]
        pred = walk(model, batch)
        runs.append(dict(donors=list(map(str, donors)), predictions=pred))
        if not repeat:
            base = np.array(pred)
            clean = base == y[test]
        else:
            changed += sum(features[a] != features[b] for a, b in zip(test, donors))
            correct = np.array(pred) == y[test]
            stats.append(dict(flips=int(sum(base != pred)), lost=int(sum(clean & ~correct)),
                              recovered=int(sum(correct & ~clean))))
    payload = dict(schema="joint-permutation/v1", fields=fields, model=name,
                   features_sha256=sha(feature_text), runs=runs)
    digest = sha(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    check(digest == expected["export_sha256"], name+" prediction or plan drift")
    check(stats == expected["repeats"], name+" repeat mismatch")
    n = len(test)
    drops = [Fraction(r["lost"]-r["recovered"], n) for r in stats]
    for key, value in dict(mean_drop=sum(drops)/30, clean_accuracy=Fraction(int(sum(clean)), n),
                           changed_input_rate=Fraction(changed, n*30),
                           flip_rate=Fraction(sum(r["flips"] for r in stats), n*30)).items():
        check(str(value) == expected[key], name+" "+key)
    check([str(min(drops)), str(max(drops))] == expected["drop_range"], "drop range")


def screen(y, train, test, pair, values, numeric, expected):
    def mode(labels):
        counts = Counter(labels)
        return sorted(counts, key=lambda k: (-counts[k], k))[0]

    base = mode(y[train])
    keys = []
    for j in range(2):
        column = [row[j] for row in values]
        if numeric:
            numbers = [Fraction(v) for v in column]
            ordered = sorted(numbers[i] for i in train)
            cuts = {ordered[math.ceil(q*len(train)/4)-1] for q in (1, 2, 3)}
            column = [sum(v > cut for cut in cuts) for v in numbers]
        keys.append(column)
    keys.append(list(zip(*keys)))
    predictions, probabilities = {}, {}
    joint = "+".join(pair)
    for name, column in zip([*pair, joint], keys):
        buckets = defaultdict(list)
        for i in train:
            buckets[column[i]].append(y[i])
        estimates = {k: mode(v) for k, v in buckets.items() if len(v) >= 2}
        pred = np.array([estimates.get(column[i], base) for i in test])
        r = expected[name]
        tails = []
        references = {"base": np.repeat(base, len(test))}
        if name == joint:
            references.update(predictions)
        for key, ref in references.items():
            delta = (pred == y[test]).astype(int) - (ref == y[test]).astype(int)
            w, loss = int(sum(delta > 0)), int(sum(delta < 0))
            tail = binomtest(w, w+loss, alternative="greater").pvalue if w+loss else 1
            tails.append(tail)
            obs = r if key == "base" else r["against"][key]
            check((w, loss) == (obs["wins"], obs["losses"]), "discordance counts")
            check(Fraction(obs["lift"]) == Fraction(w-loss, len(test)), "lift")
            check(math.isclose(tail, float(Fraction(obs.get("majority_p", obs["p"])))), "tail")
        probabilities[name] = max(tails)
        predictions[name] = pred
    for key, p in probabilities.items():
        adj = min(1, max(q*sum(x >= q for x in probabilities.values())
                         for q in probabilities.values() if q <= p))
        r = expected[key]
        check(math.isclose(float(Fraction(r["adjusted_p"])), adj), "Holm")
        check(r["signal"] == (adj <= .05 and all(Fraction(v["lift"]) > 0
              for v in [r, *r.get("against", {}).values()])), "decision")


def audit(dataset, data):
    with Path(f"runs/joint/{dataset}.csv").open(newline="") as f:
        header, *rows = csv.reader(f)
    offset = int(dataset == 17)
    matrix = np.array([r[offset:-1] for r in rows], dtype=float)
    y = np.array([r[-1] for r in rows])
    order = list(range(len(rows)))
    Random(505).shuffle(order)
    train = sorted(order[:len(rows)*2//3])
    test = sorted(order[len(train):], key=str)
    columns = [0, 1] if dataset == 17 else [0, 6]
    rng = Random(dataset+505)
    classes = sorted(set(y))
    for arm in ("recorded", "planted"):
        pair = [header[j+offset] for j in columns] if arm == "recorded" else ["a", "b"]
        values = []
        kind = "num" if arm == "recorded" else "cat"
        lines = ["split,sample," + ",".join(kind+":"+k for k in pair)]
        for i, row in enumerate(rows):
            if arm == "recorded":
                v = [row[j+offset] for j in columns]
            else:
                a = rng.randint(0, len(classes)-1)
                v = [str(a), str((classes.index(y[i])-a) % len(classes))]
            values.append(v)
            lines.append(",".join(["train" if i in train else "test", str(i), *v]))
        screen(y, train, test, pair, values, arm == "recorded", data[arm]["screen"]["fields"])
        for name, result in data[arm]["models"].items():
            x = matrix
            selected = columns
            if name == "omitted":
                x, selected = np.delete(matrix, columns, axis=1), []
            if name == "ignored":
                selected = []
            if name == "codes":
                x, selected = np.array(values, dtype=float), [0, 1]
            verify_model(name, x, y, train, test, selected, pair, "\n".join(lines), values, result)


if __name__ == "__main__":
    results = json.loads(Path(__file__).with_name("joint-v1.json").read_text())
    for dataset in (17, 109):
        audit(dataset, results[str(dataset)])
    print("Verified joint fits, contrasts and every model export")
