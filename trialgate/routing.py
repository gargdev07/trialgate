"""Pinned offline routing and independent panel admission for timed outcomes."""
from collections import Counter
from fractions import Fraction

from . import sdk
from .closure import RANK
from .core import digest, ident, require
from .forecast import timestamp
from .outcomes import LEVELS, sha, valid_time

YES, NO, UNKNOWN = "CONFIRMED", "REFUTED", "UNKNOWN"
LABELS = (YES, NO, UNKNOWN)
LIMITS = ("max_false_accept", "max_false_reject", "min_decided", "min_abstain")


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()), "Invalid routing fields")


def _limits(rules):
    fields(rules, "schema policy_sha256 source_sha256 commitment rate_bps controls limits profiles")
    require(rules["schema"] == "routing/v1" and sha(rules["commitment"]),
            "Invalid routing policy")
    limits = rules["limits"]
    fields(limits, "min_cases " + " ".join(LIMITS))
    require(type(limits["min_cases"]) is int and limits["min_cases"] > 0, "Missing control minimum")
    for rate in [rules["rate_bps"], *(limits[k] for k in LIMITS)]:
        require(type(rate) is int and 0 <= rate <= 10000, "Invalid basis points")
    controls = rules["controls"]
    require(type(controls) is dict and all(ident(k) for k in controls), "Invalid controls")
    for case in controls.values():
        fields(case, "input_sha256 expected")
        require(sha(case["input_sha256"]) and case["expected"] in LABELS, "Invalid control")
    require(len({v["input_sha256"] for v in controls.values()}) == len(controls),
            "Repeated calibration input")
    profiles = rules["profiles"]
    require(type(profiles) is dict and all(ident(k) and sha(v) for k, v in profiles.items()),
            "Invalid profile pins")


def preflight(rules, grader, run):
    """Grade an independently captured set of known cases before assigning work."""
    _limits(rules)
    return _admit(rules, grader, run)


def _admit(rules, grader, run):
    if run is None:
        return dict(eligible=False, reasons=["no_calibration"])
    fields(run, "profile_sha256 config_sha256 controls_sha256 checked expires votes")
    require(timestamp(run["checked"]) < timestamp(run["expires"]), "Invalid validity window")
    controls, limits = rules["controls"], rules["limits"]
    votes = run["votes"]
    require(type(votes) is dict and votes.keys() <= controls.keys() and
            all(v in (*LABELS, "TIMEOUT") for v in votes.values()), "Invalid control votes")
    reasons = []
    if (profile_pin(grader, run["config_sha256"]) != run["profile_sha256"]
            or run["profile_sha256"] != rules["profiles"].get(grader["id"])
            or run["controls_sha256"] != digest(controls)):
        reasons.append("calibration_binding")
    totals = Counter(c["expected"] for c in controls.values())
    if any(totals[k] < limits["min_cases"] for k in LABELS):
        reasons.append("underpowered")
    if len(votes) != len(controls) or "TIMEOUT" in votes.values():
        reasons.append("unavailable")
    matrix = Counter((v["expected"], votes.get(k)) for k, v in controls.items())
    pairs = [(matrix[NO, YES], totals[NO]), (matrix[YES, NO], totals[YES]),
             (sum(matrix[a, b] for a in (YES, NO) for b in (YES, NO)), totals[YES]+totals[NO]),
             (matrix[UNKNOWN, UNKNOWN], totals[UNKNOWN])]
    rates = {}
    for key, (n, d) in zip(LIMITS, pairs):
        rates[key] = str(Fraction(n, d)) if d else None
        if d and (n*10000 > limits[key]*d if key.startswith("max") else n*10000 < limits[key]*d):
            reasons.append(key)
    return dict(eligible=not reasons, reasons=reasons, rates=rates)


def profile_pin(grader, config_sha256):
    require(sha(config_sha256), "Missing prompt and tool configuration digest")
    return digest(dict(grader=grader, config_sha256=config_sha256))


def _cheap(row, as_of):
    item = row["contract"]
    first = item["graders"][0]
    review = row["reviews"][first["id"]]
    verified = valid_time(review["check"].get("verified"))
    if (not verified or not timestamp(item["opened"]) <= verified <= min(as_of, timestamp(item["due"]))
            or "execution_outside_snapshot" in row["unresolved"]):
        return UNKNOWN
    return review["decision"]


