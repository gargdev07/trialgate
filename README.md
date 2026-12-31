# TrialGate

TrialGate checks whether recorded evidence supports a model evaluation or an agent’s claim of completed work.

Version 1.0.0rc2 | Python 3.10+ | [MIT](LICENSE) | Offline | No runtime dependencies

A model wins nine of ten trials and reduces average error. On trial 10 its
error reaches 0.800605 against a locked maximum of 0.800000. TrialGate
identifies the miss and preserves the failure when you try a looser rule.

**Release candidate.** Independent recurring use remains unverified.
Read the [candidate evidence](benchmarks/rc2-results.md),
[endurance and recovery results](benchmarks/resilience-results.md) and
[deployment checklist](docs/operations.md) before enabling a required gate.

Have historical forecasts with incomplete timing records? Use
[`retrospective`](docs/historical.md) for descriptive CSV reconciliation. It never authorizes
a deployment.

For work that never reached a verifier, start with the
[source inventory audit](docs/closure.md#reconcile-against-the-originating-system).
The [experimental controls guide](docs/verification-controls.md) covers routing,
grader admission, shuffled-label retraining and paired forecast comparisons.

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

Choose a [worked example for a CSV, an ML pipeline or an agent action](docs/start.md).
Each includes an expected decision, a deliberate failure and a repair.

## Use TrialGate in a project

Use the [Python SDK](docs/integration.md#python-sdk) in a training script
or the [`ci` command](docs/integration.md#ci-plans) in a build. Both use
the same checks. The [GitHub Action](docs/integration.md#github-actions-and-pull-requests)
adds a job summary. Other runners can collect JUnit XML and JSON.
[Optional adapters](docs/integration.md#framework-and-tracker-adapters)
connect fitted regressors and MLflow without changing the base install.

## Five-minute review

Run these commands from the directory containing this README. Use a clean checkout or choose fresh output paths. The program refuses to overwrite locks and decision directories.

    python -m trialgate lock examples/original.json -o first.lock.json
    python -m trialgate verify first.lock.json examples/original.csv -o review-one
    python -m trialgate lock examples/alternative.json -o alt.lock.json
    python -m trialgate explore review-one/bundle.json alt.lock.json -o sensitivity
    python -m trialgate lock examples/fresh.json -o next.lock.json
    python -m trialgate confirm sensitivity/bundle.json next.lock.json examples/fresh.csv -o second
    python -m trialgate replay second/bundle.json

Run each command separately. Two nonzero exits are intentional.
The first verification prints these lines.

```text
VERIFY FAILED | provenance UNAVAILABLE | eligible False
Pairs evaluated 10 of 10
forecast max missed by 0.000605
```

| Step | Exit | What to inspect |
|---|---|---|
| Verify | 1 | `review-one/report.html` identifies unit 10 and the 0.000605 miss. |
| Explore | 2 | `sensitivity/report.html` shows the relaxed maximum. The result is ineligible. |
| Confirm | 0 | `second/report.html` checks the same revised rules on units 11 through 20. |
| Replay | 0 | The verifier reconstructs all three decisions from `second/bundle.json`. |

All bundled examples are synthetic. A passing decision means the supplied
scores meet the declared rules. It cannot establish deployment safety.

## Choose a command

| Question | Start here |
|---|---|
| How many claims were reviewed, and how reliable are the graders? | [Timed reviews and `calibrate`](docs/closure.md) for coverage, errors and drift |
| Did an agent complete its task? | [`outcome`](docs/outcomes.md) for independent observations and receipts |
| Was the information available when the forecast was issued? | [Temporal `forecast` checks](docs/temporal.md) for release times, state and transformations |
| Do all baselines cover the same forecasts? | [`forecast`](docs/forecast.md) for aligned sample-level comparisons |
| Does a candidate meet predefined rules? | [`lock` then `verify`](docs/paired.md) for paired, lower-is-better scores |
| Are the scores reproducible from predictions? | [`rescore` and target-bound `verify`](docs/paired.md#recompute-scores-from-predictions) for MAE or MSE |
| What if a rule changes or a trial is invalid? | [`explore`, `amend` and `confirm`](PROVENANCE.md) for history and fresh evidence |
| Can I reproduce a recorded decision? | [`replay`](docs/paired.md) with an externally saved digest |
| Does an overall improvement hide a regression? | [Subgroup comparisons](docs/subgroups.md) with the `subgroups` command |
| Did image transformations change predictions on the same holdout? | [Paired image review](docs/images.md) with the `images` command |
| Are there split overlaps, shortcuts or stress failures? | [`inspect`](docs/diagnostics.md) for classification inventories and predictions |
| Do two inference paths agree before the final decision? | [`numeric`](docs/numeric.md) for ordered tensor exports and tolerance policies |

Use `python -m trialgate COMMAND --help` for required inputs. The
[classification examples](docs/classification-series.md) cover
[typed features](docs/features.md), [joint tests](docs/joint.md) and
[matched probability probes](docs/probe.md). The numerical example catches
eight incorrect context values even though all six final choices agree.

For large sorted prediction files, use [`stream`](docs/streaming.md).
See [compatibility and release checks](docs/reliability.md) and
[scale and project results](benchmarks/scale-results.md).

## Limits and evidence

- `CLEAR` applies only to the classification policy. Read coverage, exploratory signals and unavailable checks before drawing conclusions.
- Replay checks supplied evidence. It cannot prove independence, collection time or completeness outside the declared inventory. Protect bundles as sensitive data.
- A tensor match covers the supplied operations and tolerances. TrialGate cannot authenticate the exporting runtime.
- Forecast evidence depends on trustworthy exports and external records. Agent receipts depend on independent reviewers and task-specific observations.

Explore the [benchmark results and reproduction steps](benchmarks/README.md),
[performance measurements](benchmarks/performance.md),
[reference cases](REFERENCE_CASES.md), [research notes](docs/research.md)
and [changelog](CHANGELOG.md). To report a problem, follow the
[contribution guide](CONTRIBUTING.md) and include a small synthetic case.
