# Mixed metadata study v1

[Protocol](features-v1.md) committed at
`a5b25fe40bdc932dab735f13b6eab2d383693c33` before scoring.
[Method](../docs/features.md) · [Harness](features.py) · [Frozen results](features-v1.json)

## Synthetic controls

300 independent replicates per arm, shared draws across arms, four fields
per family. No abstentions. Counts require positive lift. Intervals are
marginal 95% Wilson intervals across replicates.

| Replacement | Any raw signal | Any Holm signal | Adjusted x hits | Other fields flagged in families | Mean x lift |
|---|---:|---:|---:|---:|---:|
| None | 20 | 4 | 2 | 2 | −0.34 pp |
| 35% | 133 | 58 | 57 | 3 | 13.66 pp |
| 100% | 297 | 294 | 294 | 3 | 45.06 pp |

Without planting, at least one false alert occurred in 6.67% of raw
families (4.36–10.07%) and 1.33% after correction (0.52–3.38%).
Adjusted x sensitivity was 19% (14.96–23.82%) and 98% (95.71–99.08%).
The screening goals passed, but the weaker intervention was missed 243
times. Even full replacement missed six times. Quartile cuts need not align
with the separating boundary. Seed 504151 gained 20.83 points yet won only
16 groups against eight losses and eight ties. Do not infer absence from
silence. Other-field counts can overlap x hits.

## Recorded metadata

Each dataset uses one prespecified split. The following results exclude
the deliberately planted field. Lift is an equally weighted mean of group
accuracy gains against a training-only majority.

| Source and field | Wins / losses / ties | Lift (pp) | Raw p | Holm p |
|---|---|---:|---:|---:|
| Telemonitoring age | 5 / 3 / 13 | 9.90 | .3633 | 1 |
| Telemonitoring time or sex, each | 0 / 0 / 21 | 0 | 1 | 1 |
| Bike hour | 51 / 2 / 0 | 34.78 | 1.59e-13 | 7.95e-13 |
| Bike humidity | 48 / 5 / 0 | 16.96 | 3.54e-10 | 1.42e-9 |
| Bike temperature | 29 / 0 / 24 | 14.03 | 1.86e-9 | 5.59e-9 |
| Bike working day or weather code, each | 0 / 0 / 53 | 0 | 1 | 1 |

Six of 21 held-out participants and all 53 held-out weekly blocks had
varying labels. Both separate augmented families detected the planted
numeric proxy (17 wins, no losses on voice and 52 wins, one loss on bikes).
All fields were estimable. Weekly dependence, seasonality and distribution
shift mean the bike p-values are descriptive calculations under a hypothetical
independence assumption. Ordinary predictors like hour are not evidence of
leakage. The voice threshold is arbitrary, with no clinical interpretation.
Paired predictions are constant placeholders. No deployed models were tested.

## Reproduce

Run `python -m benchmarks.features --download --check` once, then
`python -m benchmarks.features --check` offline. Downloads are pinned by
SHA-256 and stored under ignored runs/advanced/. Omit --check for JSON.
Synthetic arrays contain wins, losses, exact mean lift and adjusted signal.
Run `python -m benchmarks.check_features` with optional SciPy (checked on
1.15.1). This [independent implementation](check_features.py) reads the
source CSVs again, rebuilds weighted bins with integer counts, refits all
families and checks decisions with SciPy binomial tails and a separate
Holm calculation. It also compares real probabilities and Wilson bounds.
The study cases are now regression data.

## Data attribution

Both sources are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [design](features-v1.md) specifies derived targets, splits, transformations
and controls. No source rows are redistributed.

- Tsanas & Little (2009), [Parkinsons Telemonitoring](https://doi.org/10.24432/C5ZS3N),
  UCI 189. 5,875 recordings across 42 participants. Interpolated scores
  create repeated, dependent labels within participants.
- Fanaee-T (2013), [Bike Sharing](https://doi.org/10.24432/C5W894), UCI 275.
  The [catalog](https://archive.ics.uci.edu/dataset/275/bike-sharing-dataset)
  lists 17,389 instances. The pinned hourly CSV contains 17,379 rows.
  Use the file as supplied with no imputation. The last block is partial.
