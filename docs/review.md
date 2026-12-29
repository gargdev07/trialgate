# Independent practitioner review

An external reviewer should be able to complete this exercise without a
maintainer operating their environment. Participation and sharing are
optional. Keep the working copy and evidence private by default.

1. Pick one real decision with an existing independent reference. Record
   expected behavior, baseline, unit definition, thresholds and failure
   handling before installing TrialGate.
2. Install a reviewed revision in a fresh environment. Follow the
   [CI quickstart](integration.md) and record elapsed setup time, unclear
   steps and any assistance. Use the normal team process for a comparison.
3. In a disposable branch, replace the example with independently exported
   targets and predictions. Protect the pin outside the submitted change.
   Compare the exact unit scores, gate and CI exit status to the reference.
4. In separate copies remove one prediction and worsen a valid candidate
   enough to violate the policy. Confirm both block the build for the
   appropriate reason. A paired audit with missing data can be unresolved
   or invalid. A valid policy miss should fail.
5. Restore the original inputs and repeat on another revision or evaluation
   window. Record whether a team member used the result to make a decision.
   Document disagreements and dropouts even if the pilot stops early.

## Recheck two decisions privately

From the matching checkout run
`python -m examples.review_runs CHECK --first PLAN_A PLAN_PIN_A REPORT_PIN_A --second PLAN_B PLAN_PIN_B REPORT_PIN_B`.
Supply the same public check name and the original plan paths with their
retained plan and CI report digests. Keep the original evidence in place.
The tool recomputes both reports and requires distinct native digests for
the selected check. Exit 0 means two definite decisions were reproduced,
including any policy failures. Exit 3 means incomplete review. This tool
must never authorize deployment. A formatting change can alter a digest.
Only the reviewer can establish that distinct real decisions occurred,
who operated the workflow and whether it was used again.

## Independent use and consent

Start with a decision the reviewer already checks. Ask them to record
their expected outcome before seeing the TrialGate result. Leave the
first attempt unassisted. Record assistance, failures, elapsed minutes
and unresolved discrepancies. Preserve rejected and abandoned attempts
in the denominator. Ask separately for consent to a follow-up and
permission to publish any summary. Keep the identity record private.

At 14 and 30 days, distinguish a second tutorial from a new decision in
the team's actual workflow. Track unique teams invited, opted in,
attempted, completed, independently repeated and still using the gate.
Report unavailable follow-up separately. A maintainer-operated run,
download, issue or form response alone cannot establish adoption.

For public-safe observations, use the optional workflow feedback form
on GitHub. Never post private receipts. The exercise follows
[Open Source Guides](https://opensource.guide/finding-users/) on finding
users where their problems occur. Obtain permission before outreach.

## Private record

| Item | Reviewer entry |
|---|---|
| TrialGate revision, Python, OS, CI system | |
| Independent operator and assistance received | |
| Task type, number of units and observations | |
| Setup minutes and recurring effort | |
| Expected and observed decisions, including controls | |
| Discrepancies, resolution and repeat use | |
| Decision changed, unchanged or abandoned | |
| Permission to share a redacted summary | Default no |

Keep independently checkable receipts with the reviewer. Never upload
data, tokens, internal paths, participant names or logs to a public issue.
Share only consented summaries. For defects, use a synthetic reproducer
following [CONTRIBUTING](../CONTRIBUTING.md). Count a completed external
exercise as a review. Record adoption only when an independent team
confirms recurring use in its own workflow. Downloads, repository stars,
maintainer-run benchmarks and this blank form cannot establish adoption.
