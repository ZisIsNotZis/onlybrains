# Depth-22 blocking and recovery

**Result.** In this matched synthetic permutation cohort, sequential 7/7/8 map blocks with unchanged model-state handoffs outperformed repeated full-path calls on final exact answers. This is a single-family, single-depth result and does not establish a general complexity threshold or a broad multi-agent advantage.

| Final outcome | Full path | Blocked handoff | Paired difference, blocked − full | 95% paired task bootstrap CI | Exact paired test |
|---|---:|---:|---:|---:|---:|
| Both routes correct, n=20 tasks | 0/20 (0%) | 6/20 (30%) | +30 pp | +10 to +50 pp | McNemar p=.03125 |
| Route correct, n=40 routes | 4/40 (10%) | 24/40 (60%) | +50 pp | +32.5 to +67.5 pp | Task-cluster sign-flip p=.000198 |

Every task-arm completed all six calls. There were no API failures, missing cells, malformed/missing final answers, or truncated responses. Each arm used 120 calls. Full path used 67,966 prompt and 62,171 completion tokens, 130,137 total. Blocked used 33,285 prompt and 36,041 completion tokens, 69,326 total. Summed request latency was 9,236.573 seconds full-path and 5,071.463 seconds blocked. These are per-request sums, not elapsed wall time. Blocked used 46.7% fewer total tokens and 45.1% less summed latency.

## Handoff audit

The evaluator checks each block result against the state implied by the actual prior model answer, as well as against the true trajectory from the original start. The former measures local execution fidelity, while the latter detects accumulated state drift.

| Block | Locally faithful to received state | At the true state |
|---|---:|---:|
| First 7 maps | 33/40 (82.5%) | 33/40 (82.5%) |
| Next 7 maps | 34/40 (85.0%) | 27/40 (67.5%) |
| Final 8 maps | 37/40 (92.5%) | 24/40 (60.0%) |

Of 40 routes, 34 had a locally correct second-block handoff. Twenty-four of those ended correct and ten ended wrong. The six routes with an incorrect second-block handoff all ended wrong. No wrong handoff was recovered. The high local fidelity on the last block therefore did not restore truth once the received position had drifted.

## Interpretation and limits

The result favors chunked state propagation under this exact workload and budget. Repeated full-path prompting was unusually weak here, with 0/20 fully correct two-route tasks. The paired comparison supports a conditional result for these generated depth-22 permutation problems. It does not identify whether the effect comes from reduced context length, decomposed computation, or another prompt-structure feature. There is no evidence here about other depths, task families, models, or human use.

The frozen protocol is in `experiments/phase_ii/BLOCKING.md`; executable analysis is `scripts/ob_blocking.py`; derived results are `analysis/blocking.json`; append-only request records and per-cell data are under `runs/p2/blocking/`. The run reused `ob_complexity.task(2, seed)` with the fresh matched seeds 800–819. Intermediate audit calculations were offline and were not given to the model.
