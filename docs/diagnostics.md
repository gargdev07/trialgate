# Classification diagnostics

Use `trialgate inspect` to investigate hard-label predictions. These checks
produce a review report separate from paired score qualification. Choose
the split boundaries and tolerances before inspecting test results.

## Check a classification split under stress

This synthetic example generates 24 grayscale images and runs a small
classifier before and after halving the resolution. Run from the repository
root with a fresh output directory.

    python -m examples.stress_demo runs/demo
    python -m trialgate inspect runs/demo/cases.csv runs/demo/predictions.csv examples/diagnostics.json -o runs/demo/report.json

Expect **REVIEW** (exit 1). Clean accuracy is 12/12. After degradation
it falls to 6/12. Camera metadata predicts 12/12 labels compared with
6/12 for the training majority. Both clues merit investigation. No sample,
entity, batch or file digest crosses this synthetic split.

## Read the summary

Read `status` first. `CLEAR` means no configured review trigger, detected
overlap or unresolved core check. A statistical signal can still be present.
The CLI prints the interpretation before detailed estimates. In JSON,
`interpretation` is covered by the report digest.

| Field | How to read it |
|---|---|
| `policy_verdict` | Same as `status`. Only the existing policy determines the exit code. |
| `shared_values` | Distinct values present in both splits per field. A row can contribute to several fields. Confirm identities at the source. |
| `review_triggers` | Threshold hits and vector warnings. Even high accuracy can trigger review. Verify each lead independently. |
| `missing_evidence` | Unresolved core checks, retained even when overlap takes precedence. |
| `optional_checks` | Requested diagnostics only. An absent entry means the check was omitted. |
| `exploratory_signals` | Positive statistical flags from metadata or feature tests. Inspect the corresponding estimates, assumptions and adjusted tests. Model interventions are descriptive. |
| `unavailable` | Reasons by check, feature or subgroup interval. An unavailable estimate supplies no negative evidence. |
| `coverage` | Pairs are [covered, total]. Unexpected prediction IDs are counted separately. |
| `investigations` | Suggested follow-up work. No automatic remediation or policy change. |

Prediction coverage counts matched test IDs. Seen metadata counts test rows
whose category occurs in training. Subgroup support counts slices meeting
the row minimum. Interval coverage counts slices with a group interval.
Feature coverage includes the joint hypothesis when requested. Probe
eligibility measures design support even if prediction validation fails.
When prediction IDs differ, subgroup accuracy coverage is omitted.

## Inputs

1. Export a trusted train/test inventory. Use the exact CSV header below.
2. Evaluate the same classifier twice on every test sample. Keep model
   weights, inference settings and label mapping fixed. Change only the
   intervention named in the diagnostic policy.
3. Export both predictions on one row per test ID. Run from the checkout.

`python -m trialgate inspect cases.csv predictions.csv examples/diagnostics.json -o report.json`

### Inventory

`split,sample,entity,group,sha256,subgroup,metadata,target`

- `split` is train or test. A sample ID must be unique within each split.
- `entity` identifies the underlying subject or item. `group` identifies a
  batch or other unit that should stay in one split. Use stable IDs. If a
  boundary is irrelevant, use the sample ID for that column and document
  the choice. A shared placeholder would flag every row.
- `sha256` is a lowercase digest of canonical input bytes, excluding labels.
  The checker compares submitted hashes. It cannot verify source files,
  discover near duplicates or detect changes in canonicalization.
- `subgroup` defines a reporting slice, such as site or lighting condition.
  Unlike a group, it can occur in both splits.
- `metadata` is one categorical value such as camera model. Bin continuous
  features using training data only. Never encode targets in this field.
- `target` is a class label. IDs, categories and labels use 1 to 96 ASCII
  letters, digits, underscores, periods or hyphens, starting with a letter
  or digit. Use pseudonymous identifiers.

### Predictions

`sample,clean,degraded`

The two predictions are class labels. Missing or unexpected sample IDs
suppress accuracy statistics. A duplicate ID or malformed row is an input
error. For example, use the Python helper with a mapping of sample IDs to
grayscale images and a deterministic callable returning label strings.

```python
from trialgate.stress import paired_predictions

csv_text = paired_predictions(images, predict)
```

The default transform averages 2 by 2 blocks of integer grayscale pixels
(0 through 255), rounds down and repeats each result to restore the original
dimensions. Supply even sizes or pass a custom transform for other inputs.
The CLI reads exports and cannot verify how a model or transform was run.

## Reading the report

[Example policy](../examples/diagnostics.json) values illustrate mechanics.
Calibrate thresholds for your population. Rates are exact fractions.
A drop of 1/10 means ten percentage points.

