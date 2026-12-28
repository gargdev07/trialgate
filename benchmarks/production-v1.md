# Candidate validation protocol

Use the [NYC TLC January 2024 yellow taxi file](https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet)
with SHA-256 c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510.
See the [publisher's documentation](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
Select January pickups with zone IDs 1–265, fare_amount between 0 and
1,000 dollars and trip_distance between 0 and 200 miles, inclusive.
Record exclusions. Keep one unit per observed pickup zone and hour of
day. Compare a constant $15 baseline to a simple retrospective rule of
$3 plus $3.50 per mile. Round both target and estimate to cents using
DuckDB round. Require mean unit MAE no greater than the baseline.
Distance is known after the ride. This is a software stress test with
correlated records and an illustrative rule, unsuitable for fare setting.

Use independent SQL aggregates and decimal half-even rounding for
all units. Run three processes concurrently on identical immutable
evidence, two with the complete export and one missing its last row.
Require identical reports for both complete jobs, agreement on all
counts, scores and decisions, and rejection of the incomplete job.

For decision error checks use the first 256 sorted units, first 16
retained trips per unit (or fewer when necessary). Compare perfect,
tied, observed and deliberately degraded exports, plus a missing-row
control. Count incorrect authorizations and incorrect blocks separately
against independent arithmetic. These are designed controls and repeated
exposures, without population-level error-rate inference.

Repeat the [two project protocols](scale-v1.md) and frozen 0.8 study
without changing model tuning. Do not infer external adoption.
