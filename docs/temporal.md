# Temporal integrity

Choose `forecast/v2` when the timing of a prediction matters. It extends
the [window contract](forecast.md) and keeps the same CLI, metric bounds
and exit codes. A v1 score report provides no temporal assurance. Lock the
schema and mode with the inventory before running an evaluation.

## Run the offline example

    python -m examples.forecast_demo runs/timed --temporal
    python -m trialgate forecast runs/timed/policy.json runs/timed/actuals.json runs/timed/predictions.json --expect-policy e4374a9b2f5da7422b8988716d7d2f9460c527a6a5282518e54e873f1cda2e66 -o runs/timed/report.json

Expect `MET historical_backtest eligible True`. Eligibility is restricted
to the declared historical comparison. These are synthetic records. For
a negative control, change a feature's `available` to its row's `target`
and write a new report. Expect `UNKNOWN`, no baseline comparisons and
a `future_feature` reason under `temporal.unresolved` for that arm and ID.

## Evidence categories

The policy declares an `executor` ID, one `mode` and `designs` keyed by
all arm names. Each mode describes the entire comparison.

| Mode | Meaning | Required support |
|---|---|---|
| `historical_backtest` | Evaluation of past observations | Reconstructed chronology |
| `retrospective_replay` | Rerun of a prior process | Supplied point-in-time records and state history |
| `prospective_shadow` | Recorded before outcomes, without a live-use claim | Independently pinned seal events |
| `verified_live` | Independent verifier attests deployment and issuance | Pinned seal events plus deployment references |

A report never infers a stronger mode. Missing support leaves evidence
`unresolved`. Historical modes reject external promotion. For either
prospective mode, supply an independent JSON file with `--receipt` and
a separately obtained canonical digest with `--expect-receipt`. The file
must contain the following fields.

- `mode`, a `verifier` ID distinct from the executor, `policy_sha256`,
  `predictions_sha256` and `actuals_sha256` over the complete JSON inputs.
- `events` keyed by exactly the evaluated IDs. Each event records a UTC
  `sealed` time for the complete set of arms on that ID, at or after
  every issuance and no later than the origin. A live event also requires
  a `deployment` ID. The verifier binds the archived events to outcomes
  **after** reconciliation. Live use means the candidate was deployed.
  Reference forecasts may run in shadow.

Verify the external log, operator identities, original timestamps, deployment
records and digest custody independently. Different names cannot prove
independence. A receipt supplied by the evaluated party alone cannot
establish live use. TrialGate checks consistency with the trust anchor.
It does not fetch logs, authenticate a clock, verify signatures or witness
deployment. Replay retains the same mode and needs the same receipt and pins.

## Records for each evaluated ID

Use UTC second precision throughout. The horizon runs from the scheduled
origin to the target. Early issuance is allowed.

1. Add `observed` to the actual. It represents first availability and must
   be at or after target time. Forecast `issued` must be at or before the
   scheduled origin and strictly earlier than observation.
2. In each arm design declare `learning` as `cold` or `persistent`, and
   `features` mapping every input name to an `operation` ID and a
   `replacement` decimal string or null to forbid imputation.
3. Each forecast has the same named `features`. Record `available` for
   the input or missingness event, `operation`, `source` (decimal or null),
   `used` (decimal) and `fitted_through`. Use null for an unfitted raw
   input. Other operations require the latest timestamp used to fit or
   compute them. Availability and fit cutoff cannot exceed issuance.
   Raw nonmissing values must be unchanged. A null source requires an
   authorized final replacement. Reports count missing inputs, approved
   imputations and zero fills separately. An omitted field is unresolved.
4. Each forecast has `state` with a lowercase `sha256` of the model state
   or fixed rule, `parent`, `training_cutoff` and `observations`. Use
   null parent for every cold start and the first persistent record per
   series. Later persistent rows must cite the preceding state digest.
   Persistent issuance times cannot go backwards. Retain initial state artifacts externally. Declare each training window
   as an object mapping stable observation IDs to first availability.
   Use an empty object for a fixed rule without fitting. Availability
   cannot exceed training cutoff, which cannot exceed issuance.
   Shared IDs must agree with target releases and earlier declarations.

`temporal.arms` counts adjacent overlapping training windows, total shared
IDs across adjacent windows and observations seen in any earlier window
within an arm and series. Legitimate rolling windows can overlap. Inspect
reuse before claiming fresh evidence. These counts cover declared training
IDs, excluding feature-only lookbacks. IDs and hashes cannot reveal omitted
inputs, hidden prior state, relabeling, earlier exposure outside the log or
an unreported replacement. Named transformations are checked for timing
and missingness. Their arithmetic is not re-executed.

## Binary probabilities

For `brier`, supply event outcomes 0 or 1 and probability forecasts in
[0, 1]. Complete temporal reports include ten equal-width reliability
bins per arm with count, mean probability and empirical event frequency
as exact fractions. Bins are left-closed and right-open except that 1
belongs to the last bin. Empty bins retain null values. Sparse bins,
correlated forecasts and selective sampling can mislead. These descriptive
summaries have no effect on eligibility. Point-valued regression errors
do not establish probability calibration.

## Method references

See [rolling origins](https://otexts.com/fpp3/tscv.html),
[naive and seasonal benchmarks](https://otexts.com/fpp3/simple-methods.html),
[point-in-time joins](https://docs.feast.dev/getting-started/concepts/point-in-time-joins)
and [reliability diagrams](https://scikit-learn.org/stable/modules/calibration.html).
The [public validation](../benchmarks/forecast-results.md) uses simulated timing.
