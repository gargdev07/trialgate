# Operating a review gate

1. Start with an advisory trial on historical records. Choose an
   independent owner for targets and the threshold policy. Before
   collecting submissions, retain the approved plan digest and the
   reviewed verifier revision outside the contributor's control.
2. Install the wheel in an isolated environment. Run
   `python -I -m trialgate --version` and compare with the approved
   build. Keep the environment and original distributions for replay.
3. Separate training from verification. Give the verifier read-only
   evidence in a private directory, a fresh output path and a bounded
   job timeout. Do not allow producers to mutate files or links during
   checks. Avoid running code from a submission in the verifier process.
4. Require a successful process exit and the expected gate. A missing
   report, timeout, disagreement or partial write blocks promotion.
   Preserve logs privately and investigate. Do not rerun repeatedly
   to select a passing decision.
5. Retain the plan, inputs, policy pin, verifier revision and externally
   recorded report digest together under your retention policy. Run
   separate jobs with distinct output directories and tracker run IDs.
   Delete temporary evidence according to its classification.
6. For rollback, pause promotion and restore the previously reviewed
   wheel, plans and input snapshots. Reproduce the stored reference
   decision before resuming. Preserve disputed outputs and disclose
   changes in decisions. Never change thresholds to hide a regression.

## Cross-host handoff

The Cross-host and endurance validation workflow runs on separate
[hosted virtual machines](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners).
The producer builds a wheel, records its digest and generates synthetic
targets, predictions and a policy. Consumers retrieve the artifact,
check the wheel against job outputs, install offline and replay the
pinned stream outside the checkout. A changed prediction must fail replay.
An artifact carries data across hosts. It does not prove the producer is
trustworthy. The CI job outputs share its trust boundary. For production,
authorize pins and the verifier separately, outside the submission job.
Use a private store for real evidence. The public example must never
receive real customer files. Artifact storage and setup require network
access. Verification after installation is local.

For production qualification, first run the workload against a read-only
shadow copy and an independent comparator. Record arrival rates, queue
depth, retries, tail latency, CPU, peak memory, storage and incorrect
decisions. Choose time and cost budgets before running. Stop on any
wrong authorization, integrity mismatch or resource exhaustion.
Keep the previous verified environment ready. Test loss of a worker,
retention expiry and restoration with actual organizational permissions.
A short replay on hosted runners cannot validate those conditions.

## Privacy boundary

Native reports may contain raw labels, model outputs, policy text,
identifiers and execution traces. CI summaries include check names,
statuses and digests. Use public-safe identifiers. Digests can correlate
records and do not anonymize small inputs. Keep originals private.
Do not attach credentials or real evidence to public issues. Use a
minimal synthetic reproducer following [CONTRIBUTING](../CONTRIBUTING.md).
TrialGate does not run a telemetry service. Calls to an explicitly
configured tracking client can transmit metadata.

## Service deployment

Use a trusted runner and protect the CI configuration independently.
Follow [GitLab storage guidance](https://docs.gitlab.com/install/docker/installation/)
and require successful pipelines in project settings. Verify restore
procedures in your own environment. The test harness provisions an
isolated administrator and destroys its volumes. Never use it against
a shared host.

For [MLflow authentication](https://mlflow.org/docs/latest/self-hosting/security/basic-http-auth/),
use a trusted certificate chain, a restricted hostname and one identity
per writer. Keep secrets in your deployment's secret manager. Check
anonymous denial and a second user's access after restoration. Use
[verified logging](integration.md) for dedicated runs. If tracking is
required, propagate authentication, transport and readback failures.
Avoid trusting a tracker tag alone for release authorization.

See the [database and proxy drills](../benchmarks/acceptance.md) for the tested scope.

### Recovery after a tracking outage

1. Stop the release if required logging fails. Retain the original pinned
   evidence and run ID outside MLflow. A completed verification can still
   have an incomplete tracking record.
2. Restore connectivity and recheck the server identity and permissions.
   Confirm that the writer can retrieve the intended run and an unrelated
   identity cannot read or change it.
3. With the original writer stopped, compare every `trialgate.` tag
   against the independently verified report. If all tags match, a
   verified retry is safe. If there are no tags, retry with one writer
   on the same dedicated run after establishing that no write is pending.
4. Preserve conflicting or partial records for investigation. Mark the
   attempt failed in the deployment system and use a fresh run ID after
   review. Never fill gaps from a different evaluation or accept a
   single gate tag. Require successful readback and the intended run
   status before resuming.

The [RC2 drill](../benchmarks/resilience-results.md) exercises application
server loss. Qualify database, load balancer and site recovery separately
with the identities, retention rules and arrival rates of your deployment.
