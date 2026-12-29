# Integrate TrialGate

Use the Python SDK inside a trusted evaluation process. Use the CI runner
when a separate job should reconstruct a decision from exported evidence.
Both call the same offline checkers. The base package needs only Python 3.10+.

## Try the SDK and gate

From a checkout, use a fresh report directory.

    python -m examples.sdk_demo
    python -m trialgate ci examples/ci.json --expect-plan b5a0f2b7591be13192d67f85aea8607e6a1b68b0a41f80d77745d3f09363f83e -o runs/ci-demo

Expect `PASS` for both commands. The [SDK example](../examples/sdk_demo.py)
and [CI plan](../examples/ci.json) check the same prediction export against a
separately locked sample inventory. Compare the SDK digest to the check's
`sha256` in `runs/ci-demo/report.json`. The outer CI report has its own digest.

## Python SDK

```python
from trialgate import sdk

result = sdk.paired(policy, targets=answer_key_csv, predictions=prediction_csv,
                    expect_policy=trusted_lock_digest)
print(result.summary())
result.require_pass()
```

Pass JSON as a dictionary or JSON text. Pass CSV as text. Paths are
never opened by these functions. Preserve UTF-8 text and line endings
when a digest binds file content. Use `path.read_bytes().decode("utf-8-sig")`
to avoid newline translation. Read and pin the policy **before** collecting
data. Use `sdk.fingerprint(document)` for canonical JSON and
`sdk.paired_pin(policy, targets)` for a target-bound paired protocol.

| Function | Required data | Additional support |
|---|---|---|
| `sdk.paired` | Protocol and scores, or protocol, targets and predictions | Supply all four to audit existing score claims. Optional manifest. |
| `sdk.replay` | Original paired bundle | Pin the recorded bundle digest. Retains native eligibility and history. |
| `sdk.inspect` | Policy, inventory and predictions | Keyword options from [classification](diagnostics.md). Always advisory. |
| `sdk.numeric` | Policy, reference and candidate | [Ordered inference exports](numeric.md) |
| `sdk.forecast` | Policy, actuals and predictions | [Temporal receipts](temporal.md) when required |
| `sdk.outcome` | Policy, executions and checks | [Timed work inventory](closure.md) via `as_of` |
| `sdk.calibrate` | Suite and runs | Independent pins for both files |

Use `expect_` plus each pin name in the table below for SDK keyword
arguments. Keep the original `trialgate.lock`, `assess` and `replay`
APIs for paired history creation. Their return types are unchanged.

`result.status` is the native verdict. `result.gate` is the integration
decision. `result.sha256` is the native report digest. `result.report`
returns a new copy of the potentially sensitive full report. `summary()`
returns only kind, status, gate and digest. Store summaries separately
from private evidence. Never use object truthiness for a release decision.
`require_pass()` raises `sdk.GateError` unless the gate is `PASS`.
Invalid data and pin mismatches raise `sdk.InputError`. Treat exception
text as private. Public SDK annotations ship with the package.

## CI plans

A `ci/v1` plan contains `schema` and `checks`, a mapping of 1–64 stable
public IDs to checks. Every check needs `kind`, `inputs` mapping the file
arguments below to paths, and `pins` mapping the named trust anchors to
lowercase SHA-256 digests. Use `options` for scalar or list arguments only.
There is no configuration for silently dropping failed checks.

| Kind | Input files | Pins | Options |
|---|---|---|---|
| [stream](streaming.md) | policy, sorted targets and predictions | policy (target-bound), optional report | none |
| paired | policy, scores and/or the pair targets and predictions, optional manifest | policy (lock digest) | none |
| replay | bundle | bundle (printed digest) | none |
| inspect | policy, inventory, predictions, optional vectors, features, probe or reliance | policy | metadata_iid, metadata_groups, joint, class_report, ordinal, radius |
| numeric | policy, reference, candidate | policy | none |
| forecast | policy, actuals, predictions, optional receipt | policy and receipt when supplied | none |
| outcome | policy, executions, checks | policy and checks | as_of for timed snapshots |
| calibrate | suite, runs | suite and runs | none |

All paths are relative to the plan directory. Use forward slashes with
ASCII letters, digits, underscores, dots, spaces or hyphens. No absolute
paths, dot segments or links outside that directory. Each file has a
16 MB limit except the two sorted CSV inputs to `stream`. Use an isolated read-only evidence directory. The runner
does not execute models or resolve URLs.

Compute the plan digest with `sdk.fingerprint(plan)` in a trusted
preparation step. Retain it outside the change being evaluated. The plan
binds file locations, check options and required pins. Predictions and
other mutable inputs still need trusted collection. Regenerate and
independently approve pins for each new verifier export. Never derive
the expected digest from the submission in the gate job.

| Exit | Gate | Meaning |
|---|---|---|
| 3 | ERROR | Invalid input, digest mismatch, output conflict or integration error |
| 1 | FAIL | At least one required comparison failed |
| 2 | UNKNOWN | Required evidence is unresolved or no qualifying check ran |
| 0 | PASS | At least one qualifying check passed and every required check passed |

