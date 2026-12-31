"""Reconcile independently captured intermediate values for one execution."""
from . import sdk
from .core import digest, ident, require
from .forecast import timestamp
from .outcomes import sha


@sdk._validated
def audit(policy, trace, *, expect_policy, expect_trace):
    """A final match cannot repair an earlier discrepancy or fill a gap."""
    policy, trace = map(sdk._object, (policy, trace))
    require(digest(policy) == expect_policy and digest(trace) == expect_trace,
            "Stage policy or observation pin mismatch")
    require(set(policy) == {"schema", "run", "executor", "observer", "input_sha256", "stages"}
            and policy["schema"] == "stages/v1" and sha(policy["input_sha256"])
            and all(ident(policy[k]) for k in ("run", "executor", "observer"))
            and policy["executor"] != policy["observer"], "Invalid stage contract")
    expected = policy["stages"]
    require(type(expected) is list and len(expected) >= 2 and all(
        type(row) is dict and set(row) == {"name", "expected_sha256"} and
        ident(row["name"]) and sha(row["expected_sha256"]) for row in expected),
        "Declare ordered expectations")
    names = [row["name"] for row in expected]
    require(len(set(names)) == len(names), "Duplicate stage")
    require(set(trace) == {"schema", "policy_sha256", "run", "observer", "input_sha256", "events"}
            and trace["schema"] == "stage-trace/v1" and trace["policy_sha256"] == expect_policy
            and all(trace[k] == policy[k] for k in ("run", "observer", "input_sha256")),
            "Trace belongs to a different execution")
    events = trace["events"]
    require(type(events) is dict and events.keys() <= set(names), "Unexpected trace stage")
    previous = None
    missing, failures, matched = [], [], []
    for stage in expected:
        name = stage["name"]
        if name not in events:
            missing.append(name)
            continue
        event = events[name]
        require(type(event) is dict and set(event) == {"at", "observed_sha256"} and
                sha(event["observed_sha256"]), "Invalid observation")
        at = timestamp(event["at"])
        require(previous is None or previous <= at, "Stage time regression")
        previous = at
        if stage["expected_sha256"] != event["observed_sha256"]:
            failures.append(name)
        else:
            matched.append(name)
    status = "REFUTED" if failures else "UNKNOWN" if missing else "CONFIRMED"
    report = dict(schema="stage-report/v1", policy_sha256=expect_policy, trace_sha256=expect_trace,
                  status=status, matched=matched, mismatches=failures, missing=missing,
                  first_observed_mismatch=failures[0] if failures else None,
                  last_stage_matches=names[-1] in matched)
    report["sha256"] = digest(report)
    return sdk._result("stages", report)
