# Route composition confirmation

## Result

All 144 cells completed across 48 matched fresh seeds at fixed depth 10 and width 10. The call log contains 384 successful API calls, all reporting `default`, with no failed calls or token truncations. Every cell made the planned number of calls: three for free and integrated, two for packaged.

| Arm | Exact joint completion | Difference from free | Paired 95% bootstrap CI | Discordant pair gains / losses vs free | Holm-adjusted exact p | Nontruncated sensitivity |
|---|---:|---:|---:|---:|---:|---:|
| Free | 7/48 | baseline | — | — | — | 7/48 |
| Integrated | 8/48 | +2.1 pp | −12.5 to +16.7 pp | 7 / 6 | 1.0 | 8/48 |
| Packaged | 30/48 | +47.9 pp | +31.3 to +64.6 pp | 25 / 2 | 0.0000113 | 30/48 |

The paired tests compare each alternative to free with a two-sided exact binomial test on discordant pairs. Holm adjusts the two primary p-values. The packaged contrast remains strong after adjustment. The integrated model arm does not show a reliable difference from free on these tasks.

Both worker outputs were correct for 30/48 packaged cases, exactly matching deterministic concatenation success. The model integrator delivered 8/48 correct joint answers. Its output was correct in 6 cases where packaging was correct and wrong in 28, while it recovered 2 cases where packaging was wrong. The model integrator could recompute and was not constrained to preserve the worker values. This is direct evidence that a packaging-only route retained substantially more correct specialist answers in this cohort. It does not show that a deterministic wrapper is generally preferable outside this protocol.

There were no truncated calls in any role, so excluding truncated pairs does not change any arm’s count. Mean completion tokens per cell were 1542 for free, 1139 for integrated, and 680 for packaged. The packaged arm used two calls instead of three, so its lower cost is partly a planned call-count difference. Token use was not matched exactly.

## Scope and evidence

This is a fixed-width, depth-10 symbolic permutation task with one model endpoint and 48 seeds. It supports conclusions about these route tasks and this prompt/handoff implementation only. The main observed gap is between stored worker correctness and the model integrator’s delivered joint result. No broad claim about agent collaboration or general software work follows.

- Protocol: `experiments/phase_ii/ROUTE_CONFIRM.md`
- Runner and deterministic oracle: `scripts/ob_confirm_routes.py`
- Machine summary: `analysis/route_confirm.json`
- Raw call records and cell outputs: `runs/p2/route_confirm/`
