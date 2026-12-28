"""Snapshot closure and workload accounting over the complete declared inventory."""
from collections import Counter
from fractions import Fraction

from .core import ident, require
from .forecast import timestamp
from .outcomes import LEVELS, valid_time

RANK = {"code_checked": 1, "runtime_checked": 2, "externally_checked": 3}


def validate(policy, as_of):
    snapshot = timestamp(as_of)
    tiers = policy["risks"]
    require(type(tiers) is dict and tiers, "Declare risk requirements")
    for name, tier in tiers.items():
        require(ident(name) and type(tier) is dict and set(tier) == {"min_graders", "level"}
                and type(tier["min_graders"]) is int and tier["min_graders"] >= 0
                and tier["level"] in tuple(RANK), "Invalid risk requirements")
    for item in policy["items"].values():
        require(type(item) is dict and ident(item.get("risk")) and item["risk"] in tiers,
                "Unknown risk tier")
        require(timestamp(item.get("opened")) <= snapshot and
                timestamp(item["opened"]) < timestamp(item.get("due")), "Invalid work schedule")
    return snapshot


def close(receipt, tier, snapshot):
    item = receipt["contract"]
    due, opened = timestamp(item["due"]), timestamp(item["opened"])
    reasons = receipt["unresolved"]
    reviews = receipt["reviews"]
    if not reviews:
        reasons.append("unassigned")
    if len(reviews) < tier["min_graders"]:
        reasons.append("insufficient_graders")
    families = [g["family"] for g in item["graders"] if g["family"]]
    if len(families) != len(set(families)):
        reasons.append("shared_grader_family")
    if RANK[LEVELS[item["goal"]["adapter"]]] < RANK[tier["level"]]:
        reasons.append("insufficient_level")
    executed = valid_time(receipt["execution"].get("executed"))
    if executed and not opened <= executed <= snapshot:
        reasons.append("execution_outside_snapshot")
    for review in reviews.values():
        verified = valid_time(review["check"].get("verified"))
        if verified and verified > snapshot:
            reasons.append("future_review")
        elif verified and verified > due:
            reasons.append("late_review")
    if reasons:
        receipt.update(decision="UNKNOWN", level="declared", unresolved=sorted(set(reasons)))
    if receipt["decision"] != "UNKNOWN":
        status = "closed"
    elif snapshot >= due:
        status = "expired"
    elif not reviews and not tier["min_graders"]:
        status = "unassigned"
    elif not reviews or any(not r["check"] for r in reviews.values()):
        status = "pending"
    else:
        status = "unresolved"
    receipt["closure"] = status


def summarize(rows):
    total = len(rows)
    outcomes = Counter(r["decision"] for r in rows)
    statuses = Counter(r["closure"] for r in rows)
    levels = Counter(r["level"] for r in rows)
    checks = [v["check"] for r in rows for v in r["reviews"].values() if v["check"]]
    result = dict(total=total, assigned=sum(bool(r["reviews"]) for r in rows),
                  submitted_checks=len(checks), outcomes=dict(outcomes), closure=dict(statuses),
                  levels=dict(levels), coverage=str(Fraction(statuses["closed"], total)),
                  disagreements=sum("grader_disagreement" in r["unresolved"] for r in rows))
    for field in ("latency_ms", "cost_usd_micros"):
        samples = [c[field] for c in checks if c.get(field) is not None]
        result[field] = dict(measured=len(samples), missing=len(checks)-len(samples),
                             total=sum(samples) if samples else None,
                             mean=str(Fraction(sum(samples), len(samples))) if samples else None)
    return result


def apply(report, policy, as_of):
    snapshot = validate(policy, as_of)
    rows = list(report["receipts"].values())
    groups = {}
    for row in rows:
        risk = row["contract"]["risk"]
        close(row, policy["risks"][risk], snapshot)
        groups.setdefault(risk, []).append(row)
    report.update(schema="outcome-report/v2", as_of=as_of, summary=summarize(rows),
                  by_risk={tier: summarize(group) for tier, group in groups.items()})
