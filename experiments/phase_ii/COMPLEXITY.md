# Permutation composition complexity crossover

## Frozen protocol

Question: on independent symbolic route-composition problems, does isolated path specialization with an integrator improve exact joint completion over one solver making three attempts? This is a narrow test of compositional load and handoff, not a general multi-agent claim.

The cohort has 12 matched seeds at each of three levels. Both arms receive the same two paths for each level-seed pair. Each path composes permutations of width 10 from a specified start position. Depth is 3, 10, or 22 maps. Each path has one exact terminal-position answer, and success requires both answers in order. The deterministic seed is `570031 + seed*101 + level*10007`. The oracle applies each map by indexing the current position. Task payloads and answers are generated offline.

`free` receives both paths on each of three sequential calls and may revise. `isolated` makes two independent specialist calls, each seeing only one path, then an integrator call seeing both paths and both specialist outputs. All calls use default, high reasoning, a 1024 completion-token cap, and the same strict JSON array schema (`values`, one integer per specialist and two for free/final). There are 72 cells total, 36 matched pairs, 12 concurrent cells. Subject outputs receive no execution feedback or hidden reference.

Primary outcome is exact joint final completion. Secondary outcomes are individual route accuracy, isolated specialist joint accuracy before integration, corrections and losses, generation cost, and deterministic handoff packaging. Packaging merely concatenates the two stored specialist integers in route order. It computes no answer and is reported separately from model integrator scores.

Pair differences are isolated minus free within each level, with exact discordance counts and percentile paired bootstrap intervals over the 12 matched seeds. Each level is reported separately. The three-level pattern is descriptive. No significance claim will be made from a single small level without its uncertainty. Cost is observed completion tokens and calls, not normalized compute. Formatting failures remain failures in strict scoring. Any API failures are retained and reported.

## Oracle and reproducibility

`scripts/ob_complexity.py` contains the frozen generator, oracle, prompts, runner, and analysis. `tests/test_complexity.py` checks permutation validity, composition targets, seed matching, and strict parser behavior. The endpoint is the configured 5.100 default service. No browser, tools, shell, or runtime probes are available to the subject.

## Results

Run completed. The concise result and limitations are in `findings/COMPLEXITY.md`; machine-readable level summaries are in `analysis/complexity_results.json`. Raw outputs remain under `runs/p2/complexity/`.
