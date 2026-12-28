# Verify large prediction files

Use `stream` when two sorted CSV files exceed the in-memory budget. You
need an independent inventory of targets and a [paired policy](paired.md)
using MAE or MSE. The first command validates that inventory and prints
the policy pin. Keep the pin outside the prediction producer's control
before collecting predictions. The second command verifies the files.
The third checks that rerunning the same audit reproduces a trusted digest.

    python -m trialgate stream examples/mae.json examples/targets.csv
    python -m trialgate stream examples/mae.json examples/targets.csv examples/predictions.csv --expect-policy 98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668 -o compact.json
    python -m trialgate stream examples/mae.json examples/targets.csv examples/predictions.csv --expect-policy 98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668 --expect-report 1a9e1bc21ca305758fbfae4b525b5edf339f9cc43e0a090d2340fc52372fcc77

Expect `PASS` on both evaluations. Use a new output path. The digest
covers the canonical report excluding its own `sha256` field. A matching
failed decision still exits 1. Unresolved decisions exit 2. Invalid
inputs, missing pins, replay mismatches and output conflicts exit 3.

## File contract

- Use the exact headers in [targets](../examples/targets.csv) and
  [predictions](../examples/predictions.csv). Use plain ASCII, no quotes
  or BOM, one record per line, LF or CRLF and at most 4,096 bytes per line.
- Both files must have identical strictly increasing `(task, unit, sample)`
  tuples in byte order. Use zero-padded numbers for numeric order.
  Every declared unit needs a sample. IDs follow paired rules.
- Use ordinary decimal numbers with 1–20 integral digits, optional minus
  and optional decimal fraction of 1–20 digits. Targets must agree
  numerically. The raw file hashes also bind formatting and newlines.
- Each arm accumulates absolute or squared errors in scaled integers.
  Unit means round half to even at 12 places before applying paired rules.
  Existing score range limits apply. Rules weight units equally.

## Python and CI

```python
from trialgate import streaming

pin = streaming.paired_pin(policy, targets_path)
# In the verification job, retrieve the independently protected pin.
result = streaming.paired(policy, targets_path, predictions_path, expect_policy=pin)
result.require_pass()
```

Use `expect_report=` for an additional replay check. Supply policy JSON
text or a dictionary and regular file paths for the two CSVs. Invalid
evidence raises `sdk.InputError`. Filesystem failures can raise `OSError`.
For [CI](integration.md), change the example check's kind to `stream`
and pin the revised plan. For exact replay also set `pins.report` to
the externally recorded stream digest. A changed digest produces an input
error. Omit this extra pin when evaluating genuinely new predictions. Keep the files immutable throughout the job.

Memory grows with the policy and declared units. Policy and compact report
retain the 16 MB cap. Budget time and disk for upstream sorting and set a
job timeout. The `stream/v1` report includes the policy, input hashes,
counts, scores and decision. It omits raw observations. Retain both input
files separately. Use the original paired bundle workflow for embedded
history, amendments, manifests or unsorted data. A pin cannot establish
collection time, provenance or independence.
