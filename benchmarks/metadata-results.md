# Metadata reliability study v1

**Decision: keep inference experimental.** It detected more weak associations
in the simulation and on Digits, with additional false alarms in simulation.
It missed every evaluable weak intervention on Iris.

The [design](metadata-v1.md) was committed at
`631efab2006de600f74fe99f5e4ee2caf031b0af` before measurement.
After preparing the [pinned files](README.md), run
`python -m benchmarks.metadata --check` offline from the checkout.
Omit the flag to print [all results](metadata-v1.json). Review
[the harness](metadata.py) and [assumptions](../docs/diagnostics.md#experimental-metadata-inference).
The original benchmark remains separate.

## Independent synthetic replicates

Each row below uses 400 replicates with paired conditions. Rates exclude
unavailable estimates. Intervals are marginal 95% Wilson bounds on the
conditional alert rate across replicates. Mean lift includes all replicates.

| Injection | Mean lift | Practical alerts | Experimental alerts | Experimental misses or true negatives | Unavailable | Experimental rate (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| None | −0.15 pp | 0/400 | 14/396 | 382 TN | 4 | 3.54% (2.12–5.85%) |
| 15% | 9.21 pp | 11/400 | 300/400 | 100 FN | 0 | 75.00% (70.53–78.99%) |
| 100% | 74.78 pp | 400/400 | 400/400 | 0 FN | 0 | 100% (99.05–100%) |

All four screening targets were met. The four unavailable controls had
constant predictions. Ten weak experimental hits and fourteen strong hits
also triggered on the paired control. The same controls serve both comparisons.
The practical rule missed 389 weak injections, but flags only measured lift
above 20 points by design. A missed injection need not violate that rule.
Arm rates do not estimate the effect of deploying the tool.

## Reused public populations, new splits

Each cell gives practical / experimental alert counts out of ten splits.
The final column gives experimental abstentions **per condition**.

| Data | Control | 15% | 100% | Unavailable |
|---|---:|---:|---:|---:|
| Digits | 0 / 0 | 0 / 10 | 10 / 10 | 0 |
| Iris | 1 / 1 | 0 / 0 | 10 / 5 | 5 |

Repeated test digests blocked Iris seeds 22, 23, 26, 28 and 29.
Among the other five, the experimental rule flagged one control and
missed five weak interventions. Mean weak lift over all splits was
14.45 points on Digits and 8.57 on Iris. No population intervals apply.
The labels are real and the associations are planted. Inputs to the centroid
classifier exclude the artificial feature. New splits reuse records and
the simulated identities cannot verify independence.

On Windows with CPython 3.13.7, first-run seconds for control, weak and
strong report generation including serialization of inputs, excluding data
generation and model fitting, were 8.40 / 8.45 / 8.43 for synthetic,
0.045 / 0.045 / 0.044 for Iris and 0.80 / 0.78 / 0.80 for Digits.
Timing is printed separately and excluded from equality checks.

## Remaining evidence

These cases are now regression data. Neither clustered inference nor
continuous or multiple-feature searches were evaluated. A next study should
use genuine group IDs, justify the randomization unit, and measure both false
alarms and abstentions on fresh cases before broadening use.
