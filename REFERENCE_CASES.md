# Reference cases for review

The portable unit is one task, one experimental unit ID and two scores computed under the same metric contract. Before running the experiment, identify the task, population, statistic, pairing, denominator, invalid-data policy and smallest meaningful effect.

## Current acceptance criteria

1. Every task must have exactly the declared pairs. Missing records, duplicates and invalid score strings prevent qualification. A score file alone cannot distinguish an invalid target from an invalid prediction.
2. A candidate may improve its mean and lose the maximum clause. Display the exact miss and the worst seed in each arm. Keep the largest paired deterioration separate.
3. An exploratory threshold change is always ineligible. The original decision is preserved in the child. Confirmation following exploration must retain the proposed rules and use new unit IDs. With manifests, reject reused fingerprints too.
4. Verify the history by recomputing from the original observations. In strict mode require independently retained pins. A replay match can reproduce a failure.
5. Preserve a jointly non-finite trial in the original bundle. Test a proposed replacement against the [amendment rules](PROVENANCE.md#propose-a-replacement). Require independent human review of the input evidence.
6. Recompute paired MAE and MSE from predictions. Reject a duplicate observation or an absent unit. With a locked target inventory, reject missing samples, unexpected samples, altered targets and mismatched scores.

## Numerical comparison cases

The [numeric example](docs/numeric.md) distinguishes fully masked queries
from a masked first tile followed by readable keys. Check the first
observed divergence and its exact bound. Reject missing coverage as
unknown. Preserve a replayed failure. The optional measured adapters cover
specific CPU and DirectML graphs only.

## Further cases

- Detect an extreme run even if its arithmetic mean looks ordinary. Keep a retrospective diagnostic distinct from an original rule.
- For kernel testing distinguish a row with no readable keys from an initially masked tile followed by valid keys. Verify against an independent reference and record unsupported GPU paths as unknown. A matched diagnostic graph cannot certify a production kernel.
