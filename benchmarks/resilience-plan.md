# RC2 follow-up protocol

Run the unchanged [endurance protocol](rc2-plan.md) for 7,200 seconds on
the RC2 commit. Retain its thresholds and report the actual elapsed
time, count, tails and resource observations. Repeat the ten-million-row
control and cross-runner handoff separately.

For tracking, require two simultaneously live Ubuntu guest kernels, an
authenticated MLflow endpoint, distinct server certificates, a shared
PostgreSQL store and no public listener. Route through HAProxy. Use a
new experiment and isolated run IDs. Verify the first decision on both
servers before abruptly stopping the active VM during a separate write.

Require the surviving server to serve the original record, deny
unauthorized access, reject reuse of the partial record through TrialGate,
and accept a fresh negative decision. Stop the survivor and require the
verified logger to surface a transport failure. Boot a replacement from
a clean disk. Check both complete decisions, run identities, authorization
and the incomplete record again via HTTP. Fail on any missing check.
Report observed recovery time without an availability target.

This is a controlled interruption study. The client, router, database
and guest machines share a runner. Database replication, router or
physical host loss, external identity and sustained customer traffic
are outside this protocol. Keep all keys and records ephemeral.

## Concurrent workload

Separately run two Linux processes for 7,200 seconds each on the same
100,000 eligible household rows. After a warmup cycle each must overlap
for at least 95% of the requested duration and satisfy the single-worker
resource limits. Each full cycle must pass the frozen positive replay,
fail the comparison with the two forecasts exchanged and reject the
exchanged predictions against the original report digest. Check both
scores against Decimal arithmetic. Report per-worker cycle counts,
median and nearest-rank p95 for whole cycles, excluding warmup. No
inference about independent samples or arrival rates.
