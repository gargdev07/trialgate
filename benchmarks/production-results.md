# 1.0 candidate evidence

## Concurrent evaluation

The [protocol](production-v1.md) fixed the January 2024 NYC TLC data,
selection, comparison and controls before scoring. The
[Windows and Linux jobs](https://github.com/gargdev07/trialgate/actions/runs/52389057773)
read 2,964,624 trips, excluded 37,502 and retained 2,927,122 in 5,298
pickup-zone and hour groups. Each group received equal weight. Mean
unit MAE was 1,848.9643 cents for the constant and 1,161.1809 cents
for the distance rule. Both complete jobs passed on each system.
The third job on each system rejected a missing final prediction.

| Hosted system | Wall time for three jobs | Largest individual peak |
|---|---:|---:|
| Ubuntu 24.04 | 32.18 s | 49,592 KiB |
| Windows | 23.14 s | 38,968 KiB |

The full report digest was
`ee953f461e6534443ee7df1e522e5ae19eb850477195b3b01f832453bd2846f7`
on both systems and in a separate Windows run. Timings include process
startup and collection of results. They exclude download, SQL preparation,
pin generation and controls. Memory is the largest child process peak,
measured as Linux VmHWM or Windows peak working set. Do not treat it as
a total memory budget. The verifier scales with declared units and still
caps the serialized report at 16 MB. Only three simultaneous readers
of immutable local files were tested. The task exceeds the 2,000-unit
bootstrap limit. The sign test also has a 2,000 non-tied pair limit.
No inference about trip independence, speed guarantees or predictive
validity follows.

## Error accounting

For each of the first 256 sorted units, five small exports exercised
perfect, tied, observed, degraded and missing predictions. The reference
decision compares sums of absolute integer-cent errors. Independently
computed SQL group totals, divided and rounded with Decimal, also agreed
with all 10,596 full-export scores. The two implementations share the
source selection and candidate definition. These tests cannot detect
a common mistake there.

| Reference | Observed PASS | Observed FAIL | Observed input error |
|---|---:|---:|---:|
| PASS | 726 | 0 | 0 |
| FAIL | 0 | 298 | 0 |
| Incomplete | 0 | 0 | 256 |

With a policy failure as the positive class, there were 0/726 false
alarms and 0/298 missed failures. All 256 incomplete files were rejected
separately. Repeated cases from the same units and operating systems are
not independent trials. These results do not estimate field error rates,
coverage of unrelated audits or human reviewer reliability.

## Reproduce

Install DuckDB 1.4.4 separately in a Python 3.13 environment, download
the [pinned data](production-v1.md) and run
`python -m benchmarks.production nyc.parquet` from the checkout.
Allow temporary disk space for one target and two prediction files.
The verifier itself needs no DuckDB installation. The
[hosted workflow](https://github.com/gargdev07/trialgate/blob/main/.github/workflows/scale.yml)
also reruns the [household study](scale-results.md).

The installed candidate was exercised separately inside disposable
[MLflow and seaborn project clones](scale-results.md#disposable-project-integrations).
Both matched the previous holdout scores and digests, blocked degraded
exports and rejected missing rows. The [0.8 diabetes and bike-sharing
study](integration-results.md) matched its frozen results. These were
maintainer-run evaluations. No upstream repository was modified.

## Service recovery and access

- [GitLab CE 19.7.0](https://github.com/gargdev07/trialgate/actions/runs/52387991477)
  ran a passing pipeline and imported JUnit. After replacing the server
  container using its original data, logs and configuration volumes, the
  harness recovered the project, pipeline, report and required-pipeline
  rule. A degraded branch produced a failed JUnit case and GitLab reported
  `ci_must_pass` on the merge request. Restoring predictions produced a
  successful case and `mergeable`. This covers one project rule on the
  same server version. It does not cover GitLab.com, organization-specific
  rules, upgrades, disaster recovery or long-term operation.
- [MLflow 3.19.0](https://github.com/gargdev07/trialgate/actions/runs/52388921388)
  ran on a separate container from its clients with certificate verification
  and basic authentication. Two concurrent client processes each wrote
  passing and failing runs and retried the same writes. After recreating
  the server, a REST client verified all four finished runs and their tags.
  All four anonymous reads returned 401. Four cross-user reads and four
  attempted cross-user tag changes returned 403. Earlier setup attempts
  encountered a 403 and a startup timeout. The final configuration allows
  the test hostname and retries transient readiness errors. Certificate
  failures still stop the test.
- The test network was local to one disposable host. The tracking service
  used SQLite, a test certificate, two test users and a single worker.
  No managed service, enterprise identity provider, multi-host network,
  production certificate rotation, sustained load or shared-run write
  isolation was validated.

See [release criteria](../docs/reliability.md) for the remaining evidence.
