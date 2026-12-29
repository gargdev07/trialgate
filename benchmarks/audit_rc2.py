"""Deterministic reference checks and labeled development controls. Run from checkout."""
import itertools
import math
import random
import statistics
import time
import tracemalloc
from collections import Counter
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

from examples import closure_demo, forecast_demo, outcome_demo
from trialgate import (ci, classification, core, features, forecast,
                       grouped, metadata, numeric, probe, sdk, temporal)
from trialgate.statistics import mean_delta_interval


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def references():
    import numpy as np
    from scipy.stats import binomtest, hypergeom
    from sklearn.metrics import balanced_accuracy_score, cohen_kappa_score, confusion_matrix

    for n in range(1, 19):
        for i in range(n+1):
            check(math.isclose(float(F(core.sign_test(i, n-i))), binomtest(i, n).pvalue), "sign")
            for j in range(n+1):
                for k in range(max(i+j-n, 0), min(i, j)+1):
                    check(math.isclose(float(grouped.upper_tail(n, i, j, k)),
                                       hypergeom.sf(k-1, n, i, j)), "group")
    for values in ([0], [1]*9, [0, 0, 1, 1], [1, 2, 5, 9, 10**16]):
        xs = list(map(F, values))
        stats = core.summarize(xs)
        check(stats["median"] == statistics.median(xs) and stats["mean"] == statistics.mean(xs)
              and stats["p90"] == np.quantile(values, .9, method="inverted_cdf"), "summary")
    labels = [0, 1, 1, 0]
    count = metadata.permutation_tail(labels, labels, itertools.permutations(labels))
    check(count == 4, "permutation tail")
    for perm in itertools.permutations([F(1, 100), F(1, 20), F(1, 20), F(1)]):
        # Closed testing with Bonferroni local tests, exhaustively enumerated.
        subsets = [s for n in range(1, 5) for s in itertools.combinations(range(4), n)]
        closed = [min(1, max(len(s)*min(perm[i] for i in s) for s in subsets if k in s))
                  for k in range(4)]
        check(features.holm(perm) == closed, "Holm")
    rng = random.Random(42)
    xs = [-2, -1, 0, 0, 3]
    boot = mean_delta_interval([dict(delta=str(x), unit=str(i)) for i, x in enumerate(xs)])
    totals = [sum(rng.choices(xs, k=5)) for _ in range(2000)]
    endpoints = np.quantile(totals, [.025, .975], method="inverted_cdf")
    check([F(boot[k])*5 for k in ("lower", "upper")] == list(endpoints), "bootstrap")
    for truth, predicted in [([0, 1, 2, 1], [2, 0, 2, 1]), ([0]*99+[2], [0]*100)]:
        result = classification.metrics({i: dict(target=v) for i, v in enumerate(truth)},
                                        {i: dict(x=v) for i, v in enumerate(predicted)},
                                        [0, 1, 2], "x", True)
        check(result["matrix"] == confusion_matrix(truth, predicted, labels=[0, 1, 2]).tolist(), "matrix")
        check(math.isclose(float(F(result["balanced_accuracy"])),
                           balanced_accuracy_score(truth, predicted)), "balanced accuracy")
        check(math.isclose(float(F(result["qwk"])),
                           cohen_kappa_score(truth, predicted, weights="quadratic", labels=[0, 1, 2])), "kappa")
        for k, row in result["classes"].items():
            hits = list(zip(truth, predicted)).count((k, k))
            for name, source in [("precision", predicted), ("recall", truth)]:
                check(row[name] == (str(F(hits, source.count(k))) if k in source else None), name)
    check(probe.loss([250000, 750000], 1) == 125000000000, "Brier")
    bins = temporal.calibration([(F(1), F(1)), (F(9, 10), F(0))])
    check(bins[-1] == dict(n=2, probability="19/20", frequency="1/2"), "calibration")
    for metric in ("mae", "mse", "rmse", "brier"):
        pairs = [(F(1, 4), F(0)), (F(1, 2), F(1))]
        _, data = forecast.measure(metric, pairs)
        expected = Decimal(".375") if metric == "mae" else Decimal(".15625")
        if metric == "rmse":
            expected = expected.sqrt()
        check(data["score"] == f"{expected:.12f}", metric)
    suite, runs = closure_demo.calibration()
    result = sdk.calibrate(suite, runs, expect_suite=sdk.fingerprint(suite),
                           expect_runs=sdk.fingerprint(runs)).report
    check(result["reference"]["false_acceptance"]["wrong"] == 1 and
          result["current"]["false_acceptance"]["wrong"] == 0, "grader errors")
    print("Reference checks passed")


