# Changelog

## Unreleased
- Reduce historical review memory and speed up paired resampling. Add [performance measurements](benchmarks/performance.md) and optional binary research checkpoints.
- Compare paired subgroup scores with cluster and time-block sensitivity checks.
- Screen similar steel images and run separate file-property and full-model controls.
- Add paired image diagnostics and optional macro F1 or quadratic kappa shuffle scores.
- Reconcile gate-side persistence and creation records with optional v2 snapshots.
- Audit participation, pooled RMSE and rolling baseline zeros in player exports.

- Separate image and metadata refit budgets and report attainable permutation resolution.
- Reconcile matched image exports and check external state adapters against pinned feature traces.

- Identify intermediate process mismatches and missing observations independently of the final answer.

- Check paired targets and forecast baselines against independently pinned sources in CI.
- Add fixed-model time resampling, a sparse ESN and group bootstrap diagnostics.

- Audit deterministic routing, sampled reviews and versioned panel calibration against an independent inventory.
- Add exploratory grouped training controls and paired forward comparisons with a synthetic ESN harness.
- Map player forecast exports into historical audits while retaining the source digest.
- Add optional independent source comparisons and per-category fault results.
- Test proxy loss during a write, PostgreSQL promotion and segmented replay.

- Exercise sequential and concurrent two-hour replays with decision and resource checks.
- Add an isolated MLflow failover drill and document incomplete-write handling.

## 1.0.0rc2

- Remove the CLI's eager 16 MB target read for sorted stream verification.
- Optimize exact decimal scoring and retain historical report digests.
- Add advisory retrospective forecast CSV audits.
- Avoid allocating a full input budget for small CI files. Reject size drift.
- Delay publication of the final CI JSON until supporting writes succeed.
- Add cross-host transport, sustained replay and extended stress checks.

## 1.0.0rc1

- Add optional stream report pins to CI and readback checks for dedicated MLflow runs.
- Measure decision errors and multi-unit concurrency on [real trip records](benchmarks/production-results.md).
- Retain checked wheel and source distributions with checksums on push.
- Exercise service persistence and access controls on disposable infrastructure.
- Final production sign-off remains pending independent use.

## 0.9.0

- Add exact file-backed paired evaluation, compact replay digests and CI support.
- Guard the 0.8 public call signatures and paired digest, and compare repeated
  wheel builds under a fixed timestamp.
- Validate [large real datasets and disposable projects](benchmarks/scale-results.md).
- Test live self-managed GitLab pipelines and MLflow server persistence.

## 0.8.0

- Add a [Python SDK and CI runner](docs/integration.md) with immutable
  result snapshots, explicit trust checks and separate native and gate statuses.
- Add a read-only composite GitHub Action, Markdown job summaries, JUnit
  output and a versioned CI report schema.
- Integrate fitted single-output regressors and optional MLflow tags.
  Record [real-data tests and performance limits](benchmarks/integration-results.md).
- Preserve the paired 0.4.0 bundle, prior CLI commands and runtime dependencies.
  New CI rules apply only to the integration layer.

## 0.7.1

- Add [timed verification and grader calibration](docs/closure.md), including
  expiry, risk-specific coverage, disagreement, cost and latency accounting,
  and paired review of known positive and negative cases.
- Record [public task and release checks](benchmarks/outcome-results.md).
  Untimed `outcome/v1` receipts remain replayable.

## 0.7.0

- Add [agent outcome receipts](docs/outcomes.md) with separate executor
  and grader profiles, scoped evidence, external digest checks and replay.
  Existing forecast, classification, numeric and paired formats are unchanged.

## 0.6.3

- Add [temporal evidence](docs/temporal.md) in `forecast/v2`. Check
  issuance, availability, training windows, learning state, transformations,
  imputation and prospective evidence. Add descriptive binary calibration.
- Reproduce [daily demand comparisons](benchmarks/forecast-results.md)
  with controlled timing faults. The `forecast/v1` window audit remains available.

## 0.6.2

- Add [forecast window audits](docs/forecast.md), independent target alignment,
  mandatory named baselines, denominator checks and exact error bounds.
  Existing paired decisions and numeric reports are unchanged.

## 0.6.1

- Separate classification policy outcomes, exploratory signals, unsupported
  estimates and coverage in the CLI and JSON. The added `interpretation`
  field changes inspection digests. Verdict rules and exit codes are unchanged.
