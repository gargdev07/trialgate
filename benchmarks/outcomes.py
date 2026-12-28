"""Pinned public agent records and external CI observations. No patch execution."""
import argparse
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from trialgate import calibration, outcomes
from trialgate.core import digest, require

DATA = "a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd"
RESULTS = "26971f1a55d711fd7c5f585443ce6945ff612f7ced94b3bca70268d2d030f65a"
JOBS = "4f351cf0bfd88bb18fbe9daacd6af7cbd6feb4eaae0ce8411e28227e0517fa2a"
RUN = "a888b2f64dc82fc92b79cf3bec40aae5d4c0e5d236147f7a7b463e5e7511784c"
HEAD = "2820ff30d5ba94c851d4155e1aaf9375ca5cd7ba"
YES, NO, UNKNOWN = "CONFIRMED", "REFUTED", "UNKNOWN"


def review(p, runs, checks, as_of=None):
    return outcomes.assess(*map(json.dumps, (p, runs, checks)), expect_policy=digest(p),
                           expect_checks=digest(checks), as_of=as_of)


def agent_records(folder):
    import duckdb

    path = folder / "test.parquet"
    raw = (folder / "results.json").read_bytes()
    require(sha256(raw).hexdigest() == RESULTS and sha256(path.read_bytes()).hexdigest() == DATA,
            "Source revision mismatch")
    tasks = duckdb.connect().execute("SELECT instance_id FROM read_parquet(?) ORDER BY instance_id",
                                     [str(path)]).fetchall()
    ids = [row[0] for row in tasks]
    require(len(ids) == len(set(ids)) == 500, "Invalid official inventory")
    records = json.loads(raw)
    sets = {key: set(values) for key, values in records.items()}
    require(all(keys <= set(ids) for keys in sets.values()), "Out-of-scope task")
    generated, empty, truth = sets["generated"], sets["no_generation"], sets["resolved"]
    conflict = generated & empty
    absent = set(ids) - generated - empty
    errors = set().union(*(sets[k] for k in ("install_fail", "reset_failed", "test_errored", "test_timeout")))
    uncertain = conflict | absent | errors
    cases = {k: dict(truth=YES if k in truth else NO, sha256=digest([DATA, k])) for k in ids}
    inventory = digest({k: v["sha256"] for k, v in cases.items()})
    suite = dict(schema="calibration/v1", cases=cases)
    snapshots = {}
    for slot, proxy in (("reference", "generated"), ("current", "applied")):
        grader = dict(id="proxy", method=proxy, version="1", family=None, model_version=None)
        votes = {k: UNKNOWN if k in uncertain else YES if k in sets[proxy] else NO for k in ids}
        snapshots[slot] = dict(grader=grader, votes=votes, inventory_sha256=inventory)
    result = calibration.assess(json.dumps(suite), json.dumps(snapshots),
                                expect_suite=digest(suite), expect_runs=digest(snapshots))
    for slot, proxy in (("reference", "generated"), ("current", "applied")):
        accepted = sets[proxy] - uncertain
        require(result[slot]["false_acceptance"]["wrong"] == len(accepted-truth)
                and result[slot]["false_rejection"]["wrong"] == len(truth-uncertain-accepted)
                and result[slot]["decisions"] == len(ids)-len(uncertain), "Proxy discrepancy")
    require(len(result["drift"]["conflicts"]) == len((generated ^ sets["applied"]) - uncertain),
            "Disagreement discrepancy")

    # Model missing execution and review evidence separately. Dates are synthetic.
    actor = dict(id="archive", family=None, model_version=None)
    grader = dict(id="reader", family=None, model_version=None, method="membership", version="1")
    p = dict(schema="outcome/v2", risks={"audit": dict(level="externally_checked", min_graders=1)}, items={})
    runs, checks = {}, {}
    for key in ids:
        goal = dict(adapter="state", subject=key, expected={"listed": True})
        p["items"][key] = dict(claim="Listed as resolved", executor=actor, goal=goal, graders=[grader],
                               opened="2026-01-01T00:00:00Z", due="2026-01-02T00:00:00Z", risk="audit")
    pin = digest(p)
    for key in sorted(generated - uncertain):
        runs[key] = dict(run=key, executor=actor, artifact_sha256=digest([RESULTS, key]),
                         executed="2026-01-01T01:00:00Z")
        checks[key] = dict(reader=dict(grader=grader, verified="2026-01-01T02:00:00Z",
                                       binding=digest(dict(policy_sha256=pin, item=key, execution=runs[key])),
                                       observation=dict(subject=key, data={"listed": key in truth})))
    early = review(p, runs, checks, "2026-01-01T12:00:00Z")["summary"]
    late = review(p, runs, checks, "2026-01-02T00:00:00Z")["summary"]
    eligible = generated - uncertain
    require(early["closure"]["pending"] == late["closure"]["expired"] == len(ids)-len(eligible)
            and late["outcomes"][YES] == len(eligible & truth)
            and late["outcomes"][NO] == len(eligible - truth), "Closure discrepancy")
    return dict(total=len(ids), conflicts=len(conflict), absent=len(absent), errors=len(errors),
                reference=result["reference"], current=result["current"],
                transitions=result["drift"]["transitions"], early=early, late=late)


