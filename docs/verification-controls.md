# Review controls for the next candidate

These optional checks extend the [source coverage audit](closure.md).
Existing outcome readers and retained digests stay unchanged. The routing
audit can block CI. The two experiment helpers are exploratory Python APIs
and cannot authorize a release.

## Reproduce a synthetic decision

From a checkout, choose a new directory and run these commands.

    python -m examples.routing_demo runs/panel
    python -m trialgate routing --help
    python -m unittest tests.test_routing tests.test_studies -v

The generator writes a CI plan and four JSON inputs. For a local exercise,
use the printed plan digest with the [CI runner](integration.md). Real
deployments must acquire their pins through a trusted channel. The generator
uses public controls, a fixed nonce and toy thresholds for demonstration.
Never use its sample quality thresholds to authorize work.

### Data flow and trust boundary

1. A registrar freezes opaque IDs and a UTC snapshot in work-source/v1.
   Retain the original population even if no one receives an assignment.
   Freeze outcome/v2 contracts with risk high or routine. For routine
   items reserve the first grader for deterministic readback (null family,
   method readback). All other graders form the reserved panel. For high
   risk all graders belong to the panel. The tier minimum applies to
   panel size. At least one panel member is mandatory when escalated.
2. Freeze routing/v1 separately. Bind canonical policy and source digests,
   grader configuration pins, labeled controls, limits and a commitment
   computed with core.digest on a fresh private 64-character lowercase hex
   nonce. Protect the selection process from worker control. Seal routine
   outputs before revealing the nonce. The offline reader verifies bindings
   and assumes the registrar enforces chronology and completeness.
3. Use routing.profile_pin with the full grader profile and a digest of
   prompt, tool and runtime configuration. Retain that configuration digest
   as config_sha256 in calibration and live panel checks. A calibration
   export binds the labeled controls, profile, validity window and votes.
   Do not expose labels to the grader. Compare held-out confirmed, refuted
   and ambiguous cases. UNKNOWN is correct on an ambiguous case. TIMEOUT
   or an omitted control makes a grader unavailable. Preflight thresholds
   are integer basis points. Error denominators are all known negatives
   or positives respectively. Decision coverage uses definite controls.
4. With the sealed first-stage records and an empty dispatch map, run
   routing.audit to obtain proposed reasons. This snapshot cannot pass.
   High-risk and unresolved work needs a panel. Confirmed routine slots
   are ranked by the canonical digest of the routing policy digest,
   nonce and slot ID. Select the ceiling of eligible count times rate_bps
   divided by 10,000. A contradictory deterministic result blocks release.
5. The caller dispatches work and retains a separately trusted final
   evidence export. Each dispatch records tier (panel or readback) and
   UTC assigned time. Panel evidence must follow assignment and precede
   calibration expiry. Grader identities and model families must satisfy
   the independence constraints. Preserve individual observations and
   the first-stage export for review.
6. Supply policy, source, rules and evidence in that order to the routing
   CLI, each with its own --expect-NAME digest and a new -o destination.
   CI kind routing takes the same four inputs and pins. Protect the CI
   plan externally. Upgrade consumers to the matching report schema.
   Require exit 0. Exit 1 indicates refutation, 2 incomplete evidence and
   3 invalid input. Missing coverage never counts as a verified success.
   Retain the native report privately. Generic CI summaries omit work IDs.

The audit cannot run graders, prove model lineage, establish real-world
independence or enforce a downstream merge policy. Keep source, rules
and evidence outside worker control. Never calculate production trust
anchors from untrusted job output.

## Classification training controls

See tests/test_studies.py for a complete small fixture. Pass separate
training and test dictionaries keyed by unique sample IDs to
trialgate.controls.study. Supply ordered class labels, minimum distinct
test groups per class, a seed, a configuration digest and a trusted
fit_predict callback. Each row has a target, group, stratum, metadata
category and views mapping. Keep source identifiers and labels out of
features. Precompute the clean and degraded views from identical samples.
Choose metadata bins on training data only.

The callback receives training features, training labels, test views
and a fixed initialization seed. It must initialize a fresh model and
return exactly one prediction per test ID and view. Fit once on the real
labels and again on each within-stratum permutation of group labels.
Held-out labels never enter the callback. Require exchangeability and
one training label per group. A training-only majority lookup per metadata
category supplies a simple shortcut comparator with a global fallback.

The upper tail includes ties and the observed fit. It tests association
under the chosen permutation scheme. It cannot identify the mechanism of
a shortcut. Inspect null hits, unique permutations, confusion matrices,
class support, paired losses and gains. Treat underpowered strata as
inconclusive. A callback may retain state or access external data.
Independently verify fresh fits and preprocessing. This helper does not
supply clinical evidence.

## Forecast architecture study

Use trialgate.comparison.compare with one pinned comparison/v1 plan,
pinned actuals and a predictions mapping indexed by arm, seed and UTC
target timestamp. Use the same regular time grid across all arms. The
example in tests/test_studies.py is synthetic. Freeze a separate manifest
for the code, causal preprocessing, state, compute and tuning budget,
unseen period, practical margin and block length. Keep learning modes
separate. Follow the [experiment protocol](reference-protocols.md).

