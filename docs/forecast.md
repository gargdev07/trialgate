# Forecast window integrity

Use `forecast` when one candidate must meet an error bound against
**every** named baseline on the same samples. Use [paired review](paired.md)
for two sets of precomputed trial scores. The two formats are independent.

See [temporal integrity](temporal.md) for point-in-time evidence and probability calibration.

## Try a fixed schedule

From the repository root, run each command separately with a fresh folder.

    python -m examples.forecast_demo runs/window
    python -m trialgate forecast runs/window/policy.json runs/window/actuals.json runs/window/predictions.json --expect-policy f7b3c8b35756630e2e8cf318a5c97769c7edd31e4a32b18c9f0d537b01aa56b0 -o runs/window/report.json
    python -m trialgate forecast runs/window/policy.json runs/window/actuals.json runs/window/predictions.json --expect-policy f7b3c8b35756630e2e8cf318a5c97769c7edd31e4a32b18c9f0d537b01aa56b0 --replay runs/window/report.json

Expect `MET`. Three hourly forecasts have MAE 0.5 against errors of 1
and 2. The warm-up record is excluded for all arms. Delete one forecast
and write to a fresh path to see `UNKNOWN`. No intersection is substituted.

## Input contract

Read the [generator](../examples/forecast_demo.py) for concrete JSON.
Use unique ASCII identifiers as in [paired review](paired.md). Before
evaluating, archive the policy and its canonical digest independently.
Compute it with `trialgate.core.digest(trialgate.core.parse(text))` after
importing `trialgate.core`. A digest cannot establish the time of registration.

- Policy `forecast/v1` declares `candidate`, `baselines` mapping names to
  maximum error ratios from 0 to 1, `metric`, `horizon` in positive whole
  seconds and `samples` keyed by ID. Each entry has `series`, `origin`,
  `target` and `exclude` (null or an explicit reason such as `warmup`).
  Use UTC timestamps like `2024-01-01T12:00:00Z`. Each series and origin
  appears once. Use separate policies for different horizons.
- Independent actuals map evaluated IDs to `series`, `target` and `value`.
  Predictions map each arm name to `count` and `rows` keyed by ID.
  Every forecast has `series`, `origin`, `target`, `horizon` and `value`.
  Omit excluded IDs from both exports. Count is an integer. An optional
  arm `score` must match the reconstructed 12-place decimal string.
- Values are signed decimal strings with up to 20 digits on each side.
  No exponent notation. Missing values never become zeros. Each row has
  equal weight. Use `mae`, `rmse` or `brier` (binary outcomes and probabilities).
  Loss sums are exact. RMSE bounds compare mean squared errors with squared
  ratios. Relative reduction is 1 minus candidate error divided by baseline
  error, null for zero baseline error. A zero baseline requires zero candidate
  error. Display uses 12 decimal places. Bounds use unrounded quantities.

## Read the report

`coverage` shows missing, extra and misaligned IDs and denominators per arm.
`actuals` reports target coverage. Incomplete evidence suppresses all
comparisons. Complete arms may retain descriptive scores. `MET` with a
matching policy pin exits 0. A missed bound exits 1. `UNKNOWN` or unpinned
`MET` exits 2. Invalid contracts, replay mismatches and file conflicts
exit 3. Replay requires the same inputs and pin options. Protect the
original report digest separately. Preserve the raw exports for replay.

The v1 result concerns scores only. It cannot establish data availability,
baseline suitability, model identity, state provenance or prospective use.
