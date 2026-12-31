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

## Import a player and gameweek export

    python -m trialgate retrospective examples/games.csv --player-gameweek -o games.json

Use this preset only when the baseline is the naive comparator. Keep the
original CSV private. Supply a stable opaque player ID in `player` or
`player_id`, plus `gameweek`, `prediction`, `actual` and `baseline`.
Optional evidence fields above remain available. Use one season per file.

```csv
player_id,gameweek,prediction,actual,baseline
p1,1,0,1,3
p2,1,,0,3
```

Expect exit 2, one complete case, candidate MAE 1 and baseline MAE 2.
The blank forecast remains missing. The first forecast is a genuine numeric
zero in the export. Source logs are required to determine its origin.
`source_sha256` binds the exact original bytes including a possible UTF-8
BOM. `input_sha256` binds the mapped CSV. Review `column_mapping` before
comparing results. The Python entry point is
`trialgate.retrospective.player_gameweek(raw_bytes)`.

Independently reconcile the same player-week pairs and denominator before
comparing pooled MAE. Keep historical and prospective files separate.
Never add invented deadlines to a backtest. A future decision requires
a separately frozen forecast inventory and genuine timing evidence.

### Inspect participation and rolling baselines

The player adapter also accepts minutes (nonnegative integer) and played
(0 or 1). When both are present they must agree. Missing values in both
fields form an unknown group. The exploratory participation breakdown
uses complete scoring rows and reports baseline MAE minus candidate MAE.
Participation observed after a game cannot select prospective forecasts.
Pooled RMSE uses the same complete cases as MAE.

Run `python -m trialgate retrospective export.csv --player-gameweek --rolling-five -o audit.json`
or pass `rolling_five=True` to the player adapter. Use one season per file
and positive integer weeks without leading zeros. The optional rule orders
each player by week and averages up to five preceding exported actuals,
including observations with no minutes. It defaults empty history to zero,
clips negative means to zero and rounds to four places with ties to even.
A blank historical actual makes affected windows unresolved. Absent rows
cannot be inferred. The check reports record numbers for mismatches and
unresolved comparisons, and counts zero explanations. A matching zero
does not establish upstream data quality. Historical decisions stay UNKNOWN.
