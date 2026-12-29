"""Optional, fail-closed source comparison for paired and forecast SDK callers."""
import csv
import io

from trialgate import sdk
from trialgate.core import parse


def paired_gate(policy, targets, predictions, *, policy_pin, source_pin=None):
    """Compare against an independently pinned answer key and baseline inventory."""
    if not source_pin or not policy_pin:
        return "UNKNOWN"
    if not all(isinstance(x, str) for x in (policy, targets, predictions)):
        raise sdk.InputError("Supply immutable text inputs")
    result = sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=policy_pin)
    rows = csv.reader(io.StringIO(predictions, newline=""), strict=True)
    next(rows)
    inventory = sorted(row[:5] for row in rows)
    observed = sdk.fingerprint(dict(schema="paired-source/v1", targets=targets, rows=inventory))
    return result.gate if observed == source_pin else "UNKNOWN"


def forecast_gate(policy, actuals, predictions, *, policy_pin, source_pin=None):
    """Compare all baseline exports and actuals against a separately held pin."""
    if not source_pin or not policy_pin:
        return "UNKNOWN"
    if not all(isinstance(x, str) for x in (policy, actuals, predictions)):
        raise sdk.InputError("Supply immutable JSON texts")
    result = sdk.forecast(policy, actuals, predictions, expect_policy=policy_pin)
    arms = parse(predictions.lstrip("\ufeff"))
    names = parse(policy.lstrip("\ufeff"))["baselines"]
    baselines = {k: arms[k] for k in names if k in arms}
    observed = sdk.fingerprint(dict(schema="forecast-source/v1",
                                    actuals=parse(actuals.lstrip("\ufeff")), baselines=baselines))
    return result.gate if observed == source_pin else "UNKNOWN"
