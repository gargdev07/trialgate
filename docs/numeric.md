# Numerical inference verification

Compare raw tensors from two frozen execution paths. The first recorded
difference can expose an internal error even when all predicted classes
agree. This diagnostic is independent of paired qualification and the
classification report. It never loads a model or runs code from an input.

## Reproduce a failure offline

From a checkout choose a fresh directory. The example includes two left pads,
a width-three causal window and a deliberately faulty tile loop. It stops at
the first empty tile, missing later readable keys. A residual keeps all six
final decisions identical.

    python -m examples.numeric_demo runs/trace-demo
    python -m trialgate numeric runs/trace-demo/policy.json runs/trace-demo/reference.json runs/trace-demo/correct.json --expect-policy fdf2bb3a8b40292e90d88a1a3b4382ebf6dffc6a6c5435674734c06672cdf2ff -o runs/trace-demo/match.json
    python -m trialgate numeric runs/trace-demo/policy.json runs/trace-demo/reference.json runs/trace-demo/faulty.json -o runs/trace-demo/failure.json
    python -m trialgate numeric runs/trace-demo/policy.json runs/trace-demo/reference.json runs/trace-demo/faulty.json --replay runs/trace-demo/failure.json

Expected exits in order are 0, 0, 1, 1. The last invocation successfully
replays a failure. Inspect first_mismatch at head0, token 2, coordinate
[2, 0]. Eight context values disagree. Both final choice tensors match.

| Status | Exit | Meaning |
|---|---:|---|
| MATCH | 0 | Every expected value met its rule. |
| FAILED | 1 | Complete aligned evidence has at least one violation. |
| UNKNOWN | 2 | Missing profiles, coverage or alignment prevent a complete conclusion. |
| Rejected | 3 | Malformed input, conflicting output path, bad pin or replay mismatch. |

Syntax errors use argparse exit 2. UNKNOWN takes precedence over failures.
Inspect all reasons and available mismatches. Artifact or runtime disagreement
suppresses comparison across the entire trace. Missing, extra or unaligned
tensors leave unaffected aligned checks visible.

## Prepare your own evidence

1. Freeze a representative input set and its order, including padding,
   tokenizer files and settings, attention masks, window offsets, positions
   and generation settings. Use identical weights. For autoregressive
   checks feed the same prefix at every step. Divergent sampled prefixes
   confound later comparisons.
2. Write the ordered policy **before** inspecting candidate outputs. Decide
   which values must match exactly and justify tolerances per operation,
   target hardware and dtype. Use representative calibration cases separate
   from confirmation. A wide tolerance can conceal a real defect.
3. Pin the canonical policy SHA-256 outside the change under review. In
   Python use `trialgate.core.digest(trialgate.core.parse(policy_text))`.
   Supply --expect-policy for trusted comparisons. Without it the command
   explicitly reports an unpinned comparison. Digests bind content and
   cannot establish authorship or time.
4. Export both paths separately in evaluation mode. Confirm actual provider
   assignment, model bytes, preprocessing and precision settings. Repeat
   inference to detect nondeterminism separately. Capture tensors before
   rounding, top-k selection or aggregate scoring. Use a genuinely separate
   reference computation when possible. Instrumenting intermediate tensors
   can change fusion and execution. Verify the observed path.
5. Keep the three input files, report and trusted pins privately. Reports
   can expose tensor values, identifiers and digests. Replay reconstructs
   the comparison from supplied exports. It does not rerun the model.
   Use a nonexisting output file for -o.

See [small complete exporter](../examples/numeric_demo.py) and
[optional measured adapters](../benchmarks/numeric.py). The Python API
`trialgate.numeric.assess(policy, reference, candidate, expect_policy=...)`
takes three JSON strings. For `trialgate.numeric.replay`, pass the report
text as the fourth argument. Both return the full report or raise ValueError
on validation failure.

## Versioned JSON contract

Use UTF-8. Duplicate keys, extra fields and missing required fields are
rejected. Identifiers follow the [inventory convention](diagnostics.md).
Each input and CLI report is capped at 16 MB. Large models need separate,
prespecified slices. A slice match says nothing about omitted values.

- Policy fields are schema (`numeric/v1`), artifacts, reference, candidate,
  checks and profiles. Reference and candidate are distinct runtime objects
  with engine, version, device, hardware, driver and precision identifiers.
  Bind additional configuration by a digest identifier where needed.
- Each trace has schema `trace/v1`, artifacts, runtime and tensors.
  Artifacts in all files have weights, inputs and tokenizer, each a lowercase
  SHA-256 hex string. Hash canonical content and configurations. For
  nontoken data bind the input transformation instead. The verifier cannot
  independently authenticate declarations.
- Each ordered check has name, op, shape, reference_dtype and dtype (candidate).
  Optional token_axis selects a zero-based dimension. An empty shape means
  a scalar. Up to eight positive dimensions, 512 unique tensors and 250,000
  total elements per input. The order of checks defines localization.
- A tensor contains name, op, shape, dtype and a flat row-major values array.
  Align by name, operation, shape and each side's expected dtype. Trace list
  order does not imply execution order. Include actual token IDs explicitly.
  Transpose to a common layout before export and document the mapping.
- int8, uint8, int32 and int64 use in-range JSON integers of the same dtype
  on both sides. Floating types float16, bfloat16, float32, float64 and
  decimal use decimal **strings**, optionally signed by a leading minus
  with an optional exponent (up to three exponent digits, 100 characters
  total). Use round-trip formatting. Dtype checks reject gross range errors
  but cannot reconstruct original bits. Signed zeros compare equal.
- Each profile has op, hardware, dtype, atol and rtol. Both tolerances are
  nonnegative decimal strings. The lookup uses candidate hardware and
  operation/dtype within the policy's fixed runtime pair. No default float
  tolerance is supplied. Integer comparison is always exact.

Finite comparisons use exact rational arithmetic on exported decimals.
Accept equality at the boundary
`abs(candidate-reference) <= atol + rtol*abs(reference)`.
This [asymmetric rule](https://numpy.org/doc/stable/reference/generated/numpy.isclose.html)
uses the reference as scale. At zero only atol applies and relative error
is undefined. Relative maxima exclude zero references. Error maxima exclude
nonfinite positions. The report gives zero-based indices, first mismatch
per tensor, allowed and observed errors and the first observed mismatch
across checks. That location need not be the root cause.

## Attention semantics

The reserved operations scores, attention and context require a bit string
mask with one bit per exported element. A 1 marks an ordinary comparison.
For scores a 0 requires the string `-Infinity` on both paths. For attention
weights a 0 requires exact zero. For context, repeat the query visibility
bit across the value width. A fully masked query requires zero context
**before** adding residuals. A partially visible query uses normal bounds.
All other occurrences of `NaN`, `Infinity` or `-Infinity` fail even if equal.
Masks are trusted policy data. Derive them independently of the tested kernel.
Do not repurpose masked constant checks for arbitrary skipped positions.

`trialgate.attention.causal_mask` constructs square causal masks with
optional left_pad and window, including the current position. The separate
`masked_attention` reference accepts dense 2D lists of finite Q, K, V and
a boolean visibility matrix (True means readable). It performs stable
softmax with 60-digit Decimal arithmetic and returns scores, attention and
context. Use small cases (dimensions <=512, at most two million multiply
terms). It does not implement an entire transformer, KV cache or fused
kernel. Other mask conventions need explicit conversion.

See [measured results, controls and limitations](../benchmarks/numeric-results.md).
