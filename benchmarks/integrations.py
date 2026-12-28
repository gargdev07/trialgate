"""Offline integration checks. Install optional dependencies from integration-results.md."""
import argparse
import csv
import io
import json
import os
import statistics
import subprocess
import sys
import tempfile
import tracemalloc
from decimal import Decimal, localcontext
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

from trialgate import sdk
from trialgate.core import require
from trialgate.integrations import log_mlflow, sklearn_predictions, tracker_tags


def protocol():
    return dict(schema="paired/v1", name="holdout", metric="mae", direction="lower",
                baseline="constant", candidate="tree", tasks={
                    "error": dict(units=list("abcd"), rules={"mean": "1", "max": "1"})})


def inputs(path):
    import numpy as np
    from sklearn.datasets import load_diabetes
    from .forecast import load

    x, y = load_diabetes(return_X_y=True, scaled=False)
    require(x.shape == (442, 10), "Unexpected input shape")
    yield "diabetes", x, y, 330
    counts = [int(day["cnt"]) for day in load(path)]
    x = [[counts[i-1], counts[i-7]] for i in range(7, len(counts))]
    yield "rentals", np.asarray(x), np.asarray(counts[7:]), 365-7


def independent(labels, predictions):
    import numpy as np

    with localcontext() as context:
        context.prec = 60
        losses = [abs(Decimal(str(int(y))) - Decimal(str(p))) for y, p in zip(labels, predictions, strict=True)]
        return [(sum(section)/len(section)).quantize(Decimal("1e-12"))
                for section in np.array_split(losses, 4)]


def cli(folder, policy, targets, predictions, pin, result):
    plan = dict(schema="ci/v1", checks={"holdout": dict(
        kind="paired", inputs=dict(policy="policy.json", targets="targets.csv", predictions="predictions.csv"),
        pins=dict(policy=pin))})
    anchor = sdk.fingerprint(plan)

    def execute(name, answers, rows):
        for filename, text in (("plan.json", json.dumps(plan)), ("policy.json", json.dumps(policy)),
                               ("targets.csv", answers), ("predictions.csv", rows)):
            (folder/filename).write_text(text, encoding="utf8", newline="")
        command = [sys.executable, "-m", "trialgate", "ci", str(folder/"plan.json"),
                   "--expect-plan", anchor, "-o", str(folder/name)]
        return subprocess.run(command, capture_output=True, text=True, timeout=120).returncode

    require(execute("full", targets, predictions) == {"PASS": 0, "FAIL": 1}[result.gate], "CLI decision")
    report = json.loads((folder/"full/report.json").read_text())
    require(report["checks"]["holdout"] == result.summary(), "CLI report mismatch")
    suite = ElementTree.parse(folder/"full/junit.xml").getroot()
    require(int(suite.attrib["failures"]) == int(result.gate == "FAIL"), "JUnit mismatch")
    require(execute("short", targets, predictions.rsplit("\n", 2)[0] + "\n") == 3, "Missing row")
    require(execute("changed", targets.rstrip() + "0\n", predictions) == 3, "Target pin")
    plan["checks"]["other"] = plan["checks"]["holdout"]
    require(execute("wrong-plan", targets, predictions) == 3, "Plan pin")


def evaluate(folder, x, y, cutoff, client, experiment):
    import numpy as np
    from sklearn.dummy import DummyRegressor
    from sklearn.tree import DecisionTreeRegressor

    folder.mkdir()
    keys, stream = [], io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["task", "unit", "sample", "target"])
    for unit, indices in zip("abcd", np.array_split(np.arange(cutoff, len(y)), 4)):
        for i in indices:
            key = ("error", unit, str(i))
            keys.append(key)
            writer.writerow([*key, int(y[i])])
    targets, policy = stream.getvalue(), protocol()
    pin = sdk.paired_pin(policy, targets)
    models = [DummyRegressor(strategy="mean"), DecisionTreeRegressor(max_depth=4, random_state=8)]
    for model in models:
        model.fit(x[:cutoff], y[:cutoff])
    predictions = sklearn_predictions(targets, keys, x[cutoff:], *models)
    result = sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=pin)
    expected = [independent(y[cutoff:], model.predict(x[cutoff:])) for model in models]
    actual = list(csv.DictReader(io.StringIO(result.report["scores"])))
    for role, values in zip(("baseline", "candidate"), expected):
        means = {row["unit"]: Decimal(row["score"]) for row in actual if row["arm"] == policy[role]}
        require(means == dict(zip("abcd", values)), "Per-unit MAE discrepancy")
    passes = all(f(expected[1]) <= f(expected[0]) for f in (max, sum))
    require(result.gate == ("PASS" if passes else "FAIL"), "Independent decision mismatch")
    cli(folder, policy, targets, predictions, pin, result)
    run = client.create_run(experiment)
    run_id = run.info.run_id
    log_mlflow(result, client=client, run_id=run_id)
    client.set_terminated(run_id)
    tags = client.get_run(run_id).data.tags
    require({k: v for k, v in tags.items() if k.startswith("trialgate.")} == tracker_tags(result),
            "Tag readback")
    return dict(holdout=len(keys), gate=result.gate, report=result.sha256, policy=pin,
                mean_mae=[str(sum(group)/4) for group in expected], max_mae=[str(max(group)) for group in expected])


def scale(n):
    targets = "task,unit,sample,target\n"
    predictions = "task,unit,sample,target,baseline,candidate\n"
    rows = [f"error,{'abcd'[i%4]},{i},1" for i in range(n)]
    targets += "".join(r+"\n" for r in rows)
    predictions += "".join(r+",3,2\n" for r in rows)
    policy = protocol()
    pin = sdk.paired_pin(policy, targets)
    elapsed, peaks = [], []
    for _ in range(3):
        tracemalloc.start()
        start = perf_counter()
        sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=pin).require_pass()
        elapsed.append(perf_counter()-start)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return dict(seconds_median=statistics.median(elapsed), peak_bytes=max(peaks))


def study(path):
    os.environ["MLFLOW_ENABLE_ASYNC_LOGGING"] = "false"
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    from mlflow.tracking import MlflowClient

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        client = MlflowClient(tracking_uri=(root/"tracking").as_uri())
        experiment = client.create_experiment("trialgate")
        return {name: evaluate(root/name, x, y, cutoff, client, experiment)
                for name, x, y, cutoff in inputs(path)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bike_zip", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--scale", action="store_true")
    args = parser.parse_args()
    print({name: version(name) for name in ("numpy", "scikit-learn", "mlflow-skinny")}, file=sys.stderr)
    results = study(args.bike_zip)
    if args.check:
        require(results == json.loads(Path(__file__).with_name("integration-v1.json").read_text()), "Study drift")
        print("Integration checks matched")
    else:
        print(json.dumps(results, sort_keys=True, indent=2))
    if args.scale:
        for size in (100, 1000, 10000):
            print(size, scale(size), file=sys.stderr)
