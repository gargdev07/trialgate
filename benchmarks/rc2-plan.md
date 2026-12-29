# RC2 engineering validation protocol

Baseline is commit 2ef0c60a07ae6728d57a939d8b201fe06ed15fdb. Preserve
frozen fixtures. All existing studies, seeds and public data are regression
evidence. No new claims of statistical power or independent adoption.

1. Run the offline suite on the original checkout. Record errors, skips and
   timing. Cross-check exact quantities with independent arithmetic or
   scientific libraries. Profile sorted scoring before changing it.
2. Use synthetic one-unit MAE records with ascending zero-padded IDs,
   target 10, reference 12 and candidate 11. Check 100 through ten million
   rows including five million. Require exact scores 2 and 1. Use fresh
   files, one size at a time. Abort on less than 2 GB free. Record elapsed,
   CPU, peak RSS, temporary bytes and digest. Count pinning separately.
3. Send only a synthetic 100,000-row fixture between hosted machines
   through Actions artifacts. Protect expected policy and report digests
   separately in job outputs. Require byte-identical decisions on Linux
   and Windows and refusal of modified evidence. This tests store-and-forward
   deployment, without a shared filesystem or direct server connectivity.
4. Sustain repeated verification on Linux for at least 600 seconds using
   the first 100,000 eligible rows of the frozen household power study.
   Require every digest to match RC1, with no ignored errors. Report
   throughput, latency, memory and file descriptors. Flag more than 32 MiB
   peak growth after warmup or unexplained open descriptors. Repetitions
   are dependent. Report p95 after 100 runs and p99 after 500.
5. Compare any optimization in alternating order on identical 100,000-row
   files over five pairs. Require exact report equality, at least 5% lower
   median wall time and no material memory regression before adoption.
6. For deterministic controls compare each labeled decision with its
   specified fault. Report clean, failed, invalid and abstaining separately.
   No tolerance for incorrect authorizations. Unsupported cases stay open.
   Synthetic cases are development checks, not independent draws. Unmet
   requirements or missing evidence prevent release sign-off.
