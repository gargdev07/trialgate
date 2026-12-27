# Metadata reliability study v1 — design before measurement

Keep results.json and seeds 0–19 for regression only. Commit this design before
running the study. Record the commit separately. This is an exploratory plan,
without external registration. Any method change requires new confirmation data.

## Estimand and test

One prespecified categorical field, one test per independent experiment.
Reuse both existing training-only predictors unchanged, including lexical ties
and unseen fallback. Keep the practical warning at lift strictly above 0.20.
Separately test exchangeability of held-out labels relative to fixed predictions
conditional on training and test class counts. The alternative favors unusually
high lift. Permute labels across test rows 499 times with replacement across
draws (Python Random, seed 502 for individual reports, study seed per replicate).
Count ties as extreme. Use (extreme + 1)/500 <= .05 AND positive lift for
an experimental signal. The majority score is permutation invariant. No feature
selection or multiple tests within a report. No inference comparing study arms.
Give a separate conservative 95% Hoeffding interval for population mean lift
with fixed predictors, radius sqrt(2 log(40)/n), clipped to [-1,1].

Require declared iid test rows and exchangeability under the null. Abstain on
split overlap, repeated test entity, group or digest, incomplete predictions,
fewer than two classes per split, fewer than 10 test rows, fewer than 10 test
rows with a category seen at least twice in training, constant test predictions
or over 5 million row-draws. Reject malformed input. No cluster inference.
Record abstentions separately for the experimental rule. Never change status.

## Independent simulations

Use 400 independent synthetic replicates (seeds 502000–502399), giving about
±2.2 percentage points nominal precision near 5% and ±5 near 50%. Each uses
256 train then 128 test rows. For each row draw uniform class and independent
category from four values, then a uniform integer 0–99 using Python Random
with the replicate seed. Replace category by class if the integer is below
0, 15 or 100 respectively, pairing arms on the same draws. Use matching
constant zero clean/degraded predictions, unique row identities, alternating
subgroups. Use a separate permutation seed 1000000 + replicate seed.
The oracle identity mapping gains 11.25 points in expectation at 15%,
below the practical threshold. The learned rule may do worse.

Report TP/FN for each planted arm, FP/TN on the shared null once, abstentions,
mean lift, coverage, conditional alert rates with 95% Wilson intervals,
paired warnings also seen on null, and elapsed time. Screening targets:
at least 90% available per arm, upper Wilson null limit <= 8%, lower strong
limit >= 95%, more weak detections than legacy in absolute count. Report all
failures. No promotion to default even if all pass.

## Public-data sensitivity check

Use pinned Iris and Digits, fresh partition seeds 20–29 with validate.py's
control and proxy construction, identical clean/degraded centroid predictions.
Use permutation seed 502 + split seed. Report counts by dataset and strength,
including abstentions. Treat independence solely as a hypothetical simulation
assumption here. Subject identities are unavailable and splits reuse records.
No pooled inference, population validation or targets on these runs.
Do not infer that any classifier uses the planted field.
