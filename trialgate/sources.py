"""Independent source bindings for decisions that already require policy pins."""
import csv
import io

from . import sdk
from .core import digest, ident, require
from .outcomes import sha


def _bound(kind, result, observed, expected):
    require(sha(expected), "Missing or malformed independent source pin")
    matched = observed == expected
    report = dict(schema="source-review/v1", check=result.summary(),
                  observed_sha256=observed, expected_sha256=expected, matched=matched,
                  status=result.status if matched else "UNKNOWN")
    report["sha256"] = digest(report)
    return sdk.Result(kind, report["status"], result.gate if matched else "UNKNOWN",
                      report["sha256"], sdk._document(report))


@sdk._validated
def paired_pin(targets, baseline):
    """Trusted registrar input is a five-column file, independent of model output."""
    targets = sdk._text(targets)
    rows = csv.reader(io.StringIO(sdk._text(baseline), newline=""), strict=True)
    require(next(rows, None) == ["task", "unit", "sample", "target", "baseline"],
            "Expected task,unit,sample,target,baseline")
    records = list(rows)
    require(records and all(len(row) == 5 and all(ident(k) for k in row[:3]) for row in records)
            and len({tuple(r[:3]) for r in records}) == len(records), "Invalid source inventory")
    return digest(dict(schema="paired-source/v1", targets=targets, rows=sorted(records)))


@sdk._validated
def forecast_pin(actuals, baselines):
    """Pin all and only the required independent baseline arms, plus the actuals."""
    arms = sdk._object(baselines)
    require(arms, "Missing baselines")
    return digest(dict(schema="forecast-source/v1", actuals=sdk._object(actuals), baselines=arms))


@sdk._validated
def paired(policy, targets, predictions, *, expect_policy, expect_source, manifest=None):
    require(sha(expect_policy), "Required policy pin")
    targets, predictions = sdk._text(targets), sdk._text(predictions)
    result = sdk.paired(policy, targets=targets, predictions=predictions,
                        expect_policy=expect_policy, manifest=manifest)
    rows = csv.reader(io.StringIO(predictions, newline=""), strict=True)
    next(rows, None)
    pin = digest(dict(schema="paired-source/v1", targets=targets, rows=sorted(r[:5] for r in rows)))
    return _bound("source_paired", result, pin, expect_source)


@sdk._validated
def forecast(policy, actuals, predictions, *, expect_policy, expect_source,
             receipt=None, expect_receipt=None):
    require(sha(expect_policy), "Required policy pin")
    policy, actuals, predictions = map(sdk._object, (policy, actuals, predictions))
    result = sdk.forecast(policy, actuals, predictions, expect_policy=expect_policy,
                          receipt=receipt, expect_receipt=expect_receipt)
    arms = {k: predictions[k] for k in policy["baselines"] if k in predictions}
    pin = digest(dict(schema="forecast-source/v1", actuals=actuals, baselines=arms))
    return _bound("source_forecast", result, pin, expect_source)
