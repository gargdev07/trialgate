# Strict verification

Create a policy lock before inspecting results. Store its digest in a protected system outside the experiment. For subsequent decisions store the expected parent digest there too. In automation use trusted copies of the verifier and pins. Reading both the pin and the evidence from a candidate pull request removes this protection.

    python -m trialgate verify first.lock.json examples/original.csv --strict --manifest examples/manifest.json --expect-policy POLICY_DIGEST -o pinned
    python -m trialgate replay pinned/bundle.json --strict --expect BUNDLE_DIGEST

Replace the placeholders with the independently retained values. Both commands reproduce the synthetic maximum failure (exit 1). For explore, amend and confirm also supply --expect-parent and an updated manifest. A history cannot drop provenance halfway through. The default quickstart remains a score-only workflow.

The example manifest uses invented runtime and code identifiers. Production exporters should record the actual source revision, dataset version, environment profile and study ID. The reason explains the experiment or amendment. Scores use the SHA-256 of CSV bytes, excluding any UTF-8 BOM, including line endings. Policy digest comes from the lock. Unit fingerprints should be SHA-256 of stable, canonical, independently produced case content or experimental lineage, excluding display names and outcomes. The demonstration fingerprints use synthetic case labels only.

Within a task, each fingerprint must be unique. For repeated training runs on shared data, define the independent unit and document the seed and generator lineage in the fingerprint input. Fresh training runs on the same data cannot establish unseen-data performance. The check rejects overlapping declared unit fingerprints across prior decisions, including cases given fresh IDs. The verifier cannot authenticate the exporter's assertions or prove there are no near duplicates. Strict mode validates bindings and requires external pins. It does not provide trusted timestamps, signatures, protected storage or access control.

Treat manifests, report data and embedded raw CSV as potentially sensitive. Review privately. Persist only the digests needed by an independent reviewer in a trusted store. The bundle contains the entire ancestry.

## Propose a replacement

Use this path only for a documented input failure affecting both arms of one
unit in a verify or confirm bundle. Both scores must explicitly read NaN, Inf,
+Inf or -Inf (case insensitive). A malformed field, a missing row or a failure
in just the candidate is ineligible. Investigate the input independently.

    python -m trialgate amend original/bundle.json revised.lock.json revised.csv change.json -o proposal

The change file has six required fields. Replace the illustrative digest
with the SHA-256 of the independent evidence retained by the reviewer.

    {
      "task": "forecast",
      "exclude": "a",
      "replace": "c",
      "reviewer": "reviewer-1",
      "reason": "Generator produced a non-finite target for both arms",
      "evidence_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    }

The revised lock swaps a single unit for an unused ID. Retain all other
scores and rules. A manifest must preserve retained fingerprints, runtime,
dataset and code. The software checks digest syntax only for the external
evidence. A human reviewer must check the evidence and authority to amend.

The original UNKNOWN decision stays in the history. A valid amendment exits
2 even if its checks pass. Confirm with fresh units under unchanged rules.
All previously exposed IDs, including the excluded and replacement IDs,
are unavailable for confirmation.

## Target-bound audits

For MAE or MSE, add `--targets targets.csv` to `lock`. Supply a UTF-8 CSV
with header `task,unit,sample,target`. Every declared unit must occur.
Sample IDs are unique within a task and unit. Targets are signed decimals.
The lock incorporates the SHA-256 digest of the file after stripping a UTF-8
BOM. Row order and line endings affect this digest. Store the printed policy
digest independently. A changed target file requires a new lock.

Pass that same file to `rescore` when using a target-bound lock. For `verify`
and `confirm`, pass both `--targets` and `--predictions` alongside the reported
score CSV. You can combine these flags with strict mode. The verifier checks
sample membership, compares numeric targets and recomputes both per-unit
errors to 12 places. It requires numeric equality to the reported scores.
Exports rounded to fewer places may disagree. A mismatch yields UNKNOWN
and prevents qualification. A lock mismatch is an input error (exit 3).

Exploration reuses the original observations. Confirmation needs a new
target-bound lock and fresh unit IDs. Use independent unit fingerprints to
help detect relabeled cases. Amendments are limited to score-only histories.

**Privacy**  Bundles include target and prediction CSVs for every audited
decision. Keep them private. The 16 MB serialized bundle limit includes the
full history. Replay checks submitted observations without running a model.
An inventory derived from the predictions can repeat the same omissions.
Independent origin, correct labels and the identity of the generating model
remain the reviewer's responsibility.