def _plan(rules, source, nonce, rows, cutoff, tiers):
    require(sha(nonce) and digest(nonce) == rules["commitment"], "Sampler commitment mismatch")
    snapshot = timestamp(cutoff)
    plans, pool = {}, []
    for key in sorted(source):
        if key not in rows:
            plans[key] = dict(reason="missing_policy", readback=UNKNOWN)
            continue
        row = rows[key]
        item = row["contract"]
        routine = item["risk"] == "routine"
        require(item["risk"] in ("routine", "high"), "Unsupported risk")
        graders = item["graders"]
        require(len(graders) >= int(routine)+max(1, tiers[item["risk"]]["min_graders"]),
                "Missing reserved panel")
        if routine:
            require(graders[0]["family"] is None and graders[0]["method"] == "readback",
                    "Expected deterministic readback")
        vote = _cheap(row, snapshot) if routine else UNKNOWN
        reason = "high" if not routine else "unresolved" if vote == UNKNOWN else "readback"
        if vote == YES:
            pool.append(key)
        plans[key] = dict(reason=reason, readback=vote)
    salt = digest(rules)
    pool.sort(key=lambda k: (digest([salt, nonce, k]), k))
    for key in pool[:(len(pool)*rules["rate_bps"]+9999)//10000]:
        plans[key]["reason"] = "sampled"
    return plans


def _panel(row, plan, rules, dispatch, runs, admissions, as_of):
    item = row["contract"]
    graders = item["graders"][int(item["risk"] == "routine"):]
    needs_panel = plan["reason"] != "readback"
    votes, problems = {}, []
    if dispatch is None:
        return UNKNOWN, ["unrouted"], votes
    fields(dispatch, "tier assigned")
    assigned = timestamp(dispatch["assigned"])
    require(dispatch["tier"] in ("panel", "readback"), "Unknown route")
    if dispatch["tier"] != ("panel" if needs_panel else "readback"):
        problems.append("wrong_route")
    if not timestamp(item["opened"]) <= assigned <= min(timestamp(item["due"]), as_of):
        problems.append("assignment_time")
    if "execution_outside_snapshot" in row["unresolved"]:
        problems.append("execution_time")
    if not needs_panel:
        if any(row["reviews"][g["id"]]["check"] for g in graders):
            problems.append("unexpected_panel")
        first = row["reviews"][item["graders"][0]["id"]]["check"]
        if timestamp(first["verified"]) < assigned:
            problems.append("assignment_time")
        return plan["readback"] if not problems else UNKNOWN, problems, votes
    families = set()
    if item["risk"] == "routine":
        first = row["reviews"][item["graders"][0]["id"]]["check"]
        when = valid_time(first.get("verified"))
        if when and when > assigned:
            problems.append("premature_escalation")
    for grader in graders:
        name = grader["id"]
        review = row["reviews"][name]
        record = review["check"]
        run = runs.get(name)
        family = grader["family"]
        votes[name] = review["decision"]
        if not family or family in families or family == item["executor"]["family"]:
            problems.append("independence")
        families.add(family)
        if grader["id"] == item["executor"]["id"]:
            problems.append("self_verification")
        if name not in admissions:
            admissions[name] = _admit(rules, grader, run)
        if not admissions[name]["eligible"]:
            problems.append("ineligible")
            continue
        if (not sha(record.get("config_sha256")) or
                profile_pin(grader, record["config_sha256"]) != run["profile_sha256"]):
            problems.append("changed_profile")
        verified = valid_time(record.get("verified"))
        if (not verified or not timestamp(run["checked"]) <= assigned <= verified
                or verified >= timestamp(run["expires"]) or verified > min(timestamp(item["due"]), as_of)):
            problems.append("unavailable_or_late")
    decisions = set(votes.values())
    if plan["readback"] != UNKNOWN:
        decisions.add(plan["readback"])
    if YES in decisions and NO in decisions:
        problems.append("disagreement")
    if UNKNOWN in decisions:
        problems.append("incomplete")
    return (UNKNOWN if problems else next(iter(decisions))), sorted(set(problems)), votes


def _workload(rows, plans):
    metrics = {}
    for tier in ("readback", "panel"):
        records = []
        for key, row in rows.items():
            routine = row["contract"]["risk"] == "routine"
            graders = row["contract"]["graders"]
            if tier == "readback":
                graders = graders[:int(routine)]
            elif plans[key]["reason"] != "readback":
                graders = graders[int(routine):]
            else:
                graders = []
            records.extend(row["reviews"][g["id"]]["check"] for g in graders)
        stats = dict(required=len(records), submitted=sum(bool(r) for r in records))
        for field in ("cost_usd_micros", "latency_ms"):
            values = [r[field] for r in records if r.get(field) is not None]
            stats[field] = dict(missing=len(records)-len(values), total=sum(values) if values else None)
        metrics[tier] = stats
    return metrics


@sdk._validated
def audit(policy, source, rules, evidence, *, expect_policy, expect_source, expect_rules, expect_evidence):
    policy, source, rules, evidence = map(sdk._object, (policy, source, rules, evidence))
    pins = dict(policy=expect_policy, source=expect_source, rules=expect_rules, evidence=expect_evidence)
    for pin, obj in zip(pins.values(), (policy, source, rules, evidence)):
        require(digest(obj) == pin, "Routing pin mismatch")
    _limits(rules)
    require(rules["policy_sha256"] == expect_policy and rules["source_sha256"] == expect_source,
            "Wrong routing population")
    fields(source, "schema as_of items")
    keys = source["items"]
    require(source["schema"] == "work-source/v1" and type(keys) is list and keys
            and all(ident(k) for k in keys) and len(set(keys)) == len(keys), "Invalid work list")
    fields(evidence, "schema rules_sha256 nonce executions checks dispatch calibration")
    require(evidence["schema"] == "routing-evidence/v1" and evidence["rules_sha256"] == expect_rules,
            "Wrong evidence batch")
    dispatch, runs = evidence["dispatch"], evidence["calibration"]
    require(type(dispatch) is dict and dispatch.keys() <= set(keys)
            and all(type(d) is dict for d in dispatch.values())
            and type(runs) is dict and runs.keys() <= rules["profiles"].keys(), "Unexpected records")
    outcome = sdk.outcome(policy, evidence["executions"], evidence["checks"], as_of=source["as_of"],
                          expect_policy=expect_policy, expect_checks=digest(evidence["checks"]))
    rows = outcome.report["receipts"]
    require(rows.keys() <= set(keys), "Unexpected policy items")
    plans = _plan(rules, keys, evidence["nonce"], rows, source["as_of"], policy["risks"])
    snapshot = timestamp(source["as_of"])
    admissions, profiles = {}, {}
    for row in rows.values():
        for g in row["contract"]["graders"]:
            require(profiles.setdefault(g["id"], g) == g, "Grader identity reused across versions")
    for key, plan in plans.items():
        if key not in rows:
            plan.update(decision=UNKNOWN, problems=["missing_policy"], closure="unresolved")
            continue
        row = rows[key]
        decision, problems, votes = _panel(row, plan, rules, dispatch.get(key), runs, admissions, snapshot)
        item = row["contract"]
        if RANK[LEVELS[item["goal"]["adapter"]]] < RANK[policy["risks"][item["risk"]]["level"]]:
            decision = UNKNOWN
            problems.append("insufficient_level")
        if decision != UNKNOWN:
            closure = "closed"
        elif snapshot >= timestamp(item["due"]):
            closure = "expired"
        elif "disagreement" in problems or "wrong_route" in problems:
            closure = "unresolved"
        else:
            closure = "pending"
        plan.update(decision=decision, problems=problems, votes=votes, closure=closure)
    totals = Counter(p["decision"] for p in plans.values())
    status = NO if totals[NO] or any(p["readback"] == NO for p in plans.values()) else (
        UNKNOWN if totals[UNKNOWN] else YES)
    sampled = [p for p in plans.values() if p["reason"] == "sampled"]
    workload = _workload(rows, plans)
    cost = [tier["cost_usd_micros"] for tier in workload.values()]
    closed = len(keys)-totals[UNKNOWN]
    per_closed = None
    if closed and not any(row["missing"] for row in cost):
        per_closed = str(Fraction(sum(row["total"] for row in cost if row["total"] is not None), closed))
    report = dict(schema="routing-report/v1", pins=pins, status=status, outcome_sha256=outcome.sha256,
                  plans=plans, admissions=admissions, counts=dict(totals), expected=len(keys),
                  coverage=str(Fraction(len(keys)-totals[UNKNOWN], len(keys))),
                  reasons=dict(Counter(p["reason"] for p in plans.values())),
                  workload=workload, cost_per_closure_usd_micros=per_closed,
                  sampled_completed=sum(p["decision"] != UNKNOWN for p in sampled),
                  assigned=len(dispatch),
                  sampled_unresolved=sum(p["decision"] == UNKNOWN for p in sampled),
                  disagreements=sum("disagreement" in p["problems"] for p in plans.values()),
                  closures=dict(Counter(p["closure"] for p in plans.values())),
                  unrouted=sorted(set(keys)-dispatch.keys()))
    report["sha256"] = digest(report)
    return sdk._result("routing", report)