- Expand command help and split the quickstart from the paired methods guide.
- Add installed example checks, distribution checks, a historical v0.4.0
  replay fixture and a Windows and Linux test matrix. Paired bundles retain
  format 0.4.0.

## 0.6.0

- Add the [numeric command](docs/numeric.md) and Python comparison API
  for policy-bound raw tensors, integer equality, masked values, explicit
  tolerance profiles, discrepancy localization and deterministic replay.
- Add a dense Decimal attention reference and offline fault example.
- Record [CPU and DirectML results](benchmarks/numeric-results.md) from
  two trained models with optional ONNX adapters and independent checks.
  Existing paired bundles remain at 0.4.0. No new runtime dependencies.

## 0.5.6

- Close the [classification series](docs/classification-series.md) with
  a context-matched probability probe, deterministic input checks and
  paired global comparison on the same supported rows.
- Add optional class reports, ordinal kappa, subgroup intervals and
  radius-two byte neighbor review. Preserve the default radius, existing
  rules, exit codes, MIT license and paired 0.4.0 bundle format.
- Publish the [study and independent checks](benchmarks/probe-results.md)
  including excluded rows, negative controls and natural neighbor alerts.

## 0.5.5

- Add one prespecified 2–4 field cross to the optional feature family.
  Compare it against every constituent and the global baseline.
- Add a [joint permutation probe](docs/joint.md) with a local callback,
  independent identity check and data-only CLI. Existing verdicts and the
  paired 0.4.0 bundle format are unchanged.
- Publish [controlled and recorded results](benchmarks/joint-results.md)
  and an optional independent tree traversal check.

## 0.5.4

- Add [mixed metadata screening](docs/features.md) with weighted
  training quartiles, varying outcomes, paired group signs and Holm
  correction. The optional CSV leaves existing modes and exit codes intact.
- Add a local example, [simulation and recorded-data study](benchmarks/feature-results.md)
  and an independent optional SciPy audit. Paired bundles remain at 0.4.0.

## 0.5.3

- Add optional exact grouped binary inference to inspect. Existing row
  rules, iid inference, exit codes and paired bundle format are unchanged.
- Add [grouped validation](benchmarks/group-results.md) with two pinned
  datasets, independent simulations and an optional SciPy cross-check.

## 0.5.2

- Add experimental single-field permutation inference to inspect via
  `--metadata-iid SEED`, including support checks and a fixed-fit interval.
- Publish a [paired comparison](benchmarks/metadata-results.md) with
  false alarms, misses and abstentions. Preserve default rules, frozen
  benchmark results, exit codes and the 0.4.0 paired bundle format.

## 0.5.1

- Add an optional hash-bound byte-vector check to `inspect`. A one-step
  neighbor prompts review without declaring split overlap.
- Add a reproducible two-dataset benchmark, including controls, per-split
  results and documented misses. No datasets are bundled.

## 0.5.0

- Add `inspect` for train/test overlap, a metadata-only baseline, unusually
  high accuracy, paired degradation and subgroup gaps in classification.
- Add a Python helper for paired inference and a runnable resolution stress
  example using synthetic grayscale images.
- Keep the paired bundle format at 0.4.0. Classification reports are
  separate JSON files and do not affect eligibility.

## 0.4.0

- Bind an independent CSV of sample IDs and targets to an MAE or MSE policy.
- Check observations against that inventory and compare both reported scores
  with values recomputed from predictions. Inconsistent evidence yields UNKNOWN.
- Embed observation exports for offline replay and preserve coverage across
  exploration and confirmation. Existing score-only policies still work.
- Replay 0.3.0 bundles with the verifier at commit `6950455`. Version 0.4.0
  adds an observations field to every bundle.

## 0.3.0

- Rename the project to TrialGate. The installable distribution is `trialgate-ml` and the Python module and command are both `trialgate`.
- Compute per-unit MAE and MSE from paired predictions with `rescore`.
- Include a deterministic paired bootstrap interval for mean error differences.
- Preserve jointly invalid trials through an ineligible `amend` proposal. Require fresh confirmation and unchanged rules.
- Move the test suite to `tests/` and exercise the README examples.

### Compatibility

The bundle format includes amendment records and uncertainty estimates. Replay
0.2.0 bundles with the 0.2.0 verifier at commit `96e1f3e`. No automatic migration
is performed. Existing paired/v1 policy and score files remain valid inputs.

## 0.2.0

Added provenance manifests, external digest checks and history verification.
