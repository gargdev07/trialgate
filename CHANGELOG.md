# Changelog

## 0.3.0

- Rename the project to TrialGate. The installable distribution is `trialgate-ml` and the Python module and command are both `trialgate`.
- Compute per-unit MAE and MSE from paired predictions with `rescore`.
- Include a deterministic paired bootstrap interval for mean error differences.
- Preserve jointly invalid trials through an ineligible `amend` proposal. Require fresh confirmation and unchanged rules.
- Move the test suite to `tests/` and exercise the README examples.

### Compatibility

The bundle format includes amendment records and uncertainty estimates. Replay
0.2.0 bundles with the 0.2.0 verifier at commit `96e1f3e`. No automatic migration
is performed. Existing paired/v1 policy and score files remain valid inputs.

## 0.2.0

Added provenance manifests, external digest checks and history verification.
