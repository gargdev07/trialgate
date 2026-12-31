# Review predictions on the same images

From the repository root, choose a fresh output directory.

```sh
python -m examples.image_demo runs/image-demo
python -m trialgate images runs/image-demo/plan.json runs/image-demo/predictions.csv --expect-plan 379a59c9d5bca077c3e04a47fc64902fcc415fdf52395feb1d51f99593ba2794 -o runs/image-demo/review.json
```

Expect exit 2 and UNKNOWN. Of four cases, two correct predictions became
wrong and one wrong prediction became correct. Accuracy fell from 3/4
to 2/4. Exit 3 means invalid evidence or a file error. Keep reports private.
The library equivalent is `trialgate.image_review.review(csv_bytes, plan, expect_plan=pin)`.

## Prepare the plan

Use [the synthetic builder](../examples/image_demo.py) as a template.
Freeze the plan and protect its canonical `trialgate.core.digest` separately
from the submission. Collect predictions independently. The demo only
exercises the mechanics.

- Build the cohort using `trialgate.images.cohort(train, validation, test, excluded)`.
  Supply original training IDs and declared exclusions. Only retained
  training images enter comparisons. Record effective training ID digests
  under training.clean and, when present, training.metadata. Require
  independent training receipts before trusting these declarations.
- Use opaque IDs and a trusted mapping of every held-out ID to its true label.
  Supply ordered label strings and set ordinal true only for ordered classes.
  The first view is clean. Give each transformation a distinct column and
  optionally use metadata for a separately fitted file-property baseline.
  Use one row per test ID with the exact header image_id,true_label followed
  by all view names in order. Do not include image pixels or patient details.
- Set content to a map of retained image IDs across all splits to lowercase
  SHA-256 file hashes. A null map leaves the check unverified. Exact
  cross-split matches block review by default. For forensic reconstruction
  only, the Python option diagnose_overlap=True returns OVERLAP with affected
  IDs. This cannot qualify a model. Never silently remove test rows.
- Optionally call `similar_pairs(split, fingerprints, max_distance=...)`
  with separately generated 16-character lowercase hex perceptual hashes.
  Record the algorithm and threshold before review. Manually inspect
  candidates. Visual similarity does not establish file identity.
- Supply groups across all retained splits for cluster resampling. Shared
  groups across splits are invalid. With null groups the unit is an image.
  Patient independence remains unverified. Resolution is a complete map
  for test IDs or null. Use declared buckets for high-cardinality data.

## Interpret the report

Each arm reports class support, precision, recall, accuracy, macro F1 and
balanced accuracy. Inspect support before comparing subgroups. Absent
classes have undefined recall and contribute zero to macro F1. Kappa is
only available with ordered labels. Paired results count all flips,
including wrong-to-wrong changes. Accuracy drop is clean minus comparator.
The percentile interval samples complete groups with replacement.
Below minimum support, class recall differences remain null. Observed
differences are exploratory and cannot promote a release.

For training controls use `trialgate.controls.study` with a fresh training
callback and a separately pinned metadata estimator. Choose
`permutation_metric` from accuracy (default), macro_f1 or qwk before
fitting. A failed refit stops the study and identifies the failed draw.
Keep the original failure. Never reduce the denominator after a failed fit.
Five shuffles give a minimum corrected tail probability of 1/6. Treat
that as a screen. With 99 metadata shuffles the minimum is 1/100.

## Optional steel reproduction

Use a separate Python 3.12 environment and the exact dependencies in
[the workflow](../.github/workflows/image-study.yml). Download the
[NEU-CLS archive](https://doi.org/10.6084/m9.figshare.28903550.v1)
and run `python -m benchmarks.steel PATH_TO_ZIP`. The script verifies
both archive and ordered holdout digests before scoring. It checks
the six published accuracy, macro F1 and flip counts against independent
calculations. The separate exclusion run keeps all test IDs unchanged.
A successful reproduction does not certify the split.

Reference method and original measurements by Senanur Çetin in the
[NEU-CLS perturbation study](https://github.com/senanurcetin/visual-qc-project/blob/main/docs/NEU_CLS_ROBUSTNESS_REPRODUCTION_2026-10-15.md).
This study covers the classical Random Forest only.

## Follow-up controls

The optional steel study also runs a separate exploratory analysis after
excluding training files byte-identical to test files. It screens 64-bit
horizontal difference hashes at Hamming distance at most four and checks
candidate pixel differences. Similar textures can collide. No perceptual
match automatically changes the cohort.

The file-property arm uses height, width and encoded byte count, never
filenames. Separate fits isolate dimensions and byte count. Both metadata
and full estimators use the same retained cohort. Within training, identical
file hashes share a permutation unit. The 99 property and five full-model
shuffles assume exchangeable groups and do not rule out correlated crops.
The study also reports full versus metadata accuracy by true class via the
[subgroup audit](subgroups.md). These diagnostics cannot establish why a
model predicts a class.
