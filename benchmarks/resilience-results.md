# RC2 endurance and recovery

See the [test plan](resilience-plan.md) and [operating checklist](../docs/operations.md).
These are maintainer-run engineering tests. The production package and
frozen report pins are unchanged.

## Two-hour sequential replay

The [RC2 run](https://github.com/gargdev07/trialgate/actions/runs/52579208622)
used commit `c3f4893702927b8a334e7816c719eec2118faa92`, Linux, Python
3.12.3 and an AMD EPYC 9V74 runner with four visible logical CPUs.

| Measurement | Result |
|---|---:|
| Timed 100,000-row verifications | 15,508 |
| Wall / process CPU seconds | 7,200.132 / 7,199.581 |
| Row visits per second | 215,385 |
| Median / p95 / p99 per replay (ms) | 464.81 / 469.24 / 471.51 |
| Peak RSS after warmup / end (KiB) | 41,920 / 41,920 |
| Open descriptors before / after | 6 / 6 |

Every timed replay required a passing decision and the frozen report
digest. All 155 checkpoints at 100-replay intervals reported the same
high-water mark. This includes input preparation and cannot detect
smaller allocations below an earlier peak. Percentiles use nearest rank.
There were 1,550,800,000 row visits to the same 100,000 eligible rows
from [UCI household power](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption).
They are dependent warm-cache reads.

A separate CSV reader on Windows parsed the first 101,461 source
records from the checksum-matched archive. Using integer thousandths
of a kW and excluding missing target or lag values, sums of absolute
errors for lags 1,440 and 1 were 125,273,754 and 14,329,272 respectively.
Dividing by 100,000,000 gives MAEs of 1.25273754 and 0.14329272 kW.
These confirm the arithmetic on this prefix, without testing generalization.

Separate jobs repeated the seven synthetic sizes through ten million
rows. At that size, pinning took 20.985 s and verification took 41.848 s
at 21,760 KiB peak RSS. The original 100,000-row synthetic report
matched on both Windows and Linux. Both consumers rejected altered
predictions. This cross-runner transfer used artifacts.

## Two-hour concurrent replay

The [mixed run](https://github.com/gargdev07/trialgate/actions/runs/52580704861)
used commit `0bea357`, Linux, Python 3.12.3 and Intel Xeon Platinum 8370C.
Two workers read the same immutable files. Each timed cycle included
one positive verification with the RC1 report pin, one negative with
the forecasts exchanged, and one required report mismatch using the
exchanged file and original pin. Decimal scores matched the direct
calculation above. No cycle was skipped after an error.

| Worker | Timed cycles | Wall s | CPU s | Median / p95 cycle s | Peak RSS growth KiB | Descriptors start / end |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 3,997 | 7,201.741 | 7,201.379 | 1.801 / 1.832 | 116 | 15 / 15 |
| 2 | 4,037 | 7,200.727 | 7,200.448 | 1.782 / 1.814 | 116 | 17 / 17 |

The timed intervals overlapped for 7,200.720 s. Across 8,034 full
cycles, all 24,102 expected outcomes matched. These are closed-loop
workers without a request queue. A cycle spans three calls. Do not
compare its latency directly with a single replay or combine the two
concurrent experiments into four hours of continuous availability.

To repeat, dispatch **Cross-host and endurance validation** and
**Concurrent mixed replay** on a reviewed revision with `seconds=7200`.
The jobs download the same pinned public archive. No dataset is
committed. The tests exercise local file verification only. Neither
measures sustained networked tracking, production arrivals or multi-day
resource behavior.

## Tracking drill design and failures

Dispatch **MLflow guest failover** on a disposable Ubuntu hosted runner.
The [workflow](../.github/workflows/resilience.yml) checks the Ubuntu
guest image digest and stages the installed Python environment on a
read-only disk. Reproduction requires network access during setup.
Package dependencies and runner images are not fully locked.

Each guest boots its own kernel and disk with a distinct boot ID and
TLS certificate. MLflow 3.19.0 uses separate tracking and authorization
databases in one PostgreSQL 16 instance on the runner. HAProxy forwards
TLS on loopback. Credentials and the test CA are temporary. The database
connection is private to the fixture and does not test database TLS.
See [MLflow authentication](https://mlflow.org/docs/latest/self-hosting/security/basic-http-auth/)
and [HAProxy health checks](https://www.haproxy.com/documentation/haproxy-configuration-tutorials/reliability/health-checks/).

Two early attempts stopped in guest provisioning
([first](https://github.com/gargdev07/trialgate/actions/runs/52580270103),
[second](https://github.com/gargdev07/trialgate/actions/runs/52600596122)).
They provided no service evidence. Isolating the serial console and
staging configuration directly allowed the guests to start. A subsequent
[failed drill](https://github.com/gargdev07/trialgate/actions/runs/52601844722)
on software-emulated guests reached the backup, then lost it from the
routing pool during authorization checks. HAProxy logged TLS check
timeouts at 1,001 ms. The test failed on an unexpected EOF. The revised
fixture uses four threads per Gunicorn worker, a five-second check
interval and explicit connect and check timeouts. These changes were
tested together. This does not isolate their individual effects or
establish appropriate thresholds for other installations.

A [fourth attempt](https://github.com/gargdev07/trialgate/actions/runs/52603041673)
kept the backup in the routing pool. The authenticated SDK read of
the partial run exceeded 15 seconds. The primary used KVM while the
backup fell back to software emulation. The final harness checks KVM
access for each guest and refuses a fallback. It retains the 15-second
client timeout. Service under software emulation remains unqualified.

## Recovery checks

In the [first successful KVM drill](https://github.com/gargdev07/trialgate/actions/runs/52604848543/attempts/1)
at `e9ae9d2`, the backup served the original PASS record directly
while the primary was active. A wrapper stopped the primary VM after
one acknowledged tag on a separate run and explicitly interrupted
the writer. The test checked the router's new peer certificate, rejected
anonymous and cross-user reads and a cross-user write, then retrieved
the original record as its owner. Those steps, including VM termination
and polling, took 12.879 s.

The verified logger refused to complete the partial record. The backup
accepted a fresh FAIL decision. Both VMs were then offline and the
logger surfaced a transport error. Booting a third guest from a fresh
disk through the final checks took 38.643 s. The HTTP checks compared
both run IDs, FINISHED status and all four summary tags before and
after idempotent SDK calls. The one-tag run remained RUNNING and
could not be reused. The test uses the SDK summaries as expected
metadata and an independent HTTP reader. It does not independently
grade model quality.

These times include test operations and do not measure exact downtime.
Interruption was injected between calls, so the live drill does not
measure a write with an uncertain commit. Offline tests cover lost
responses before and after each possible persisted tag count, a
mismatched run ID and readback loss.

A [second run](https://github.com/gargdev07/trialgate/actions/runs/52604848543/attempts/2)
at the same revision repeated every check with three new guest boot
IDs. Primary loss through backup checks took 9.428 s and replacement
through final checks took 53.401 s. Two observations do not establish
a latency distribution or recovery guarantee.

## Remaining boundaries

The guests are separate virtual hosts on one runner. Their physical
failure domain, load balancer, client, database and administrative
control are shared. No PostgreSQL promotion, load balancer failover,
site outage, enterprise identity service or externally operated
production deployment was tested. No external practitioner adoption
is claimed. Preserve independent evidence and apply the
[recovery procedure](../docs/operations.md#recovery-after-a-tracking-outage)
before requiring a tracking record for release.
