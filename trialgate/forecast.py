"""One-horizon forecast comparisons against an independent inventory."""
import re
from datetime import datetime
from decimal import Context, Decimal, localcontext
from fractions import Fraction

from .core import digest, ident, number, parse, require


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ), "Expected UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
    return datetime.fromisoformat(value[:-1])


def amount(value):
    require(isinstance(value, str), "Use decimal strings")
    return -number(value[1:]) if value.startswith("-") else number(value)


def policy_fields(policy):
    """Validate a fixed cohort before accepting observations."""
    keys = {"schema", "candidate", "baselines", "metric", "horizon", "samples"}
    if type(policy) is dict and policy.get("schema") == "forecast/v2":
        keys.update(("designs", "mode", "executor"))
    require(type(policy) is dict and set(policy) == keys, "Invalid forecast policy fields")
    require(policy["schema"] in ("forecast/v1", "forecast/v2"), "Unsupported forecast schema")
    require(policy["metric"] in ("mae", "rmse", "brier"), "Unsupported metric")
    require(type(policy["horizon"]) is int and policy["horizon"] > 0, "Expected positive horizon")
    candidate = policy["candidate"]
    rules = policy["baselines"]
    require(ident(candidate) and type(rules) is dict and rules and candidate not in rules,
            "Expected distinct candidate and mandatory baselines")
    for arm, bound in rules.items():
        require(ident(arm) and number(bound) <= 1, "Expected maximum error ratio in [0,1]")
    if policy["schema"] == "forecast/v2":
        from .temporal import validate_design

        validate_design(policy)
    samples = policy["samples"]
    require(type(samples) is dict and samples, "Expected sample inventory")
    seen, expected, excluded = set(), {}, {}
    for key, row in samples.items():
        require(ident(key) and type(row) is dict and set(row) == {"series", "origin", "target", "exclude"}
                and ident(row["series"]), "Invalid sample")
        span = timestamp(row["target"]) - timestamp(row["origin"])
        require(span.total_seconds() == policy["horizon"], f"Inconsistent policy horizon for {key}")
        point = row["series"], row["origin"]
        require(point not in seen, "Duplicate series and origin")
        seen.add(point)
        if row["exclude"] is None:
            expected[key] = row
        else:
            require(ident(row["exclude"]), "Name each exclusion reason")
            excluded[key] = row["exclude"]
    require(expected, "Empty evaluation window")
    return expected, excluded


def display(value, root=False):
    with localcontext(Context(prec=48)):
        x = Decimal(value.numerator) / Decimal(value.denominator)
        return format(x.sqrt() if root else x, ".12f")


def measure(metric, pairs):
    """Return mean loss. For RMSE retain the exact square until display."""
    errors = [abs(pred - actual) for pred, actual in pairs]
    total = sum(errors) if metric == "mae" else sum(e * e for e in errors)
    return total / len(errors), dict(n=len(errors), loss_sum=str(total),
                                     score=display(total / len(errors), metric == "rmse"))


def compare(policy, means):
    rows = {}
    root = policy["metric"] == "rmse"
    candidate = means[policy["candidate"]]
    for arm, limit in policy["baselines"].items():
        baseline = means[arm]
        ratio = number(limit)
        allowed = baseline * (ratio ** 2 if root else ratio)
        reduction = None
        if baseline:
            with localcontext(Context(prec=48)):
                relative = candidate / baseline
                value = Decimal(relative.numerator) / Decimal(relative.denominator)
                reduction = format(1 - (value.sqrt() if root else value), ".12f")
        rows[arm] = dict(max_ratio=limit, relative_reduction=reduction,
                         meets_bound=candidate <= allowed)
    return rows


