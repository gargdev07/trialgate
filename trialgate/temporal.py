"""Point-in-time evidence checks. External records are caller trust anchors."""
import re
from collections import Counter

from .core import digest, ident, parse, require
from .forecast import amount, timestamp

MODES = ("historical_backtest", "retrospective_replay", "prospective_shadow", "verified_live")


def validate_design(policy):
    require(policy["mode"] in MODES, "Unknown evidence category")
    require(ident(policy["executor"]), "Expected executor ID")
    designs = policy["designs"]
    require(type(designs) is dict and set(designs) == {policy["candidate"], *policy["baselines"]},
            "Declare a design for every arm")
    for design in designs.values():
        require(type(design) is dict and set(design) == {"learning", "features"}
                and design["learning"] in ("cold", "persistent"), "Invalid learning design")
        features = design["features"]
        require(type(features) is dict and features, "Declare input features")
        for name, spec in features.items():
            require(ident(name) and type(spec) is dict and set(spec) == {"operation", "replacement"}
                    and ident(spec["operation"]), "Invalid transformation design")
            if spec["replacement"] is not None:
                amount(spec["replacement"])


def at(record, field, reasons):
    try:
        return timestamp(record.get(field))
    except ValueError:
        reasons.append("missing_or_invalid_" + field)
        return None


def check_features(design, row, issued, stats, reasons):
    records = row.get("features")
    if type(records) is not dict or records.keys() != design.keys():
        reasons.append("feature_inventory")
        return
    for name, spec in design.items():
        item = records[name]
        if type(item) is not dict:
            reasons.append(name + "/missing_transform")
            continue
        errors = []
        available = at(item, "available", errors)
        if issued and available and available > issued:
            errors.append("future_feature")
        if item.get("operation") != spec["operation"]:
            errors.append("operation_mismatch")
        if "fitted_through" not in item or (item["fitted_through"] is None and spec["operation"] != "raw"):
            errors.append("missing_fit_cutoff")
        elif item["fitted_through"] is not None:
            cutoff = at(item, "fitted_through", errors)
            if issued and cutoff and cutoff > issued:
                errors.append("future_transform")
        if "source" not in item or item.get("used") is None:
            errors.append("missing_transform_values")
        else:
            used = amount(item["used"])
            if item["source"] is None:
                stats["missing"] += 1
                stats["zero_fills"] += int(used == 0)
                if spec["replacement"] is None or amount(spec["replacement"]) != used:
                    errors.append("undeclared_replacement")
                else:
                    stats["imputed"] += 1
            else:
                source = amount(item["source"])
                if spec["operation"] == "raw" and source != used:
                    errors.append("raw_value_changed")
        reasons.extend(name + "/" + problem for problem in errors)


def check_state(row, issued, previous, learning, stats, reasons, releases, exposures):
    state = row.get("state")
    if type(state) is not dict:
        reasons.append("missing_state")
        return None, set()
    current = state.get("sha256")
    if not isinstance(current, str) or not re.fullmatch("[0-9a-f]{64}", current):
        reasons.append("missing_state_digest")
        current = None
    prior, last_window = previous
    if "parent" not in state or state["parent"] != (prior if learning == "persistent" else None):
        reasons.append("state_lineage")
    cutoff = at(state, "training_cutoff", reasons)
    if cutoff and issued and cutoff > issued:
        reasons.append("future_training")
    training = state.get("observations")
    if type(training) is not dict:
        reasons.append("missing_training_window")
        return current, set()
    for key, released in training.items():
        require(ident(key), "Invalid training ID")
        try:
            observed = timestamp(released)
        except ValueError:
            reasons.append("missing_training_availability")
            continue
        if key in releases and releases[key] != released:
            reasons.append("inconsistent_training_release")
        if key in exposures:
            stats["repeated_observations"] += 1
            if exposures[key] != released:
                reasons.append("changed_release")
        exposures[key] = released
        if cutoff and observed > cutoff:
            reasons.append("training_after_cutoff")
    common = last_window.intersection(training)
    stats["overlapping_windows"] += int(bool(common))
    stats["shared_observations"] += len(common)
    return current, set(training)


