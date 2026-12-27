# Strict verification

Create a policy lock before inspecting results. Store its digest in a protected system outside the experiment. For subsequent decisions store the expected parent digest there too. In automation use trusted copies of the verifier and pins. Reading both the pin and the evidence from a candidate pull request removes this protection.

    python -m seedverdict verify first.lock.json examples/original.csv --strict --manifest examples/manifest.json --expect-policy POLICY_DIGEST -o pinned
    python -m seedverdict replay pinned/bundle.json --strict --expect BUNDLE_DIGEST

Replace the placeholders with the independently retained values. Both commands reproduce the synthetic maximum failure (exit 1). For explore and confirm also supply --expect-parent and an updated manifest. A history cannot drop provenance halfway through. The default quickstart remains a score-only workflow.

The example manifest uses invented runtime and code identifiers. Production exporters should record the actual source revision, dataset version, environment profile and study ID. The reason explains the experiment or amendment. Scores use the SHA-256 of CSV bytes, excluding any UTF-8 BOM, including line endings. Policy digest comes from the lock. Unit fingerprints should be SHA-256 of stable, canonical, independently produced case content or experimental lineage, excluding display names and outcomes. The demonstration fingerprints use synthetic case labels only.

Within a task, each fingerprint must be unique. For repeated training runs on shared data, define the independent unit and document the seed and generator lineage in the fingerprint input. Fresh training runs on the same data cannot establish unseen-data performance. The check rejects overlapping declared unit fingerprints across prior decisions, including cases given fresh IDs. The verifier cannot authenticate the exporter's assertions or prove there are no near duplicates. Strict mode validates bindings and requires external pins. It does not provide trusted timestamps, signatures, protected storage or access control.

Treat manifests, report data and embedded raw CSV as potentially sensitive. Review privately. Persist only the digests needed by an independent reviewer in a trusted store. The bundle contains the entire ancestry.
