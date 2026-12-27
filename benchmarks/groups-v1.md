# Grouped metadata study v1

Exploratory design committed before scoring. Schema, file digests, group counts
and duplicate feature checks inspected for feasibility. No external registration.

## One test for one prespecified categorical field

Use one label and one category per group in both splits. Require two identical
class vocabularies of size two, no overlap, no entity or content hash spanning
groups, complete prediction IDs and at least ten groups per split. Require ten
test groups with categories represented by at least two training groups. Cap
test groups at 2000. Abstain with reasons on violations. Fit majority per
category and overall using one vote per training group and lexical ties.
Fallback to overall for categories seen in fewer than two groups.

Measure group accuracy minus group majority accuracy. Assuming independent
groups with exchangeable labels under the null conditional on frozen predictions
and label totals, compute the exact upper hypergeometric tail of aligned
positives. This is the one-sided Fisher test, equivalent to testing agreement
at fixed margins. Constant predictions give p=1. Flag only positive lift with
p <= .05. Report marginal 95% Hoeffding bounds as in v0.5.2 using group count.
Keep the legacy row-based >20 point rule and iid mode unchanged.
No inference across arms or datasets. Do not select the best split.

## Independent controls

400 independent Random seeds 503000–503399, giving about 2.2 percentage
points nominal half-width near 5%. For each of 128 training then 64 test
groups draw a uniform binary label, independent binary category, integer
0–99 and repeat count 1–5 uniformly in that order. Use shared draws for
0%, 35% and 100% replacement of category with label in both splits.
The ideal identity mapping gains 17.5 points in expectation at 35%.
Use unique feature digests per row, group as entity and constant paired
predictions. Compare practical flags, grouped signals and a deliberately
invalid row Fisher test repeating the group predictions by group size.
Report alerts, misses, unavailable, Wilson 95% intervals among available
replicates and mean lift. Screening goals for grouped mode are >=95% coverage
per arm, null upper bound <=8%, perfect proxy lower bound >=95%, and
more weak hits than the practical rule. Keep optional regardless of results.

## Real grouped sensitivity checks

Use pinned UCI 342 (72 mice, Genotype) and 174 (32 recording prefixes,
status, source describes 31 people so independence is unverified). Strip
only the final underscore suffix. Hash measurement fields without labels
or IDs. For seeds 503–512 shuffle sorted groups with Random(seed), first
half train. In shuffled order draw binary category then 0–99 per group as
above for paired interventions. Also evaluate recorded Treatment against
Genotype on 342, without assuming a known ground truth for association.
Keep all observations. Record counts and abstentions per dataset, no
intervals across dependent splits. Verify that iid mode abstains and that
replicating a group cannot change group results. Independently cross-check
exact tails with exhaustive enumeration and SciPy. Do not tune on results.
