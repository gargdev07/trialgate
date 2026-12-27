"""Independent binary study checker. No TrialGate imports or model inference calls."""
import csv
import gzip
import hashlib
import json
import math
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from random import Random

import numpy as np
from scipy.spatial.distance import cdist
from scipy.special import expit
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (balanced_accuracy_score, cohen_kappa_score, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.naive_bayes import GaussianNB


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def probabilities(model, x):
    if isinstance(model, GaussianNB):
        logs = []
        for mean, var, prior in zip(model.theta_, model.var_, model.class_prior_):
            logs.append(math.log(prior)-.5*(np.log(var)+(x-mean)**2/var).sum(axis=1))
        return expit(logs[1]-logs[0])
    x = x.astype("float32")
    total = np.zeros(len(x))
    for estimator in model.estimators_:
        tree = estimator.tree_
        nodes = np.zeros(len(x), dtype=int)
        for _ in range(tree.max_depth):
            active = np.flatnonzero(tree.feature[nodes] >= 0)
            current = nodes[active]
            left = x[active, tree.feature[current]] <= tree.threshold[current]
            nodes[active] = np.where(left, tree.children_left[current], tree.children_right[current])
        total += tree.value[nodes, 0, 1]
    return total / len(model.estimators_)


def audit(dataset, expected):
    with Path(f"runs/probe/{dataset}.csv").open(newline="") as stream:
        header, *rows = csv.reader(stream)
    heart = dataset == "45"
    selected = 0 if heart else 1
    context = 7 if heart else 2
    data = {}
    for row in rows:
        key = tuple(Decimal(v) for v in row[:11 if heart else 4])
        data[key] = int(int(row[-1]) != 0)
    x = np.array(list(data), dtype=float)
    y = np.array(list(data.values()))
    order = list(range(len(x)))
    Random(506).shuffle(order)
    train = sorted(order[:len(order)*2//3])
    test = sorted(order[len(train):], key=str)
    check(len(test) == expected["test"], "test size")
    # Rebuild the bound CSVs independently from the pinned files.
    cases = ["split,sample,entity,group,sha256,subgroup,metadata,target"]
    names = ["age", "thalach", "sex"] if heart else ["skewness", "curtosis"]
    features = ["split,sample," + ("num:age,num:thalach,cat:sex" if heart
                                   else "num:skewness,num:curtosis")]
    for i, row in enumerate(data):
        part = "train" if i in train else "test"
        raw = [format(value, "f") for value in row]
        digest = sha(json.dumps(raw).encode())
        cases.append(f"{part},{i},{i},{i},{digest},{i%2},base,{y[i]}")
        features.append(",".join([part, str(i)]+[raw[header.index(k)] for k in names]))

    def bins(column):
        edges = np.quantile(x[train, column], [.25, .5, .75], method="inverted_cdf")
        return np.searchsorted(np.unique(edges), x[:, column])

    z = bins(selected)
    c = [(a, b) for a, b in zip(bins(context), x[:, 1] if heart else np.zeros(len(y)))]
    counts = Counter((c[i], z[i]) for i in train)
    allowed = np.array([[counts[c[i], z[j]] >= 2 for j in test] for i in test])
    valid = np.diag(allowed)
    blocks = []
    for key in sorted(set(c)):
        ids = [j for j, i in enumerate(test) if valid[j] and c[i] == key]
        if len(set(x[test, selected][ids])) > 1:
            blocks.append(ids)
    eligible = sorted(sum(blocks, []))
    plans = [list(range(len(test)))]*2
    for groups in ([eligible], blocks):
        rng = Random(506)
        for _ in range(30):
            donors = list(range(len(test)))
            for ids in groups:
                shuffled = ids[:]
                rng.shuffle(shuffled)
                for index, donor in zip(ids, shuffled):
                    donors[index] = donor
            plans.append(donors)
    donor_array = np.array(plans)
    for name, result in expected["models"].items():
        report = result["probe"]
        check(report["eligible"] == len(eligible) and report["unsupported"] == sum(~valid), "coverage")
        model = (GaussianNB() if name == "gaussian" else
                 RandomForestClassifier(n_estimators=51, random_state=506))
        matrix = np.delete(x, selected, axis=1) if name == "blind" else x
        model.fit(matrix[train], y[train])
        batch = np.tile(matrix[test], (62, 1, 1))
        if name != "blind":
            batch[:, :, selected] = matrix[test, selected][donor_array]
        raw = probabilities(model, batch.reshape(-1, matrix.shape[1])).reshape(62, -1)
        units = np.rint(raw*1_000_000).astype(int)
        runs = [dict(donors=d, predictions=np.stack([1000000-p, p], axis=1).tolist())
                for d, p in zip(plans, units)]
        payload = dict(schema="context-probe/v1", model=name, fields=names[:1], context=names[1:],
                       classes=["0", "1"], inventory_sha256=sha("\n".join(cases).encode()),
                       features_sha256=sha("\n".join(features).encode()), runs=runs)
        check(sha(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()) ==
              result["export_sha256"], name+" export")
        labels = raw[0] > .5
        stats = result["classes"]
        check(stats["matrix"] == confusion_matrix(y[test], labels).tolist(), "confusion")
        check(math.isclose(float(Fraction(stats["balanced_accuracy"])),
                           balanced_accuracy_score(y[test], labels)), "balanced accuracy")
        precision, recall, _, _ = precision_recall_fscore_support(y[test], labels, zero_division=np.nan)
        for k, entry in stats["classes"].items():
            check(math.isclose(float(Fraction(entry["precision"])), precision[int(k)]) and
                  math.isclose(float(Fraction(entry["recall"])), recall[int(k)]), "class rates")
        p = units[:, eligible]/1e6
        correct = (p > .5) == y[test][eligible]
        loss = 2*(p-y[test][eligible])**2
        check(np.isclose(report["clean_brier"], loss[0].mean()) and
              np.isclose(report["clean_accuracy"], correct[0].mean()), "baseline")
        measures = dict(flip_rate=correct != correct[0], mean_tv=np.abs(p-p[0]),
                        brier_increase=loss-loss[0], drop=correct[0]*1.-correct,
                        changed_rate=x[test, selected][donor_array[:, eligible]] != x[test, selected][eligible],
                        unsupported_rate=~allowed[eligible, donor_array[:, eligible]])
        for mode, start in (("global", 2), ("matched", 32)):
            for metric, values in measures.items():
                rates = values[start:start+30].mean(axis=1)
                target = report[mode]
                check(abs(target[metric]-rates.mean()) <= 1e-11 and
                      np.allclose(target["ranges"][metric], [min(rates), max(rates)], atol=1e-12),
                      mode+" "+metric)


def neighbors(filename, expected):
    raw = Path("runs/validation", filename).read_bytes()
    digits = filename.endswith(".gz")
    reader = csv.reader((gzip.decompress(raw) if digits else raw).decode().splitlines())
    if not digits:
        next(reader)
    data = [bytes(round(float(v)*(1 if digits else 10)) for v in row[:-1]) for row in reader]
    for seed, result in expected.items():
        test, train = [], []
        for vector in data:
            (test if int(sha(bytes([int(seed)])+vector), 16)%4 == 0 else train).append(vector)
        variant = next(bytes([x[0]+2])+x[1:] for x in sorted(train)
                       if x[0] < 254 and bytes([x[0]+2])+x[1:] not in train)
        distances = cdist(list(map(list, test+[variant])), list(map(list, train)), "cityblock").min(axis=1)
        check(result == dict(one=sum(distances[:-1] == 1), both=sum(distances[:-1] <= 2),
                             rows=len(test), injected=distances[-1]), "vector mismatch")


def verify_ordinal():
    # Check frozen package examples against sklearn's quadratic weighting.
    samples = json.loads(Path(__file__).with_name("ordinal-v1.json").read_text())
    for sample in samples:
        y, pred = sample["labels"], sample["predictions"]
        expected = cohen_kappa_score(y, pred, labels=sample["order"], weights="quadratic")
        check(math.isclose(expected, float(Fraction(sample["qwk"])), abs_tol=1e-12), "ordinal kappa")


if __name__ == "__main__":
    verify_ordinal()
    results = json.loads(Path(__file__).with_name("probe-v1.json").read_text())
    for dataset in ("45", "267"):
        audit(dataset, results[dataset])
    for filename, runs in results["vectors"].items():
        neighbors(filename, runs)
    print("Verified all exports, class rates, probability metrics and distances")
