# Scale protocol

Use UCI Individual Household Electric Power Consumption (Hébrail and Bérard,
[DOI 10.24432/C58K54](https://doi.org/10.24432/C58K54), CC BY 4.0).
Require 2,075,259 source rows. For each row after the first 1,440 with
observed Global_active_power at the current, previous and 1,440th prior
positions, compare a daily lag baseline with previous-row persistence.
Use a single unit, require candidate MAE no higher than baseline and record
all exclusions. Test prefixes of 10,000, 100,000, one million and all usable
rows. Independently recompute from raw columns with integer arithmetic.
Measure one fresh process per size, including file reads and verification.
No speed threshold. This checks data handling, without independence or
prospective forecasting claims.

In disposable clones of [mlflow-example](https://github.com/mlflow/mlflow-example/tree/0651d1c962aa35e4dd02608c51a7b0efc2412407)
and [seaborn-data](https://github.com/mwaskom/seaborn-data/tree/71e2436a092d714350de0fc409ca8a8714e7e78f),
add runnable CI plans and evaluate wine quality using all other columns
and diamond price using carat, depth, table, x, y and z. Use a quarter
holdout with seed 40 and a training mean baseline. Use the wine example's
ElasticNet defaults (alpha and l1_ratio 0.5, seed 42) and a depth-six
regression tree (seed 42) for diamonds. Same one-unit MAE rule. Compare
against Decimal on the original predictions, rerun with a degraded
candidate and drop a row. Keep all outcomes. No upstream changes.
