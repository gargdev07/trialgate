"""Offline closure and calibration controls."""
import argparse
import json
from copy import deepcopy
from pathlib import Path

from examples.outcome_demo import generate
from trialgate.core import digest
from trialgate.outcomes import binding


def timed():
    policy, executions, checks = generate()
    item = policy["items"]["order"]
    item.update(risk="high", opened="2026-01-01T11:00:00Z", due="2026-01-01T13:00:00Z")
    policy.update(schema="outcome/v2", risks={"high": dict(min_graders=1, level="externally_checked")})
    other = deepcopy(item)
    other["claim"] = "Order 43 was marked shipped"
    other["goal"]["subject"] = "orders/43"
    policy["items"]["second"] = other
    checks["order"]["monitor"]["binding"] = binding(policy, "order", executions["order"])
    return policy, executions, checks


def calibration():
    suite = dict(schema="calibration/v1", cases={})
    for name, value in (("good", True), ("bad", False), ("absent", None)):
        suite["cases"][name] = dict(sha256=digest({"shipped": value}),
                                    truth="CONFIRMED" if value else "REFUTED")
    inventory = digest({k: v["sha256"] for k, v in suite["cases"].items()})
    grader = dict(id="checker", family=None, model_version=None, version="1", method="flag")
    old = dict(grader=grader, inventory_sha256=inventory,
               votes=dict(good="CONFIRMED", bad="CONFIRMED", absent="UNKNOWN"))
    new = dict(grader=dict(grader, version="2"), inventory_sha256=inventory,
               votes=dict(good="CONFIRMED", bad="REFUTED", absent="REFUTED"))
    return suite, dict(reference=old, current=new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    names = ("policy", "executions", "checks", "suite", "runs")
    for name, obj in zip(names, timed()+calibration()):
        (args.folder / (name+".json")).write_text(json.dumps(obj, indent=2), encoding="utf8")
        print(name, digest(obj))
