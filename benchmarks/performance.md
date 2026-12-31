# Performance and result parity

These [synthetic observations](performance-results.jsonl) compare the working tree
with commit `5bac11a08a9d13c3065ab369c1cf9f8ff16c5609` on Linux x86-64,
CPython 3.12.16. The host was shared. Use these numbers to size a repeat
experiment. They are neither service guarantees nor model accuracy results.

## Paired workloads

Median wall seconds across three observations per revision, alternating the
order. Every paired workload produced the same report digest across revisions
and repetitions. Group labels specify rows, cells and bootstrap draws.
Image reviews use two views and 200 draws on saved predictions.

| Workload | Base (s) | Current (s) |
| --- | ---: | ---: |
| Historical 10,000 | 0.987 | 0.642 |
| Historical 100,000 | 11.038 | 5.668 |
| Groups 10,000 / 10 / 200 | 5.542 | 3.483 |
| Groups 2,000 / 100 / 1,000 | 4.607 | 3.081 |
| Groups 10,000 / 1,000 / 200 | 6.677 | 3.338 |
| Groups 200 / 10 / 10,000 | 3.347 | 1.982 |
| Images 1,000 | 0.101 | 0.095 |
| Images 10,000 | 2.438 | 1.569 |

Historical review at 100,000 rows reduced median peak RSS from 156,204
to 84,088 KiB. The synthetic columns repeat many values, which benefits
the bounded numeric cache. Results can vary with cardinality.

Single pairs tested the 16,000,000-byte historical input boundary
(100,000 rows padded via model version, 12.509 to 7.705 s) and 100,000
images (46.220 to 19.791 s). These are spot checks.

## Capture cost

Nine rounds rotated the starting mode on a synthetic series of 3,624 values.
Median times were 1.033 s without capture, 2.009 s with default JSON and
1.041 s with binary capture. The binary overhead of 0.74% fell below the
15% goal in this run. Earlier development measurements are retained in
the checkpoints and rotated batches. The latter measured 16.04% overhead
before the final changes. Use finalcheck for the current implementation.
The separate parity batch flagged a 17.6% slowdown without capture.
A seven-pair repeat measured 0.924 s against 1.057 s. The reversal means
there is no reliable speed conclusion for the uncaptured path.

The research harness accepts `capture=True, encoding="binary64-v1"`.
Pin the encoding in a separate study manifest before collecting results.
Never compare checkpoint digests between encodings or switch a locked study.
The byte sequence starts with ASCII `trialgate/forward/binary64-v1`, a NUL
and a big-endian unsigned 32-bit width. Big-endian binary64 vectors follow
in candidate then ESN order for features, then the same order for readouts
including bias. Tests check prediction parity, boundary counts and sensitivity
to the final update. JSON remains the default.

## Scale and memory

The scale batch measures the current revision once per size. At ten million
rows the sorted paired stream took 55.389 s with 16,000 KiB peak RSS.
The coverage case took 0.714 s for 100,000 items with one verified item
and the rest missing. This exercises omissions, not full receipt processing.
Ten thousand replays of a tiny two-unit bundle took 23.166 s.

Each timed observation starts a fresh interpreter. Elapsed and CPU time
exclude fixture construction, imports during setup and stream pinning.
Peak RSS includes setup and is available on Linux and macOS. The driver
rejects changed digests within a mode and flags median increases above
15% wall time or 20% RSS for review. Timing thresholds are advisory.
The separate trace batch samples retained Python allocations after warmup
and garbage collection. Retained bytes rose over 12 iterations in all three
cases, reaching 4,412, 14,046 and 10,469 respectively. Sampling itself retains
objects. Longer runs and allocation attribution are needed to assess leaks.

## Reproduce

Run from the repository root with a trusted baseline checkout and test
fixtures present. The stream cases create temporary CSV files on disk.
Use the same Python interpreter for both revisions.

```sh
git worktree add --detach ../p3base 5bac11a08a9d13c3065ab369c1cf9f8ff16c5609
python -m unittest tests.test_performance
python -m benchmarks.performance --base ../p3base history:10000 history:100000 images:1000 images:10000
python -m benchmarks.performance --base ../p3base groups:10000:10:200 groups:2000:100:1000 groups:10000:1000:200 groups:200:10:10000
python -m benchmarks.performance --base ../p3base --repeat 1 limit:100000 images:100000
python -m benchmarks.performance --repeat 1 stream:100000 stream:1000000 stream:5000000 stream:10000000
python -m benchmarks.performance --repeat 1 coverage:1000 coverage:10000 coverage:100000 replay:100 replay:1000 replay:10000
python -m benchmarks.performance --repeat 9 checkpoints:3624
python -m benchmarks.performance --base ../p3base --repeat 7 forward:3624:off forward:3624:on
python -m benchmarks.performance --allocations --repeat 12 history:300 coverage:1000 replay:5
```
