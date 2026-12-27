# Numerical verification study v1

Record design before evaluating trained models. The hardware probe only
confirmed DirectML assignment on a 2x2 identity matrix. No external
registration. Compare the following frozen observations without tuning
thresholds. Keep failures and unavailable cases.

## Models and inputs

- Original pinned Digits vectors, partition seed 60. Train a scikit-learn
  MLPClassifier with one 24-unit ReLU layer, seed 600, 60 iterations,
  batch size 64 and inputs divided by 16. Evaluate the first 32 held-out
  rows in file order. Record affine, activation, logits, probabilities,
  and exact predicted labels.
- Tiny Shakespeare from karpathy/char-rnn, SHA-256
  86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed.
  Sorted character vocabulary. Train a small causal character predictor
  on the first 90% with a 16-dimensional embedding, single scaled
  dot-product attention head, residual and output projection. NumPy Adam
  for 400 steps, batch 32, length 12, seed 600. Use held-out suffix at
  offsets 0, 100, 200, 300 for full causal, four left pads, width-four
  sliding window and combined masks. Require zero attention probabilities
  and zero attention context (before residual) on fully masked rows.
  Compare token IDs, Q/K/V, masked scores, attention probabilities,
  attention context, logits, output probabilities and next-token IDs.

## Locked comparison design

Round parameters and numeric inputs once to float32, then use identical
values in all paths. Independent scalar high-precision reference (>=50
decimal digits), ONNX Runtime CPU float32 and DirectML float32 if available.
Check actual provider assignments in the runtime profile. Record mixed
execution explicitly. Record CPU, device, driver, precision and runtime
metadata. Rerun each path twice for repeatability. Compare the reference
with a separate vectorized NumPy float64 computation. No production
kernel, hardware certification, model-quality or cross-device claims.

Per element use abs(candidate-reference) <= atol + rtol*abs(reference).
For CPU and DirectML separately set rtol 0.00002, atol 0.00002 for affine,
activation, Q/K/V, scores, context and logits, 0.000003 for probabilities.
Use exact integer matching. Masked logits must be negative infinity and
masked probabilities exactly zero. Unexpected nonfinites always fail.
No matching operation / device / dtype profile or incomplete evidence
cannot pass. One mismatch suffices. Localize by declared operation order
then row-major index. Validate policy pins, time-independent replay and
mutations against the same policy. Never expand a bound after observation.

## Controls

On reference-derived copies inject one above-limit hidden value with final
predictions preserved, a changed integer, a NaN and an incorrect zero
attention context for a query whose first four keys are masked but later
keys are visible. Check missing profile, missing output, provenance mismatch,
fully masked rows, invalid masks and zero-reference boundaries. Independently
cross-check measured discrepancies and counts. Record both hits and misses.
Archive inputs by digest and preserve separate results for the measured
environment. No model weights, raw corpus or execution traces in Git.
