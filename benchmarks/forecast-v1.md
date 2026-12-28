# Forecast audit validation plan

Use Hadi Fanaee-T's [UCI Bike Sharing dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
Pin the ZIP by SHA-256
`b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401`.
Use all 731 consecutive daily total counts in day.csv. Reserve the
first seven days for history. Score all 724 remaining days at one day
ahead. Map civil dates to UTC midnight as a simulation. Assume the
previous total is then available. Source publication times are unknown.

Compare a trailing seven-day arithmetic mean rounded to six decimals
with yesterday and the same weekday one week earlier. Require RMSE no
greater than each baseline. Also verify MAE. Recompute from the source
using an independent calculation and check both decisions. Retain losses.
Perturb each arm separately by removing the first prediction, shifting
an origin, using a future feature and suppressing transformation records.
Expect every perturbed submission to be ineligible.

This is a retrospective software check. The timing metadata is simulated.
It cannot demonstrate live performance or establish real-world detection rates.
