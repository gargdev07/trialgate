# Distribution-aware probability probes

Use this experimental check when correlated fields make arbitrary shuffles
implausible or when a model's confidence may move without a label change.
It compares the same frozen model on the same supported subset in two ways.
Global permutation moves selected values between eligible rows. Matched
permutation moves them only between rows in the same context bin.

## Try it offline

Use fresh paths in a checkout.

    python -m examples.probe_demo runs/context-demo
    python -m trialgate inspect runs/context-demo/cases.csv runs/context-demo/predictions.csv examples/diagnostics.json --features runs/context-demo/features.csv --probe runs/context-demo/probe.json --class-report -o runs/context-demo/report.json

Expect CLEAR, exit 0. On 48 eligible rows no hard label flips. Mean total
variation falls from 0.0613 globally to 0.0245 with device matching.
The probe and class report leave the original decision rules unchanged.
Inspect the nested status separately even after CLEAR.

## Connect a model

1. Before looking at outcomes, choose 1–4 fields to move together and 1–4
   different context fields. Use the [typed feature CSV](features.md) with
   one entry per inventory key. Exclude identifiers, targets, descendants
   of the target and post-outcome fields. Preserve independent clean labels
   in the standard predictions CSV. Do not use the degraded column for the
   reference. Keep one independently sampled row per held-out group.
2. In trusted Python, call
   `trialgate.probe.export(inventory, features, fields, context, model, predict)`.
   The first two arguments are exact CSV text. To preserve newlines use
   `path.read_bytes().decode("utf-8-sig")`. Supply ordered field-name lists
   and a stable model identifier. Use the [demo](../examples/probe_demo.py)
   or [benchmark adapter](../benchmarks/probe.py) as a template.
3. The callback receives a fresh mapping of sample ID to **selected**
   values. Numeric values are Fractions, categories are strings. Copy that
   sample's original inputs, substitute only the supplied values, then run
   frozen preprocessing and inference. Return every ID mapped to a dictionary
   of class strings and native Python probabilities. Require all observed
   training classes, finite values in [0,1] and sum within 1e-9 of one.
4. Save the returned JSON privately. Supply --probe with --features or pass
   the JSON text via `probe=` to inspect_splits. No code is loaded by the
   CLI. The existing hard-label --reliance export has a different contract.
   Inspecting features also produces a separate association screen, including
   the context fields. Account for any additional searches across runs.

The export binds inventory and feature bytes by SHA-256. It stores class order,
field lists, declared model ID and full probability arrays. For each run,
donor indices and output rows refer to lexically sorted test IDs. Keep the
export private and pin inputs, configuration, callback and fitted model
artifacts independently. These checks cannot authenticate the model, untouched
inputs, output provenance or whether the callback actually used an override.

## Matching and denominators

Training-only quartiles use equal group weights and the same cut conventions
as the feature screen. Categories match exactly. A row needs at least two
distinct training groups in its joint selected/context bin. A supported
context block needs two different raw selected tuples in the test set.
Check rows, unsupported, blocks, eligible and coverage. The difference
between supported and eligible counts reflects blocks without variation.
The analysis abstains below ten eligible rows or 50% coverage. Excluded
rows remain unchanged during inference and do not enter either estimate.

Use 2–16 classes, at most 2,000 test rows and at most 12,000 test row/class
cells. CLI inputs and each export are capped at 16 MB. Both arms start from
the same eligible cohort. Each uses 30 fresh permutations from Python Random
seed 506. Selected columns move jointly. Matching preserves the observed
coarse context distribution by construction. No target labels determine
the bins or donor order. No model refitting occurs.

Identity is evaluated twice. Probabilities are normalized and quantized to
millionths by largest remainder with lexical ties. Argmax ties use the same
class order. Clean labels must agree with the first identity run. Repeated
predictions for a recipient with identical selected inputs must agree at this
precision. Instability, split problems, repeated test groups and incomplete
prediction IDs yield UNKNOWN. Ineligible designs may contain only identity
runs. Invalid bindings, donor plans, vector dimensions or probability units
are input errors. A model using a custom decision threshold requires an
appropriate separate study.

## Interpret the probe section

- clean_accuracy and clean_brier describe the eligible cohort only.
- drop is the fraction correct before minus after. Negative means improvement.
- brier_increase is perturbed minus clean mean squared error summed across
  classes against a one-hot target. The unscaled multiclass loss ranges from
  0 to 2, also for binary problems. A positive change indicates worse scoring.
- mean_tv averages half the sum of absolute class probability changes.
  flip_rate counts changed argmax labels. Compare these with changed_rate,
  the fraction receiving different selected inputs.
- unsupported_rate counts combinations below training support. Zero under
  matching is a design invariant. It cannot establish full-record realism.
- Ranges show repeat minima and maxima. They are not confidence intervals.

The method adapts the [conditional subgroup approach](https://link.springer.com/article/10.1007/s10618-022-00901-9)
using explicit blocks, without estimating a full conditional law. Matching
may remove informative variation. Redundant fields, sparse contexts and
within-bin differences can all change interpretation. This is descriptive
model sensitivity. Do not infer causal effects, safety, model calibration,
shortcut intent or population-level significance. Review the
[study and negative results](../benchmarks/probe-results.md).
