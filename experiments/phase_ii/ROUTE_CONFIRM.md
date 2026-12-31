# Route composition confirmation

Fresh independent cohort, seeds 500–547, fixed depth 10, permutation width 10. Each seed generates two independent routes and the exact completion is both terminal positions in route order. Oracle is repeated indexing through each permutation. Fixed seed function is in `scripts/ob_confirm_routes.py`.

Arms are free (three sequential joint attempts), integrated (two isolated one-route workers then a model integrator), and packaged (the same two isolated worker calls followed by deterministic concatenation, no third model call). All model calls use default, high reasoning, strict JSON schema and a 1024 generated-token cap. Arms are interleaved with fixed-seed shuffle and 12 concurrent cells. No feedback or subject execution is provided. The deterministic packaging intervention uses only worker outputs and performs no answer computation.

Primary comparisons are exact joint completion for integrated minus free and packaged minus free. Each uses a paired two-sided exact binomial test. Holm adjustment covers those two primary tests. Report paired percentile bootstrap intervals over 48 matched seeds. The nontruncated sensitivity excludes any pair with a token-truncated call in either arm. Truncation is counted by role. Packaged uses two calls while free and integrated use three, so its cost is explicitly not call-matched.

The study confirms only this depth-10 symbolic permutation workload under this model endpoint. It does not establish a general complexity or multi-agent result. No output was sampled or retried for correctness.
