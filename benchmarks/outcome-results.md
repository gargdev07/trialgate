# Agent verification evidence

The [study design](outcomes-v1.md) was committed in `4e135e0` before
running the verifier, after inspecting the archive structure and category
counts. [Frozen results](outcomes-v1.json) cover two distinct checks.

## Archived agent tasks

The official [SWE-bench Verified inventory](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a)
contains 500 distinct IDs. The [SWE-agent archive](https://github.com/SWE-bench/experiments/blob/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/verified/20240402_sweagent_gpt4/results/results.json)
lists 472 generated IDs. Three also appear in the no-generation list.
Five inventory IDs appear in neither. A reset failure and a test timeout
account for two additional abstentions in the proxy comparison.

We tested what happens if a verifier substitutes intermediate progress
for the narrow claim that the task is listed as resolved.

| Deliberately weak rule | Decisions | False acceptances on 388 negatives | False rejections on 112 positives |
|---|---:|---:|---:|
| Accept generation | 490 | 355 | 0 |
| Accept patch application | 490 | 350 | 0 |

The rules disagree on five of 490 jointly decided items. Both abstain on
ten. Both make many of the same mistakes. Agreement between graders alone
would be misleading here. These are constructed rules, not measurements
of grader model releases or the accuracy of SWE-bench itself.

The closure simulation requires an uncontested generated record and
no recorded execution error before checking list membership. That leaves
467 decisions on 500 items (93.4% coverage). Of these, 112 were listed
and 355 were absent from the resolved list. The other 33 stayed `UNKNOWN`
as they moved from pending to expired. No costs or latencies were inferred.
A [separate SQL check](check_outcomes.py) agreed on denominators and errors.

No patches were executed. Absence from the list does not prove an issue
was unsolved. We use the archive as the reference for membership and
simulate verifier records and deadlines. This exercises reconciliation
and accounting without independently regrading code or estimating adoption.

## Observed repository outcomes

All 12 Windows and Linux jobs in [this prior release run](https://github.com/gargdev07/trialgate/actions/runs/52361639258)
matched the expected commit, job names and successful run summary.
For every job we changed the subject, conclusion and execution binding
in separate copies. All 36 controlled changes produced the expected
outcome. The summary and jobs share GitHub as a source. These are checks
of one release, not 12 independent agent projects. The execution artifact
is the canonical commit identifier. The release model version was not
recorded. Review timestamps use observed job completion times.

An additional [read-only HTTPS probe](outcome_http.py) checked the two
agent-authored guides at the same commit. Both responded with HTTP 200
and matched the file hashes computed from the local Git objects. These
were point-in-time observations. Repeating them requires network access.
A transport error interrupts the probe without establishing a verdict.
The probes use local digest calculation for reproducibility. An operational
deployment needs independent custody of reviewer exports.

## Reproduce

Use an isolated Python environment with DuckDB (tested with 2.0.1)
and GitHub CLI access to public workflow metadata. In a checkout, create
`runs/v07` and download the pinned [test.parquet](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/resolve/c104f840cc67f8b6eec6f759ebc8b2693d585d4a/data/test-00000-of-00001.parquet)
and [results.json](https://raw.githubusercontent.com/SWE-bench/experiments/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/verified/20240402_sweagent_gpt4/results/results.json)
under those filenames. The [runner](outcomes.py) verifies both hashes.
Use a shell with UTF-8 redirection to collect the two projections.

    gh api repos/gargdev07/trialgate/actions/runs/52361639258 --jq '{id,head_sha,conclusion,run_started_at,updated_at}' > runs/v07/run.json
    gh api repos/gargdev07/trialgate/actions/runs/52361639258/jobs --jq '.jobs|map({id,name,status,conclusion,started_at,completed_at,head_sha})' > runs/v07/jobs.json
    python -m benchmarks.outcomes runs/v07 --check
    python -m benchmarks.check_outcomes runs/v07
    python -m benchmarks.outcome_http

Archive those inputs privately. GitHub retention or later metadata changes
can prevent an exact rerun. The final probe prints a fresh receipt and
records measured request latency. No third-party code, patches or raw
task records are distributed here.