| Signal | Interpretation |
|---|---|
| Overlap | Shared sample, entity, group or content digest across train and test. Investigate the declared split boundary. |
| Metadata lift | Test accuracy of a training-only majority classifier per category minus test accuracy of the global training majority. Ties choose the lexically smallest class. Unseen categories use the global majority. |
| Accuracy drop | Clean minus degraded accuracy, overall and within each supported subgroup. Lost and recovered count changes in correctness. |
| Subgroup gap | Highest minus lowest clean accuracy across supported subgroups. |
| High accuracy | Clean accuracy at or above the configured threshold warrants review. |

Lift, drop and gap flag only values strictly above their limits. Small groups
are described but excluded from threshold checks. Missing class diversity,
no shared metadata categories, incomplete predictions, undersized slices or
fewer than two supported subgroups leave checks unresolved. Review every
warning and unknown even if the summary shows overlap.

| Status | Exit | Meaning |
|---|---|---|
| OVERLAP | 1 | Shared identifiers take precedence over other findings. |
| UNKNOWN | 2 | At least one core check is unresolved and there is no overlap. |
| REVIEW | 1 | A threshold or vector check triggered review with complete core evidence. |
| CLEAR | 0 | Core evidence is complete and no review trigger fired. Check optional findings separately. |
| Input or output error | 3 | Check files, field formats and output path. |

This report cannot establish that the model used metadata or that a high
score is invalid. A weak classifier can pass all diagnostic checks. Accuracy
can also obscure minority-class failures. Inspect class-level performance
separately. No statistical significance is implied.

Keep reports private. They may contain identifiers, fingerprints and group
names. Retain the original inputs and policy for reproduction. The JSON
records input digests after UTF-8 BOM removal and a digest of the report
before adding its own sha256 field. These are integrity checks, not signatures.

## Optional one-step neighbor check

Append `--vectors vectors.csv` to the inspect command. Provide a CSV
headed `split,sample,hex` with exactly one row per inventory entry.
Use fixed-width vectors of 1 through 256 unsigned bytes, encoded as lowercase
hex. The inventory SHA-256 must cover the decoded bytes. Run locally with
trusted files. The vectors may expose sensitive features.

The checker searches training vectors at Manhattan distance exactly one
from each test vector. One coordinate must differ by one and all others
must match. It reports one training ID and zero-based coordinate per
affected test ID. Exact duplicates remain under the separate hash check.
Larger changes, crops and rescaling fall outside this test. A natural
neighbor can trigger REVIEW even when two examples are independent.
The [benchmark](../benchmarks/README.md) illustrates this on Iris.

For continuous fields, multiple comparisons or changing outcomes within
groups, see [mixed metadata screening](features.md).

## Experimental metadata inference

For **one categorical feature chosen before seeing test labels**, append
`--metadata-iid 502` to an inspect command, using a fresh output path.
Python callers pass `metadata_iid=502` to `inspect_splits`. Choose and record
an unsigned 32-bit seed in advance. Omit the option to skip inference.
The stress demo has shared batches and intentionally produces a nested
UNKNOWN with reason `repeated_group`.

Only opt in when test rows are independent draws from the same population,
separate from training, and test labels under the null are exchangeable
relative to fixed metadata predictions. For instance, repeated visits or
site-specific sampling can invalidate unrestricted label shuffling. Unique
IDs cannot establish independence. Never rename groups to bypass checks.

Read `metadata_test` separately from status and exit code. A CLEAR report
can contain an experimental signal. An UNKNOWN inside this section means
no estimate was made. Other reports and paired decisions are unchanged.

- `practical_warning` preserves the configured strict lift comparison.
- `p` tests whether agreement is unusually high under random label
  assignment with the same class totals. Training fits stay frozen.
  The global majority score stays constant, so counting correct predictions
  gives the same upper tail as lift. Sort by sample ID, then independently
  shuffle copies of the labels 499 times with Python Random. Include ties
  and report (extreme + 1)/500 as an exact fraction. This is a Monte Carlo
  estimate with finite resolution. Near .05 the sampling standard error
  is about .01. Do not retry seeds until a result crosses the cutoff.
- `signal` requires positive lift and p at most .05. Low p does not prove
  reliance, leakage, causation or operational importance. A missed signal
  cannot establish absence. Repeated feature searches need a separate
  multiplicity plan and fresh evaluation. No adjustment is performed.
- `hoeffding_95` bounds expected paired accuracy gain for fixed predictors
  using differences in [-1,1]. It can be wide and include zero even with
  a signal. It addresses a different question from exchangeability and
  excludes uncertainty from refitting. Interpret it as a marginal bound
  before screening for availability, without conditional coverage claims.

