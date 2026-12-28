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
Run `python -m benchmarks.scale power.zip` on Linux or Windows with the original
[UCI download](https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip).
The script checks the archive digest. Wall time covers a single verification
in a fresh process per size after pin creation. Linux VmHWM includes the
interpreter. File caches may be warm. Preparation, reference calculation,
pin generation and startup time are excluded. The reference uses a
separate in-memory array. These overlapping prefixes represent one home,
one task and one unit. Results do not bound memory for many units, other
audit types or concurrent jobs. Lag positions assume source order.

A [second Linux run](https://github.com/gargdev07/trialgate/actions/runs/52385769092)
reproduced the full digest in 12.031 seconds at 21,304 KiB. A Windows
CPython 3.13.7 run reproduced all four digests. Full verification there
took 13.025 seconds with 22,404 KiB peak working set. Windows and Linux
measure resident memory differently. The script checks the full digest
in addition to the independent comparison.

## Service checks

The [service run](https://github.com/gargdev07/trialgate/actions/runs/52385361108)
started GitLab CE 19.7.0 and a separate runner on an ephemeral Docker
network. A private fixture project received two commits. The API returned
a passing pipeline and a failed pipeline after deliberate prediction
degradation. GitLab parsed one matching JUnit case in each. The initial
external readiness check timed out. Probing from container localhost
respects the [monitoring allowlist](https://docs.gitlab.com/administration/monitoring/health_check/).
These results cover a self-managed instance. GitLab.com, persistent
upgrades and organization-specific policies remain untested.

A separate job used MLflow 3.19.0 over HTTP, restarted the server with its
SQLite database intact and verified the four TrialGate tags per finished
run via the REST API for both PASS and FAIL. This tests a server boundary
and restart persistence on loopback. It leaves authenticated remote
hosting, TLS, concurrency and multi-tenant isolation untested.

A [live GitHub pull request](https://github.com/gargdev07/trialgate/actions/runs/52385819642)
exercised the action, job summaries, tests and isolated installs across
12 OS/Python combinations. See the [release checklist](../docs/reliability.md)
and [independent review protocol](../docs/review.md). No external adoption
is claimed.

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
