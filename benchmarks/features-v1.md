# Feature family study v1

Exploratory plan before scoring. File shape, uniqueness and provenance checked.
Commit locally before measurement. No external registration or production claims.

## Method

One family of 1–16 prespecified fields, separate univariate predictions.
Training rows weigh 1/group size. Use the weighted majority with lexical
ties overall and per category or training quartile. Lower inverse empirical
CDF edges, include equality on the left, collapse repeats, omit the maximum.
Require two distinct training groups per bin else use global fallback.
All test rows count. Reject malformed, missing and nonfinite fields and
inexact inventory joins. Require disjoint splits, nested entities, no repeated
content, complete prediction IDs, >=10 groups per split and same class
sets of size >=2. Require supported rows in >=10 test groups per field.
Abstentions count as p=1 for correction and remain unknown.

Compute accuracy differences within groups then average across test groups.
Use one-sided exact binomial sign test on group wins versus losses excluding
ties (all ties p=1). Under null, independent non-tied signs have probability
of improvement <=1/2 conditional on the fit. Holm across the entire family,
alpha .05, signal requires adjusted p <= .05 and positive mean lift. Include
marginal fixed-fit Hoeffding interval as in v0.5.3. Do not change eligibility,
existing modes or the practical warning.

## Controls

300 independent Python Random seeds 504000–504299 (nominal half-width
about 2.5 points near 5%). 32 training then 32 test groups with three
rows each. Uniform binary group label flipped independently per row
with probability 1/4. For each row draw flip via randrange(4)==0, then
uniform integers x,z in 0..999, a binary category and integer 0..99.
Compare paired null, 35% and 100% arms. If last draw below strength,
replace x by 500*label + x%500. Four fields: numeric x, numeric z,
categorical binary draw and categorical floor(z/250). Unique row hashes.
Measure raw versus adjusted any-signal on null, adjusted x detections,
non-x false alerts, unavailable, mean lift and 95% Wilson bounds by arm.
Screen for >=95% availability, upper adjusted null bound <=8%, lower
perfect proxy detection bound >=90%. Report misses even on failure.

## Recorded features

UCI 189: split sorted numeric subject IDs odd train, even test. Target
motor_UPDRS >=20 (arbitrary sensitivity cutoff, no clinical meaning).
Use age, test_time as numeric and sex categorical. Hash 16 voice measures.
UCI 275: seven-day blocks since 2011-01-01, first 52 train then test.
Target cnt >=150. Numeric hr, temp and hum, categorical workingday and
weathersit. Hash date through windspeed. Exclude component counts.
For each dataset also run a separate positive control family appending
numeric 1000*target + row_index%100. Pair constant predictions across
conditions. Report group variation, lift, win counts, raw and adjusted p,
unknowns and planted detections. Temporal dependence makes bike results
descriptive. No inference across datasets or arms. Independently recompute
the real fits and compare all sign tails and adjustments. Freeze results
separately from earlier studies. New designs require fresh evidence.
