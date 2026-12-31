"""Synthetic observations for process and memory failures."""
from trialgate.core import digest


def example(kind):
    if kind == "memory":
        data = [("storage", "v2"), ("retrieval", "v2"), ("prompt", "v2"), ("answer", "blue")]
    elif kind == "analysis":
        data = [("metric", "distinct_accounts"), ("filter", "active"),
                ("aggregation", "count_distinct"), ("result", 17)]
    else:
        raise ValueError("Unknown example")
    policy = dict(schema="stages/v1", run="synthetic-1", executor="worker", observer="observer",
                  input_sha256=digest(["input", kind]),
                  stages=[dict(name=k, expected_sha256=digest(v)) for k, v in data])
    trace = dict(schema="stage-trace/v1", policy_sha256=digest(policy), run=policy["run"],
                 input_sha256=policy["input_sha256"], observer=policy["observer"], events={
                     k: dict(at=f"2026-01-01T00:00:0{i}Z", observed_sha256=digest(v))
                     for i, (k, v) in enumerate(data)})
    return policy, trace
