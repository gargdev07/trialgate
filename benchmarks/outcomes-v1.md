# Agent verification study design

## Public task records

Use all IDs from [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a)
and [archived SWE-agent results](https://github.com/SWE-bench/experiments/blob/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/verified/20240402_sweagent_gpt4/results/results.json).
We inspected category counts and conflicting IDs before specifying this
audit. It is a regression study, without blinded or prospective claims.
Keep raw records outside the distribution. Never execute third-party patches.

1. Reconcile the unique official inventory with generated and no-generation
   lists. Keep conflicts and absent IDs unresolved. Use explicit failure
   categories as abstentions when execution is uncertain.
2. Test two intentionally weak proxies for resolution, first generation
   and then patch application. Compare against archived resolved membership
   on the fixed inventory. An unlisted resolution is negative for **list
   membership only**. Keep missing or conflicting inputs in the denominator.
   Cross-check all counts from set operations. These are competing rules,
   not two actual model-judge releases.
3. Exercise pending and expired work with a simulated deadline and synthetic
   reviewer metadata. Preserve raw task identity. Do not infer real timestamps,
   verification costs or evidence of live completion.

## Direct observations

Check the actual GitHub Actions jobs from TrialGate run `52361639258`
against the 12 required OS and Python combinations for commit
`2820ff30d5ba94c851d4155e1aaf9375ca5cd7ba`. Compare job conclusions with the
separate run summary. Mutate the target, status and execution binding
individually to test refusal of unsupported success. No release operations,
secrets or third-party code execution are needed.

## References

[Agent evaluation design](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents),
[τ-bench state evaluation](https://arxiv.org/abs/2406.12045),
[SWE-bench evaluation](https://www.swebench.com/SWE-bench/guides/evaluation/)
and [model judge limitations](https://arxiv.org/abs/2306.05685) informed
the separation of observations, target contracts and review coverage.
