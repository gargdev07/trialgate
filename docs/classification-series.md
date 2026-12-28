# TrialGate 0.5 classification series

This series closes at 0.5.6. The classification report remains independent
of the paired decision chain. All added inference and model probes are
exploratory. A CLEAR summary may coexist with a statistical signal or an
unavailable probe. Read the nested evidence before acting.

| Reviewer question | Implemented evidence | Important limit |
|---|---|---|
| Are records shared across splits? | [Identifiers, digests and vector neighbors](diagnostics.md) | Hashes depend on the exporter. Near matches can be natural. |
| Does performance degrade? | Paired clean and stressed predictions, losses, recoveries and subgroup drops | The reviewer must justify that the intervention preserves labels. |
| Does one field predict labels? | [Practical lift and iid permutation](diagnostics.md#experimental-metadata-inference) | Association does not establish reliance. |
| Are outcomes repeated? | [Exact binary group test](diagnostics.md#grouped-metadata) or [varying group outcomes](features.md) | Select the unit before testing. Group IDs cannot prove independence. |
| Are multiple fields or combinations informative? | [Continuous bins, Holm adjustment](features.md) and [one joint screen](joint.md) | Weak signals can be missed. Repeated searches need separate controls. |
| Does a frozen model respond? | [Joint label changes](joint.md) and [matched probability shifts](probe.md) | Held-out permutation probes require independent rows. Matching is approximate. |
| What does average accuracy hide? | [Per-class errors, ordinal kappa and subgroup uncertainty](diagnostics.md#class-reports-and-subgroup-uncertainty) | Small slices may have little evidence. Kappa needs a defensible order. |

## Applying a domain-specific stress

Use the `paired_predictions` callback for a deterministic transformation
of a copied input. For example, preselect a missing sensor channel and its
documented neutral value, hold all other channels and inference conditions
fixed, and record that intervention in the policy. For new data modalities
one can export paired labels from an external evaluator instead. Preserve
raw exports and validate the transformation independently. The built-in
image example tests only one resolution operation. There is no general
guarantee for a domain-specific transformation.

## Scope of validation

The [benchmark index](../benchmarks/README.md) links protocols, frozen
controls, misses and reproducible checks. There is no deployment approval,
clinical validation, general perceptual duplicate search, causal shortcut
attribution or automatic guarantee that submitted predictions came from
the named model. No claim of independent external review is implied.
For aligned raw outputs across inference paths, see the separate
[numerical verification guide](numeric.md). For current report fields,
see [classification summaries](diagnostics.md#read-the-summary).
