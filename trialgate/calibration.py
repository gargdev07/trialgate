"""Paired comparisons of grader snapshots on a fixed labeled inventory."""
from collections import Counter
from fractions import Fraction

from .core import digest, ident, parse, require
from .outcomes import profile, sha

GOOD, BAD, ABSTAIN = "CONFIRMED", "REFUTED", "UNKNOWN"


def group_stats(labels, votes, truth):
    group = [key for key, case in labels.items() if case["truth"] == truth]
    wrong = sum(votes[k] not in (truth, ABSTAIN) for k in group)
    decided = sum(votes[k] != ABSTAIN for k in group)
    return dict(total=len(group), decided=decided, wrong=wrong, abstained=len(group)-decided,
                rate_all=str(Fraction(wrong, len(group))),
                rate_decided=str(Fraction(wrong, decided)) if decided else None)


def evaluate(run, labels, inventory):
    require(type(run) is dict and set(run) == {"grader", "inventory_sha256", "votes"}
            and run["inventory_sha256"] == inventory, "Wrong calibration inventory")
    profile(run["grader"], True)
    supplied = run["votes"]
    require(type(supplied) is dict and supplied.keys() <= labels.keys()
            and all(v in (GOOD, BAD, ABSTAIN) for v in supplied.values()), "Invalid grader votes")
    votes = {key: supplied.get(key, ABSTAIN) for key in labels}
    decided = sum(v != ABSTAIN for v in votes.values())
    return dict(grader=run["grader"], missing=sorted(labels.keys()-supplied.keys()),
                coverage=str(Fraction(decided, len(labels))), decisions=decided,
                false_acceptance=group_stats(labels, votes, BAD),
                false_rejection=group_stats(labels, votes, GOOD)), votes


def compare(labels, before, after):
    transitions = Counter()
    regressions, recoveries, conflicts, changed = [], [], [], []
    for key in sorted(labels):
        old, new = before[key], after[key]
        transitions[old + "/" + new] += 1
        if old == new:
            continue
        changed.append(key)
        if ABSTAIN not in (old, new):
            conflicts.append(key)
        if old == labels[key]["truth"]:
            regressions.append(key)
        if new == labels[key]["truth"]:
            recoveries.append(key)
    joint = sum(ABSTAIN not in (before[k], after[k]) for k in labels)
    return dict(transitions=dict(transitions), changed=changed, conflicts=conflicts,
                both_decided=joint, regressions=regressions, recoveries=recoveries,
                disagreement_rate=str(Fraction(len(conflicts), joint)) if joint else None)


def assess(suite_text, runs_text, *, expect_suite, expect_runs):
    suite, runs = parse(suite_text), parse(runs_text)
    require(digest(suite) == expect_suite and digest(runs) == expect_runs, "Calibration digest mismatch")
    require(type(suite) is dict and set(suite) == {"schema", "cases"}
            and suite["schema"] == "calibration/v1", "Invalid calibration suite")
    labels = suite["cases"]
    require(type(labels) is dict and labels, "Expected labeled cases")
    for key, case in labels.items():
        require(ident(key) and type(case) is dict and set(case) == {"truth", "sha256"}
                and case["truth"] in (GOOD, BAD) and sha(case["sha256"]), "Invalid calibration case")
    require({case["truth"] for case in labels.values()} == {GOOD, BAD}, "Both classes required")
    hashes = {key: case["sha256"] for key, case in labels.items()}
    require(len(set(hashes.values())) == len(labels), "Repeated calibration input")
    require(type(runs) is dict and set(runs) in ({"current"}, {"current", "reference"}),
            "Expected current and optional reference runs")
    inventory = digest(hashes)
    current, votes = evaluate(runs["current"], labels, inventory)
    report = dict(schema="calibration-report/v1", suite_sha256=expect_suite, runs_sha256=expect_runs,
                  inventory_sha256=inventory, total=len(labels), current=current)
    if "reference" in runs:
        report["reference"], old = evaluate(runs["reference"], labels, inventory)
        report["drift"] = compare(labels, old, votes)
        previous = report["reference"]["grader"]
        report["drift"]["profile_changes"] = sorted(
            field for field, value in current["grader"].items() if previous[field] != value
        )
    errors = current["false_rejection"]["wrong"] + current["false_acceptance"]["wrong"]
    report["status"] = "ERRORS" if errors else "INCOMPLETE" if ABSTAIN in votes.values() else "MATCH"
    report["sha256"] = digest(report)
    return report
