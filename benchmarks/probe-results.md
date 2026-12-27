# Matched probability study and classification checks

[Design](probe-v1.md) committed at `4717d2dbb311a0da91a06e285282715756ec7d6e`
before scoring. [Implementation](probe.py) · [Frozen results](probe-v1.json)
· [Interpretation](../docs/probe.md)

## Distribution shift and sensitivity

For Banknote, move skewness given kurtosis (source spelling curtosis).
For Heart, move age given maximum heart rate and sex. Each comparison uses
the same eligible test rows and 30 shuffles per arm. Unrestricted shuffling
produced combinations below the training support minimum on 10.72% of
Banknote and 11.32% of Heart interventions. Matching eliminated those
combinations by construction. This says nothing about unmeasured constraints.

Table entries with a slash give global / matched results. Drop is measured
in percentage points. Brier changes are increases in unscaled loss.
Total variation is mean probability movement on a 0–1 scale.

| Dataset and model | Clean accuracy | Drop (pp) | Brier change | Total variation |
|---|---:|---:|---:|---:|
| Banknote forest | 99.33% | 26.17 / 22.27 | .3312 / .2954 | .2481 / .2094 |
| Banknote Gaussian NB | 84.44% | 3.10 / 6.31 | .0534 / .1057 | .0993 / .0708 |
| Banknote blind forest | 98.22% | 0 / 0 | 0 / 0 | 0 / 0 |
| Heart forest | 76.04% | 0.14 / 1.01 | −.0051 / .0053 | .0760 / .0626 |
| Heart Gaussian NB | 73.96% | −1.42 / 0.03 | −.0186 / .0032 | .0435 / .0311 |
| Heart blind forest | 78.13% | 0 / 0 | 0 / 0 | 0 / 0 |

All 450 held-out Banknote records and 96 of 101 Heart records were
eligible. Full-test class reports and cohort-specific accuracy use different
denominators on Heart. Both models excluding the tested feature had zero
movement. On Banknote the forest lost less accuracy with matching while
Gaussian NB lost more. The direction of Heart Brier changes reversed.
These differences do not rank the methods by correctness. Different swaps
ask different questions. Lower movement alone is not evidence of greater
realism. These splits and fitted models are shared across comparisons.

## Near-duplicate review burden

The radius-two check found all ten planted variants. Nine were reported at
distance two. Iris seed 43 already had a closer training neighbor at distance
one. Counting repeated test appearances across five splits gives the following counts.

| Source | Test appearances | Natural distance one | Natural distance one or two |
|---|---:|---:|---:|
| Iris | 191 | 5 | 52 |
| Digits | 2,251 | 0 | 0 |

The larger radius increased alerts sharply on Iris. These records are
unaltered, without ground truth for leakage. Retain the one-step default.
Proximity has no general perceptual interpretation. Do not infer production
false-positive rates from dependent splits.

## Reproduce

Use the optional [benchmark environment](joint-results.md#reproduce-and-independently-check)
from the checkout root. Raw inputs stay in ignored runs/ directories.

    python -m benchmarks.probe --download --check
    python -m benchmarks.probe --check
    python -m benchmarks.check_probe

The explicit download retrieves missing checksum-pinned files. The last two
commands run offline. Omit --check for JSON. The [independent checker](check_probe.py)
rebuilds cohort membership, NumPy quartiles, donor plans and the six bound
export hashes covering 102,486 probability vectors, including two identity
runs per model. It walks fitted tree arrays directly and uses Gaussian log
densities for NB. It checks score changes and ranges, class rates and
confusion matrices, [synthetic ordinal cases](ordinal-v1.json) against
scikit-learn, and vector distances by brute force. It shares the original
training library, data and assumptions. No external validation is claimed.
Three-way and higher probability outputs have synthetic tests only.

## Attribution and limitations

Both new sources are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
No source rows are distributed. The previous [Iris and Digits sources](README.md)
remain unchanged.

- Lohweg (2012), [Banknote Authentication](https://doi.org/10.24432/C55P57).
  Keep the first occurrence of each numeric feature vector. 1,372 rows
  became 1,348 after removing 24 repeats, with 898 training rows.
- Janosi, Steinbrunn, Pfisterer & Detrano (1989),
  [Heart Disease](https://doi.org/10.24432/C52P4X). The pinned file has
  303 rows, 202 training. Exclude ca and thal due to missing values. Map
  num > 0 to the positive class. Treat the other fields as numeric model
  inputs, including category codes. No clinical conclusions follow.

Record uniqueness cannot establish independence or source separation.
One split per dataset, no tuning, no external model validation. No claims
about real-world use or decision policies follow from these exercises.
