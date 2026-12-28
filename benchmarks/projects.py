"""Write and exercise gates in temporary directories inside pinned project clones."""
import csv
import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import ElasticNet
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeRegressor

from trialgate import sdk, streaming
from trialgate.integrations import sklearn_predictions

PROJECTS = {
    "wine": ("0651d1c962aa35e4dd02608c51a7b0efc2412407", "wine-quality.csv", "quality"),
    "diamonds": ("71e2436a092d714350de0fc409ca8a8714e7e78f", "diamonds.csv", "price"),
}


def dataset(project, clone):
    revision, filename, label = PROJECTS[project]

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=clone, text=True).strip()

    if (git("rev-parse", "HEAD") != revision or
            git("hash-object", filename) != git("rev-parse", "HEAD:" + filename)):
        raise ValueError("Wrong project snapshot")
    with (clone / filename).open(newline="") as source:
        reader = csv.DictReader(source)
        fields = ([k for k in reader.fieldnames if k != label] if project == "wine"
                  else "carat depth table x y z".split())
        return np.array([[float(r[k]) for k in fields + [label]] for r in reader])


def run(project, data, work):
    train, test = train_test_split(data, random_state=40)
    y = test[:, -1].astype(int)
    if not np.array_equal(y, test[:, -1]):
        raise ValueError("Expected integral labels")
    keys = [(project, "test", f"{i:06}") for i in range(len(y))]
    targets = "task,unit,sample,target\n" + "".join(
        f"{','.join(key)},{value}\n" for key, value in zip(keys, y, strict=True))
    policy = dict(schema="paired/v1", name=project, metric="mae", direction="lower",
                  baseline="mean", candidate="model",
                  tasks={project: dict(units=["test"], rules={"mean": "1"})})
    left = work / "targets.csv"
    right = work / "predictions.csv"
    left.write_bytes(targets.encode())
    pin = streaming.paired_pin(policy, left)
    (work / "policy.json").write_text(json.dumps(policy))
    files = dict(policy="policy.json", targets=left.name, predictions=right.name)
    check = dict(kind="stream", inputs=files, pins=dict(policy=pin))
    plan = dict(schema="ci/v1", checks={project: check})
    (work / "plan.json").write_text(json.dumps(plan))
    anchor = sdk.fingerprint(plan)

    candidate = (ElasticNet(alpha=0.5, l1_ratio=0.5, random_state=42) if project == "wine"
                 else DecisionTreeRegressor(max_depth=6, random_state=42))
    models = [DummyRegressor(), candidate]
    x = test[:, :-1]
    scores = []
    for model in models:
        model.fit(train[:, :-1], train[:, -1])
        total = sum(abs(Decimal(str(v)) - int(t)) for v, t in zip(model.predict(x), y, strict=True))
        scores.append(f"{total / len(y):.12f}")
    expected = "PASS" if Decimal(scores[1]) <= Decimal(scores[0]) else "FAIL"
    predictions = sklearn_predictions(targets, keys, x, *models)
    right.write_bytes(predictions.encode())
    result = streaming.paired(policy, left, right, expect_policy=pin)
    original = sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=pin)
    actual = [s.split(",")[-1] for s in result.report["scores"].splitlines()[1:]]
    if (scores != actual or original.report["decision"] != result.report["decision"]
            or expected != result.gate):
        raise RuntimeError("Independent score mismatch")
    lines = predictions.splitlines()
    lines[-1] = lines[-1].rsplit(",", 1)[0] + ",999999999999"
    for case, evidence, gate in [("observed", predictions, expected),
                                 ("degraded", "\n".join(lines), "FAIL"),
                                 ("missing", "\n".join(lines[:-1]), "ERROR")]:
        right.write_bytes(evidence.encode())
        job = subprocess.run([sys.executable, "-I", "-m", "trialgate", "ci", "plan.json",
                              "--expect-plan", anchor, "-o", case], cwd=work, capture_output=True)
        report = json.loads((work / case / "report.json").read_text())
        if (report["gate"] != gate or job.returncode != {"PASS": 0, "FAIL": 1, "ERROR": 3}[gate]
                or case == "observed" and report["checks"][project]["sha256"] != result.sha256):
            raise RuntimeError(case)
    return dict(rows=len(data), test=len(y), scores=scores, gate=expected, sha256=result.sha256)


if __name__ == "__main__":
    for name in PROJECTS:
        path = Path(sys.argv[1]) / name
        with tempfile.TemporaryDirectory(dir=path) as folder:
            print(name, run(name, dataset(name, path), Path(folder)))
