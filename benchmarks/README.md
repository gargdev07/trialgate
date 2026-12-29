# Benchmark guide

| Study | Evidence |
|---|---|
| [RC2 follow-up](acceptance.md) | PostgreSQL promotion, proxy loss, source controls, fault rates and local path timings |
| [RC2 endurance and recovery](resilience-results.md) | Two-hour workloads and authenticated tracking during VM loss |
| [RC2 engineering audit](rc2-results.md) | Correctness controls, multi-host replay, performance and remaining risks |
| [1.0 candidate](production-results.md) | Concurrent taxi audits, decision controls and service recovery |
| [Scale and project checks](scale-results.md) | Sorted files, independent scores and disposable installations |
| [SDK and CI integrations](integration-results.md) | scikit-learn, MLflow, holdout errors and scaling |
| [Agent verification](outcome-results.md) | Archived tasks, review coverage, grading errors and observed CI outcomes |
| [Forecast audits](forecast-results.md) | Daily demand, mandatory baselines and simulated timing faults |
| [Inference paths](numeric-results.md) | Raw tensors, masked attention and hardware limitations |
| [Probability probes](probe-results.md) | Matched comparisons, class metrics and vector distances |
| [Joint screening](joint-results.md) | Interactions and model sensitivity |
| [Feature screening](feature-results.md) | Multiple tests and varying outcomes |
| [Grouped inference](group-results.md) | Repeated observations |
| [Metadata inference](metadata-results.md) | Single-field permutation tests |
| [Classification splits](#classification-splits) | Stress, overlap and near duplicates |

## Classification splits

This benchmark evaluates individual diagnostic signals on public data with
controlled interventions. It does not estimate real-world leakage prevalence,
validate a production release or reproduce any private study.

## Reproduce

From the repository root with Python 3.10 or newer, run
`python -m benchmarks.validate --download --check`. The explicit download
flag fetches two public files into the ignored directory `runs/validation/`.
Alternatively place the pinned files there and run
`python -m benchmarks.validate --check` offline. SHA-256 values in
[validate.py](validate.py) are verified before parsing. Omit `--check`
to print the full results. No third-party packages are required.

Data source: [scikit-learn dataset files at the pinned revision](https://github.com/scikit-learn/scikit-learn/tree/f159b78dc59f250cdde8fe391a21f0bc871960ad/sklearn/datasets/data).
The benchmark uses iris.csv and digits.csv.gz. No data files are distributed here.
See the [Iris](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_iris.html)
and [Digits](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html)
dataset descriptions.

## Method

For each dataset and seed, hash the seed byte and input bytes to allocate
approximately one quarter to testing. Identical vectors stay together.
Iris feature values are encoded in tenths. Digits uses 64 pixel intensities.
Fit a nearest-centroid classifier with squared Euclidean distance on training
examples only. All positions have equal weight. Repeat with seeds 0 through
9 for initial analysis and 10 through 19 for follow-up. The datasets recur
across splits, so these are repeated measurements on two populations.

Controls use identical predictions in both columns, unique placeholder
entities and groups, random-looking deterministic subgroups and metadata
assigned independently of labels. The latter fields are synthetic. These
experiments do not validate subject-level identity. Policies use
[the example limits](../examples/diagnostics.json) with the stress name set
per intervention. No thresholds were tuned to the follow-up results.

## Follow-up results

| Model input | Mean original accuracy | Mean stressed accuracy | Stress alerts |
|---|---:|---:|---:|
| Digits, half resolution then restore shape | 89.49% | 69.37% | 10/10 |
| Iris, replace both petal measurements with zero | 94.64% | 32.86% | 10/10 |

Means weight each split equally. Masking is a severe artificial input
change. These drops describe this classifier and chosen perturbations.

| Signal on 20 follow-up splits | Interventions flagged | Missed | Untouched controls flagged |
|---|---:|---:|---:|
| Exact training digest copied to a test row | 20 | 0 | 0 |
| Single byte increment, hash check alone | 0 | 20 | 0 |
| Single byte increment, optional vector check | 20 | 0 | 8 |
| Metadata assigned the label for every row | 20 | 0 | 1 |
| Metadata assigned the label with 15% probability | 2 | 18 | 1 |
| Overall accuracy drop above 10 percentage points | 20 | 0 | 0 |

Each row counts its own signal. Controls are reused across interventions.
The digest tests mutate a test record using a training vector, leaving model
outputs unchanged to isolate the data check. The vector check counts a hit
only on the injected test ID. On untouched data it found 15 naturally adjacent
test records out of 362 Iris test appearances and 0 of 4,580 Digits appearances.
Repeated appearances can represent the same original record. Adjacency alone
cannot establish copying.

The weak proxy is a sensitivity probe. A randomized 15% assignment does
not guarantee a measured lift above the 20-point policy threshold. A miss
means the planted association received no warning. It does not imply a
threshold implementation error. The classifier receives only the original
features. A metadata warning cannot prove model reliance.

Without the vector option, 2 of 20 follow-up controls prompted REVIEW.
All 20 initial controls were CLEAR. Full counts and exact per-split accuracy
fractions are in [results.json](results.json). In that file tp/fn count
flagged/unflagged interventions and fp/tn count flagged/unflagged controls.
Natural similarity, sampling variation and benign high accuracy can all
prompt review. These controls do not assign a probability of leakage.

## Metadata reliability study

The separate [v1 study](metadata-results.md) compares the practical rule
with optional inference on synthetic controls and new public-data splits.
