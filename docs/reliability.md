# Compatibility and release checks

## 1.0 release decision

The [RC2 engineering audit](../benchmarks/rc2-results.md) extends the
[RC1 candidate evidence](../benchmarks/production-results.md). Together they cover
compatibility, decision controls, concurrent workloads and disposable
services. Independent recurring use is still unverified. Before final
1.0 sign-off, obtain a consented [independent review](review.md) of
repeat use on real decisions and investigate mismatches. Record the
scope and unresolved limitations. A public repository search cannot
establish whether private use exists.

## Supported surface in the 1.0 candidate

Use the root `lock`, `assess` and `replay` functions for paired histories.
Use [SDK functions and integrations](integration.md) for in-memory audits
and [streaming](streaming.md) for sorted file pairs. Depend on the
documented parameters, exception classes, `Result` properties, `summary`
and `require_pass`. Avoid constructing results manually. Gate on `PASS`
explicitly. CLI users can depend on documented commands, options and
exit codes. Use JSON for automation. Human messages can change.

Patch updates preserve those call shapes and existing valid input formats.
A correction may reject invalid evidence previously accepted in error.
Document changed verdicts and rerun pinned fixtures before upgrading.
After 1.0, incompatible public changes require migration notes and a
new major version. Give incompatible evidence layouts a new schema identifier.
Consumers of `ci-report/v1` should reject unknown gate values and install
the matching schema when opting into new check kinds.

Keep the original verifier and inputs for archival replay. CI envelope
hashes include the verifier version. The original paired format remains
0.4.0. Compatibility checks compare the public parameter names, kinds and
defaults from [0.8.0](https://github.com/gargdev07/trialgate/commit/718572f704e1ba567645d216ce0150c1dc663d8e)
and replay exact example digests. This guards selected behaviors. It
cannot prove compatibility for all possible inputs.

## Before a release

1. Run `python -m unittest discover -s tests -v` and the
   [documented studies](../benchmarks/README.md). Keep negative results.
2. Use `python -m pip install build twine` in an isolated build environment.
   Set `TRIALGATE_REPEAT_BUILD=1` and run `python ci/verify_install.py`.
   It builds from the source distribution, checks packaged files, license
   and dependency metadata, installs offline, exercises CLI examples and
   historical replay, checks metadata with Twine and compares two wheel
   builds using the same fixed timestamp. Retain the printed digests.
   This checks repeatability within a runner. Toolchain versions can
   change and source archive timestamps can vary.
3. Inspect Windows and Linux checks for Python 3.10–3.15 and both GitHub
   events. Independently run Scale acceptance, Authenticated tracking and Service acceptance on
   the reviewed revision via Actions. These jobs require network access.
   Only use disposable hosted runners for the self-managed GitLab test.
   It uses a temporary administrator token and a private synthetic
   project on a disposable container network. Never point it at an
   existing server or allow untrusted jobs on its shell runner.
4. Review [evidence and limitations](../benchmarks/scale-results.md),
   privacy, migration impact and the [practitioner review](review.md).
   Withhold a production-readiness claim until there is independent
   evidence. A passing build does not publish a package.

## Inspect the candidate distributions

For a successful push, open the exact commit's TrialGate checks run and
download `trialgate-distributions` within 14 days. Only use a reviewed
commit and a fully successful matrix. Compare the extracted wheel and
source archive with the digests printed by the Linux 3.13 build job.
Run `sha256sum -c SHA256SUMS` in the extracted directory on Linux.
Install the exact checked wheel with `python -m pip install --no-index
--no-deps PATH_TO_WHEEL` in a fresh environment. Keep your own trusted
copy. The included checksum file does not authenticate its own source.
The workflow does not sign distributions, create releases or publish
to a package index. See [operations](operations.md) for rollback.

References include [Python packaging guidance](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/),
[reproducible timestamps](https://reproducible-builds.org/docs/source-date-epoch/)
and [semantic versioning](https://semver.org/).
