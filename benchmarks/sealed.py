"""Offline audit of fixed-pair, one-step forecast receipts. Never authorizes release."""
from datetime import timedelta
from decimal import Decimal, localcontext
from math import isclose

from trialgate.comparison import compare
from trialgate.core import digest, require
from trialgate.forecast import timestamp
from trialgate.outcomes import sha

BASELINES = ["lag", "seasonal", "ar1", "ridge"]


def _rmse(times, actuals, values):
    """Independent decimal pass over the original time-keyed exports."""
    with localcontext() as context:
        context.prec = 50
        errors = (Decimal(values[t]) - Decimal(actuals[t]) for t in times)
        return (sum(x*x for x in errors) / len(times)).sqrt()


def audit(plan, manifest, receipts, actuals, *, expect_plan, expect_receipts, expect_actuals):
    """Check a fixed forecast pair against separately retained source and gate pins."""
    require(digest(plan) == expect_plan and digest(manifest) == plan["manifest_sha256"]
            and digest(receipts) == expect_receipts and digest(actuals) == expect_actuals,
            "Study evidence changed")
    require(plan["schema"] == "fixed-comparison/v1" and plan["seeds"] == ["fixed"]
            and plan["baselines"] == BASELINES and plan["candidate"] == "candidate"
            and plan["reference"] == "esn" and plan["horizon_seconds"] == 3600,
            "Expected a fixed hourly pair and four conventional baselines")
    require(set(manifest) == {"frozen_at", "prefix_end", "prefix_sha256", "artifact_sha256",
                              "initial_state_sha256", "settings_sha256", "mode", "washout"}
            and manifest["mode"] == plan["mode"]
            and all(sha(v) for k, v in manifest.items() if k.endswith("_sha256"))
            and type(manifest["washout"]) is int and manifest["washout"] >= 0,
            "Invalid fixed study manifest")
    times = plan["timestamps"]
    require(type(times) is list and len(times) >= 2 and type(receipts) is list and
            len(receipts) == len(times), "Incomplete scoring window")
    hour = timedelta(hours=1)
    start = timestamp(manifest["prefix_end"])
    frozen = timestamp(manifest["frozen_at"])
    require(start <= frozen < start + hour, "Invalid freeze boundary")
    first = start + (manifest["washout"] + 1) * hour
    state = manifest["initial_state_sha256"]
    predictions = {arm: {"fixed": {}} for arm in ("candidate", "esn", *BASELINES)}
    prior_available = frozen
    for i, (key, row) in enumerate(zip(times, receipts)):
        target = timestamp(key)
        require(target == first + i*hour and set(row) == {
            "target", "issued", "sealed", "available", "features_available",
            "before", "after", "values", "plan_sha256"} and row["target"] == key
            and row["plan_sha256"] == expect_plan, "Wrong receipt or timestamp")
        issued, sealed = timestamp(row["issued"]), timestamp(row["sealed"])
        available = timestamp(row["available"])
        require(target-hour <= issued <= sealed < target <= available
                and prior_available <= issued and timestamp(row["features_available"]) <= issued,
                "Forecast timing or availability violation")
        require(row["before"] == state and sha(row["after"]), "Broken learning state chain")
        require(type(row["values"]) is dict and row["values"].keys() == predictions.keys(),
                "Missing or extra forecast arm")
        for arm, value in row["values"].items():
            predictions[arm]["fixed"][key] = value
        state, prior_available = row["after"], available

    result = compare(plan, actuals, predictions, expect_plan=expect_plan, expect_actuals=expect_actuals)
    for arm, rows in predictions.items():
        other = _rmse(times, actuals, rows["fixed"])
        require(isclose(float(other), result["mean_rmse"][arm], rel_tol=1e-12, abs_tol=1e-12),
                "Independent RMSE mismatch")
    return dict(eligible=False, receipts_sha256=expect_receipts, final_state_sha256=state,
                comparison=result, independent_scores=len(predictions))
