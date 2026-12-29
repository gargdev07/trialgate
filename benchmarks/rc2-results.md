# RC2 engineering audit

**Recommendation: retain candidate status.** The [validation plan](rc2-plan.md)
separates regression data from independent use. Cross-host replay and
controlled sustained verification passed. No outside team has yet provided
verifiable evidence of recurring use. A repository search cannot observe
private deployments. See the [review procedure](../docs/review.md).

## Baseline and corrections

RC1 at `2ef0c60a07ae6728d57a939d8b201fe06ed15fdb` ran 221 tests in
41.81 seconds without failures or skips. Parent process high-water memory
was 52,288 KiB, excluding child processes. The original wheel was 68,317
bytes. Host was Windows 11 build 26300, Intel Core 5 120U, 12 logical CPUs,
approximately 4 GiB free RAM and CPython 3.13.7. Frozen classification,
integration and consumer checks matched. Prior evidence is unchanged.
See [RC1 service and decision checks](production-results.md).

| Finding | Consequence and correction |
|---|---|
| High impact on availability | CLI dispatch read the entire target before entering streaming. A valid 17,850,040-byte target file failed the 16 MB check while the SDK accepted it. Dispatch now bypasses that reader for both pinning and evaluation. The same file produced the SDK pin. |
| High impact on automation | GitHub output failure could leave a final PASS JSON despite exit 3. Publish the JSON only after supporting writes finish. Require both successful exit and the expected report. Markdown, JUnit or partial files can survive interruptions. There is no atomic transaction across GitHub and disk. |
| Resource failure handling | Simulated low memory could escape CI's input and output handlers. The tested paths now exit 3. Permission denial, disk exhaustion and size changes fail closed. OS process kills still require an external job timeout and failure policy. |
| Allocation overhead | Reading the full 16 MB budget for tiny CI files allocated excess memory. Bound reads by the open file's measured size and reject changes in length. This cannot detect every concurrent mutation. Use immutable files. |

## Independent references and fault controls

Run `python -m benchmarks.audit_rc2` with Python 3.13, NumPy 2.6.0,
SciPy 1.18.1 and scikit-learn 1.10.0. Reference checks passed for
two-sided binomial and grouped hypergeometric tails through n=18,
permutation enumeration, closed Bonferroni versus Holm, fixed-seed
bootstrap endpoints, median and nearest-rank p90, confusion matrices,
precision, recall, balanced accuracy, quadratic weighted kappa, MAE,
squared loss, RMSE, Brier, fixed calibration bins and grader error
counts. The bootstrap check shares a pseudorandom sequence and tests
calculation only. It does not validate interval coverage.

These are deterministic development cases. Count the intended finding
only, including its location where tested. Each row is a separate test
family. A positive means a fault, an abstention stays outside TP/TN.

| Family | TP | TN | FP | FN | Abstentions | Decision coverage |
|---|---:|---:|---:|---:|---:|---:|
| Exact content, entity or group overlap | 3 | 1 | 0 | 0 | 0 | 4/4 |
| Numerical tolerance including exact boundary | 3 | 3 | 0 | 0 | 0 | 6/6 |
| Agent state observation | 1 | 1 | 0 | 0 | 1 | 2/3 |
| Temporal evidence | 0 | 1 | 0 | 0 | 5 | 1/6 |

The first three rows have precision, recall, specificity and F1 of 1
on the decided cases, with both conditional error fractions zero.
Temporal tests localized missing data, wrong target time, future feature
availability, count mismatch and combined faults. All five correctly
withheld a verdict. Specificity was 1/1. Recall and precision for definite
faults are undefined there. Do not infer field error rates, independence
or confidence bounds. The tests do not estimate power for every detector.
See [older studies](README.md) for metadata, subgroup and stress limitations.

## Performance and limits

