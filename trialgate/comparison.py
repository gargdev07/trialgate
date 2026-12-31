"""Exploratory matched forecast comparison on an independently frozen evaluation grid."""
from math import fsum, isfinite, sqrt
from random import Random

from .core import digest, ident, require
from .forecast import timestamp
from .outcomes import sha

DRAWS = 10000


def _finite(x):
    return type(x) in (int, float) and isfinite(x) and abs(x) <= 1e100


def compare(plan, actuals, predictions, *, expect_plan, expect_actuals):
    """One horizon, mode and series per run. Resample seeds and shared time blocks."""
    require(digest(plan) == expect_plan and digest(actuals) == expect_actuals, "Wrong study pins")
    fixed = isinstance(plan, dict) and plan.get("schema") == "fixed-comparison/v1"
    require(type(plan) is dict and set(plan) == {
        "schema", "timestamps", "seeds", "candidate", "reference", "baselines", "margin",
        "block", "min_blocks", "seed", "mode", "manifest_sha256", "horizon_seconds"}
        and (fixed or plan["schema"] == "comparison/v1") and sha(plan["manifest_sha256"])
        and plan["mode"] in ("cold", "persistent"), "Invalid comparison plan")
    times, seeds, block = plan["timestamps"], plan["seeds"], plan["block"]
    candidate, reference = plan["candidate"], plan["reference"]
    require(type(plan["baselines"]) is list and type(times) is list and len(times) >= 2
            and type(seeds) is list and (len(seeds) == 1 if fixed else len(seeds) >= 2), "Missing study axes")
    arms = [candidate, reference, *plan["baselines"]]
    for axis in (arms, seeds):
        require(all(ident(k) for k in axis) and len(set(axis)) == len(axis), "Invalid or duplicate IDs")
    margin = plan["margin"]
    require(_finite(margin) and margin > 0 and type(block) is int and 1 <= block <= len(times)
            and type(plan["seed"]) is int and type(plan["min_blocks"]) is int and plan["min_blocks"] >= 2
            and type(plan["horizon_seconds"]) is int and plan["horizon_seconds"] > 0, "Invalid protocol")
    ts = list(map(timestamp, times))
    require(all(a < b for a, b in zip(ts, ts[1:])) and
            len({b-a for a, b in zip(ts, ts[1:])}) == 1, "Expected a regular forward time grid")
    require(type(actuals) is dict and actuals.keys() == set(times) and all(map(_finite, actuals.values()))
            and type(predictions) is dict and predictions.keys() == set(arms), "Unmatched evaluation")
    n = len(times)
    scores, squares = {}, {}
    for arm in arms:
        rows = predictions[arm]
        require(type(rows) is dict and rows.keys() == set(seeds), "Unmatched seeds")
        scores[arm], squares[arm] = {}, []
        for s in seeds:
            row = rows[s]
            require(type(row) is dict and row.keys() == actuals.keys() and all(map(_finite, row.values())),
                    "Unmatched prediction timestamps or nonfinite value")
            errors = [(row[t]-actuals[t])**2 for t in times]
            scores[arm][s] = sqrt(fsum(errors)/n)
            squares[arm].append(errors)
    means = {k: fsum(v.values())/len(seeds) for k, v in scores.items()}
    report = dict(schema="comparison-report/v1", eligible=False, plan_sha256=expect_plan,
                  actuals_sha256=expect_actuals, predictions_sha256=digest(predictions),
                  rmse=scores, mean_rmse=means, worst_rmse={k: max(v.values()) for k, v in scores.items()},
                  advantage=means[reference]-means[candidate], finding="INSUFFICIENT", interval=None)
    if fixed:
        report.update(schema="fixed-comparison-report/v1", resampling="time_only")
    if n//block >= plan["min_blocks"]:
        rng = Random(plan["seed"])
        values = []
        for _ in range(DRAWS):
            indexes = []
            while len(indexes) < n:
                start = rng.randrange(n-block+1)
                indexes.extend(range(start, start+min(block, n-len(indexes))))

            def score(series):
                return sqrt(fsum(series[j] for j in indexes)/n)

            differences = []
            for _ in seeds:
                i = 0 if fixed else rng.randrange(len(seeds))
                differences.append(score(squares[reference][i])-score(squares[candidate][i]))
            values.append(fsum(differences)/len(seeds))
        values.sort()
        lo, hi = values[249], values[9749]
        report.update(interval=[lo, hi], draws=DRAWS)
        if lo > margin:
            report["finding"] = "ADVANTAGE"
        elif hi < -margin:
            report["finding"] = "DISADVANTAGE"
        elif lo > -margin and hi < margin:
            report["finding"] = "EQUIVALENT"
    report["sha256"] = digest(report)
    return report