def controls():
    counts = Counter()

    def record(kind, expected, actual):
        counts[kind, expected, actual] += 1
        check(expected == actual, (kind, expected, actual))

    for x in ("0", "0.00999999999999999999", "0.01", "0.01000000000000000001", "1", "1000"):
        spec = dict(name="layer", op="affine", shape=[2], dtype="float32")
        row = numeric.compare(spec, ["0", "0"], ["0", x], (F(1, 100), F(1, 10)))
        failed = Decimal(x) > Decimal(".01")
        record("tolerance", "FAILED" if failed else "MATCH", row["status"])
        if failed:
            check(row["first_mismatch"]["index"] == [1], "numeric location")
    for mode in ("clean", "missing", "wrong_time", "late_feature", "miscount", "combined"):
        p, a, f = forecast_demo.temporal()
        rows = f["model"]["rows"]
        if mode in ("missing", "combined"):
            del rows["h2"]
        if mode == "wrong_time":
            rows["h1"]["target"] = rows["h3"]["target"]
        if mode in ("late_feature", "combined"):
            rows["h3"]["features"]["reading"]["available"] = forecast_demo.stamp(6)
        if mode == "miscount":
            f["model"]["count"] = 4
        r = sdk.forecast(p, a, f, expect_policy=sdk.fingerprint(p))
        record("temporal", "PASS" if mode == "clean" else "UNKNOWN", r.gate)
        info = r.report["coverage"]["model"]
        if mode in ("missing", "combined"):
            check(info["missing"] == ["h2"], "missing ID")
        if mode == "wrong_time":
            check("target" in info["invalid"]["h1"], "wrong timestamp")
        if mode in ("late_feature", "combined"):
            check("future_feature" in str(r.report["temporal"]["unresolved"]["model"]["h3"]), "future")
        if mode == "miscount":
            check(not info["denominator_ok"], "denominator")
    for value, expected in [(True, "PASS"), (False, "FAIL"), (None, "UNKNOWN")]:
        p, e, checks = outcome_demo.generate()
        obs = checks["order"]["monitor"]["observation"]["data"]
        if value is None:
            obs.clear()
        else:
            obs["shipped"] = value
        r = sdk.outcome(p, e, checks, expect_policy=sdk.fingerprint(p), expect_checks=sdk.fingerprint(checks))
        record("state", expected, r.gate)
    for overlap in (None, "entity", "group", "sha256"):
        header = "split,sample,entity,group,sha256,subgroup,metadata,target"
        train = ["train", "a", "first", "g1", "a"*64, "s", "m", "Y"]
        test = ["test", "b", "second", "g2", "b"*64, "s", "m", "Y"]
        if overlap:
            i = header.split(",").index(overlap)
            test[i] = train[i]
        data = "\n".join([header, ",".join(train), ",".join(test)])
        r = sdk.inspect(Path("examples/diagnostics.json").read_text(), data, "sample,clean,degraded\nb,Y,Y")
        record("overlap", overlap, next(iter(r.report["overlaps"]), None))
    print("Reference / actual", sorted(counts.items(), key=str))


def timing():
    p, a, f = forecast_demo.temporal()
    op, e, c = outcome_demo.generate()
    policy = Path("examples/mae.json").read_text()
    targets = Path("examples/targets.csv").read_text()
    predictions = Path("examples/predictions.csv").read_text()
    pin = sdk.paired_pin(policy, targets)
    def paired():
        return sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=pin)
    result = paired()
    plan = Path("examples/ci.json")
    anchor = sdk.fingerprint(plan.read_text())
    tasks = dict(paired=paired, replay=lambda: sdk.replay(result.report, expect_bundle=result.sha256),
                 temporal=lambda: sdk.forecast(p, a, f, expect_policy=sdk.fingerprint(p)),
                 outcome=lambda: sdk.outcome(op, e, c, expect_policy=sdk.fingerprint(op),
                                             expect_checks=sdk.fingerprint(c)),
                 ci=lambda: ci.audit(plan, anchor), serialize=lambda: core.canonical(result.report))
    for name, task in tasks.items():
        times = []
        for _ in range(100):
            start = time.perf_counter()
            task()
            times.append(1000*(time.perf_counter()-start))
        tracemalloc.start()
        task()
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print(name, "median/p95 ms, peak bytes", statistics.median(times), sorted(times)[94], peak)


if __name__ == "__main__":
    references()
    controls()
    timing()
