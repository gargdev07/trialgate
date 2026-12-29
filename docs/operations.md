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
