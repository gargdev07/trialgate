# RC2 follow-up acceptance

These are maintainer-run checks. RC2 remains a candidate. See the
[earlier workload and recovery report](resilience-results.md) for the
original scope and failures.

## Database and proxy interruption

[First drill](https://github.com/gargdev07/trialgate/actions/runs/52610659102/attempts/1)
and [fresh repeat](https://github.com/gargdev07/trialgate/actions/runs/52610659102/attempts/2)
at `9c24b23` both passed. Dispatch **Database and proxy failover** to
repeat with disposable loopback services. Each test did the following.

1. Start PostgreSQL 16, copy a streaming replica and check synchronous
   state and [remote application of commits](https://www.postgresql.org/docs/16/runtime-config-wal.html#GUC-SYNCHRONOUS-COMMIT).
   Use authenticated MLflow 3.19.0 over TLS behind two HAProxy processes.
   Compare the original finished PASS record via the second endpoint
   and SQL on the standby.
2. Hold an insert with a PostgreSQL advisory lock, observe a blocked
   request and kill the first proxy before releasing the lock. The writer
   saw a transport failure. Exactly one tag committed. The verified
   logger refused to fill the gap through the second proxy. An explicit
   switch to that endpoint allowed a separate completed FAIL record.
3. Verify replication, stop the original primary in immediate mode,
   check shutdown and [promote the replica](https://www.postgresql.org/docs/16/warm-standby-failover.html).
   Use [libpq read-write selection](https://www.postgresql.org/docs/16/libpq-connect.html#LIBPQ-CONNECT-TARGET-SESSION-ATTRS).
   Recheck both complete records, denial of anonymous reads and the
   partial tag count, then create and verify another run. Elapsed time
   from stopping the leader through the last check was 5.371 s and
   3.838 s. This includes test work and permits bounded read retries.
   Never blindly replay an interrupted write.

One runner hosted the processes. Promotion was scripted after shutdown.
The drill did not exercise automatic leader election, network partitions,
a floating IP, DNS failover, restoration of redundancy or physical site
loss. A surviving endpoint must be provisioned and selected by the
deployment. The previous [guest drill](resilience-results.md) separately
tests application-server routing. These are distinct fault models.

## Cross-machine handoff

A [hosted Linux producer](https://github.com/gargdev07/trialgate/actions/runs/52612026313)
at `63354e9` exported a synthetic 100,000-row case. A separate physical
Windows workstation retrieved the artifact, reconstructed both input files
byte for byte, checked the policy and compared all 28 Python source files
in the producer wheel with the checkout after newline normalization.
Replay using the local verifier matched the previously retained
`c2f6901f475680c8a9cd64c58f37c67dc2aa4e2dc29cc5bd98fb031b85c2af86`
report digest. A changed first prediction failed the report pin. Hosted
Linux and Windows consumers also passed. This verifies artifact transfer
across separate machines. No simultaneous cross-site database or tracking
service was deployed. No separately administered physical servers were
available to test host loss.

## Fault injection and blind spots

Run `python -m benchmarks.fault_matrix` from the checkout. The
[per-detector results](fault-results.json) retain every category and
denominator. There are 20 clean and 20 altered invocations per category.
A positive means release was blocked. Thus a TP includes an abstention
or input rejection on faulty evidence. Decision coverage counts only
PASS and FAIL. A correct block does not prove fault localization.

| Fault families | Fault outcome | TP / TN / FP / FN per category | Decision coverage |
|---|---|---|---:|
| Missing forecast, wrong window, future feature, undeclared zero fill, omitted required baseline | UNKNOWN | 20 / 20 / 0 / 0 | 50% |
| Timeout, self-verification, absent source observation, missing execution | UNKNOWN | 20 / 20 / 0 / 0 | 50% |
| Contradicted state, numerical divergence, disastrous prediction | FAIL | 20 / 20 / 0 / 0 | 100% |
| Duplicate row, altered locked policy, corrupted report | INVALID | 20 / 20 / 0 / 0 | 50% |
| Weakened baseline or shared faulty target before pinning, ordinary SDK | PASS | 0 / 20 / 0 / 20 | 100% |
| Same two substitutions with [independent source comparison](../docs/source-review.md) | UNKNOWN | 20 / 20 / 0 / 0 | 50% |

On the two ordinary SDK boundary cases, every manipulated comparison
passed, recall was zero and precision undefined. These are false
acceptances against the external truth. The inner arithmetic was correct
for the supplied values. Source comparisons require a genuinely separate
reference. Never treat a passed calculation as proof of data provenance.

The [post-freeze controls](source_holdout.py) were written after fixing
the optional comparator at `1ef00f6`. Run `python -m benchmarks.source_holdout`.
The cases varied cohort sizes, shuffled paired inputs and used three
forecast baselines. For each of two families, 50 clean cases passed
and 50 alterations returned UNKNOWN. No incorrect decisions occurred
within this constructed set. These are new synthetic fixtures by the
same maintainer, not independently authored field evidence. Some matrix
repeats vary only labels or locations. Do not infer population accuracy.
Undisclosed seed reuse, common upstream defects, falsely asserted model
identity and actual service availability require external evidence.

The [closure regression](../tests/test_fault_matrix.py) registers 198
items with execution records and no receipts. After expiry all 198
remain UNKNOWN, verified coverage is zero, the SDK refuses authorization,
CI maps the outcome to exit 2 and JUnit contains an error. Require the
CI check in the consuming system.

## Local path timings

`python -m benchmarks.paths` on Windows with CPython 3.13.7 used one warmup
and 40 timed calls per path, requiring stable outputs. Times below are
median and nearest-rank p95 in milliseconds. These are small fixture
measurements including Python overhead and some digest construction.

| Path | Median | p95 |
|---|---:|---:|
| Paired | 7.377 | 13.275 |
| Forecast | 1.109 | 3.704 |
| Temporal | 2.047 | 2.659 |
| 16-pair bootstrap | 10.497 | 12.089 |
| One outcome | 0.467 | 0.590 |
| 198 expired closures | 51.727 | 65.346 |
| Grader calibration | 0.563 | 0.942 |
| Serialize closure | 5.753 | 11.053 |
| Historical 100 rows, 10 entities | 19.565 | 28.647 |
| Historical 1,000 rows, 10 entities, 20% missing predictions | 122.106 | 180.876 |
| Historical 1,000 rows, 1,000 entities | 138.482 | 189.484 |

No paid grading, queue residence, practitioner effort or field latency
was measured. The historical cases change multiple factors together.

## Segmented workload

[Run 52610001415](https://github.com/gargdev07/trialgate/actions/runs/52610001415)
targets 12 serialized four-hour sessions at `8558ad5d865b504536fdd92142bcf29aad4675ae`.
Dispatch **Segmented 48-hour verification** to repeat. Each session
uses the [two-worker mixed controls](resilience-plan.md) on the pinned
household dataset. The [hosted job limit](https://docs.github.com/en/actions/reference/limits)
requires separate processes. Gaps and new hosts prevent any inference
about uninterrupted process uptime or memory retention across days.
Only count completed jobs. The [report reader](segment_report.py) requires
a successful first attempt, the approved revision, twelve separate
segments, measured overlap and acceptable resource observations. Run
`python -m benchmarks.segment_report RUN_ID APPROVED_FULL_COMMIT` after
completion. A scheduled duration alone is not evidence of a pass.
