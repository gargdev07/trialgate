"""Offline parity checks for a fresh state-update adapter and a pinned reference trace."""
from math import isfinite

from trialgate.core import digest, require
from trialgate.outcomes import sha


def _finite(x):
    return type(x) in (int, float) and isfinite(x)


def check(factory, plan, trace, *, expect_plan, expect_trace):
    """Compare every feature in order. Supply an independent reference outside the adapter."""
    require(digest(plan) == expect_plan and digest(trace) == expect_trace, "Adapter pin mismatch")
    require(type(plan) is dict and set(plan) == {"schema", "seed", "artifact_sha256", "inputs",
                                               "width", "atol", "rtol"}
            and plan["schema"] == "adapter/v1" and sha(plan["artifact_sha256"])
            and type(plan["seed"]) is int and type(plan["width"]) is int and plan["width"] > 0
            and all(_finite(plan[k]) and 0 <= plan[k] < 1 for k in ("atol", "rtol"))
            and type(plan["inputs"]) is list and plan["inputs"] and all(map(_finite, plan["inputs"])),
            "Invalid adapter plan")
    require(type(trace) is dict and set(trace) == {"plan_sha256", "states"}
            and trace["plan_sha256"] == expect_plan and type(trace["states"]) is list
            and len(trace["states"]) == len(plan["inputs"]), "Invalid reference trace")
    step = factory(plan["seed"])
    maximum = mismatches = 0
    first = None
    for i, (x, expected) in enumerate(zip(plan["inputs"], trace["states"])):
        actual = tuple(step(x))
        require(type(expected) is list and len(actual) == len(expected) == plan["width"]
                and all(map(_finite, actual)) and all(map(_finite, expected)), "Invalid feature state")
        for j, (a, b) in enumerate(zip(actual, expected)):
            error = abs(a-b)
            require(isfinite(error), "Nonfinite difference")
            maximum = max(maximum, error)
            if error > plan["atol"] + plan["rtol"]*abs(b):
                mismatches += 1
                if first is None:
                    first = dict(step=i, feature=j, expected=b, actual=a)
    return dict(eligible=False, plan_sha256=expect_plan, trace_sha256=expect_trace,
                status="MISMATCH" if mismatches else "MATCH", mismatches=mismatches,
                first=first, max_absolute_error=maximum, compared=len(plan["inputs"])*plan["width"])
