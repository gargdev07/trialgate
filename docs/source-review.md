# Check the source behind a score

An exact score can still use the wrong answer key or a weak baseline.
In the [fault study](../benchmarks/fault-results.json) both manipulations
passed ordinary reconstruction when introduced before pinning.

Use [the optional SDK example](../examples/source_review.py) from a
reviewed checkout when a second party controls the input records.
A separate owner must authorize the policy. A records custodian should
freeze the following source object from independent records and keep its
`sdk.fingerprint` outside the submission job.

| Entry point | Source object |
|---|---|
| `paired_gate` | `schema` = `paired-source/v1`, `targets` = original target CSV text, `rows` = sorted lists of five strings in task, unit, sample, target, baseline order. Exclude the header and candidate. |
| `forecast_gate` | `schema` = `forecast-source/v1`, `actuals` = actuals object, `baselines` = object keyed by every required baseline name, including the full baseline payloads and counts. |

Use UTF-8 text. Preserve line endings in the paired target CSV. Sort rows
lexicographically as strings. Use the exact representations from the
source contract. For instance, `1.0` and `1` are different strings.
For a paired comparison, pass the locked `sdk.paired_pin(policy, targets)`
as `policy_pin`. For a forecast use `sdk.fingerprint(policy)`.
Pass the separately held fingerprint as `source_pin`. Pass the three
input documents as strings. Require the returned string to equal `PASS`.
Block exceptions and all other results. A missing source pin or mismatch
returns `UNKNOWN` on otherwise valid inputs. The example does not accept
a deployment receipt. Use the full forecast workflow for live receipts.

The digest comparison cannot authenticate a custodian, prove the
independence of two implementations or detect a mistake common to both.
Never derive the trusted digest from the submitted predictions. Retain
the source data, versions and collection times privately. If no independent
record exists, keep the external claim unresolved even if a score matches.
