# Independent outcome checks

Use `outcome` to compare an agent's completion claim with a separate
observation of the intended result. An explanation, a valid output and a
change to an external system answer different questions. Choose the
adapter before starting the task.

For pending reviews, deadlines, risk tiers and grader comparisons, see
[verification closure and grader reliability](closure.md).

## Try it locally

The [generator](../examples/outcome_demo.py) writes a synthetic state
readback. These public example digests demonstrate the mechanics only.

    python -m examples.outcome_demo runs/outcome
    python -m trialgate outcome runs/outcome/policy.json runs/outcome/executions.json runs/outcome/checks.json --expect-policy 3ca26ddcfd75694383f2e8aa6cf24d4234956c17b1904620e5f0573b5fbadd4e --expect-checks 1f1d93df71ba371d040b295e579fe2c6030c4aad34c16935eca327d728636e67 -o runs/outcome/report.json
    python -m trialgate outcome runs/outcome/policy.json runs/outcome/executions.json runs/outcome/checks.json --expect-policy 3ca26ddcfd75694383f2e8aa6cf24d4234956c17b1904620e5f0573b5fbadd4e --expect-checks 1f1d93df71ba371d040b295e579fe2c6030c4aad34c16935eca327d728636e67 --replay runs/outcome/report.json

Expect `CONFIRMED` for the recorded shipping flag. Delivery to a customer
would require different evidence. Remove the two digest options and write
to a fresh path to get `UNKNOWN`. A changed file with its old digest is
an input error.

## Prepare a review

1. Create a policy with `schema` set to `outcome/v1` and `items` keyed by
   stable work IDs. Each item declares a nonempty `claim`, an `executor`,
   a nonempty list of required `graders` and a `goal`. A goal contains
   `adapter`, `subject` (exact resource identifier) and `expected`.
   Pin the canonical policy digest before execution.
2. Each actor has `id`, `family` and `model_version`. Use null for both
   model fields on deterministic tools. Graders also declare `method`
   and `version`. Use stable IDs, with the same identifier rules as
   [paired review](paired.md). An executor ID match or shared non-null
   model family prevents a conclusive review. Different IDs cannot
   establish organizational independence.
3. Export executions keyed by work ID. Each contains the matching
   `executor`, a `run` ID, `executed` completion time and `artifact_sha256`
   over the raw execution artifact. Use lowercase hex and UTC timestamps
   like `2026-01-01T12:00:00Z` throughout.
4. The independent verifier exports checks keyed by work ID then grader ID.
   Each record carries the full `grader` profile, `verified` timestamp,
   `binding` from `trialgate.outcomes.binding(policy, item_id, execution)`
   and `observation` with the same subject and a `data` field. Record
   integer `cost_usd_micros` and `latency_ms` per check when measured.
   Omit or use null for unavailable measurements. Zero means measured zero.
5. Retain the original policy and verifier digests through independent
   channels. They are `trialgate.core.digest` of the parsed JSON objects.
   Pass both pins to the CLI and preserve the three inputs for replay.
   The report includes claims, evidence, identity, reasons and observations.
   Keep it private when records contain sensitive data. The CLI accepts
   files up to 16 MB each and enforces the same limit on the report.

## Adapter contracts

| Adapter | Expected outcome | Observation data | Evidence level |
|---|---|---|---|
| `json` | Exact JSON value | Raw UTF-8 document as a string matching the execution artifact digest | `code_checked` |
| `tests` | Nonempty list of required test IDs | Object mapping each ID to `pass` or `fail` | `runtime_checked` |
| `http` | Successful integer `status` and `body_sha256` | Independently observed status and response body digest | `externally_checked` |
| `state` | Nonempty object of required fields | Independently read state with those fields | `externally_checked` |

JSON comparison uses canonical serialization and rejects duplicate keys.
A malformed matching document refutes a JSON claim. A wrong subject,
incomplete readback, timeout or missing test cannot decide a claim.
A complete observation that contradicts the expected result refutes it.
Use the exact URL or state key as the subject. Publish separate tasks
for separate effects. Record immutable or versioned subjects where possible.

## Interpret the receipt

All requested checks must agree. Contradictory votes, missing evidence,
untrusted records and incomplete checks yield `UNKNOWN`. The receipt
retains individual decisions. `declared` grants no verified assurance.
For a batch the CLI returns 1 if any claim is `REFUTED`, 2 if unresolved
items remain without a refutation, 0 if every claim is `CONFIRMED` and 3
for invalid input or replay mismatch. Inspect each receipt even after
a batch failure.

The offline verifier neither executes supplied code nor queries external
services. Operators must authenticate source logs, judge independence,
subject identity, evidence freshness and collector behavior separately.
A locally recomputed pin cannot establish these properties. A matching
observation establishes only the declared condition at the observation
time. It does not prove the agent caused it or that the result persisted.
