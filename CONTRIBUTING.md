# Contributing to TrialGate

Start with a failure a reviewer can reproduce. Include a minimal synthetic
policy, example observations, the expected verdict and the observed result.
Never upload private bundles, customer records, credentials or model weights.

## Local checks

Use Python 3.10 or later from the repository root.

    python -m unittest discover -s tests -v
    python -m trialgate --help
    git diff --check

The [CI template](ci/tests.yml) describes the Windows and Linux matrix.
It is inactive until installed under `.github/workflows/`.

## Review checklist

- Add a regression test that demonstrates the original failure.
- Cover incomplete evidence and boundary values when changing a rule.
- Keep exploratory results ineligible and replay prior evidence without edits.
- Document any change to the CLI, bundle format or exit codes.
- Explain statistical assumptions and how a reviewer can verify the result.
