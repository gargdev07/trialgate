# Prespecified joint and reliance checks v1

Exploratory design before scoring. File counts, class vocabulary, uniqueness
and schema inspected. No external registration.

## Separate estimands

Add one prespecified 2–4 field tuple to the v0.5.4 family. Cross the existing
training-only bins. Same group weights, support and fallback. Compare paired
group accuracy with (a) the majority and (b) every constituent alone. Require
positive mean gains and one-sided sign evidence against all comparators.
Use their maximum p as an intersection-union test then Holm across singles
and the tuple, alpha .05. Abstain on insufficient support or invalid groups.
This screens these specific learners, without claiming statistical interaction.

Separately freeze one deterministic model. For independent test rows run an
identity control then 30 independent joint shuffles of the chosen fields
(Random 505, fresh sorted sample IDs each time). Keep other inputs and labels
fixed. Recheck clean outputs, donor plans and coverage. Report hard-label
flips, lost/recovered correctness, mean accuracy drop and repeat range as
descriptive sensitivity. Reject bad exports. No decision thresholds, p-values
or causal conclusions. Unsupported grouped tests and missing evidence stay
unresolved. Existing verdicts unchanged.

## Controls and data

300 independent synthetic seeds 505000–505299 (~2.5 percentage points
nominal half-width near 5%). Random binary y, a, b then integer 0–99 per
row via randrange. First 128 train then 96 test. Replace b by a XOR y if
draw < 0, 50 or 100 respectively, pairing arms. Count joint hits and misses,
any single alerts, unknowns and Wilson 95% bounds. Screen for >=95%
availability, null upper <=8%, full lower >=90%. Keep optional regardless.

UCI 17 and 109, pinned CSVs. Hash all feature cells excluding ID and target.
Shuffle row indices with Random(505), first floor(2n/3) train. One group
per unique record, no claims about subject identity. Recorded pairs:
radius1 and texture1 on WDBC, Alcohol and Flavanoids on Wine. Fit a
scikit-learn decision tree and 51-tree random forest (seed 505, default
settings otherwise) on all measurements. Evaluate the pair screen and
joint permutation responses. Compare a negative-control tree omitting
both fields. No tuning, thresholds or model selection on these splits.

Separately plant complementary categorical codes a and b per source row.
Draw a uniformly over K classes with Random(505 + dataset ID) in file order,
b = (sorted class index - a) mod K. Fit a tree using just the codes and
contrast with the full recorded-feature tree that ignores them. Expect
positive drop for the code tree, zero flips for controls. Check actual
outcomes even on failure. Independently rebuild joint tables, sign tests
and model predictions for all real cases, including every perturbation.
Report model accuracy, comparison limits and screening failures. No
production, clinical or natural shortcut claims.
