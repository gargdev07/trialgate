# SDK, CI and tracker validation

The [study plan](integration-v1.md) was committed locally in `e10b4f0`
before scoring. [Frozen outputs](integration-v1.json) include policy and
native report digests. The [runner](integrations.py) uses public datasets
with fitted scikit-learn regressors and an explicit local MLflow client.

| Holdout | Rows | Constant mean MAE | Tree mean MAE | Constant maximum MAE | Tree maximum MAE | Gate |
|---|---:|---:|---:|---:|---:|---|
| [Diabetes](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_diabetes.html) | 112 | 68.57 | 52.52 | 72.62 | 69.59 | PASS |
| [Daily rentals](forecast-results.md) | 366 | 2462.54 | 1390.86 | 3495.73 | 1820.29 | PASS |

Each statistic summarizes **four chunk MAEs** with equal weight per
chunk. The underlying datasets and units differ. Do not compare error
magnitudes between rows. Both models used only the fitting partition
for training. Predictions were joined to a separate answer key by ID.
This does not verify how an external producer orders feature rows.

A separate Decimal calculation using the original labels and fresh calls
to each model agreed on all 16 per-arm, per-chunk errors at 12 places.
Python and the CI subprocess agreed on the native digests and decisions.
MLflow returned the four intended summary tags for each run. All six
negative controls exited 3. Those cases exercised a missing prediction,
a changed target inventory and an altered plan for each dataset.
The test harness supplies local pins. A real release needs an independent
trust channel.

A [separate consumer check](check_integrations.py) validates emitted
JSON against the published schema, recomputes the summary digest without
the SDK and reads JUnit counts with junitparser. It exercises an actual
failed comparison, an incomplete score export and a plan pin mismatch.

## Performance sample

Windows, CPython 3.13.7. Three runs per size, with Python allocation
tracing enabled throughout each measured call. Times include rebuilding
the target-bound paired decision and serializing its SDK snapshot.

| Rows | Median wall seconds | Largest traced peak in bytes |
|---:|---:|---:|
| 100 | 0.806 | 182,807 |
| 1,000 | 2.152 | 354,716 |
| 10,000 | 26.623 | 3,003,201 |

These are single-machine observations. Tracing adds overhead and excludes
some native memory. Background work, hardware and environment affect
timing. The study does not establish a throughput guarantee or test
streaming, concurrency or large model inference.

## Reproduce

Use an isolated Python 3.13 environment. Install `scikit-learn==1.10.0`,
`numpy==2.6.0`, `scipy==1.18.1` and `mlflow-skinny==3.19.0`.
Download the [pinned UCI archive](forecast-v1.md) as described in the
[daily rental study](forecast-results.md#reproduce). Keep the ZIP at
`runs/bike.zip`. From the checkout run
`python -m benchmarks.integrations runs/bike.zip --check`.
Add `--scale` to repeat the timing sample. Timing is excluded from equality
checks. Inspect differences before changing any frozen results.

For the consumer check, install `jsonschema==4.26.0` and
`junitparser==5.0.3` and run `python -m benchmarks.check_integrations`.
The nested CLI intentionally reports failures during this check.

Use the pinned software versions for exact reproduction. Other versions
can alter tree splits or output serialization. The runner uses a temporary
local file store with the legacy store opt-in and disables MLflow
telemetry. It does not exercise a remote tracking server. The controlled
experiments use real libraries and data. They measure integration behavior,
not clinical validity, production reliability or independent user adoption.