The helper computes per-seed RMSE, means and maxima. It estimates the
reference minus candidate difference with 10,000 paired moving-block
resamples using the same time indices across arms and seeds. Bounds use
nearest ranks 250 and 9750. A nonpositive margin or missing timestamp
invalidates the comparison. Too few blocks yields insufficient evidence.
An interval touching a margin is inconclusive. The input horizon is a
declaration. Separately verify issue times, artifact identity and state
with the temporal audit. A manifest digest alone cannot prove fairness.

### Forward harness

The optional checkout helper `benchmarks.forward.run` accepts a trusted
candidate factory that returns a fresh state update function for each
seed. It receives a single normalized value and returns a real feature
vector. Both arms have the same width, bias, normalized LMS learning
rule and target index. The comparator is a sparse cyclic tanh ESN with
random signs. Its defaults are illustrative. Add a tuned comparator
before drawing conclusions about a family of architectures.

Freeze a strictly historical normalization and regression prefix. In
cold mode start both models at the split. In persistent mode reconstruct
their state by replaying that prefix once. Both modes learn through
washout. Keep only the common forward window. The helper returns
one-step persistence, seasonal persistence, AR(1), ridge and both
online prediction streams. It operates on a regularly spaced series
supplied by the caller. Record the complete model state and environment
separately. A readout digest cannot identify the internal reservoir.
The synthetic identity test uses the same ESN on both sides and perturbs
the last target to check that predictions remain unchanged.

### Further reading

