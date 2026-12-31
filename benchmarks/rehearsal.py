"""Synthetic fixed-pair rehearsal. Receipts simulate clocks and cannot prove live use."""
from datetime import datetime, timedelta
from math import cos, sin

from benchmarks.forward import EchoState, SparseESN, run
from benchmarks.sealed import BASELINES, audit
from trialgate.core import digest, require


def rehearse(factory=EchoState, *, mode, artifact, comparator=SparseESN):
    """Exercise the complete hourly grid without opening any held-out observation."""
    start, washout, count = 1440, 24, 2160
    values = [20 + sin(i/3) + cos(i/17) for i in range(start+washout+count)]
    result = run(values, start=start, washout=washout, season=24, candidate_factory=factory,
                 seed=0, mode=mode, reference_factory=comparator, capture=True)
    states = result["scoring_states"]
    require(len(states) == count+1, "Missing checkpoint")

    def hour(i):
        return (datetime(2000, 1, 1) + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ")

    first = result["first"]
    manifest = dict(frozen_at=hour(start-1), prefix_end=hour(start-1), washout=washout,
                    prefix_sha256=result["prefix_sha256"], mode=mode, artifact_sha256=artifact,
                    initial_state_sha256=states[0], settings_sha256=digest(dict(
                        synthetic=True, reference=comparator.__name__, seed=0,
                        boundary=result["boundary_sha256"], width=128, season=24)))
    times = [hour(t) for t in range(first, len(values))]
    plan = dict(schema="fixed-comparison/v1", timestamps=times, seeds=["fixed"],
                candidate="candidate", reference="esn", baselines=BASELINES, margin=0.05,
                block=72, min_blocks=20, seed=20261230, mode=mode,
                manifest_sha256=digest(manifest), horizon_seconds=3600)
    plan_pin = digest(plan)
    rows = [dict(target=t, issued=hour(first+i-1), sealed=hour(first+i-1), available=t,
                 features_available=hour(first+i-1), before=states[i], after=states[i+1],
                 values={k: v[i] for k, v in result["predictions"].items()}, plan_sha256=plan_pin)
            for i, t in enumerate(times)]
    actuals = dict(zip(times, values[first:]))
    report = audit(plan, manifest, rows, actuals, expect_plan=plan_pin,
                   expect_actuals=digest(actuals), expect_receipts=digest(rows))
    return dict(synthetic=True, eligible=False, mode=mode, hours=len(times),
                arms=report["independent_scores"], draws=report["comparison"]["draws"],
                receipts_sha256=report["receipts_sha256"])


if __name__ == "__main__":
    for condition in ("cold", "persistent"):
        print(rehearse(mode=condition, artifact=digest("synthetic-cyclic")))
