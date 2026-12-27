# SeedVerdict

**Your model won 18 out of 20 trials. Should you ship it?**

SeedVerdict reconstructs the decision against the rules you specified. Find the seed behind a bad maximum, inspect all paired differences and explore a revised threshold without overwriting the original result. The HTML report and JSON evidence bundle work offline.

Python 3.10+ · No runtime dependencies · Experimental v0.2.0

    git clone https://github.com/gargdev07/seedverdict.git
    cd seedverdict

## Five-minute review

Run these commands from the directory containing this README. Use a clean checkout or choose fresh output paths. The program refuses to overwrite locks and decision directories.

    python -m unittest -v
    python -m seedverdict lock examples/original.json -o first.lock.json
    python -m seedverdict verify first.lock.json examples/original.csv -o review-one
    python -m seedverdict lock examples/alternative.json -o alt.lock.json
    python -m seedverdict explore review-one/bundle.json alt.lock.json -o sensitivity
    python -m seedverdict lock examples/fresh.json -o next.lock.json
    python -m seedverdict confirm sensitivity/bundle.json next.lock.json examples/fresh.csv -o second
    python -m seedverdict replay second/bundle.json

The first verdict deliberately exits 1. Nine wins and a better mean coexist with a maximum error 0.000605 above the bound. Exploration exits 2 even when its alternative clauses pass. New IDs meet the alternative rule and the final decision replays with exit 0. Read report.html inside each output directory. All included fixtures are synthetic. Optional installation with python -m pip install . provides the seedverdict command if build dependencies are available.

| Workflow | Inputs | Result |
|---|---|---|
| verify | Locked rules and paired scores | Exact threshold decision, failed clauses and affected units |
| explore | Existing bundle and alternate rules | Hypothetical verdict, always ineligible |
| confirm | Prior bundle, new lock and fresh trial records | Checks prior exposure and recomputes every clause |
| replay | Bundle and optional external digest | Reconstructs the entire decision chain |

For externally pinned histories and checks against relabelled cases, see [strict mode](PROVENANCE.md). For the review plan see [reference cases](REFERENCE_CASES.md).

## Review your own experiment

Copy examples/original.json. Declare the metric, arm IDs, tasks, expected units and rules before collecting results. Store the lock outside the change under review. Use canonical, stable IDs for experimental units across all tasks. CSV header is task,unit,arm,score. Each expected pair needs exactly one score for each named arm. IDs are case-sensitive ASCII letters or digits followed by letters, digits, dots, dashes or underscores. Use plain nonnegative decimal scores with a leading digit, up to 20 digits on each side. No exponent notation. Use one lower-is-better metric per experiment.

The mean, median, p90 and max rules specify maximum allowed multiples of the corresponding baseline statistic. Quantiles use nearest rank. A ceiling is an absolute per-run upper bound. min_wins counts strict improvements. All declared rules must hold. Decimal strings become exact rational numbers. Reports round display only. Invalid or incomplete evidence suppresses evaluation of the entire comparison. IDs are checked across all ancestral tasks for confirmation. Exploration retains the original cohort and input. Confirmation after exploration must retain the proposed rules.

- Exit 0 means the recorded scores qualify under the declared rules.
- Exit 1 means at least one declared requirement failed.
- Exit 2 means insufficient evidence or exploratory use.
- Exit 3 means malformed input, output conflict or replay mismatch. CLI syntax errors use argparse exit 2.

For replay, keep a trusted copy of the printed bundle digest elsewhere and supply --expect DIGEST. A replay that matches a failed decision still exits 1. JSON embeds raw CSV and previous bundles. Protect it as sensitive data. The 16 MB size cap applies to individual inputs and serialized bundles. Report HTML is a convenience rendering. Recheck the bundle itself before relying on the report.

## What it proves

A consistent replay verifies arithmetic and declared coverage. The lock and digest cannot establish registration time, origin or independence. Renamed units, selectively omitted trials outside the manifest, unverifiable model identity and manipulated data require additional controls. A new verify invocation can start an unrelated history. Use independent storage and an approved parent in CI. The tool does not execute models, generate scores or redistribute third-party experiments. No network calls or hosted services are required.

## External check

Using the recorded [V12 results](https://github.com/SimoesCTT/riemann-ctt-reservoir/blob/main/RESULTS_V11_V13.md) from Riemann-CTT Reservoir by Americo Simoes (SimoesCTT), we mapped the frozen single_fixed and ens4_lamsel scores to the CSV contract, seeds 321 through 340 for four tasks. We transcribed the [original Stage A policy](https://github.com/SimoesCTT/riemann-ctt-reservoir/blob/main/PROTOCOL_V12.md). The sole failing clause was the Lorenz maximum, 0.690024 against 0.689419. This was score replay, not a rerun of the benchmark. No third-party source or logs are included.

## Interpretation

The two-sided paired sign test excludes ties. It assumes independent pairs with equally probable signs under the null, and is descriptive only. All ties or over 2,000 non-tied pairs yield no p-value. A small p-value does not establish operational safety. The maximum and the largest paired deterioration can occur on different units.

Version 0.2 requires its own bundle format. Keep older bundles with their original verifier. No automatic migration or silent regrading.

## Next engineering milestones

Amendment records and invalid-instance handling, independent score recomputation and external pilot comparisons. Please share minimal synthetic reproductions in issues. Do not post customer records, model weights, patient data or private evaluation bundles.

The Windows and Linux CI template is in ci/tests.yml. To activate it, place it in .github/workflows/tests.yml with a workflow-authorized account.
