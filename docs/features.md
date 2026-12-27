# Mixed metadata and varying group outcomes

Use this experimental mode to ask which individual fields predict held-out
labels more consistently than a majority baseline. Repeated observations
may have different labels, category values and measurements. Each group has
equal weight, even when the number of observations varies. Use independent
groups such as separately sampled participants. With independent single
observations, use the sample ID for group and entity.

For a prespecified combination, see [joint screening and model sensitivity](joint.md).

## Try it offline

From a checkout, choose a fresh output directory.

    python -m examples.feature_demo runs/mixed
    python -m trialgate inspect runs/mixed/cases.csv runs/mixed/predictions.csv examples/diagnostics.json --features runs/mixed/features.csv -o runs/mixed/report.json

The example has 24 held-out groups. Each has both labels. The deliberately
planted duration field gains 50 percentage points and wins in all 24.
The legacy report stays CLEAR with exit 0. Check the separate
`feature_tests` section for signals even when the practical rule is clear.
Python callers pass CSV text as `features=` to `inspect_splits`. Choose
only one of --features, --metadata-iid or --metadata-groups.

## Input contract

Keep the [standard inventory, predictions and policy](diagnostics.md).
Provide one extra CSV with a header like this and one row for every
inventory key in both splits. Row order is irrelevant.

    split,sample,num:duration,cat:channel,num:noise
    train,s001,-2.35,web,1
    test,s002,7,mobile,0.05

- Declare 1–16 fields before looking at held-out outcomes. Use distinct
  names ignoring case, following inventory ID syntax. Inventory column
  names and id are reserved. Categories follow the same ID syntax.
  Numeric values allow a minus sign and up to 20 digits on either side
  of the decimal point. No exponents, blanks, NaNs or infinities.
- Missing, duplicate or extra keys and malformed inputs fail validation.
  Limits are 30,000 rows and 200,000 feature cells in addition to CLI limits.
  Predefine any imputation or transformations and fit them on training only.
- Exclude identifiers, targets, their derivatives and post-outcome data.
  Column checks cannot detect disguised leakage. Reports store field names
  and a file digest, omitting raw values and cut points. Keep inputs private.

## How to read the results

1. Fit one predictor per field. Each training row weighs the reciprocal of
   its group size. Numeric cut points are the first values reaching 25%,
   50% and 75% of weighted training mass. Assign equal values to the lower
   bin, merge duplicate cuts, omit the maximum and extend outer bins to
   unseen extremes. A constant column has one bin.
2. Predict the weighted majority label per category or bin with lexical
   ties. Fall back to the global weighted majority for unseen values or
   bins supported by only one training group. Coverage counts test rows
   avoiding fallback. All rows contribute to their group's accuracy.
3. Average the within-group accuracy differences to get lift. Report
   wins, losses and ties. The [one-sided sign test](https://www.stat.berkeley.edu/~stark/Teach/S240/Notes/ch6.htm)
   asks whether a non-tied group is more likely to improve than deteriorate.
   It requires independent signs with null win probability at most half,
   conditional on training and which groups tie. All ties give p = 1.
   The separate marginal 95% Hoeffding interval uses independent group
   differences in [-1,1] with frozen fits. It does not cover refitting or
   provide simultaneous intervals after selection.
4. Apply [Holm correction](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html)
   to all declared fields, including unavailable fields as p = 1 internally.
   It permits dependent fields when individual tests are valid. A signal
   needs adjusted p at most .05 and positive lift. Neither criterion changes
   qualification, existing warnings or exit codes.

UNKNOWN applies to overlapping splits, repeated content hashes, entities
spanning groups, incomplete predictions, differing label sets, fewer than two
classes, fewer than ten groups per split or more than 2,000 test groups.
A field needs at least one supported row in each of at least ten test groups.
Some unavailable fields yield PARTIAL, all unavailable yields UNKNOWN.

These are separate univariate screens. They cannot detect every interaction,
prove model reliance, or correct for trying multiple families or splits.
A feature may win often and lose badly on a few groups. Inspect both lift
and signs. A time series divided into blocks may still violate independence.
See [the study](../benchmarks/feature-results.md) for measured misses.
