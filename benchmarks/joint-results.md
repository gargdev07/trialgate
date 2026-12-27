# Joint feature study v1

[Protocol](joint-v1.md) committed at
`62b2d093b8f673f36392b719de76b1ee8ae26232` before scoring.
[Method](../docs/joint.md) · [Frozen runs](joint-v1.json) · [Harness](joint.py)

## Synthetic exclusive OR

Each arm uses 300 paired seeds. All families were estimable. The joint
screen must beat both single-field fits and the training majority. Bounds
are marginal 95% Wilson intervals across independent replicates within arm.

| Replacement | Joint alerts | Quiet | Joint rate (95% interval) | Any single alert |
|---|---:|---:|---:|---:|
| None | 1 | 299 | 0.33% (0.06–1.86%) | 2 |
| 50% | 253 | 47 | 84.33% (79.79–88.01%) | 2 |
| 100% | 300 | 0 | 100% (98.74–100%) | 3 |

All screening goals passed, with 47 partial misses. These fixtures favor
a categorical lookup. They do not validate high-cardinality interactions
or calibrate arbitrary searches. Frozen synthetic arrays contain the two
single decisions followed by the joint decision.

## Recorded fields and real fitted models

Each dataset has one held-out split. Training follows file order after
selecting membership. Numeric screens use training quartiles. Models use
raw numeric values. Columns below show clean accuracy, mean percentage
points lost after moving both fields together and the proportion of changed
hard predictions. The omitted tree is fitted separately without those inputs.

| Data | Model | Clean | Drop (pp) | Flips |
|---|---|---:|---:|---:|
| Wisconsin | Decision tree | 94.74% | 5.09 | 5.09% |
| Wisconsin | Random forest | 95.79% | 0.95 | 1.33% |
| Wisconsin | Omitted tree | 92.63% | 0 | 0% |
| Wine | Decision tree | 98.33% | 17.94 | 17.94% |
| Wine | Random forest | 100% | 7.94 | 7.94% |
| Wine | Omitted tree | 85% | 0 | 0% |

- Wisconsin (379 train, 190 test). Radius and texture improved over the
  stronger single fit by 4.21 points. The joint test missed the cutoff
  (Holm p ≈ .0669). The fitted tree still changed labels. Forest accuracy
  sometimes improved under permutation (drop range −0.53 to 2.11 points).
- Wine (118 train, 60 test). Alcohol and flavanoids improved over the
  stronger single fit by 16.67 points (Holm p ≈ .00647). Both full models
  changed labels. The fields are ordinary measurements. No evidence here
  establishes an undesirable shortcut.

## Planted dependence versus ignoring the same fields

The two complementary codes together reveal the class by modular addition.
Both joint screens flagged and neither constituent flagged alone. Trees
trained only on the planted codes reached 100% clean accuracy and lost
46.74 points on Wisconsin and 63.78 on Wine under permutation. The original
trees ignoring those exact codes had zero flips. These are controlled
interventions on real labels. No natural leakage ground truth is available.

The small held-out sets recur across models and repetitions. Model quality
and effect sizes need fresh external checks. Unique feature vectors do not
certify subject or batch independence. Permuting correlated features can
take a model outside its training distribution. No clinical conclusions,
causal effects or universal alarm rates follow.

## Reproduce and independently check

From a checkout use a separate benchmark environment. The core remains
dependency-free. Tested with CPython 3.13.7 on Windows, NumPy 2.1.3, SciPy
1.15.1, scikit-learn 1.6.1, joblib 1.4.2 and threadpoolctl 3.5.0.

    python -m benchmarks.joint --download --check
    python -m benchmarks.joint --check
    python -m benchmarks.check_joint

The first command explicitly retrieves missing pinned CSVs into ignored
runs/joint/. The latter two run offline. Omit --check for JSON. Different
tree library versions can change fits. Investigate any drift before reuse.
The [independent checker](check_joint.py) imports no TrialGate code. It
refits the same estimator classes, traverses learned nodes directly on
float32 inputs, averages forest leaf probabilities and reconstructs all
ten export digests (38,750 hard predictions including identity). It also
checks real joint tables, SciPy sign tails, Holm values, flips and drops.
It shares the training library and data, so cannot rule out common training
errors. It is a computational cross-check, not an external replication.

## Attribution

Both UCI datasets are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Only derived results are committed. The harness excludes IDs and targets,
splits records, constructs the controls and checks file hashes.

- Wolberg, Mangasarian, Street & Street (1993), [Breast Cancer Wisconsin (Diagnostic)](https://doi.org/10.24432/C5DW2B), 569 records.
- Aeberhard & Forina (1991), [Wine](https://doi.org/10.24432/C5PC7J), 178 records.