The table is in precedence order. A native positive result without required
pins cannot authorize a build. `inspect`, explorations and amendment
proposals are `ADVISORY`. They remain visible and cannot qualify a build
alone. A mixed run may pass with advisory warnings. Read every row.
A pass applies only to the declared checks, including historical scopes.

### Reports

`-o` creates a fresh directory with [versioned JSON](ci-report.schema.json),
`summary.md` and `junit.xml`. The schema describes report structure.
Recompute the digest with `sdk.fingerprint` after removing the outer
`sha256` field. Re-evaluate evidence to authenticate a decision. JUnit
represents failures as failures, unresolved and invalid checks as errors,
and advisory rows as skipped. An advisory-only suite has an extra error
to prevent a green empty gate. Preserve the command's exit status.
Malformed inputs produce generic error rows to avoid logging raw evidence.
Use the native commands privately for detailed troubleshooting.

### GitHub Actions and pull requests

The [composite action](../action.yml) uses the runner's Python in isolated
mode. It appends a table to the job summary and exposes `gate` and
`report-sha256` step outputs. Pull requests see the job through Checks.
There are no comments, uploads or write permissions. See the
[working matrix](../ci/tests.yml) for the repository smoke test. To gate a
different project, provision Python and check out its evidence first.
Replace `REVIEWED_COMMIT_SHA` with the full trusted action revision.

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803
    with:
      persist-credentials: false
  - uses: actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1
    with:
      python-version: "3.13"
  - uses: gargdev07/trialgate@REVIEWED_COMMIT_SHA
    id: audit
    with:
      plan: evidence/ci.json
      expect-plan: ${{ vars.TRIALGATE_PLAN_SHA256 }}
```

Protect the workflow and required check in repository rules. Use
`pull_request` and least privilege. Run untrusted training code in a
different job from trusted verification. The local action in this project's
own tests exercises development code and a synthetic plan. It is not a
trust anchor against a change to the workflow itself.

### Other CI systems

In a trusted job image containing the reviewed wheel, invoke the installed
CLI from outside untrusted Python source paths. For example, GitLab can
ingest the JUnit result while preserving the gate's exit code.

```yaml
evaluation:
  script:
    - python -I -m trialgate ci evidence/ci.json --expect-plan "$TRIALGATE_PLAN_SHA256" -o review
  artifacts:
    when: always
    reports:
      junit: review/junit.xml
```

See the [tested GitLab job](../ci/gitlab.yml) for the built-in example.
For production, keep the job definition and plan pin under trusted control.
The [service checks](../benchmarks/scale-results.md#service-checks) describe
what has been exercised.

Only public check IDs, fixed statuses and digests belong in shared logs.
IDs and hashes can still identify an experiment. Store full reports,
claims, labels and predictions privately.

## Framework and tracker adapters

```python
from trialgate.integrations import sklearn_predictions, tracker_tags, log_mlflow

csv_text = sklearn_predictions(answer_key_csv, ordered_keys, X_test, baseline, candidate)
result = sdk.paired(policy, targets=answer_key_csv, predictions=csv_text,
                    expect_policy=trusted_lock_digest)
tags = tracker_tags(result)
log_mlflow(result, client=client, run_id=run_id)
result.require_pass()
```

Supply fitted single-output regressors and stable `(task, unit, sample)`
string tuples in feature-row order. Only feature data are passed to
`predict`. Predictions become plain decimal strings with up to 20 digits
per side. The adapter checks counts and keys. It cannot prove feature
ordering, training independence or non-mutating model behavior. Use trusted
estimator objects. The adapter does not load serialized models.

`tracker_tags` returns a vendor-neutral string mapping. `log_mlflow`
writes its four tags through the client you provide, without starting
a run or sending raw evidence. Use an explicitly configured tracking URI.
A remote client may transmit tags. Tag updates are sequential, may partly
succeed and can replace existing tags of the same kind. Use separate runs
for separate decisions. Tracking errors propagate. Retain original reports
as the source of truth. No tracker or ML library is imported by the core.

For dedicated runs, `log_mlflow_verified(result, client=client, run_id=run_id)`
requires a client with `get_run` and `set_tag`. It accepts an identical
retry and raises `sdk.GateError` for conflicting or partial TrialGate
tags, a mismatched run ID or missing writes on readback. Client exceptions
propagate. Use one writer per run. This check cannot make sequential
writes atomic. A failed write may leave a partial run. Inspect the
original record and retry with a new run after resolving the cause.
See [operational guidance](operations.md) and [service validation](../benchmarks/production-results.md).

[Integration results and reproduction](../benchmarks/integration-results.md)
cover the actual dependencies and performance limits. Design references
include [GitHub workflow commands](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands),
[secure workflow use](https://docs.github.com/en/actions/reference/security/secure-use),
[GitLab test reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
and [MLflow client APIs](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.client.html).
