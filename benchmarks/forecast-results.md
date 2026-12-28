# Forecast validation on daily bike rentals

The [plan](forecast-v1.md) was committed locally in `3c9175c` before scoring.
The [runner](forecast.py) checks [frozen results](forecast-v1.json).
Source data are from Hadi Fanaee-T, [Bike Sharing](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset),
UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The benchmark derives rolling forecasts and simulated availability records.
No source rows are distributed.

| Forecast | Daily predictions | MAE | RMSE |
|---|---:|---:|---:|
| Trailing seven-day mean | 724 | 718.35 | 1006.76 |
| Yesterday | 724 | 734.43 | 1068.68 |
| Same weekday last week | 724 | 933.52 | 1341.11 |

Both metrics met the predeclared bounds. A separate Decimal calculation
reconstructed demand from casual and registered rentals and repeated the
comparisons without using the exported predictions. Scores agreed within
1e-10. For each arm the checker withheld qualification after removing one
prediction, changing its origin, advancing feature availability beyond issue
time or omitting transformation evidence. All 12 interventions yielded
`UNKNOWN` and suppressed comparisons.

## Reproduce

Save the [source ZIP](https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip)
as `runs/bike.zip` and run `python -m benchmarks.forecast runs/bike.zip --check`
from the checkout. The script verifies the archive digest before parsing.
No additional dependencies are required.

These checks exercise one retrospective series with correlated windows,
simple fixed rules and synthetic UTC availability. Actual source release
times and live deployments were not measured. The cross-check shares
the dataset and protocol. It is a separate calculation by the same
project, without independent practitioner adjudication. The controlled
fault count cannot estimate field sensitivity or false positives.