def ci_jobs(folder):
    jobs = sorted(json.loads((folder/"jobs.json").read_bytes()), key=lambda j: j["id"])
    run = json.loads((folder/"run.json").read_bytes())
    require(digest(jobs) == JOBS and digest(run) == RUN and run["head_sha"] == HEAD, "CI evidence mismatch")
    names = {f"verify ({os}-latest, 3.{minor})" for os in ("ubuntu", "windows") for minor in range(10, 16)}
    require(len(jobs) == len(names) and {job["name"] for job in jobs} == names, "CI matrix mismatch")
    actor = dict(id="release-agent", family="codex", model_version="unrecorded")
    grader = dict(id="github-actions", family=None, model_version=None, method="jobs-api", version="1")
    p = dict(schema="outcome/v1", items={})
    runs, checks = {}, {}
    for job in jobs:
        key = str(job["id"])
        goal = dict(adapter="state", subject=key, expected=dict(name=job["name"], head_sha=HEAD,
                                                                status="completed", conclusion="success"))
        p["items"][key] = dict(claim="CI passed for the published revision", goal=goal,
                               executor=actor, graders=[grader])
        runs[key] = dict(run=HEAD, executor=actor, executed=run["run_started_at"], artifact_sha256=digest(HEAD))
    for job in jobs:
        key = str(job["id"])
        record = dict(grader=grader, verified=job["completed_at"], binding=outcomes.binding(p, key, runs[key]),
                      observation=dict(subject=key, data=job))
        checks[key] = {grader["id"]: record}
    report = review(p, runs, checks)
    require(run["conclusion"] == "success" and report["status"] == YES, "Run summary mismatch")
    for key in checks:
        for fault in ("target", "status", "binding"):
            edited = deepcopy(checks)
            entry = edited[key][grader["id"]]
            if fault == "target":
                entry["observation"]["subject"] = "another"
            elif fault == "status":
                entry["observation"]["data"]["conclusion"] = "failure"
            else:
                entry["binding"] = "0"*64
            expected = NO if fault == "status" else UNKNOWN
            require(review(p, runs, edited)["receipts"][key]["decision"] == expected, fault)
    return dict(confirmed=len(jobs), controlled_mutations=3*len(jobs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = dict(archive=agent_records(args.folder), github=ci_jobs(args.folder))
    if args.check:
        require(results == json.loads(Path(__file__).with_name("outcomes-v1.json").read_text()), "Study drift")
        print("Matched archive, calibration and GitHub controls")
    else:
        print(json.dumps(results, indent=2, sort_keys=True))
