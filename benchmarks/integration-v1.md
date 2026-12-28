# Integration study plan

Test the same offline package through Python, CI and an explicit local
MLflow client. Use fitted scikit-learn regressors with no hyperparameter
search. Freeze the holdout labels separately from both prediction vectors.

| Dataset | Fit | Holdout | Features |
|---|---|---|---|
| scikit-learn diabetes | First 330 rows | Remaining 112 | All ten inputs, unscaled |
| UCI Bike Sharing daily counts | Indices 7 through 364 | Indices 365 through 730 | Lags 1 and 7 of total rentals |

Use the [existing UCI ZIP and attribution](forecast-v1.md). For each dataset
fit `DummyRegressor(strategy="mean")` and `DecisionTreeRegressor(max_depth=4, random_state=8)`.
Group consecutive holdout rows into four nearly equal chunks with
`numpy.array_split`. Require both mean and maximum chunk MAE no greater
than baseline. The chunks test routing and denominators. They are not
independent replications. The ordered splits are a software test only.

Compare each chunk with independent Decimal arithmetic from original
labels and model outputs. Require exact agreement after rounding to 12
places, identical gate decisions and report digests between CLI and SDK,
and matching summary tags read back through MLflow. Drop a prediction,
change a target and alter the plan as negative controls for each dataset.
Retain all failures. No inference about clinical use or future demand.

Measure wall time and peak Python allocations for 100, 1,000 and 10,000
synthetic sample rows in four units with fixed inputs. Run three repetitions
per size in one process. Record medians and maximum traced peak. Model
fitting, tracker calls and CI startup are excluded. No timing gate.

Inspect the GitHub action on push and portable JUnit output separately.
No unsolicited PR comments, remote tracking, third-party deployments or
claims of independent practitioner adoption.
