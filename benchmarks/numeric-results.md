# Numerical study v1

The [study design](numeric-v1.md) was committed at
`18e6eaf51a155707e3cb5bb4e4a1b2bc74e44668` before scoring.
[Measured digests and discrepancies](numeric-v1.json) · [Verifier](../docs/numeric.md)

## Findings

Two models, two ONNX Runtime providers, 25,536 compared elements including
integer decisions and masked positions. Zero violations under the recorded
limits. The largest absolute discrepancy was about 0.00000198. Final
accuracy alone would have missed the controlled intermediate faults.

| Model | Path | Compared | Max absolute logit error | Max probability error | Correct |
|---|---|---:|---:|---:|---:|
| Digits | CPU | 2,208 | 1.98e-6 | 1.56e-7 | 29/32 |
| Digits | DirectML | 2,208 | 1.98e-6 | 1.62e-7 | 29/32 |
| Character decoder | CPU | 10,560 | 1.92e-6 | 1.55e-7 | 9/40 |
| Character decoder | DirectML | 10,560 | 1.67e-6 | 2.30e-7 | 9/40 |

The correct counts are small workload checks. The decoder includes eight
padding queries in raw comparisons, excluded from the 40 observed targets.
It is a small trained single-head predictor. These counts cannot establish
model quality or deployment readiness.

### Execution evidence and a failed attempt

Windows build 26300, Intel Core 5 120U and DXGI adapter 0 Intel Graphics,
driver 32.0.101.6737. An initial optimized DirectML run could not expose
the intermediate hidden tensor and fell back to CPU. The provider check
rejected it. ONNX Runtime graph optimizations were then disabled for both
providers, preserving all thresholds and observations. Only this latter
configuration is reported. Do not extrapolate to optimized deployment graphs.

The [DirectML session](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider)
used sequential execution with memory patterns disabled. The runtime profile
showed two DirectML provider events across two runs per model and no CPU
node events in those sessions. CPU sessions recorded 10 and 34 CPU events.
Provider fusion means events need not map one-to-one to graph nodes. This
is provider-level evidence, not a per-kernel audit. Repeated exports agreed.
There was no CUDA, Linux, lower-precision or production-scale evaluation.

### Verification and controls

A separate 60-digit scalar reference evaluated the rounded weights.
NumPy float64 recomputed finite tensors within absolute and relative
1e-12 limits. The [independent checker](check_numeric.py) does not import
TrialGate or ONNX. It recomputes saved comparisons using Decimal at 200
digits, verifies digests, and rebuilds attention from reference Q/K/V at
90 digits with mpmath. It derives visible keys from positions, including
the left-pad and window cases. These checks share inputs and the declared
architecture. They cannot rule out every common assumption.

Across two models, both rounded reference controls matched. All eight
deliberate faults failed as intended, including a changed integer,
nonfinite logit and out-of-bound logit on each model, plus the changed
hidden activation and the zeroed decoder context at batch 1, query 4.
All six incomplete or misbound comparisons returned UNKNOWN. A separate
[executable fault](../examples/numeric_demo.py) stops at the first empty
tile. Live provider runs were unmodified. Mutating saved observations
tests diagnostic sensitivity, not the existence of a runtime defect.

## Reproduce

Use a separate optional benchmark environment. The verifier has no runtime
dependencies. Measured with Windows CPython 3.13.7, NumPy 2.1.3, SciPy
1.15.1, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.5.0,
ONNX 1.18.0, protobuf 5.29.5, onnxruntime-directml 1.24.4 and mpmath 1.3.0.
Use a compatible CPU-only ONNX Runtime in an environment without DirectML.
Install only one ONNX Runtime variant in a given environment.

From the checkout, use fresh output paths. The training command downloads
only missing pinned sources when explicitly requested. Omit --download
for offline training with the files already in place.

    python -m benchmarks.numeric_models runs/numeric/weights.npz --download
    python -m benchmarks.numeric --cpu Intel-Core-5-120U --dml Intel-Graphics --driver 32.0.101.6737 --save runs/numeric/traces --check
    python -m benchmarks.check_numeric runs/numeric/traces --dml

The device identifiers above describe the measured host. Use your actual
hardware and driver identifiers. On other systems omit --check to produce
a new result. Omit --dml and --driver for CPU only. The checker compares
against the frozen results and supports --dml only for the corresponding
captured path. It does not attest the physical adapter. Record your own
hardware independently. On the original host a second training run produced
byte-identical weights. The frozen archive SHA-256 is checked before loading
with pickle disabled. Differences in libraries or BLAS may change training
bytes. Do not replace the pin to force a match. Other training outputs
require a separately versioned study. The original files are left local.

The [training script](numeric_models.py) fits the 24-unit Digits MLP for
60 iterations. It reached the cap without convergence. The character model
learns embeddings, Q/K/V and readout by 400 NumPy Adam updates. The
[graph builder](numeric_paths.py) uses fixed opset-17 primitives, explicit
masks and diagnostic graph outputs. The [harness](numeric.py) records
canonical weight, input, tokenizer, policy, graph and report fingerprints.
The diagnostic paths do not exercise a fused attention API or KV caching.

## Inputs and interpretation

Digits uses the [existing pinned scikit-learn source](README.md), partition
seed 60, first 32 held-out records. The corpus is
[Tiny Shakespeare from char-rnn](https://github.com/karpathy/char-rnn/tree/master/data/tinyshakespeare),
verified by SHA-256 before use. The sorted character vocabulary is fixed
from the complete corpus. Training uses the first 90% only. Four fixed
suffix excerpts exercise causal, left-padded, sliding and combined masks.
The text and model weights are not distributed here.

[Finite precision and execution order](https://docs.pytorch.org/docs/stable/notes/numerical_accuracy.html)
can change numerical results. The bounds are exploratory engineering limits,
not universal calibration. The [attention operator conventions](https://onnx.ai/onnx/operators/onnx__Attention.html)
motivate explicit masking. The study compares particular exported values.
Agreement does not certify either implementation, and disagreement alone
cannot identify which implementation is wrong.
