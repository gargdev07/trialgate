"""Verify task-specific outcomes from supplied evidence. No code execution or network."""
import hashlib
import re

from .core import canonical, digest, ident, parse, require
from .forecast import timestamp

LEVELS = {"json": "code_checked", "tests": "runtime_checked",
          "http": "externally_checked", "state": "externally_checked"}


def sha(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def profile(actor, grader=False):
    keys = {"id", "family", "model_version"}
    if grader:
        keys.update(("method", "version"))
    require(type(actor) is dict and set(actor) == keys and ident(actor["id"]), "Invalid identity")
    if actor["family"] is not None or actor["model_version"] is not None:
        require(ident(actor["family"]) and ident(actor["model_version"]), "Incomplete model identity")
    if grader:
        require(ident(actor["method"]) and ident(actor["version"]), "Invalid grader method")


def contract(goal):
    require(type(goal) is dict and set(goal) == {"adapter", "subject", "expected"}
            and isinstance(goal["subject"], str) and goal["subject"].strip(), "Invalid outcome contract")
    kind, expected = goal["adapter"], goal["expected"]
    require(isinstance(kind, str) and kind in LEVELS, "Unknown outcome adapter")
    if kind == "tests":
        require(isinstance(expected, list) and expected and all(ident(k) for k in expected)
                and len(set(expected)) == len(expected), "Declare unique required test IDs")
    elif kind == "http":
        require(type(expected) is dict and set(expected) == {"status", "body_sha256"}
                and type(expected["status"]) is int and 200 <= expected["status"] < 300
                and sha(expected["body_sha256"]), "Expected HTTP success status and body digest")
    elif kind == "state":
        require(type(expected) is dict and expected, "Declare expected state fields")


def observe(goal, evidence):
    """Return True, False or None. Only a complete observation can decide."""
    if type(evidence) is not dict or evidence.get("subject") != goal["subject"] or "data" not in evidence:
        return None
    data, expected, kind = evidence["data"], goal["expected"], goal["adapter"]
    if kind == "json":
        if not isinstance(data, str):
            return None
        try:
            return canonical(parse(data)) == canonical(expected)
        except ValueError:
            return False
    if type(data) is not dict:
        return None
    if kind == "tests":
        if any(data.get(k) not in ("pass", "fail") for k in expected):
            return None
        return all(data[k] == "pass" for k in expected)
    if kind == "state":
        if not expected.keys() <= data.keys():
            return None
        return all(canonical(data[k]) == canonical(value) for k, value in expected.items())
    status = data.get("status")
    if type(status) is not int or not 100 <= status < 600 or not sha(data.get("body_sha256")):
        return None
    return status == expected["status"] and data["body_sha256"] == expected["body_sha256"]


def binding(policy, key, execution):
    return digest(dict(policy_sha256=digest(policy), item=key, execution=execution))


def decision(value):
    return "CONFIRMED" if value is True else "REFUTED" if value is False else "UNKNOWN"


def valid_time(value):
    try:
        return timestamp(value)
    except ValueError:
        return None


def grade(item, grader, record, token, started, pinned, artifact):
    actor = item["executor"]
    reasons = []
    if actor["id"] == grader["id"]:
        reasons.append("self_verification")
    if actor["family"] and actor["family"] == grader["family"]:
        reasons.append("shared_model_family")
    if not pinned:
        reasons.append("missing_trust_anchor")
    if not token:
        reasons.append("missing_execution")
    if not record:
        reasons.append("missing_check")
    else:
        if record.get("grader") != grader:
            reasons.append("grader_mismatch")
        if record.get("binding") != token:
            reasons.append("wrong_execution")
        verified = valid_time(record.get("verified"))
        if not verified or not started or verified < started:
            reasons.append("invalid_verification_time")
    for field in ("cost_usd_micros", "latency_ms"):
        value = record.get(field)
        require(value is None or type(value) is int and value >= 0, "Invalid cost or latency")
    result = None
    if not reasons:
        observation = record.get("observation")
        result = observe(item["goal"], observation)
        if result is not None and item["goal"]["adapter"] == "json":
            if hashlib.sha256(observation["data"].encode()).hexdigest() != artifact:
                reasons.append("artifact_mismatch")
                result = None
        if result is None:
            reasons.append("incomplete_observation")
    return dict(grader=grader, check=record, reasons=reasons, decision=decision(result),
                level=LEVELS[item["goal"]["adapter"]] if result is not None else "declared")


def check_item(item, execution, reviews, pin, key, trusted):
    require(type(item) is dict and isinstance(item.get("claim"), str) and item["claim"].strip(),
            "Expected a nonempty original claim")
    profile(item.get("executor"))
    contract(item.get("goal"))
    graders = item.get("graders")
    require(type(graders) is list and (graders or "risk" in item), "Declare independent graders")
    for grader in graders:
        profile(grader, True)
    ids = {g["id"] for g in graders}
    require(len(ids) == len(graders) and type(reviews) is dict and reviews.keys() <= ids,
            "Duplicate or undeclared grader")
    require(type(execution) is dict, "Invalid execution")
    started = valid_time(execution.get("executed"))
    token = None
    if (started and ident(execution.get("run")) and sha(execution.get("artifact_sha256"))
            and execution.get("executor") == item["executor"]):
        token = digest(dict(policy_sha256=pin, item=key, execution=execution))
    results = {}
    for grader in graders:
        name = grader["id"]
        record = reviews.get(name, {})
        require(type(record) is dict, "Invalid verification record")
        results[name] = grade(item, grader, record, token, started, trusted, execution.get("artifact_sha256"))
    votes = {row["decision"] for row in results.values()}
    reasons = sorted({issue for row in results.values() for issue in row["reasons"]})
    if {"CONFIRMED", "REFUTED"} <= votes:
        reasons.append("grader_disagreement")
    outcome = next(iter(votes)) if len(votes) == 1 else "UNKNOWN"
    return dict(item=key, contract=item, execution=execution, binding=token, reviews=results,
                decision=outcome, unresolved=reasons,
                level=LEVELS[item["goal"]["adapter"]] if outcome != "UNKNOWN" else "declared")


def assess(policy_text, executions_text, checks_text, *, expect_policy=None, expect_checks=None, as_of=None):
    policy, executions, checks = map(parse, (policy_text, executions_text, checks_text))
    require(type(policy) is dict and policy.get("schema") in ("outcome/v1", "outcome/v2"),
            "Invalid outcome policy")
    timed = policy["schema"] == "outcome/v2"
    fields = {"claim", "goal", "executor", "graders"}
    if timed:
        fields.update(("opened", "due", "risk"))
        require(set(policy) == {"schema", "items", "risks"}, "Expected risk definitions")
    else:
        require(set(policy) == {"schema", "items"} and as_of is None, "Unexpected v1 options")
    items = policy["items"]
    require(type(items) is dict and items and all(ident(key) for key in items), "Invalid inventory")
    require(all(type(rows) is dict and rows.keys() <= items.keys() for rows in (executions, checks)),
            "Evidence outside inventory")
    pin, anchor = digest(policy), digest(checks)
    require(expect_policy is None or expect_policy == pin, "Policy digest mismatch")
    require(expect_checks is None or expect_checks == anchor, "Verification digest mismatch")
    trusted = expect_policy is not None and expect_checks is not None
    receipts = {}
    for key, item in sorted(items.items()):
        require(type(item) is dict and set(item) == fields,
                "Unexpected item fields")
        receipts[key] = check_item(item, executions.get(key, {}), checks.get(key, {}), pin, key, trusted)
    report = dict(schema="outcome-report/v1", policy_sha256=pin, checks_sha256=anchor,
                  executions_sha256=digest(executions), pinned=trusted, receipts=receipts)
    if timed:
        from .closure import apply

        apply(report, policy, as_of)
    outcomes = {r["decision"] for r in receipts.values()}
    status = "REFUTED" if "REFUTED" in outcomes else "UNKNOWN" if "UNKNOWN" in outcomes else "CONFIRMED"
    report["status"] = status
    report["sha256"] = digest(report)
    return report


def replay(policy, executions, checks, saved, **options):
    result = assess(policy, executions, checks, **options)
    require(digest(result) == digest(parse(saved)), "Outcome replay mismatch")
    return result
