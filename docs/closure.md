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

## Reconcile against the originating system

Use the optional `coverage` check when every source item requires review.
A policy export can omit work before a verifier ever sees it. Retain an
independent export from the system creating the work, a separate routing
log and the original timed policy. Never derive either export from verdicts.

1. Freeze a nonempty source list of unique, opaque work IDs. Use a single
   batch with stable IDs and a common UTC cutoff. Preserve its trusted
   canonical JSON digest outside the submitted evidence.
2. Export the IDs actually dispatched by that cutoff from the router.
   An empty list is valid. Protect this digest independently as well.
3. Use the same policy, executions, checks and trusted pins as the timed
   outcome audit above. The policy must contain at least one item. If no
   policy was established, block the job as invalid input.
4. Run the command below with the protected digests substituted. Use a
   new output path on each run. Keep item-level files private.

```json
{"schema":"work-source/v1","as_of":"2026-01-02T00:00:00Z","items":["order","second","third"]}
```

```json
{"schema":"work-routes/v1","as_of":"2026-01-02T00:00:00Z","items":["order","second"]}
```

    python -m trialgate coverage runs/closure/policy.json runs/closure/executions.json runs/closure/checks.json examples/work-source.json examples/work-routes.json --expect-policy 379bd1e90aa1af51327012d6cc6393b35c0c790a6dba1327ca7a057b8a4185d5 --expect-checks cd7bae8650da63365bc11819cca3b479fd8ae211e23dfeca1c464cc34df35987 --expect-source SOURCE --expect-routes ROUTES --as-of 2026-01-02T00:00:00Z -o coverage.json

Use `trialgate.sdk.fingerprint` for canonical JSON pins in the trusted
export process. In a pinned CI plan use kind `coverage`, inputs
policy, executions, checks, source and routes, pins for policy, checks, source and routes,
and option `as_of`. Upgrade consumers to the matching CI report schema.
Require PASS in the consuming workflow. The audit cannot enforce branch rules.

The example above combined with the timed demo has one verified item,
one routed but unclosed item and one missing from both policy and routing.
Coverage is 1/3. All fractions use the source population. Gap lists overlap
and must never be summed. Submitted means at least one nonempty check.
Verified requires routing and timely conclusive closure. A refutation counts
as verified and blocks promotion. A missing route cannot erase a refutation.

| Exit | Interpretation |
|---|---|
| 0 | Every expected item confirmed, no inventory differences |
| 1 | An expected item was refuted |
| 2 | Incomplete or inconsistent coverage without a known refutation |
| 3 | Invalid inputs, duplicate IDs, wrong pins or incompatible snapshots |

The report binds the full outcome audit by digest. Retain that audit for
per-item timing and disagreement details. Rerun on the same snapshots and
compare report digests to check reproducibility. A route records membership
only. This check cannot prove dispatch timing, detect a dishonest registrar
or establish that the correct tier was selected.

### Synthetic acceptance protocol

Run `python -m unittest tests.test_coverage_gate -v`. Freeze an independent
population of 198 items. Withhold all routes and expect zero verified.
Next, expose only 20 items to the verifier and confirm every one of those.
Require 178 missing routes and exactly 20/198 verified. Compare against a
complete batch, then remove a route while retaining the check, omit a check,
inject a refutation and change a protected digest. Preserve each outcome.
No missing work can produce a passing release decision.

### Reconcile the gate's own inventory

For a persistence-sensitive decision, use both v2 documents with the same
coverage command and four independently protected pins. V1 remains a
membership check. The separate routing policy audit still uses its v1 list.

```json
{"schema":"work-source/v2","as_of":"2026-01-02T00:00:00Z","items":{"job0":{"created_at":"2026-01-01T11:00:00Z","verdict":null}}}
```

```json
{"schema":"work-routes/v2","as_of":"2026-01-02T00:00:00Z","items":{"job0":"2026-01-01T12:00:00Z"}}
```

Register work in the same transaction as creation. Read the gate's durable
record at the cutoff. Leave verdict null until the gate commits the checks.
Then supply recorded_at and checks_sha256 in the verdict object, using
`trialgate.core.digest(checks[key])` on the persisted per-item checks.
The auditor recomputes the decision. Use the receiving system's clock and
freeze all inputs at the same cutoff. Never substitute the grader's timestamp.
Future snapshot entries are invalid. Later records belong in a new snapshot.
An on-time recording at the exact deadline is eligible.

The SQLite [example](../examples/creation_ledger.py) illustrates atomic
registration with one dispatch and one final record per item. Limit writes
to trusted application paths. The example accepts injected clock values
for testing and cannot defend against a database administrator or a
dishonest source. A digest cannot prove an omitted creation ever happened.

V2 reports show confirmed / credited verdicts (null when none) alongside
credited / expected work. Only routed, timely, matching records can be
credited or refuted. Gap lists may overlap. Run
`python -m unittest tests.test_gate_inventory -v` to exercise rollback,
late receipt, missing records and the 20-of-200 case.
