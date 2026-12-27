# Classification diagnostics

Use `trialgate inspect` to investigate hard-label predictions. These checks
produce a review report separate from paired score qualification. Choose
the split boundaries and tolerances before inspecting test results.

## Inputs

1. Export a trusted train/test inventory. Use the exact CSV header below.
2. Evaluate the same classifier twice on every test sample. Keep model
   weights, inference settings and label mapping fixed. Change only the
   intervention named in the diagnostic policy.
3. Export both predictions on one row per test ID. Run from the checkout.

    python -m trialgate inspect cases.csv predictions.csv examples/diagnostics.json -o report.json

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
| UNKNOWN | 2 | At least one check is unresolved. |
| REVIEW | 1 | At least one configured threshold triggered. |
| CLEAR | 0 | No configured check triggered. |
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
