"""Reconcile timed outcomes against independent work and routing snapshots."""
from fractions import Fraction

from . import sdk
from .core import digest, ident, require
from .forecast import timestamp


def _snapshot(document, schema, pin, as_of):
    value = sdk._object(document)
    require(set(value) == {"schema", "as_of", "items"} and value["schema"] == schema
            and value["as_of"] == as_of, "Invalid snapshot schema or cutoff")
    require(digest(value) == pin, "Snapshot digest mismatch")
    items = value["items"]
    require(type(items) is list and all(ident(k) for k in items)
            and len(set(items)) == len(items), "Invalid or duplicate work IDs")
    return set(items)


@sdk._validated
def audit(policy, executions, checks, source, routes, *, as_of, expect_policy,
          expect_checks, expect_source, expect_routes):
    """Only complete, independently pinned, confirmed work can pass."""
    timestamp(as_of)
    expected = _snapshot(source, "work-source/v1", expect_source, as_of)
    routed = _snapshot(routes, "work-routes/v1", expect_routes, as_of)
    require(expected, "A nonempty independent work inventory is required")
    require(type(expect_policy) is str and type(expect_checks) is str, "Missing outcome pins")
    outcome = sdk.outcome(policy, executions, checks, as_of=as_of,
                          expect_policy=expect_policy, expect_checks=expect_checks)
    rows = outcome.report["receipts"]
    declared = set(rows)
    submitted = {k for k, row in rows.items()
                 if any(v["check"] for v in row["reviews"].values())}
    closed = {k for k, row in rows.items() if row["closure"] == "closed"}
    credited = expected & routed & closed
    refuted = {k for k in expected & declared if rows[k]["decision"] == "REFUTED"}
    gaps = dict(missing_policy=expected-declared, unexpected_policy=declared-expected,
                unrouted=expected-routed, unexpected_routes=routed-expected,
                checks_without_route=submitted-routed, missing_checks=expected-submitted,
                routed_without_closure=(expected & routed)-closed, unclosed=expected-credited)
    status = "REFUTED" if refuted else "UNKNOWN" if any(gaps.values()) else "CONFIRMED"
    populations = dict(declared=declared, routed=routed, submitted=submitted,
                       verified=credited, confirmed=credited-refuted)
    counts = {k: len(v & expected) for k, v in populations.items()}
    report = dict(schema="coverage-report/v1", status=status, as_of=as_of,
                  source_sha256=expect_source, routes_sha256=expect_routes,
                  policy_sha256=expect_policy, checks_sha256=expect_checks,
                  outcome_sha256=outcome.sha256, expected=len(expected), counts=counts,
                  coverage={k: str(Fraction(n, len(expected))) for k, n in counts.items()},
                  gaps={k: sorted(v) for k, v in gaps.items()}, refuted=sorted(refuted))
    report["sha256"] = digest(report)
    return sdk._result("coverage", report)