[Hosted run](https://github.com/gargdev07/trialgate/actions/runs/52575306267)
on four logical CPUs, Ubuntu 24.04 and Python 3.12.3. One verification
per size on AMD EPYC 9V74. Setup, generation and pinning are separate.
Input bytes cover both files. RSS is the process high-water mark shared
across sizes. The single-unit fixture has integer values and fixed width.

| Rows | Input bytes | Pin s | Verify s | CPU s | Rows/s | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 5,067 | 0.0006 | 0.0010 | 0.0010 | 103,356 | 21,804 |
| 1,000 | 50,067 | 0.0020 | 0.0040 | 0.0040 | 250,718 | 21,804 |
| 10,000 | 500,067 | 0.0183 | 0.0339 | 0.0339 | 294,906 | 21,804 |
| 100,000 | 5,000,067 | 0.1770 | 0.3296 | 0.3295 | 303,442 | 21,804 |
| 1,000,000 | 50,000,067 | 1.8121 | 3.5625 | 3.5619 | 280,705 | 21,804 |
| 5,000,000 | 250,000,067 | 9.8510 | 18.6418 | 18.6393 | 268,215 | 21,804 |
| 10,000,000 | 500,000,067 | 19.5982 | 37.0157 | 37.0113 | 270,155 | 21,804 |

The 10-million-row report serialized to 1,330 bytes. Verification used
about one logical core. Stress digests matched the [RC1 implementation](https://github.com/gargdev07/trialgate/actions/runs/52574261328).
Host CPUs differed. Do not use these runs to infer a speedup.

In one separate Linux process on Intel Xeon Platinum 8573C, 1,349
sequential repeats of the frozen 100,000-row household prefix matched
its pinned digest over 600.12 seconds (600.09 CPU seconds, 224,788
rows/s). Median 445 ms, p95 460 ms and p99 466 ms use the nearest rank.
Peak RSS stayed at 41,872 KiB after warming and descriptors stayed at six.
The archive and preparation are included in peak RSS. RC1 completed
1,133 repetitions in 600.18 seconds on a different VM. These are dependent
warm-cache replays. The same 100,000 observations recur. This is shorter
than a [multi-hour endurance study](https://grafana.com/docs/k6/latest/testing-guides/test-types/soak-testing/).
For a longer test dispatch Cross-host and endurance validation with
`seconds` between 600 and 14400 on a reviewed revision.

### Matched local measurements

A 100,000-row cProfile sample attributed 4.23 of 12.31 instrumented
seconds cumulatively to decimal parsing. Avoid reparsing identical target
strings and scale plain nonnegative integers directly. All other decimals
retain the strict parser. Run `python -m benchmarks.compare_stream` with
Git history available. In five alternating same-host pairs the median
went from 2.655 to 1.548 seconds (41.7% lower). The ranges overlapped
(0.873–3.131 versus 0.534–2.534 seconds). This noisy local result is
specific to integer fixtures. Both implementations produced identical
reports and independently expected scores.

`python -m benchmarks.io_audit` compared five alternating blocks of ten
example CI runs. Median time per audit fell from 76.18 to 28.09 ms
(63.1% lower). Separate Python allocation peaks fell from 16,021,226
to 169,015 bytes. Do not equate allocation peaks with resident memory.
Before the small-file correction, 100 warm calls per example yielded the
following local measurements in milliseconds. These include SDK parsing
and validation and exclude model execution.

| Operation | Median | p95 |
|---|---:|---:|
| Paired audit | 8.26 | 35.23 |
| Replay | 8.23 | 20.38 |
| Temporal forecast | 2.94 | 4.52 |
| Agent outcome | 0.79 | 1.81 |
| Serialization of a copied report | 0.15 | 0.29 |

Sorted scoring scans each input once per audit with storage proportional
to declared units. Paired summaries sort units and bootstrap up to 2,000
units at 2,000 draws. Replay cost grows with embedded history. In-memory
classification inventories and reports retain their existing limits.
The scale results cannot be generalized to dense near-neighbor searches,
large tensor exports, long histories or concurrent production traffic.

## Distribution, privacy and adoption

Separate hosted machines produced a synthetic export and wheel, then
installed and replayed them on Linux and Windows with separate job
outputs for pin transport. Both refused a changed prediction. See
[operating boundaries](../docs/operations.md). This verifies asynchronous
handoff, not a multi-host MLflow endpoint or a trust boundary between
administrators. No third-party dataset was uploaded in the handoff.

`python -m benchmarks.onboarding PATH_TO_WHEEL` exercised a downloaded
candidate outside the checkout on Windows. Environment creation took
47.49 s, offline installation 19.43 s, version check 1.06 s, synthetic
three-file preparation 0.034 s, pinning 1.63 s and deliberate failure
1.78 s. This was automation on a busy host. Human comprehension,
troubleshooting time and independent usability remain unmeasured.

Python audit hooks covering 42 documented example invocations observed
no socket events and all exit codes matched. This is scoped to the
instrumented interpreter, not a network sandbox. It does not exclude
native libraries, subprocess activity outside instrumentation, package
installation or optional tracker traffic. The previously reported
telemetry block was not reproduced or attributed.

For subsequent tests see [endurance and recovery](resilience-results.md).
At the time of this audit, outstanding work included real team-operated deployments, service
identity policies, multi-hour load and interruption tests, exhaustive
fault localization and detector-specific sensitivity studies. No
stable release or outside endorsement is implied.
