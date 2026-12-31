# Depth-22 recovery and handoff test

Status: frozen protocol, exploratory matched development cohort. No tuning or seed replacement after execution.

## Question

At permutation depth 22, does splitting each route's state transition into successive blocks preserve answer accuracy under an uncorrected prior handoff, compared with repeated full-path solve, recheck, and final calls? Does the split expose intermediate-state or handoff failures that final answers conceal?

## Tasks and pairing

Reuse `scripts/ob_complexity.py`'s `task(2, seed)` generator unchanged for seeds 800–819. Each task contains two independent width-10 routes with 22 positional permutations. Both arms receive the same task and have two route sequences. The subject is `default`, high reasoning effort, 1024 maximum output tokens, and the existing `ob_holdout.request` interface and static system prompt. Each arm is allotted six calls per task, three sequential calls per route. Up to 12 task-arm cells run concurrently.

## Conditions

**Full path**. For each route, call 1 receives the starting position and all 22 maps and returns its position. Call 2 receives that same full path and the model's call-1 answer in the conversation, and is asked to recheck and return the final position. Call 3 receives the full path and the immediately preceding answer in the conversation and makes a final determination. No evaluator feedback is provided.

**Blocked handoff**. For each route, divide the maps in order into blocks of 7, 7, and 8. Call 1 receives the true starting position and block 1. Calls 2 and 3 receive only the prior model-produced position and the next block. The prior position is passed unchanged, including when incorrect. Each call returns one integer. The two final route answers are concatenated mechanically in route order. No integrator call, repair, tool, or evaluator feedback is used.

Each route is an independent sequence. The two route sequences can run concurrently within a cell. A failed or unparseable call is retained and counted as a miss. No retries, substitutions, or early stops are allowed. Raw request/response/error records are append-only. Existing results are resumed only when their logged request exactly matches the frozen request.

## Outcomes and analysis

Primary outcome is joint exact correctness of both final route answers per task-arm. Also report route-level final accuracy, single-route accuracy, each handoff's exact correctness against the true state after the maps actually received, blocked-route final correctness conditional on prior handoff correctness, and whether a wrong handoff is recovered. For full-path, audit outputs against full route targets and call-1/call-2 correctness. Missing, malformed, failed, or truncated outputs count as incorrect; truncation is separately reported.

Use paired seed-level risk differences (blocked minus full path) for joint and route-level accuracy, an exact two-sided McNemar test for joint correctness, an exact task-cluster sign-flip test for route correctness, and paired task bootstrap percentile 95% intervals with 20,000 resamples and fixed seed 220822. Report all 20 seed pairs, API failures, missingness, truncations, actual prompt/completion tokens, calls, elapsed time, and per-arm cost. No significance-based stopping or post-hoc exclusion.

## Integrity and limits

Offline evaluator derives intermediate truth directly from the generator's maps. It never enters subject prompts or alters subject output. This is one synthetic permutation task family and one depth, so it cannot establish a general complexity threshold or broad multi-agent benefit. The two routes share a task/cell budget but are independently generated and separately prompted.
