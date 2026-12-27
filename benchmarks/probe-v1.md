# Distribution-aware reliance and classification closeout study v1

Design recorded before scoring. Inspected schemas, file hashes, missing values
and duplicate counts only. Local commit, no external registration.

## Paired interventions

Use 1–4 selected and 1–4 disjoint context fields. Fit numeric quartiles on
training data only with equal group weights. Match categorical values exactly.
For each held-out row require that its selected-bin and context-bin combination
occurs in at least two training groups. Keep supported rows in context blocks
with at least two distinct raw selected tuples. Require ten eligible rows and
>=50% coverage, otherwise abstain. One row per held-out group. Describe the
eligible subset explicitly. No causal, exchangeability or population claims.

Compare global and within-context joint permutation on the SAME eligible rows,
30 shuffles each, Python Random 506, lexical IDs, sorted context blocks.
Report changed inputs, flips, accuracy drop, mean total variation, increase in
unscaled multiclass Brier loss and rate of selected/context combinations
below training support. Include repeat ranges, identity and deterministic
repeat checks. Quantize probabilities to millionths using largest remainder.
Preserve other inputs and model fit. No significance or pass thresholds.
Restricted interventions must never leave supported bin combinations.
Coarse support does not guarantee realistic full records.

## Data, models and checks

Pin UCI 267 Banknote Authentication (remove identical rows after the first,
normalize decimal notation, probe skewness given curtosis), UCI 45 Heart
Disease (exclude ca and thal with missing values, binary num > 0, probe age
given numeric thalach and categorical sex). Use remaining raw measurements,
numeric model inputs. One group per unique record. Shuffle indices Random(506)
per dataset, first floor(2n/3) training, fit in source order. Assume distinct
records for a sensitivity exercise only. Resolve identical input duplicates
before splitting, reject conflicting labels.

GaussianNB defaults and 51-tree RandomForestClassifier(random_state=506),
plus the same forest excluding the selected feature. Blind controls should
give zero changes. Rebuild fits, plans, probability scores and support with
an independent implementation. Report all shortfalls. Include a controlled
fixture where hard predictions stay fixed despite probability movement,
a correlated discrete fixture, and unsupported strata. Do not select models
or vary bins after scoring. Review per-class metrics against scikit-learn.

Separately test optional Manhattan radius two on the pinned Iris and Digits
data with validate.partition seeds 40–44. Count natural matches and recovery
of a training vector modified by two units on coordinate zero, excluding
the case where it is already present. Independently compare with brute force.
Report natural matches as review burden, never confirmed leakage.
Historical datasets recur. No independent split-level inference.
