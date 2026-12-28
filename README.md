# TrialGate

**Audit paired ML experiments before accepting a model change.**

A candidate wins nine of ten trials and lowers the average error. On the last
trial its error reaches 0.800605 against a locked maximum of 0.800000.
TrialGate shows which rule failed, identifies the trial and preserves that
verdict when you explore a different threshold.

Version 0.6.0 | Python 3.10+ | MIT | Offline | No runtime dependencies

## Get started

    git clone https://github.com/gargdev07/trialgate.git
    cd trialgate

The commands below run directly from the checkout. For the standalone CLI,
create a dedicated environment with `python -m venv .venv`. Activate it with
`.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on
macOS or Linux. Then run `python -m pip install .` and `trialgate --version`.

> The distribution is named `trialgate-ml`. The PyPI project named
> `trialgate` is unrelated. Install from this checkout in a separate environment
> to avoid command and module conflicts.

## Compare numerical inference paths

A masked attention tile can hide readable keys later in the sequence.
The [offline numerical example](docs/numeric.md) catches eight incorrect
context values while all six final choices agree. Compare ordered tensor
exports under a pinned policy, inspect the first divergent operation or
token, then replay against the original inputs. No GPU is required for
the verifier. See the [measured paths and limitations](benchmarks/numeric-results.md).

## Five-minute review

Run these commands from the directory containing this README. Use a clean checkout or choose fresh output paths. The program refuses to overwrite locks and decision directories.

    python -m unittest -v
    python -m trialgate lock examples/original.json -o first.lock.json
    python -m trialgate verify first.lock.json examples/original.csv -o review-one
    python -m trialgate lock examples/alternative.json -o alt.lock.json
    python -m trialgate explore review-one/bundle.json alt.lock.json -o sensitivity
    python -m trialgate lock examples/fresh.json -o next.lock.json
    python -m trialgate confirm sensitivity/bundle.json next.lock.json examples/fresh.csv -o second
    python -m trialgate replay second/bundle.json

Run each command separately. Two nonzero exits are intentional.

| Step | Exit | What to inspect |
|---|---|---|
| Verify | 1 | `review-one/report.html` identifies unit 10 and the 0.000605 miss. |
| Explore | 2 | `sensitivity/report.html` shows the relaxed maximum. The result is ineligible. |
| Confirm | 0 | `second/report.html` checks the same revised rules on units 11 through 20. |
| Replay | 0 | The verifier reconstructs all three decisions from `second/bundle.json`. |

All bundled examples are synthetic. A passing decision means the supplied
scores meet the declared rules. It cannot establish deployment safety.

## Recompute scores from predictions

    python -m trialgate lock examples/mae.json -o mae.lock.json
    python -m trialgate rescore mae.lock.json examples/predictions.csv -o scores.csv
    python -m trialgate verify mae.lock.json scores.csv -o rescored

Use `task,unit,sample,target,baseline,candidate` with one row per sample.
The metric must be `mae` or `mse`. TrialGate averages errors within each unit
and rounds once to 12 decimal places, ties to even. Each unit carries equal
weight in the subsequent comparison. Duplicate sample IDs within a unit and
missing units are rejected. Retain predictions and an independent sample
inventory separately. The score bundle cannot detect omitted samples within
a unit or validate the source targets.

For externally pinned histories and checks against relabelled cases, see [strict mode](PROVENANCE.md). For the review plan see [reference cases](REFERENCE_CASES.md).

## Audit an exported score against independent targets

A missing prediction can improve an average even when every trial ID is
present. Lock the expected sample IDs and labels from an independent export
before evaluating the model. This example checks the scores generated above.

    python -m trialgate lock examples/mae.json --targets examples/targets.csv -o audit.lock.json
    python -m trialgate verify audit.lock.json scores.csv --targets examples/targets.csv --predictions examples/predictions.csv -o audited
    python -m trialgate replay audited/bundle.json

The example passes. To try a failure, remove one prediction from a copy of
the CSV and verify against the same lock, using a fresh output directory.
The result is UNKNOWN (exit 2). The issue identifies the missing sample.
See [target-bound audits](PROVENANCE.md#target-bound-audits) for the trust
assumptions and data retained during replay.

## Check a classification split under stress

This synthetic example generates 24 grayscale images and runs a small
classifier before and after halving the resolution. Run from the repository
root with a fresh output directory.

    python -m examples.stress_demo runs/demo
    python -m trialgate inspect runs/demo/cases.csv runs/demo/predictions.csv examples/diagnostics.json -o runs/demo/report.json

Expect **REVIEW** (exit 1). Clean accuracy is 12/12. After degradation
it falls to 6/12. Camera metadata predicts 12/12 labels compared with
6/12 for the training majority. Both clues merit investigation. No sample,
entity, batch or file digest crosses this synthetic split.

Use the [classification guide](docs/diagnostics.md) to check your own CSVs,
configure subgroup support and interpret missing evidence. Diagnostics
produce a separate report and never qualify a model for deployment.

For one prespecified categorical feature, [optional metadata inference](docs/diagnostics.md#experimental-metadata-inference)
can flag associations below the practical limit. It assumes independent
test rows, can raise false alarms and never changes the verdict.

For repeated measurements with one binary outcome and one category per
independent group, [grouped inference](docs/diagnostics.md#grouped-metadata)
gives each group one vote in training and evaluation. See the
[control results and missed signals](benchmarks/group-results.md).

For [continuous and categorical fields](docs/features.md), use
`--features` to compare individual predictors across groups, even when
labels vary within groups. A runnable example shows how Holm correction
and group-level wins affect interpretation.

[Joint screening and model sensitivity](docs/joint.md) can test whether a
combination beats its individual fields and whether a frozen model changes
predictions when those fields move together. Try the offline example.

[Compare probability changes under matched and global swaps](docs/probe.md)
when fields are correlated. The [classification guide](docs/diagnostics.md#class-reports-and-subgroup-uncertainty)
also covers confusion matrices, balanced accuracy, ordinal agreement and
subgroup uncertainty. See the [0.5 series summary](docs/classification-series.md)
for scope and remaining limits.

### Reproduce the public-data benchmark

[Validation results and reproduction steps](benchmarks/README.md) cover
40 trained classifiers across Iris and Digits. The optional `--vectors`
check caught single-step changes that exact hashes missed. Natural neighbors
also triggered alerts on Iris. Treat these as prompts for investigation.

## Review your own experiment

Copy examples/original.json. Declare the metric, arm IDs, tasks, expected units and rules before collecting results. Store the lock outside the change under review. Use canonical, stable IDs for experimental units across all tasks. CSV header is task,unit,arm,score. Each expected pair needs exactly one score for each named arm. IDs are case-sensitive ASCII letters or digits followed by letters, digits, dots, dashes or underscores. Use plain nonnegative decimal scores with a leading digit, up to 20 digits on each side. No exponent notation. Use one lower-is-better metric per experiment.

The mean, median, p90 and max rules specify maximum allowed multiples of the corresponding baseline statistic. Quantiles use nearest rank. A ceiling is an absolute per-run upper bound. min_wins counts strict improvements. All declared rules must hold. Decimal strings become exact rational numbers. Reports round display only. Invalid or incomplete evidence suppresses evaluation of the entire comparison. IDs are checked across all ancestral tasks for confirmation. Exploration retains the original cohort and input. Confirmation after exploration must retain the proposed rules.

- Exit 0 means the recorded scores qualify under the declared rules.
- Exit 1 means at least one declared requirement failed.
- Exit 2 means insufficient evidence, exploration or an amendment proposal.
- Exit 3 means malformed input, output conflict or replay mismatch. CLI syntax errors use argparse exit 2.

For replay, keep a trusted copy of the printed bundle digest elsewhere and supply --expect DIGEST. A replay that matches a failed decision still exits 1. JSON embeds raw CSV and previous bundles. Protect it as sensitive data. The 16 MB size cap applies to individual inputs and serialized bundles. Report HTML is a convenience rendering. Recheck the bundle itself before relying on the report.

## What it proves

A consistent replay verifies arithmetic and declared coverage. The lock and digest cannot establish registration time, origin or independence. Renamed units, selectively omitted trials outside the manifest, unverifiable model identity and manipulated data require additional controls. A new verify invocation can start an unrelated history. Use independent storage and an approved parent in CI. The tool does not execute models or redistribute third-party experiments. No network calls or hosted services are required.

## Interpretation

The two-sided paired sign test excludes ties. It assumes independent pairs with equally probable signs under the null, and is descriptive only. All ties or over 2,000 non-tied pairs yield no p-value. A small p-value does not establish operational safety. The maximum and the largest paired deterioration can occur on different units.

The reported 95% interval estimates mean candidate error minus mean baseline
error. Negative values favor the candidate. For 2 to 2,000 independent pairs,
TrialGate resamples whole pairs 2,000 times with seed 42 and reports nearest-rank
percentiles. Small or correlated samples can give misleading intervals.
Neither diagnostic changes the verdict.

## Review and contribute

- [Provenance and amendments](PROVENANCE.md) covers external digests and invalid trials.
- [Reference cases](REFERENCE_CASES.md) describes implemented checks and open research questions.
- [Contributing](CONTRIBUTING.md) explains tests and safe example data.
- [Changelog](CHANGELOG.md) documents compatibility. Replay older bundles with their original verifier.
