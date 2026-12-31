# Policy reconciliation study

## Result

In this static five-field document task, splitting source-specific analysis produced no accuracy gain when sources had independent ownership rules. With a conditional cross-source exception, the split arm finished exact on 15/16 matched seeds versus 16/16 for the free arm. The paired interaction was −6.25 percentage points, with a 95% paired-bootstrap interval of −18.75 to 0. The observed difference is one isolated-arm error, so this is a small signal of possible error propagation, not evidence of a general advantage for free solving.

| Document relation | Free exact | Isolated exact | Isolated − free | 95% paired bootstrap interval | Mean completion tokens, free / isolated | Mean prompt tokens, free / isolated |
|---|---:|---:|---:|---:|---:|---:|
| Independent ownership | 16/16 | 16/16 | 0 pp | 0 to 0 pp | 1,022 / 827 | 1,234 / 968 |
| Conditional exception | 16/16 | 15/16 | −6.25 pp | −18.75 to 0 pp | 1,064 / 1,030 | 1,443 / 1,105 |

There were 64 cells and 192 successful calls. Each cell used three high-effort calls with a 1,024-token output cap per call. No calls failed, outputs were malformed, or replies were truncated. Mean wall time per cell was 213 seconds free versus 186 seconds isolated in independent cases, and 225 versus 208 seconds in linked cases. These times include shared-service latency.

The linked set had eight active and eight inactive exceptions. Both arms were exact on all eight active cases. On the inactive cases, free was 8/8 and isolated was 7/8. The only isolated final error was seed 109, an inactive-exception case. Its Source B analyst replied `[0,0,120,29,39]` instead of the B-2 values `[6,19,90,29,39]`. The final integrator retained the erroneous retention value 120 although the A-controlled approval was 16 and A-2's “special approval” code was 17. Across all linked isolated cells, Source A replies were exact 16/16 and Source B replies were exact 9/16. The integrator corrected six of seven cells with at least one wrong source reply and carried one error into the final.

## Interpretation

The data do not show an accuracy benefit from dividing independent source analysis. They also do not show a benefit when the final decision depends on a cross-source exception. The single linked error demonstrates one concrete failure path: a source-only analyst emitted a value affected by a rule whose applicability depended on information withheld from that analyst, and the integrator did not correct it. Six other wrong source replies were corrected at integration, so the error was not inevitable.

The split arm used fewer completion tokens in both conditions, especially with independent sources, while maintaining exactness there. This is a cost result for this fixed protocol. It does not establish that role separation generally reduces cost or improves reliability. The free arm was at ceiling in both task classes, and the sample is small.

## Evidence and reproducibility

- Protocol and frozen conditions: [POLICY.md](../experiments/phase_ii/POLICY.md)
- Runner: [ob_policy.py](../scripts/ob_policy.py)
- Tests: [test_policy.py](../tests/test_policy.py)
- Machine summary: [policy_results.json](../analysis/policy_results.json)
- Per-cell outputs and costs: [policy_cells.csv](../analysis/policy_cells.csv)
- Compact condition table: [policy_summary.csv](../analysis/policy_summary.csv)
- Raw prompts and replies: `runs/p2/policy/raw/`; cell records: `runs/p2/policy/cells/`
- Audit pilots excluded from the analysis: `runs/p2/policy/pilot-v1/` and `pilot-v2/`

The reported intervals are 100,000-resample paired seed bootstrap percentile intervals with fixed seed 26031. Active/inactive exception intervals use fixed seeds 26031 and 26032. The 16 pairs come from a deterministic generator, and both arms received all evidence needed for the final answer. Model name `default` identifies the configured service route, not verified underlying weights.

## Limits

This experiment covers one deterministic document family with five integer-coded fields, version precedence, and one conditional exception. The natural-language “special approval” label maps to an integer code, so the task tests that cross-source inference but does not score free-form explanations or preference judgments. Eight active and eight inactive examples are too few to support stable subgroup claims. The perfect independent results and perfect free-arm results leave little room for improvements. The study does not cover longer policies, noisy records, real users, different interaction designs, or other models. Its conclusion is limited to this static-source reconciliation setup.
