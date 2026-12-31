# Find regressions hidden by a pooled score

Run the synthetic example from the repository root with a fresh output path.

```sh
python -m trialgate subgroups examples/subgroups.json examples/subgroups.csv --expect-plan 8aba3f9b1b7fbe1e371a052b234d75054dd0bcdf12766d0d80d7556af60c66c8 -o groups.json
```

Expect exit 2 and one reversal. Overall MAE improves by one unit. Region B
worsens by one. The intersections with device have just one observation
each and remain insufficient. This small example illustrates arithmetic
only. Do not use its sample thresholds for inference.

The SDK call is `trialgate.subgroups.audit(raw_bytes, plan, expect_plan=pin)`.
The result always has gate UNKNOWN. Invalid evidence raises SDK InputError
or returns CLI exit 3. Preserve the original report when changing criteria.

## Build a comparison

Copy [the plan](../examples/subgroups.json). Point target, candidate and
baseline at distinct columns. Use a unique key of one to four ID columns.
Use MAE or RMSE for decimal forecasts, or accuracy for hard labels. In JSON
the metric names are lowercase. Accuracy reports fractions correct. Positive
advantage always favors the candidate. Scores use the same complete pairs
in each group. Empty scoring fields stay missing and are counted. Empty
group labels appear as null. Additional columns are ignored.

Declare up to 12 partitions of one to four columns each. Each partition
covers the submitted population independently. Do not add counts across
partitions. The report covers observed cells only. Independently reconcile
the expected population to detect missing rows or absent categories.
Use opaque identifier values and keep the private output out of source control.

Freeze the design, thresholds and plan digest before accessing outcomes.
Use `trialgate.core.digest(plan)` and retain the pin independently. A pin
checks identity only. It cannot establish declaration timing. Label
post-hoc groups exploratory. A reversal means opposite observed directions
with sufficient support. It does not imply statistical significance or
authorize a change to the original gate.

## Choose uncertainty units

- `{"kind":"paired"}` samples complete rows as independent units.
- `{"kind":"cluster","column":"subject"}` resamples complete groups
  with replacement, weighting the point estimate by observations.
- `{"kind":"block","column":"period","length":2}` uses overlapping
  contiguous time blocks. Supply consecutive integer periods without
  leading zeros. Each draw resamples entire periods and retains empty
  periods within a subgroup. Support counts occupied, aligned full blocks.
  Freeze block length using development data. This is a sensitivity check,
  not a joint correction for repeated subjects and serial dependence.

Set minimum_rows and minimum_units before running. Intervals use paired
percentile resampling with 200 to 10,000 draws. Fewer than 95% valid
draws suppress the interval. Point estimates may remain visible for
underpowered groups. Intervals are marginal. For paired seed and time
resampling use the separate [forecast study](verification-controls.md).
The input limit is 16 MB, with at most 1,000 observed cells, one million
row memberships and 50 million unit draws.

The default test is none. Use holm_sign_flip only where exchanging
candidate and baseline within independent units is justified under the
null. It estimates the one-sided probability of deterioration by random
arm swaps within each row or whole cluster, with a plus-one correction.
For RMSE the test uses the difference of summed squared errors.
The Holm family includes all observed declared cells across partitions,
including insufficient cells conservatively counted at probability one.
Exploratory cells receive no p-values. Time-block analyses reject this test.
