"""Synthetic batch with one mandatory panel, two routine items and one escalation."""
import json
import sys
from copy import deepcopy
from pathlib import Path

from examples.closure_demo import timed
from trialgate import outcomes, routing
from trialgate.core import digest


def fixture(rate=5000):
    original, runs, observations = timed()
    monitor = original["items"]["order"]["graders"][0]
    panel = [dict(id=k, method="review", version="1", model_version="1", family=k)
             for k in ("a", "b")]
    policy = dict(schema="outcome/v2", items={}, risks={
        k: dict(min_graders=2, level="externally_checked") for k in ("high", "routine")})
    for key in ("priority", "first", "second", "missing"):
        high = key == "priority"
        item = deepcopy(original["items"]["order"])
        item["goal"]["subject"] = "orders/"+key
        item.update(risk="high" if high else "routine", claim=key+" shipped",
                    graders=deepcopy(panel if high else [monitor, *panel]))
        policy["items"][key] = item
    source = dict(schema="work-source/v1", items=list(policy["items"]), as_of="2026-01-01T12:30:00Z")
    nonce = digest("fixture only")
    controls = {k: dict(input_sha256=digest(k), expected=k) for k in routing.LABELS}
    config = digest("synthetic configuration")
    rules = dict(schema="routing/v1", source_sha256=digest(source), policy_sha256=digest(policy),
                 controls=controls, profiles={g["id"]: routing.profile_pin(g, config) for g in panel},
                 commitment=digest(nonce), rate_bps=rate,
                 limits=dict(min_cases=1, max_false_accept=0, max_false_reject=0,
                             min_decided=10000, min_abstain=10000))
    evidence = dict(schema="routing-evidence/v1", rules_sha256=digest(rules), nonce=nonce,
                    dispatch={}, checks={}, executions={}, calibration={})
    for g in panel:
        evidence["calibration"][g["id"]] = dict(
            profile_sha256=rules["profiles"][g["id"]], config_sha256=config,
            controls_sha256=digest(controls), votes={k: k for k in controls},
            checked="2026-01-01T10:00:00Z", expires="2026-01-02T00:00:00Z")
    data = dict(policy=policy, source=source, rules=rules, evidence=evidence)
    for key, item in policy["items"].items():
        run = dict(runs["order"], run=key, artifact_sha256=digest(key))
        evidence["executions"][key] = run
        checks = evidence["checks"][key] = {}
        for g in item["graders"]:
            if key == "missing" and g == monitor:
                continue
            record = deepcopy(observations["order"]["monitor"])
            record["observation"]["subject"] = item["goal"]["subject"]
            record.update(binding=outcomes.binding(policy, key, run), grader=g)
            if g != monitor:
                record.update(config_sha256=config, verified="2026-01-01T12:04:00Z")
            checks[g["id"]] = record
    for key, plan in audit(data).report["plans"].items():
        cheap = plan["reason"] == "readback"
        if cheap:
            checks = evidence["checks"][key]
            evidence["checks"][key] = {"monitor": checks["monitor"]}
        evidence["dispatch"][key] = dict(tier="readback" if cheap else "panel",
                                         assigned="2026-01-01T12:00:00Z" if cheap else "2026-01-01T12:02:00Z")
    return data


def audit(data):
    return routing.audit(**data, **{"expect_"+k: digest(v) for k, v in data.items()})


def write(folder):
    folder.mkdir(parents=True)
    data = fixture()
    check = dict(kind="routing", inputs={k: k+".json" for k in data},
                 pins={k: digest(v) for k, v in data.items()})
    plan = dict(schema="ci/v1", checks={"review": check})
    for name, value in dict(data, plan=plan).items():
        (folder/(name+".json")).write_text(json.dumps(value, indent=2), encoding="utf8")
    print("Synthetic plan", digest(plan))


if __name__ == "__main__":
    write(Path(sys.argv[1]))
