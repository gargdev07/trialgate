# Choose a first review

Use a reviewed checkout, install as described in the [README](../README.md)
and run from its root. Use a fresh output directory for each trial. Keep
real exports, reports and credentials outside public repositories.

## I have a historical CSV

    python -m examples.forecast_export examples/gameweeks.csv --reported 1.30 1.35 -o weeks.json

The [synthetic CSV](../examples/gameweeks.csv) contains one player per
gameweek per row. Supply exactly `player_id,gameweek,prediction,actual,baseline`
in any order. For a `player` header use `--entity player` and stable opaque
IDs. The adapter reads UTF-8 with optional BOM and retains the original
byte digest without rewriting the source. It maps these columns to
`entity,period,candidate,actual,baseline_naive`. It handles a single
baseline. For additional baselines or timing evidence use the
[full historical format](historical.md).

The example exits 2, `UNKNOWN`. Three of four rows have all three numbers.
Both MAEs are 1.333333333333. Week 1 has lower candidate MAE than week 2.
The optional two reported scores are candidate then baseline, and
differences use the displayed 12-place reconstruction. Check rounding
and missing-row conventions before calling a difference an error.

Inspect `historical.complete_cases`, `historical.period`, `historical.zeros`
and `weeks`. A blank is missing. Zero counts as observed. Best and worst
include ties at displayed precision and exclude periods without scores.
`above_average_missing` flags periods above the pooled incomplete-row
fraction for inspection. A change in cohort size or composition can
also explain this flag. It is descriptive, without a significance test.

**Break it.** Append the first data row to a private copy. Expect exit 3
and both record numbers. Reconcile duplicate keys against source records.
Do not drop a row just because another score looks better. An absent row
cannot be discovered without an independent expected inventory.

For the next decision, archive original predictions and baselines before
each deadline, obtain an independently maintained target inventory,
and record feature availability and release times. Review the
[forecast](forecast.md) and [temporal](temporal.md) contracts separately.
Never mix a historical backtest with prospective records.

## I have a model pipeline

    python -m trialgate ci examples/ci.json --expect-plan b5a0f2b7591be13192d67f85aea8607e6a1b68b0a41f80d77745d3f09363f83e -o runs/first-ci

Expect PASS and exit 0. The [plan](../examples/ci.json) names a policy,
an answer key and predictions. Each CSV has one row per task, evaluation
unit and sample. The independent answer key supplies the target. The
prediction file adds the baseline and candidate. This checks the locked
comparison and cannot prove how the model obtained its targets.

**Break it.** Copy the plan and three files together. In the copy change
the first candidate from 11 to 999 and rerun on the copied plan with the
same pin and a fresh output path. Expect FAIL and exit 1. Restore the
original prediction. Separately remove the last row and confirm the job
blocks. Investigate missing sample IDs against the answer key. Never
recompute an approved pin just to clear a mismatch. Follow the
[CI guide](integration.md) to protect pins and require a passing job.

## I need to verify an agent action

    python -m examples.outcome_demo runs/order-demo
    python -m trialgate outcome runs/order-demo/policy.json runs/order-demo/executions.json runs/order-demo/checks.json --expect-policy 3ca26ddcfd75694383f2e8aa6cf24d4234956c17b1904620e5f0573b5fbadd4e --expect-checks 1f1d93df71ba371d040b295e579fe2c6030c4aad34c16935eca327d728636e67 -o runs/order-pass.json

Expect a confirmed shipment and exit 0. The policy registers the intended
state and identities. The execution identifies the attempted change.
The receipt records a readback from the expected subject. The demo
simulates this readback. A real deployment needs an independently
controlled observation source.

**Break it.** Use an empty JSON object as a second checks file and the
SHA-256 of canonical `{}`, `44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a`,
as the expected checks pin, with a new report path. Expect UNKNOWN and
exit 2. Restore a fresh independent receipt bound to the correct execution.
An execution log cannot substitute for a receipt. See [closure](closure.md).

For stronger checks, [compare against independently retained source records](source-review.md).

## After the first successful run

Record time, unexpected errors and assistance. Run both negative
controls and repeat on a second genuine decision using the
[private review guide](review.md). A successful demo does not establish
recurring use.
