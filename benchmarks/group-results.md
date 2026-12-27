# What changes when each group gets one vote?

Counting repeated observations as independent produced 28 false alarms
in 400 simulated controls. Grouping produced five. The practical rule
produced three, but detected fewer weak signals. Keep inference opt-in.

[Protocol](groups-v1.md) committed as
`ebd98865486d17cfadec06796fec48d7ba80ca30` before scoring.
[Harness](groups.py) · [Frozen runs](groups-v1.json) · [Method](../docs/diagnostics.md#grouped-metadata)

## Independent simulations

Counts below are alerts out of 400 per condition. The practical rule uses
row-weighted training and scoring. The invalid comparator uses the grouped
fit but repeats each held-out prediction according to group size in Fisher's
test. It illustrates pseudoreplication and is **not** the v0.5.2 iid mode.

| Replacement | Practical | Invalid repeat counting | Grouped | Grouped rate (95% Wilson) | Mean group lift |
|---|---:|---:|---:|---:|---:|
| None | 3 | 28 | 5 | 1.25% (0.54–2.89%) | −0.05 pp |
| 35% | 146 | 367 | 315 | 78.75% (74.48–82.48%) | 16.97 pp |
| 100% | 400 | 400 | 400 | 100% (99.05–100%) | 49.93 pp |

Grouped results include 395 true negatives, 85 weak misses and no perfect
proxy misses. All screening criteria passed. Coverage was 100% across
conditions. The discrete test can be conservative, especially with constant
fits and imbalanced outcomes. A low false alarm rate here does not establish
calibration on arbitrary populations. Intervals describe repeated simulations
within each condition. Conditions share draws. The comparison with the
practical rule changes both weighting and the decision criterion.

## Two real repeated-measure datasets

Ten overlapping half-splits per dataset. Counts are alerts out of ten.
Only the recorded field is a naturally occurring metadata comparison.
Other fields are planted controls on genuine labels and group sizes.

| Dataset and field | Practical | Invalid repeat counting | Grouped | Mean group lift |
|---|---:|---:|---:|---:|
| Mice, independent control | 0 | 3 | 0 | 0.83 pp |
| Mice, 35% | 2 | 8 | 5 | 15.00 pp |
| Mice, 100% | 10 | 10 | 10 | 51.39 pp |
| Mice, recorded treatment | 0 | 0 | 0 | −2.50 pp |
| Voice, independent control | 0 | 0 | 0 | −9.38 pp |
| Voice, 35% | 0 | 0 | 0 | −13.13 pp |
| Voice, 100% | 3 | 10 | 10 | 21.88 pp |

Grouped mode estimated all 70 reports. The existing iid mode correctly
abstained on all 70. With only 16 held-out recording groups, the weak proxy
missed every time. The learned mapping can underperform the majority class.
No alert on recorded treatment cannot establish independence. Reused records
preclude independent split-level confidence intervals. No production model
was evaluated. Constant paired outputs isolate metadata diagnostics.

## Reproduction and provenance

Run `python -m benchmarks.groups --download --check` once. Then run
`python -m benchmarks.groups --check` offline. The loader verifies both
SHA-256 pins before use. Raw files stay in ignored `runs/group503/`.
Omit --check to print results. First study run on Windows CPython 3.13.7
took about 25.2 s synthetic, 3.3 s mice and 0.36 s voice excluding loading.

For a second implementation, run `python -m benchmarks.check_groups` with
SciPy available (checked with 1.15.1). It reads the CSVs separately, refits,
reconstructs tables, compares [one-sided Fisher probabilities](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.fisher_exact.html),
decisions, lifts and Wilson intervals. It imports no TrialGate code. The main
test suite also enumerates label assignments through eight groups.

- Higuera, Gardiner & Cios (2015), [Mice Protein Expression](https://doi.org/10.24432/C50S3Z),
  UCI 342. Strip the final measurement suffix from MouseID, yielding 72 mice
  with 15 rows each. Map Ts65Dn to 1, Control to 0. Hash only the 77
  measurement cells. Do not use the composite class as metadata.
- Little (2007), [Parkinsons](https://doi.org/10.24432/C59C74), UCI 174.
  Use status and hash only measurement cells. The [catalog](https://archive.ics.uci.edu/dataset/174/parkinsons)
  reports 31 people. Removing the final recording suffix from name yields 32
  prefixes across 195 recordings (29 with six and three with seven). Treat
  these as recording groups only. Subject identity and independence remain
  unresolved. No patient-level validation or clinical conclusions follow.

Both UCI sources are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Only derived study summaries and counts are distributed. Never infer independence
from ID uniqueness. Future studies need verified identities, new populations
and a justified design for within-group variation.
