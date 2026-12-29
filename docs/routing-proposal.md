# Verification routing proposal

**Design for review. No RC2 behavior changes.** Keep the current
`outcome/v1` and `outcome/v2` readers and replay fixtures intact. The
[decision table](../benchmarks/routing_table.py) is a synthetic design
check. It cannot authorize work. The [existing closure guide](closure.md)
describes the current API.

## Proposed workflow

1. An independent registrar freezes a versioned inventory of opaque
   work slots, claims, subject contracts, trusted risk labels, executors,
   allowed grader identities and profiles, due times and policy revision.
   Keep the expected digest outside the execution environment. Unknown
   risk, duplicate slots, missing registrations or an untrusted policy
   block the batch. A submitter cannot allocate or replace slots.
2. High-risk work requires an independent panel. Routine work first uses
   a deterministic readback bound to the execution and subject. An
   unresolved readback or a selected routine audit requires a panel.
   A contradictory readback is a refutation, never an opportunity to
   shop for a better answer. Preserve all original observations.
3. Before receiving evidence, each panel member must satisfy the
   independence and calibration contract below. Recheck the same
   profile on receipt. Ineligible, absent, late and timed-out votes
   are unavailable evidence. A panel cannot invent a missing source.
4. Validate source provenance, execution and subject bindings, freshness
   and task-specific predicates. Disagreement, insufficient evidence or
   an incomplete required panel remains UNKNOWN. A clear independently
   evidenced contradiction yields REFUTED. Close only on sufficient
   evidence. Follow [outcome-based evaluation guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
   when choosing task-specific observations.
5. Aggregate over every registered slot as of an externally supplied
   cutoff. Require a trusted run of the consuming CI gate. The example
   [zero-coverage control](../tests/test_fault_matrix.py) must keep
   blocking promotion regardless of recorded execution success.

## Proposed v1.1 contract

Use a new schema with explicit policy and source pins. Derive a routing
record for every slot containing the policy version and digest, inventory
digest, slot, trusted risk, readback receipt digest, selection reason,
required panel profiles and deadline. Keep the derived route independent
of actual receipts. Record whether escalation occurred, eligible receipts,
unavailable evidence, conflicts and the final source-backed decision.
Recompute on replay and refuse a claimed tier inconsistent with policy.

The initial implementation may escalate every routine item. A policy
that requests unsupported sampling or calibration must be rejected
instead of silently ignored. Block unregistered work, changed inventories
and missing requirements. Retain pending, expired and disputed counts
separately. A reviewer exception needs a scoped independent approval,
expiry, reason and audit entry. It never increments verified coverage
or converts an unresolved claim into confirmation. Any administrative
override must be a separate, visible decision outside the strict gate.

Report verified closures (confirmed plus refuted), confirmed outcomes,
unknowns and exceptions against the original denominator. A refuted item
can be fully reviewed while still failing the release. Require all
mandatory items confirmed to permit promotion. Preserve per-item evidence
when a known refutation and pending reviews coexist.

## Proposed v1.2 sampling and grader preflight

Before execution an independent administrator fixes the sampling rate
in basis points, inventory and a commitment to a private random nonce.
Seal predictions and readbacks before revealing the nonce to auditors.
Rank resolved routine slots using the specified canonical digest of
policy, nonce, frozen inventory and registrar slot. Select the first
ceiling(rate × eligible count / 10000), breaking ties by slot. Never
sample based on a worker-chosen identifier. Unresolved routine items
always escalate separately. Keep risk assignment and selection outside
worker control. Reject missing or inconsistent commitments, substitutions
and changes to the denominator. A predictable periodic sample is unsafe
when executors control ordering. Concealment still relies on the registrar.

Use a separate calibration schema with three expected judgments
(confirmed, refuted, evidence insufficient), independent labels, protected
controls and minimum counts per stratum. An explicit correct abstention
on ambiguity is distinct from service timeout or a missing response.
Lock maximum false-confirmation and false-refutation rates, minimum
decision coverage on definite controls, ambiguity abstention threshold,
validity interval and required profile before grading. A zero denominator
or omitted check makes the grader ineligible. Never pool valid results
across versions. Pin grader ID, family, method, model revision, prompt,
tool configuration, control inventory, held-out votes and scoring policy.
Require valid calibration at assignment and verification. Reject executor
overlap and shared prohibited families across panel members. Unknown
identity fails required independence. Self-reported differences do not
prove organizational or model independence.

Report assigned, selected, actually reviewed, unresolved sampled, pending,
expired, panel disagreements and sampled confirmations overturned by
independent adjudication. Distinguish disagreement from proven error.
Record latency by tier, completion minus registration time, total observed
cost, cost per verified closure and missing cost counts. Never substitute
zero for an unreported cost. Error-rate estimates for routine samples
must exclude mandatory escalations and disclose missing adjudications.

## Acceptance before integration

Replay pinned decisions under reordered inputs, tampered risk labels,
worker-controlled aliases, changed seeds, missing receipts, partial
panels, conflicting votes, stale calibration, model changes, timeout,
malformed receipts, ambiguous controls and expired exceptions. Test
rate boundaries 0 and 10000, one eligible item, no eligible items,
ties and repeated registration attempts. Exercise the protected CI job
with real retained evidence and independent adjudication before making
claims about error rates, time savings or adoption.
