# Policy reconciliation study

## Question and estimand

Does role-specific source analysis improve static reconciliation when records are independent, and does that effect change when one source contains an exception whose applicability depends on a value selected from the other source? The estimand is the paired difference in final exact-vector accuracy for `isolated − free`, separately for each document relation, plus the paired interaction `(isolated − free)interdependent − (isolated − free)independent` over 16 matched seeds.

## Frozen design

- Cohort: seeds 100–115, each rendered once as an independent-source policy and once as an interdependent-source policy. Same generated source values per seed; relation-specific rules are the manipulation. Exactly eight linked cases activate the cross-document exception and eight do not.
- Arms: `free` receives both documents in all three calls and may solve, recheck, then finalize. `isolated` receives Source A alone, then Source B alone, then both sources and both visible replies for integration.
- Equal budget: exactly three calls per cell, `default`, high reasoning effort, 1,024 maximum output tokens per call, identical JSON schema and five-field vector. API prompt tokens are reported because isolation naturally changes context size. No subject can use tools or receive evaluator feedback.
- Registered concurrency: 12 cells. Retryable request failures are preserved in append-only raw JSONL and resume only at the failed step. A failed cell remains in the denominator and is not silently dropped.
- Outcomes: final exact vector, valid vector, exact fields, per-step/source analyst correctness, completion and prompt tokens, calls, wall time, failures, and truncation. Exactness is primary.
- Oracle: newest record controls within each source. For independent cases, A controls access and approval while B controls retention, audit, and route. For linked cases, A controls access and approval, B controls the other fields, and B-X overrides retention if the final A-controlled approval equals its stated trigger. The task generator stores the oracle and provenance inputs. The evaluator is offline and not visible to subjects.
- Inference: paired seed-level exactness differences. Report exact binomial-compatible marginal counts, paired bootstrap 95% percentile intervals (100,000 resamples, seed 26031), and the paired interaction interval. Descriptive cost differences are not correctness-adjusted. No claim of general multi-agent superiority follows from this small constructed cohort.

## Run and recovery

`python scripts/ob_policy.py --smoke` runs seeds 100 and 101, one active and one inactive linked exception. The full registered batch is `python scripts/ob_policy.py --workers 12`. Raw attempts and result cells are stored under `runs/p2/policy/{raw,cells}`. Resuming the full command skips completed cells and reuses only matching successful recorded steps. The evaluator is `python scripts/ob_policy_analyze.py`.

## Interpretation limits

The relation manipulation adds one explicit conditional exception, so it tests this kind of cross-source dependency rather than arbitrary policy complexity. Seeds 0–15 from an interrupted pre-run generator audit are preserved in `runs/p2/policy/pilot-v1/` and excluded from analysis. `pilot-v2/` contains a smoke and interrupted pre-run using balanced exception exposure but before the linked ownership clause was made explicit. Both pilot directories are excluded from analysis. The corrected cohort deterministically balances active and inactive exceptions and states the same source-ownership rules in both conditions. The integer-vector output does not assess explanation quality or users' preferred interpretations. The 16 seed pairs estimate within-generator behavior and do not support population-wide claims. Model alias `default` identifies the configured service route, not verified underlying weights. Any service failure, truncation, or malformed output is part of delivery performance and must be listed.
