# Verification closure and grader reliability

A successful example can hide a backlog of unreviewed claims. Start with
the full work inventory. Record both affirmative and negative decisions,
preserve abstentions and compare graders on the same cases.

## Run both checks

These [synthetic controls](../examples/closure_demo.py) include one
completed review and one missing execution. The second command exits 2.
Run the third command separately to check a small labeled suite.

    python -m examples.closure_demo runs/closure
    python -m trialgate outcome runs/closure/policy.json runs/closure/executions.json runs/closure/checks.json --expect-policy 379bd1e90aa1af51327012d6cc6393b35c0c790a6dba1327ca7a057b8a4185d5 --expect-checks cd7bae8650da63365bc11819cca3b479fd8ae211e23dfeca1c464cc34df35987 --as-of 2026-01-02T00:00:00Z -o runs/closure/report.json
    python -m trialgate calibrate runs/closure/suite.json runs/closure/runs.json --expect-suite ded5c1edead7d9921ede0647e9dd0d9a1458c2ca58bc3131b5bf42e194fa8495 --expect-runs d002c3b9051b932342b3b011e932c2d30db18e819a6d9a11e94470038488f310 -o runs/closure/calibration.json

Expect closure coverage `1/2` and one expired `UNKNOWN`. For the earlier
snapshot `2026-01-01T12:30:00Z` the second item is pending. Use a fresh
output path. Calibration reports `MATCH` for the current grader. The
reference accepted one known failure and abstained on another.

## Timed reviews

Use [outcome receipts](outcomes.md) with policy schema `outcome/v2`.
Add the following fields before collecting any observations.

- Policy `risks` maps tier names to `min_graders` (nonnegative integer)
  and `level` (minimum of `code_checked`, `runtime_checked` or
  `externally_checked`, in that order).
- Each item adds `risk`, `opened` and `due`. Use UTC seconds throughout.
  Include only work opened by the explicit `--as-of` snapshot. Keep the
  same snapshot and pins for replay.
- All assigned graders must agree, even above the minimum. Graders sharing
  a non-null model family cannot close a timed review together. A tier
  permitting zero graders allows deliberate nonselection. Empty reviewer
  lists never yield confirmation. Changing the policy invalidates previous
  bindings. The minimum level is a floor for the task's own contract.
  It never changes what the adapter verifies.

| Closure | Meaning |
|---|---|
| `closed` | A confirmed or refuted result with adequate, timely evidence |
| `pending` | Required verification is still missing before the deadline |
| `unassigned` | A permitted omission before the deadline |
| `unresolved` | Evidence is present but insufficient, late relative to the snapshot or disputed |
| `expired` | Still unknown at or after the deadline |

A check exactly at the deadline is timely. A later check remains in the
receipt but cannot close the expired item. A future timestamp relative
to the snapshot blocks closure. Preserve immutable snapshots outside the
tool. This is an offline evaluator. It does not schedule work, poll a
queue, authenticate timestamps or notice a backdated replacement export.

`summary` and `by_risk` count assignments, decisions, assurance levels,
disagreements and closure over every listed item. Omitted histogram keys
mean zero. Coverage is closed divided by total, including unassigned work.
A refutation closes a review and still fails the claim. Cost and latency
are per submitted check, including inconclusive checks. Totals and means
cover only measured values and retain missing counts. Summed latency is
work time across checks, not elapsed batch time. Supply snapshot-specific
exports when interpreting spending. Untrusted reports cannot validate costs.

## Calibration contract

1. Build a `calibration/v1` object with `cases` keyed by stable IDs. Each
   case holds a distinct `sha256` of its fixed input and independently
   adjudicated `truth`, either `CONFIRMED` or `REFUTED`. Include both.
   Retain the cases, adjudication evidence and trusted suite digest.
2. Give graders the unlabeled inputs. Compute `inventory_sha256` as
   `trialgate.core.digest` of the mapping from case ID to input digest.
   Do not reveal truth labels or tune on the held-out set.
3. Supply `current` and optionally `reference` in a separate runs file.
   Each has a full `grader` profile, `inventory_sha256` and `votes` keyed
   by case ID. Votes use the two decisions above or `UNKNOWN`. Pin the
   complete export independently. Unlisted cases count as abstentions.
   Reordered IDs do not affect the results.
4. Run `calibrate` with both trusted digests. Exit 1 indicates observed
   errors in the current run, 2 indicates only incomplete coverage, 0
   means complete agreement with this suite and 3 indicates invalid inputs.
   A passing current run can still differ from its reference.

False acceptance divides confirmations of known failures by the number
of known failures. False rejection divides rejections of known successes
by the number of known successes. Each class shows `rate_all` and
`rate_decided`, with null when no cases were decided. Read these alongside
coverage. Abstention can reduce apparent error on the full denominator.

`drift` shows transitions on the same inputs. Changed decisions include
abstentions. Conflicts count opposing conclusive votes, with rate over
jointly decided cases only. Regressions leave a correct decision and
recoveries reach one. The `profile_changes` list flags identity, method, family or version differences. A version string alone cannot demonstrate drift.
Differences can also reflect sampling, grader configuration, correlated
failures or label errors. No significance or general reliability claim
follows from these descriptive results.

See the [public agent record audit](../benchmarks/outcome-results.md)
for evidence, controls and remaining limitations.
