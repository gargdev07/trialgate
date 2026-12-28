"""Generate synthetic independent observations for demonstration only."""
import argparse
import json
from pathlib import Path

from trialgate.core import digest
from trialgate.outcomes import binding


def generate():
    actor = dict(id="builder", family="demo", model_version="1")
    grader = dict(id="monitor", method="readback", version="1", family=None, model_version=None)
    goal = dict(adapter="state", subject="orders/42", expected={"shipped": True})
    task = dict(claim="Order 42 was marked shipped", goal=goal, executor=actor, graders=[grader])
    policy = dict(schema="outcome/v1", items={"order": task})
    run = dict(run="job-1", executor=actor, executed="2026-01-01T12:00:00Z",
               artifact_sha256=digest({"request": "ship", "id": 42}))
    check = dict(grader=grader, verified="2026-01-01T12:01:00Z", binding=binding(policy, "order", run),
                 observation=dict(subject=goal["subject"], data={"shipped": True}),
                 cost_usd_micros=100, latency_ms=55)
    return policy, {"order": run}, {"order": {"monitor": check}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    for name, data in zip(("policy", "executions", "checks"), generate()):
        (args.folder / (name + ".json")).write_text(json.dumps(data, indent=2), encoding="utf8")
        print(name, digest(data))
