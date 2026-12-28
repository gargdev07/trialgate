# Contributing to TrialGate

Start with a failure a reviewer can reproduce. Include a minimal synthetic
policy, example observations, the expected verdict and the observed result.
Never upload private bundles, customer records, credentials or model weights.

## Local checks

Use Python 3.10 or later from the repository root.

    python -m unittest discover -s tests -v
    python -m trialgate --help
    git diff --check

For a distribution check, install the build frontend and run the verifier.

    python -m pip install build
    python ci/verify_install.py

This step needs access to build dependencies. It checks the source archive
and wheel, installs into a fresh environment and exercises both entry
points. The example tests run the documented commands and replay a
[synthetic failure](tests/fixtures/v040-failed.json) generated with
revision `18e8a35`. Keep its external test digest fixed.

The [workflow definition](ci/tests.yml) targets Python 3.10 through 3.15
on Windows and Linux. Activation requires an identical copy at
`.github/workflows/tests.yml` and permission to publish workflows.
Check [Actions](https://github.com/gargdev07/trialgate/actions) for actual
runs on the commit under review. The [benchmark studies](benchmarks/README.md)
have separate data and optional dependencies. Run relevant studies before
making empirical claims.

For a new runnable guide, add the indented `python -m` commands and expected
exit codes to `tests/test_cli.py`. Keep each example offline and use fresh paths.

## Integration checks

The [sample plan](examples/ci.json) is pinned in the workflow. If its
content changes, review the evidence contract before updating the plan
digest. Preserve the expected decision. Keep `ci/tests.yml` synchronized
with the active workflow. Test each new integration with missing and
malformed evidence and check logs for unintended disclosure.
[Optional model integrations](benchmarks/integration-results.md) run
separately from the dependency-free suite.

## Review checklist

- Add a regression test that demonstrates the original failure.
- Cover incomplete evidence and boundary values when changing a rule.
- Keep exploratory results ineligible and replay prior evidence without edits.
- Document any change to the CLI, bundle format or exit codes.
- Explain statistical assumptions and how a reviewer can verify the result.
