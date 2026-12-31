# Reference experiments for review

These are draft study designs. No result is asserted. Keep the signed study
manifest, source exports and findings private pending the contributor's
review. Use a new manifest for every changed criterion. Preserve the
original decision. Do not promote exploratory reruns into confirmation.

For the synthetic missing-route study use [coverage](closure.md#reconcile-against-the-originating-system).
For historical MAE reconciliation use [the player export](historical.md#import-a-player-and-gameweek-export).
In both cases record setup time, assistance, discrepancies and the decision
affected. A maintainer-run demonstration does not establish independent use.

## Architecture comparison

**Question.** Does a proposed recurrent state update improve forward RMSE
over a matched echo state network (ESN) with the readout held fixed?

Before accessing the confirmation period record and review the following.

- Pin source revisions, environment, device, precision, input and target
  hashes, time zone, horizon, cadence, seeds, state snapshots including
  readout weights, and rules for gaps, warm-up and overlapping windows.
- Select a primary series, horizon and learning mode. Define an untouched
  chronological block and an earlier development block. Use only data
  available at each prediction time for scaling, features and updates.
  Predict, seal the output, observe the target when available, then update.
  Score each target timestamp once per arm and seed. Reject any missing
  prediction or mismatched timestamp from confirmatory scoring.
- Match input transforms, state dimension, readout implementation, training
  rule, search trials and resource ceilings. Record actual compute and
  parameter counts. Explain residual differences. Include last observation,
  preregistered seasonal lag, autoregression and lagged ridge comparators.
  Select tuning settings using chronological development folds only.
- Run cold starts from fresh initial state separately from persistent runs
  restored from a frozen pre-period checkpoint. Never carry state from a
  later window into an earlier one. Exclude unrelated model capabilities.
- Agree on a positive minimum useful RMSE reduction in target units, a
  seed list, minimum time blocks, block length based on development data
  and a fixed resampling seed. Check precision on development data first.
  Missing choices or prior access to confirmation data block confirmation.

Compute baseline RMSE minus candidate RMSE on the same observations per
seed and average those differences. Use a paired moving-block bootstrap
with 10,000 draws, sampling the same contiguous time blocks across arms
and seeds, resampling paired seeds and recomputing each RMSE. Use a
two-sided 95% percentile interval. Record dependence assumptions. Treat
insufficient independent blocks or material protocol deviations as
inconclusive. For margin m, report advantage if the lower bound exceeds
m, disadvantage if the upper bound is below −m, practical equivalence if
the entire interval is strictly inside (−m, m), and insufficient evidence
otherwise. Report secondary baselines and worst seeds descriptively.

Recompute from raw predictions with a separate scorer. Negative controls
must catch a truncated scoring window, future normalization and an
incorrect retained-state digest when provenance permits. A score file alone
cannot establish causal preprocessing. Share the protocol for review before
confirmation and return findings privately before publication.

## Image shortcuts and degradation

Freeze model, split, group assignments, effective sample IDs, labels,
preprocessing, metrics and seeds. Keep grouped subjects disjoint. Exclude
identifiers, label-bearing paths and post-label metadata from features.
Record the acquisition site and missing metadata where permitted.

1. Fit a metadata-only comparator on training rows using resolution and
   declared image statistics. Compare against a majority baseline and
   the full model on identical held-out IDs. Block paired claims for
   mismatched populations. Report class counts, confusion matrices,
   per-class recall, macro F1 and ordinal weighted kappa where appropriate.
2. Freeze separate refit budgets. For an economical first pass use
   99 shuffled training fits of the metadata classifier and five of
   the full model. Treat the latter as a screen. Preserve test labels.
   Record exchangeability strata, exclusions, failed fits and the null
   distribution. If no valid permutation exists, leave the check unresolved.
   Image exclusions cannot establish patient independence without patient
   linkage. See [separate budgets](verification-controls.md#separate-refit-budgets).
3. For the same test images compare clean predictions against half and
   quarter resolution, specifying resize kernel, restoration to model
   shape and preprocessing order. Keep contrast changes separate. Report
   paired errors, changed predictions and class-specific drops with
   subject-level bootstrap intervals. Freeze meaningful degradation
   thresholds and minimum class counts before scoring. Mark underpowered
   strata inconclusive. Do not treat a missing class as perfect performance.
4. For unavailable preprocessing code mark earlier results as reported.
   Treat a new implementation as a separate experiment. For a reproducible
   alternative, pin the original split and classifier and compare blur,
   noise, brightness, contrast and JPEG separately on identical images.
5. Check external datasets separately for endpoint, label mapping, image
   acquisition and prevalence differences. Never pool incompatible outcomes
   or infer the cause of a performance gap from two scores alone.

The project consumes exported evidence. Training and domain decisions
stay with the experiment owner. Confirm dataset permissions before use.