- [Rolling forecast origins](https://otexts.com/fpp3/tscv.html)
- [Permutation score testing](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.permutation_test_score.html)

The grouped held-out refits here differ from a cross-validation test.

## Freeze the source separately

An altered answer key copied into both the prediction file and the target
file can survive ordinary consistency checks. Use a trusted registrar
outside the evaluated job to retain the original targets and baselines.
Never calculate a production source pin from the submitted predictions.

| CI kind | inputs | pins |
|---|---|---|
| source_paired | policy, targets, predictions, optional manifest | policy, source |
| source_forecast | policy, actuals, predictions, optional receipt | policy, source, plus receipt when supplied |

Use the same policy pin as the standard job. In Python, call
`trialgate.sources.paired_pin(targets, baseline)` on independent CSV texts.
The baseline header is task,unit,sample,target,baseline. Keep the target
text byte convention stable, including line endings. The row comparison
is order independent. For forecast, use
`trialgate.sources.forecast_pin(actuals, baselines)` on JSON objects,
including every required baseline arm and excluding the candidate.

Switch the kind in the protected CI plan, add the source pin and protect
the new plan digest. A missing required pin is invalid. Mismatched evidence
returns UNKNOWN. A matching pin preserves the native decision, including
failures. Retain the nested native summary for diagnosis. Never treat an
UNKNOWN as authorization. Existing paired and forecast jobs remain
unchanged. Pinning cannot prove that an upstream source itself is correct.

## Choose uncertainty before viewing results

Use `fixed-comparison/v1` in place of `comparison/v1` with exactly one
declared seed for a fixed pair. Only time blocks are resampled. This
estimates time variation conditional on that pair. The original schema
still requires multiple seeds. A fixed candidate paired with several ESN
initializations requires a separate estimand. Do not duplicate a run.

Pass `reference_factory` to the forward harness to create a new
`benchmarks.forward.SparseESN` per seed. Its fixed fan-in rows have
absolute row sum equal to gain. This bounds connectivity strength and
does not claim an exact spectral radius. Match feature dimension,
freeze hyperparameters on development data and record actual runtime.
The cyclic comparator remains the default.

For clean versus degraded accuracy, set `bootstrap_draws` on
`controls.study` to a value between 200 and 10000. All observations from a
sampled group enter together. `uncertainty.paired_drop` also accepts
precomputed correctness flags. The point estimate is observation weighted.
Review the per-class support warnings separately.

For a single matched binary endpoint supply aligned ID mappings of integer
0/1 targets, continuous scores and subject IDs to
`uncertainty.binary_auc(targets, scores, groups, minimum=10, seed=7)`.
Here 10 is illustrative. Higher scores indicate positives. Ties receive
half credit. Report each dataset separately. The interval is withheld
when either class has fewer distinct groups than required or fewer than
95 percent of resamples contain both classes. Both helpers use nearest
rank 95 percent percentile intervals and remain advisory.

## Diagnose a correct answer reached through incorrect steps

Run `python -m unittest tests.test_stages -v` and inspect
[the two examples](../examples/stage_demo.py). For real work, freeze a
stages/v1 contract before execution. Register one run ID, the original
input digest, distinct executor and observer IDs, and an ordered sequence
of named expected values represented by canonical JSON digests. Capture
the actual value at each boundary independently. For example, bind the
revision actually delivered in the prompt separately from the revision
stored in memory. Avoid hashing a whole free-form prompt when only a
structured field matters. Retain raw data privately.

Use `trialgate.stages.audit` or CI kind `stages` with policy and trace
as both files and pins. A mismatch refutes the declared contract, even
if the final result matches. Missing observations alone yield UNKNOWN.
The first observed mismatch is a diagnostic lead. Earlier missing events
may hide the true cause. Bad pins, unexpected stages, wrong run bindings
and time regressions invalidate the input. The observer must be trusted
outside TrialGate. A digest of a low-entropy value provides no secrecy.

Routing reports distinguish assigned items, completed sampled reviews and
unresolved samples. Cost per closure divides the total across required
observations by the number of conclusive closures, including refutations.
It remains null if a required cost is absent or nothing closed. It excludes
unreported operational overhead and is not an estimate of production cost.

## Separate refit budgets

Run `python -m examples.refit_demo` in a checkout. The example uses
synthetic categories and a small classifier. It trains the full model
six times and the metadata comparator 100 times, including one original
fit apiece. The first five shuffled assignments are shared. Every
permutation requires a fresh fit. Neither model receives held-out labels.

In `controls.study`, set `draws=5, metadata_draws=99` for this design.
Full-model draws range from 1 through 9,999. Set metadata draws to 0
to skip the second permutation test. For a custom file-property model
supply `metadata_fit` and `metadata_config_sha256`. The callback receives
training ID to metadata category, training ID to label, test ID to
metadata category and the fixed initialization seed. Return one class
string per test ID. Bind feature definitions, mapping and estimator in
the configuration digest. The default is a categorical majority lookup.
A single clean view is sufficient for a shortcut study.

The v2 budget report records observed and shuffled accuracy counts,
unique permutations, ties or exceedances and the minimum attainable
tail probability. Five draws have a floor of 1/6 and 99 have a floor
of 1/100. The empirical tail adds one to both the exceedance count
and the draw count. It uses accuracy, even when descriptive QWK is
available. Below 99 draws the screen label is a reporting convention.
A larger budget cannot establish exchangeability or adequate power.
Record failed fits separately. A failed callback aborts the study.
The original multi-view default retains its v1 output.

## Matched image export

Use private UTF-8 CSV with these exact columns and stable opaque IDs.

```csv
image_id,true_label,full_prediction,metadata_prediction,resolution
sample1,1,1,0,1050x1050
```

Call `trialgate.images.cohort(train, validation, test, excluded)` with
four lists of IDs. Training is the original pool before exclusions.
Freeze the returned inventory with `trialgate.core.digest`. Obtain the
digest of the sorted training IDs independently from each actual fit.
Never infer the observed fit manifests from the expected pool.

```python
from trialgate import images

report = images.reconcile(
    raw_bytes, inventory, expect_inventory=cohort_pin,
    full_train_sha256=full_pin, metadata_train_sha256=file_pin,
    labels=list("01234"), minimum=minimum_images_per_class,
)
```

The importer rejects mismatched training pools and missing, repeated or
unexpected test IDs. It retains the raw digest, exclusion count, confusion
matrices, QWK, macro F1 and image support by resolution. Review class
support before interpretation. The upstream registrar must independently
check duplicate content, manifests and ground truth. Patient independence
remains unknown.

## External state adapter check

Use `benchmarks.adapter_check.check` to compare every feature from a
fresh state-update callback against an independent trace. Freeze a plan
with schema adapter/v1, width, artifact_sha256, seed, inputs, atol and
rtol. The trace contains plan_sha256 and states, one ordered vector per
input. Pass a trusted factory accepting a seed, the plan and trace, plus
expect_plan and expect_trace from protected sources.

All values must be finite. An error larger than atol plus rtol times the
absolute reference is recorded with the first zero-based step and feature,
total mismatches and largest error. Independently verify the loaded model
identity. A synthetic trace alone cannot qualify a forecasting claim.

## Rehearse a fixed hourly comparison

Run `python -m benchmarks.rehearsal` on a checkout. Both conditions use
synthetic inputs and simulated receipt times. Each has 1,440 prefix hours,
24 washout hours and 2,160 target hours. The six arms share the scoring
window. The example generates its own pins and cannot demonstrate live
issuance. It never provides release evidence.

Use `benchmarks.development.select` with a separately pinned development
prefix and 2–12 distinct cyclic and sparse settings. Four expanding folds
score the second half after each fold's washout. Select by mean fold RMSE
with a configuration digest tie break. Freeze the selection outside the
runner before evaluation. Times cover a complete harness including its
unused control. Invalid trials abort the grid. Retain the failure and
review any settings change before starting a new study.

The optional capture mode in `benchmarks.forward.run` hashes exposed
reservoir features and readout weights at each scoring boundary. Hidden
state outside those features requires additional adapter-specific evidence.
For an offline audit supply independently retained plan, receipt and target
digests to `benchmarks.sealed.audit`. Use the synthetic builder for the
record format. Each receipt must link to the prior state and the frozen
plan, include all arms, and be sealed before its target hour. The previous
observation must be available by issue time. This enforces hourly target
spacing, not a minimum 60-minute lead. A second decimal scorer checks every
RMSE. No receipt can independently establish the truth of its own clock,
the provenance of the preprocessing fit or the correctness of hidden state.