def witness(policy, actuals, submission, text, pin, issues):
    if policy["mode"] not in MODES[2:]:
        require(text is None and pin is None, "Historical evidence cannot be upgraded with a receipt")
        return None
    if text is None or pin is None:
        issues.append("missing_external_receipt")
        return None
    record = parse(text)
    require(digest(record) == pin, "External receipt digest mismatch")
    if (type(record) is not dict or not ident(record.get("verifier"))
            or record["verifier"] == policy["executor"] or record.get("mode") != policy["mode"]
            or record.get("policy_sha256") != digest(policy)
            or record.get("predictions_sha256") != digest(submission)
            or record.get("actuals_sha256") != digest(actuals)
            or type(record.get("events")) is not dict):
        issues.append("unverified_receipt")
        return None
    return record


def calibration(values):
    """Fixed bins. Preserve empty bins and exact fractions."""
    bins = [[] for _ in range(10)]
    for p, y in values:
        bins[min(9, int(10*p))].append((p, y))
    return [dict(n=len(bucket),
                 probability=str(sum(p for p, _ in bucket)/len(bucket)) if bucket else None,
                 frequency=str(sum(y for _, y in bucket)/len(bucket)) if bucket else None)
            for bucket in bins]


def evaluate(policy, expected, actuals, submission, receipt, pin, issues):
    external = witness(policy, actuals, submission, receipt, pin, issues)
    result = dict(requested=policy["mode"], receipt_sha256=digest(external) if external else None,
                  arms={}, unresolved={})
    ordered = sorted(expected, key=lambda k: (expected[k]["series"], expected[k]["origin"]))
    if external and external["events"].keys() != expected.keys():
        issues.append("receipt_window_mismatch")
    releases = {k: actuals.get(k, {}).get("observed") for k in expected}
    for arm, design in sorted(policy["designs"].items()):
        rows = submission.get(arm, {}).get("rows", {})
        states, failures, pairs, exposures = {}, {}, [], {}
        prior_issue = {}
        stats = Counter(missing=0, imputed=0, zero_fills=0, overlapping_windows=0,
                        shared_observations=0, repeated_observations=0, checked=0)
        for key in ordered:
            point = expected[key]
            series = point["series"]
            row, actual = rows.get(key, {}), actuals.get(key, {})
            reasons = []
            issued = at(row, "issued", reasons)
            observed = at(actual, "observed", reasons)
            origin, target = timestamp(point["origin"]), timestamp(point["target"])
            if issued and issued > origin:
                reasons.append("late_prediction")
            if observed and observed < target:
                reasons.append("premature_actual")
            if issued and observed and issued >= observed:
                reasons.append("outcome_already_observed")
            check_features(design["features"], row, issued, stats, reasons)
            if issued and design["learning"] == "persistent":
                if series in prior_issue and issued < prior_issue[series]:
                    reasons.append("state_time_reversal")
                prior_issue[series] = issued
            previous = states.get(series, (None, set()))
            states[series] = check_state(row, issued, previous, design["learning"], stats,
                                         reasons, releases, exposures.setdefault(series, {}))
            if external:
                event = external["events"].get(key)
                if type(event) is not dict:
                    reasons.append("missing_event")
                else:
                    sealed = at(event, "sealed", reasons)
                    if sealed and issued and not issued <= sealed <= origin:
                        reasons.append("invalid_seal_time")
                    if policy["mode"] == "verified_live" and not ident(event.get("deployment")):
                        reasons.append("missing_deployment")
            if not row or not actual or row.get("value") in (None, "") or actual.get("value") in (None, ""):
                reasons.append("incomplete_pair")
            if reasons:
                failures[key] = sorted(set(reasons))
            else:
                stats["checked"] += 1
                if policy["metric"] == "brier" and not issues:
                    pairs.append((amount(row["value"]), amount(actual["value"])))
        result["arms"][arm] = dict(stats, learning=design["learning"])
        if failures:
            result["unresolved"][arm] = failures
        if len(pairs) == len(expected):
            result["arms"][arm]["calibration"] = calibration(pairs)
    if result["unresolved"] or issues:
        for details in result["arms"].values():
            details.pop("calibration", None)
    if result["unresolved"]:
        issues.append("temporal_evidence")
    return result
