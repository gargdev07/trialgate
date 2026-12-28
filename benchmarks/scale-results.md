# Scale and project results

The [protocol](scale-v1.md) fixes the comparisons, exclusions and controls.
These are maintainer-run tests with independent arithmetic checks.

## Household power

[Linux run](https://github.com/gargdev07/trialgate/actions/runs/52384375571)
on Ubuntu 24.04 with CPython 3.13.18. The UCI archive had 2,075,259
records. Initial history and missing values excluded 37,456. Both MAEs
in kW agreed to 12 places with a separate integer sum from the source
series at every size. Every prefix passed the predeclared comparison.

| Usable rows | Daily lag MAE | Previous row MAE | Seconds | Peak KiB |
|---:|---:|---:|---:|---:|
| 10,000 | 1.256945600000 | 0.253577200000 | 0.071 | 21,156 |
| 100,000 | 1.252737540000 | 0.143292720000 | 0.681 | 21,328 |
| 1,000,000 | 0.835550554000 | 0.089829884000 | 6.840 | 21,300 |
| 2,037,803 | 0.791679175072 | 0.083997952697 | 13.903 | 21,200 |

Full report SHA-256 is `36706f8abad53957dc404ce92df7f53a349b7306c6441ce9abe08db9e6e075a3`.
Run `python -m benchmarks.scale power.zip` on Linux with the original
[UCI download](https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip).
The script checks the archive digest. Wall time covers a single verification
in a fresh process per size after pin creation. Linux VmHWM includes the
interpreter. File caches may be warm. Preparation, reference calculation,
pin generation and startup time are excluded. The reference uses a
separate in-memory array. These overlapping prefixes represent one home,
one task and one unit. Results do not bound memory for many units, other
audit types or concurrent jobs. Lag positions assume source order.

## Disposable project integrations

Windows, Python 3.13.7, scikit-learn 1.10.0, NumPy 2.6.0 and SciPy 1.18.1.
Both the original and streaming scorers matched the independent decimal
calculation. The installed CLI produced the same stream digest and
returned `PASS` on both observed exports, `FAIL` for an extreme final
prediction and `ERROR` for a missing row.

| Project data | Rows | Holdout | Mean baseline MAE | Model MAE |
|---|---:|---:|---:|---:|
| MLflow wine quality | 4,898 | 1,225 | 0.668957477900 | 0.627876141016 |
| seaborn diamonds | 53,940 | 13,485 | 3047.345394111943 | 793.917905845709 |

Install this checkout and those dependencies into one fresh environment.
Clone the [pinned projects](scale-v1.md) into `runs/projects/wine` and
`runs/projects/diamonds` at the listed revisions. Run
`python -m benchmarks.projects runs/projects`. The harness verifies Git
blob IDs, writes plans, evidence and reports under temporary directories
inside each clone and removes those directories afterward. It fits new
models on the project data. It does not execute upstream training code,
modify upstream services or establish practitioner adoption. Random splits
can include correlated rows. No generalization claim follows.

Wine attribution follows the [MLflow example](https://github.com/mlflow/mlflow-example)
and [Cortez et al.](https://archive.ics.uci.edu/dataset/186/wine+quality).
Diamonds come from [seaborn-data](https://github.com/mwaskom/seaborn-data)
and [ggplot2](https://ggplot2.tidyverse.org/reference/diamonds.html).
No third-party data are bundled.
