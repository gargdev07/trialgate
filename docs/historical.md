# Audit historical forecast exports

For player and gameweek exports, [map the original CSV directly](start.md#i-have-a-historical-csv).

Use this when only an exported table exists. Start from the
[synthetic example](../examples/historical.csv).

    python -m trialgate retrospective examples/historical.csv -o historical.json

Expect exit 2 and `UNKNOWN` even for perfect scores. Three of four rows
are complete. The absent candidate prediction prevents comparison on the
fourth. The report cannot establish that the author supplied all expected
rows, that labels came from an independent party or that forecasts were
made before their deadlines. For those claims use the
[forecast inventory](forecast.md) and [temporal evidence](temporal.md).

## Contract

Supply UTF-8 CSV up to 16 MB with a unique header and one row per
`entity`, `period` pair. Use non-sensitive alphanumeric IDs, optionally
with interior underscores, periods or hyphens, up to 96 characters.
Use ordinary decimal strings in `actual`, `candidate` and at least one
`baseline_NAME` column. Missing numbers are empty cells. A numeric zero
is a value. No automatic filling occurs. Reject duplicate pairs and
unknown columns. Keep the raw export private and retain its file digest.

Optional fields are `predicted_at`, `deadline`, `available_at` (UTC
YYYY-MM-DDTHH:MM:SSZ), `model_version`, `missing` (1 for a missing
input, 0 for observed, blank for unknown) and `imputation` (declared
method). Timing contradictions and missing or inconsistent imputation
records require review. They do not remove otherwise complete rows.
An undocumented zero fill cannot be proven from the exported number
alone. Compare zero counts with source-side logs.

## Interpretation

All arms share the same complete-case denominator. Compare submitted and
matched counts before reading the MAE. Inspect excluded rows, per-period
results, per-entity median error and the ten largest absolute errors.
Report record numbers count the header as 1. Relative reduction is
1 minus candidate MAE divided by baseline MAE, undefined at zero baseline.
Leave-one-period-out ranges show sensitivity of baseline minus candidate
MAE. They are unavailable for a single populated period and are not
confidence intervals. Investigate correlated errors and selective
missingness before making any generalization.

In Python, `trialgate.retrospective.audit(csv_text)` returns an SDK result.
Malformed inputs raise `sdk.InputError`. The CLI requires a new output
path. Use separate files for historical backtests and live snapshots.
