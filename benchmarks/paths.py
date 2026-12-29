"""Small local path timings. Run with python -m benchmarks.paths."""
import json
import platform
from statistics import median
from time import perf_counter_ns

from benchmarks.fault_matrix import ROOT, unreviewed
from examples import closure_demo, forecast_demo, outcome_demo
from trialgate import retrospective, sdk
from trialgate.core import canonical, digest
from trialgate.statistics import mean_delta_interval


def measurements():
    p, a, f = forecast_demo.generate()
    pt, at, ft = forecast_demo.temporal()
    o, e, c = outcome_demo.generate()
    cp, ce, cc = unreviewed()
    suite, runs = closure_demo.calibration()
    policy, targets, predictions = [(ROOT/name).read_text() for name in
                                    ("mae.json", "targets.csv", "predictions.csv")]
    pin = sdk.paired_pin(policy, targets)
    pairs = [dict(unit=f"u{i}", delta=str(i-8)) for i in range(16)]
    tasks = dict(
        paired=lambda: sdk.paired(policy, targets=targets, predictions=predictions, expect_policy=pin),
        forecast=lambda: sdk.forecast(p, a, f, expect_policy=digest(p)),
        temporal=lambda: sdk.forecast(pt, at, ft, expect_policy=digest(pt)),
        interval=lambda: mean_delta_interval(pairs),
        outcome=lambda: sdk.outcome(o, e, c, expect_policy=digest(o), expect_checks=digest(c)),
        closure=lambda: sdk.outcome(cp, ce, cc, expect_policy=digest(cp), expect_checks=digest(cc),
                                    as_of="2026-01-02T00:00:00Z"),
        calibration=lambda: sdk.calibrate(suite, runs, expect_suite=digest(suite),
                                           expect_runs=digest(runs)))
    report = tasks["closure"]().report
    tasks["serialize"] = lambda: canonical(report)
    for n, entities, gap in ((100, 10, 0), (1000, 10, 5), (1000, 1000, 0)):
        csv = "entity,period,actual,candidate,baseline_last\n"+"".join(
            f"e{i%entities},w{i//entities},2,{'' if gap and i%gap==0 else '1'},0\n"
            for i in range(n))
        tasks[f"history_{n}_{entities}_{gap}"] = lambda csv=csv: retrospective.audit(csv)
    for name, call in tasks.items():
        reference = call()
        times = []
        for _ in range(40):
            start = perf_counter_ns()
            result = call()
            times.append((perf_counter_ns()-start)/1e6)
            if result != reference:
                raise ValueError(f"Unstable output on {name}")
        yield name, [round(median(times), 3), round(sorted(times)[37], 3)]


if __name__ == "__main__":
    print(platform.system(), platform.python_version())
    print(json.dumps(dict(measurements())))
