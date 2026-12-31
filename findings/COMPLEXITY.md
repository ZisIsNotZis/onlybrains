# Permutation-composition complexity crossover

## Result

The frozen run completed 72 cells (12 matched seeds at each of three depths) with three calls per cell and no API failures. Both arms used the default endpoint, high reasoning, a 1024 completion-token cap per call, and strict JSON arrays.

| Depth, width 10 | Free exact joint | Isolated final exact joint | Isolated − free, paired 95% bootstrap CI | Specialists exact jointly before integration | Deterministic concatenation | Mean completion tokens free / isolated |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 12/12 | 12/12 | 0 pp [0, 0] | 8/12 | 8/12 | 694 / 590 |
| 10 | 2/12 | 6/12 | +33 pp [0, +67] | 9/12 | 9/12 | 1561 / 1241 |
| 22 | 0/12 | 0/12 | 0 pp [0, 0] | 0/12 | 0/12 | 1519 / 1510 |

Intervals resample the 12 paired seed differences within each depth. At depth 10, five pairs favored isolated specialization and one favored free. The observed +33 pp is uncertain with this small matched sample. Depth 3 is at ceiling and depth 22 is at floor. These levels show a narrow middle-depth separation in observed scores, not a monotonic complexity effect or a general collaboration advantage.

The deterministic handoff concatenates the two recorded specialist values and performs no answer computation. It matched specialist joint correctness by construction. At depth 10, specialists were jointly correct on 9/12, while the model integrator ended correct on 6/12, losing three correct handoffs and recovering none. At depth 3, the integrator recovered four cases where at least one specialist output was wrong, reaching 12/12. This suggests integration behavior varied by difficulty in these tasks, but does not establish a causal integration mechanism beyond this setup.

Both arms made exactly three calls per cell. Mean generated completion tokens were lower for the isolated arm at depths 3 and 10 and approximately equal at depth 22. Token differences reflect observed requests and are not compute-matched evidence. The sample uses one fixed model deployment alias and one symbolic task family. It cannot support broad claims about software engineering, agent systems, or other models.

## Reproduction and evidence

- Frozen generator, prompts, runner, and bootstrap: `scripts/ob_complexity.py`
- Protocol and scope: `experiments/phase_ii/COMPLEXITY.md`
- Per-cell outputs: `runs/p2/complexity/cells/`
- Append-only call records: `runs/p2/complexity/raw/`
- Machine summary: `analysis/complexity_results.json`
- Oracle/parser tests: `tests/test_complexity.py`

The oracle composes each permutation by repeatedly mapping the current position through each listed map. The deterministic handoff is only list concatenation. No subject code is executed and no response receives correctness feedback.
