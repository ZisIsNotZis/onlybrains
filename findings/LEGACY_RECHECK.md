# Legacy confirmation output recheck

## Original outcome before schema sensitivity

For the original task outcome alone, the same 42 resolved pairs score 33/42 for both arms. The original 33/47 figures counted evaluator failures among misses. Across the 5 unresolved pairs, a deliberately conservative bound on the full 47-pair task contrast is ±5/47. A failed benchmark setup says nothing about a model's ability to implement the four MBPP functions. The additional schema requirement below is a **post hoc sensitivity analysis**. Only one arm had to supply the extra structured artifacts. Its 12 lost passes measure contract burden, not an intrinsic reasoning deficit.

## Sensitivity to strict contract compliance

The saved `runs/pic/confirm_full_primary_high.jsonl` contains 94 records for 47 paired tasks, with one plain and one structured response per task. Recomputing the outcome from saved fields gives **33/42 (78.6%) plain** and **21/42 (50.0%) structured** among the 42 pairs with resolved outcomes. The structured-minus-plain difference is **−28.6 percentage points**, with 13 plain-only successes and 1 structured-only success. This is an audit of the legacy records, not a new confirmatory run.

The endpoint requires `parse_ok`, `schema_ok`, `eval_valid`, and `passed` all to be true. A response that fails the required structured schema counts as an end-to-end failure even if its candidate content happened to pass the task evaluator. The structured protocol's additional required fields are part of the delivered response.

## Missing evaluator outcomes

There are nine evaluator exceptions in the saved records.

| Task | Affected arm(s) | Saved exception |
| --- | --- | --- |
| MBPP/106 | plain and structured | `AttributeError: 'NoneType' object has no attribute 'setup'` |
| MBPP/267 | plain and structured | `AttributeError: 'NoneType' object has no attribute 'setup'` |
| MBPP/445 | plain and structured | `AttributeError: 'NoneType' object has no attribute 'setup'` |
| MBPP/786 | plain and structured | `AttributeError: 'NoneType' object has no attribute 'setup'` |
| state_trace2/s604_n6_a3_l120 | plain | `AttributeError: 'NoneType' object has no attribute 'get'` |

The four MBPP task pairs cannot be scored from these saved materials. The exception occurs at `t.setup(ws)`, meaning task lookup returned `None`. The workspace has the task prompts and response files, but not the MBPP benchmark rows and tests needed for a trustworthy replay. The current task loader is therefore not accepted as evidence that these candidates pass or fail. No candidate code was executed during this audit.

The `bird/formula_1/q896` structured response has no parseable JSON object. This is a known response/protocol failure, not an evaluator exception, so it remains a zero in the 42 resolved pairs. Other schema failures are also retained as end-to-end failures.

## Missingness bounds

Five task pairs have at least one evaluator exception. Leaving those outcomes unresolved, with no missing-at-random assumption, gives these full-47-pair bounds:

| Outcome | Minimum | Maximum |
| --- | ---: | ---: |
| Plain successes | 33/47 (70.2%) | 38/47 (80.9%) |
| Structured successes | 21/47 (44.7%) | 25/47 (53.2%) |
| Structured minus plain success count | −17 | −8 |
| Structured minus plain rate | −36.2 pp | −17.0 pp |

The state-trace structured arm has a recorded schema/evaluation failure, so that arm stays zero in the bound. Each MBPP arm remains unknown. Even the most favorable assignment for structured leaves its success count below plain by at least eight tasks in this set. These bounds describe the saved task set and do not establish a general effect beyond it.

## Reproduction and limits

`python3 scripts/ob_legacy_audit.py` regenerates `analysis/legacy_recheck.json` from the raw JSONL. It reads response/evaluation records only. It does not import the benchmark loader, call the old harness, or execute subject code. The raw run and old summaries remain unchanged.

This audit does not reconstruct hidden MBPP scores, validate the broader harness, or turn this legacy comparison into independent confirmation. The exact exceptions and per-task paired outcomes are recorded in the JSON artifact.