def reconcile(expected, rows, actuals, metric, issues):
    missing = sorted(expected.keys() - rows.keys())
    extra = sorted(rows.keys() - expected.keys())
    invalid = {}
    values = {}
    for key in sorted(expected.keys() & rows.keys()):
        record, ref = rows[key], expected[key]
        require(type(record) is dict, "Expected a record per ID")
        fields = ["series", "target"] if actuals else ["series", "origin", "target"]
        reasons = [field for field in fields if record.get(field) != ref[field]]
        if not actuals and "origin" not in reasons and "target" not in reasons:
            if type(record.get("horizon")) is not int or record["horizon"] != (
                    timestamp(ref["target"]) - timestamp(ref["origin"])).total_seconds():
                reasons.append("horizon")
        if record.get("value") in (None, ""):
            reasons.append("missing_value")
        else:
            value = amount(record["value"])
            if metric == "brier":
                require(value in (0, 1) if actuals else 0 <= value <= 1, "Invalid binary outcome or probability")
            if not reasons:
                values[key] = value
        if reasons:
            invalid[key] = reasons
    if missing or extra or invalid:
        issues.append("window_mismatch")
    return values, dict(submitted=len(rows), matched=len(values), missing=missing, extra=extra, invalid=invalid)


def assess(policy_text, actual_text, prediction_text, *, expect_policy=None, receipt=None, expect_receipt=None):
    policy, actuals, submission = map(parse, (policy_text, actual_text, prediction_text))
    expected, excluded = policy_fields(policy)
    pin = digest(policy)
    require(expect_policy is None or pin == expect_policy, "Forecast policy digest mismatch")
    require(type(actuals) is dict and type(submission) is dict, "Expected JSON objects")
    arms = [policy["candidate"], *sorted(policy["baselines"])]
    require(submission.keys() <= set(arms), "Undeclared forecast arm")
    issues, coverage, estimates, means = [], {}, {}, {}
    metric = policy["metric"]
    truth, targets = reconcile(expected, actuals, True, metric, issues)
    for arm in arms:
        payload = submission.get(arm, {})
        require(type(payload) is dict and payload.keys() <= {"rows", "count", "score"},
                "Unexpected arm payload")
        rows = payload.get("rows", {})
        require(type(rows) is dict, "Expected forecasts keyed by ID")
        values, info = reconcile(expected, rows, False, metric, issues)
        coverage[arm] = info
        count = info["declared"] = payload.get("count")
        info["denominator_ok"] = type(count) is int and count == len(rows) == len(expected)
        if not info["denominator_ok"]:
            issues.append("denominator_mismatch")
        if len(values) == len(truth) == len(expected) and not targets["extra"] and not info["extra"]:
            means[arm], estimates[arm] = measure(metric, [(values[k], truth[k]) for k in sorted(expected)])
            if "score" in payload and payload["score"] != estimates[arm]["score"]:
                issues.append("reported_score_mismatch")
                info["reported_score_mismatch"] = True

    report = dict(schema="forecast-report/v1", policy_sha256=pin, pinned=expect_policy is not None,
                  actuals_sha256=digest(actuals), predictions_sha256=digest(submission),
                  expected=len(expected), exclusions=excluded, actuals=targets, coverage=coverage,
                  metric=metric, estimates=estimates, comparisons={}, evidence="scores_only")
    if policy["schema"] == "forecast/v2":
        from .temporal import evaluate

        report["schema"] = "forecast-report/v2"
        report["temporal"] = evaluate(policy, expected, actuals, submission, receipt, expect_receipt, issues)
        report["evidence"] = policy["mode"] if not issues else "unresolved"
    else:
        require(receipt is None and expect_receipt is None, "Receipts require forecast/v2")
    if not issues:
        report["comparisons"] = compare(policy, means)
    passed = all(row["meets_bound"] for row in report["comparisons"].values())
    report["issues"] = sorted(set(issues))
    report["status"] = "UNKNOWN" if issues else "FAILED" if not passed else "MET"
    report["eligible"] = report["status"] == "MET" and report["pinned"]
    report["sha256"] = digest(report)
    return report


def replay(policy, actuals, predictions, saved, **kwargs):
    result = assess(policy, actuals, predictions, **kwargs)
    require(digest(result) == digest(parse(saved)), "Forecast replay mismatch")
    return result