The test abstains on cross-split overlap, repeated test entities, groups or
hashes, missing or extra predictions, a single class in either split, constant
test predictions, fewer than ten test rows or fewer than ten with at least
two training examples in their category, or over five million row-shuffles.
Malformed files still fail validation. Coverage counts rows with any training
match, including singleton categories (`rare_rows`). Only unseen categories
use the global fallback. All rows contribute to the statistic. Inspect low
coverage and class imbalance manually. No raw feature values are added.

See the [study and limitations](../benchmarks/metadata-results.md),
[Hemerik and Goeman on random permutations](https://pmc.ncbi.nlm.nih.gov/articles/PMC6405018/)
and [Hoeffding's inequality](https://mathweb.ucsd.edu/~xip024/Teaching/Math281C_Spring2020/lect3.pdf).

## Grouped metadata

When each independent group has one binary outcome and one categorical
value, append `--metadata-groups` to inspect, or pass `metadata_groups=True`
to `inspect_splits`. Choose this mode or `--metadata-iid SEED` in advance.
For example, if multiple recordings belong to one speaker, use the same
group for all their recordings and split whole speakers. Keep a separate
sample ID per recording. Never group by the target.

The optional `metadata_test` fits both predictors again, giving each training
group one vote and resolving ties lexically. Categories seen in fewer than two
training groups use the overall group majority. Coverage is the fraction of
test groups meeting that support rule. Each test group contributes once,
including fallbacks. `lift` is the group accuracy gain. `row_lift` and
`practical_warning` retain the legacy row-based comparison. Neither top-level
status nor exit code is changed by experimental inference.

The table has true labels in rows and predictions in columns, with the
training majority first on both axes. Under exchangeability conditional on
fixed fits and class totals, the bottom-right count follows a hypergeometric
distribution. Each extra aligned positive increases correct predictions by
two at fixed margins. Summing the exact upper tail including ties gives a
[one-sided Fisher test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.fisher_exact.html)
without a seed or Monte Carlo error. Constant predictions give p = 1.
A signal requires positive group lift and p at most .05. The marginal
Hoeffding interval uses the number of test groups and assumes independent
identically distributed groups. It excludes refitting uncertainty.

UNKNOWN means no grouped estimate. Check reasons for mixed targets or
metadata in either split, entities or digests spanning groups, split overlap,
incomplete predictions, unequal or nonbinary class sets, fewer than ten
groups per split, fewer than ten supported test groups or over 2,000 test
groups. Repeated copies within a group add no votes.

Use only for one prespecified field. Dependence between groups, site effects,
selection or informative sampling may invalidate exchangeability. The test
cannot establish model reliance. Do not collapse changing outcomes or
categories to force eligibility. See [the study](../benchmarks/group-results.md).

## Class reports and subgroup uncertainty

Append `--class-report` or pass `class_report=True`. The classification
section gives clean and degraded confusion matrices (true rows, predicted
columns), class support, predicted counts, precision and recall. Balanced
accuracy is the unweighted mean recall across represented true classes.
Zero denominators give null. Labels include prediction-only classes.
Incomplete prediction IDs leave the section UNKNOWN. The 128-class limit
bounds matrix size. Class names and support can be sensitive.

For ordered outcomes supply `--ordinal low,medium,high` or
`ordinal=["low","medium","high"]`. This enables the report and
[quadratic weighted kappa](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.cohen_kappa_score.html).
Specify a unique order covering all observed and predicted labels. Extra
declared levels retain their positions. Use only when squared distances
between ranks are defensible. Kappa is one minus observed squared rank
disagreement divided by expected disagreement under independent margins.
Zero expected disagreement gives null. Never infer severity from sorting IDs.

Within each reporting slice, calculate paired clean minus degraded accuracy
per group and average groups equally. This can differ from the existing
row-weighted drop. Marginal 95% Hoeffding intervals assume independent
groups, a fixed classifier and a prespecified slice. Require at least ten
groups and the policy support minimum, whichever is larger. Withhold bounds
on split overlap, repeated test content or entities crossing test groups.
Check reasons on every slice. Bounds can be very wide. No simultaneous
coverage or independence across slices is claimed.

## Optional two-step review

Use `--vectors vectors.csv --radius 2` or pass `radius=2` with vectors.
The default radius remains one. At radius two, prefer one-step neighbors,
then check total absolute byte difference two, including changes in two
coordinates. Exact overlaps remain separate. Report a single witness with
distance and changed coordinates. This opt-in rule may trigger REVIEW.
Reject wider searches above 60 million potential byte comparisons
(unique training vectors × test rows × width). The [control study](../benchmarks/probe-results.md)
shows how quickly natural alerts can rise. This is not a perceptual metric.
