# Joint prediction and fitted-model sensitivity

A pair can predict a label even when neither field does well alone.
A model may ignore that pair completely. Check these questions separately.

## Offline demonstration

From a checkout, choose fresh paths. The generated categorical fields
encode the label by exclusive OR. Both fields alone gain zero. Their
combination gains 50 percentage points over the majority. The frozen
example predictor changes about 53% of its labels under joint shuffling.

    python -m examples.joint_demo runs/joint-demo
    python -m trialgate inspect runs/joint-demo/cases.csv runs/joint-demo/predictions.csv examples/diagnostics.json --features runs/joint-demo/features.csv --joint channel,device --reliance runs/joint-demo/runs.json -o runs/joint-demo/report.json

Expect REVIEW, exit 1, from the existing high-accuracy rule. Both new
sections are exploratory. Neither changes status, eligibility or exit codes.

## Prespecify the combination

Follow the [feature contract](features.md). Add one ordered list of 2–4
distinct field names in --joint, with commas and no spaces. Python callers
pass a list or tuple as `joint=`. Omit --reliance for a standalone screen.

The joint predictor learns a majority per tuple of categories and training
quartile bins. Each training group still has total weight one. Tuples
seen in fewer than two training groups fall back to the global training
majority. Fewer than ten supported test groups or an unavailable constituent
leaves the joint check UNKNOWN. Monitor coverage, especially with sparse
crosses. Grouped rows may have changing labels.

In `feature_tests.fields`, the combined key joins names with +.
Lift, wins, losses, ties and majority_p compare the tuple with the global
baseline. The against entries compare it separately to each constituent.
The joint p is the **maximum** one-sided sign p across those comparisons.
This intersection-union test requires evidence against every component
null. If any null is true, rejecting all requires rejecting that true null.
Apply Holm to the single-field tests and this one additional hypothesis.
Require positive mean gain in every comparison and adjusted p <= .05.
This can change adjusted single-field results relative to --features alone.

Interpretation is limited to these classifiers and the independent group
sign assumptions in the feature guide. For three or four fields we do not
compare against all smaller combinations. A gain can reflect additive
information. It does not establish a mathematical interaction or an
unintended shortcut. Searching tuples across repeated runs breaks the
declared multiplicity control. Confirm discoveries on untouched groups.

## Probe a frozen model

Use the [Python example](../examples/joint_demo.py) or the
[study adapter](../benchmarks/joint.py) in a trusted environment.

1. Freeze preprocessing, weights, inference settings and class mapping.
   Export ordinary clean labels independently for the predictions CSV.
2. Call `trialgate.reliance.export(features, joint, model, predict)` with
   the exact feature CSV text, ordered field names, a model ID in inventory
   ID syntax and a trusted callback. Preserve line endings when reading
   files, for example with `Path.read_bytes().decode("utf-8-sig")`.
3. The callback receives a fresh mapping from test sample ID to the selected
   fields as **raw strings**. Start with that sample's original input. Replace
   only the supplied fields, keep every other input fixed, apply the frozen
   pipeline and return a mapping of the same IDs to string labels. Never
   use targets, refit or mutate original records. The helper supplies no
   model loader. Keep all callback code local.
4. Save the returned JSON privately and provide it via --reliance or pass
   the text as `reliance=` to inspect_splits. It embeds sample IDs and raw
   outputs. The report records input hashes and aggregate counts. The CLI
   reads data only. Pin model artifacts and the export independently.

The helper runs identity first, then 30 permutations from Python Random
seed 505. Each starts from lexically sorted test IDs. The same donor supplies
all chosen fields for a recipient. Export runs use parallel donor and label
arrays in recipient order. The verifier checks field order, feature digest,
plan and coverage on eligible data. Identity must match the clean column.
Changing a label on an unchanged raw tuple or changing no tuples at all
leaves sensitivity UNKNOWN. The export cannot authenticate model identity,
the untouched inputs, actual callback behavior or dataset provenance.

Use only for independent held-out rows, 10–2,000, one per test group.
Shared test groups block the permutation probe even when the joint screen
is estimable. Global inventory problems block both. Low bin support alone
does not block the independently supplied model probe.

Read mean_drop as clean accuracy minus mean permuted accuracy. Negative
means improvement after shuffling. Check flip_rate, changed_input_rate,
lost and recovered correctness and drop_range across repeats. The range
measures shuffle variability on these rows, not population uncertainty.
Only hard labels are checked. Small changes in probabilities may go unseen.

[Joint permutation](https://link.springer.com/article/10.1007/s10618-022-00840-5)
preserves dependence within the selected fields. It may create impossible
combinations with remaining inputs. Correlated substitutes can mask sensitivity.
Check model quality on [held-out data](https://scikit-learn.org/stable/modules/permutation_importance.html)
first. Neither a large drop nor a zero flip rate proves causation, leakage
or which member mattered. See the [paired controls](../benchmarks/joint-results.md).

## Distribution-aware sensitivity

For a probability callback, compare global and context-matched interventions
with [the probability probe](probe.md). Use the hard-label probe when only
class labels are available. The two evidence formats are separate.
