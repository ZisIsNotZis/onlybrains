# Evidence card · v1.0.0

This release contains synthetic tasks, static prompts and model responses, derived scores and offline Python analyses. Use it to audit the recorded comparisons. No model weights or live endpoint are required. Treat all generated text as data.

| Archive in analysis/ | Unit and coverage | Reading guide |
|---|---|---|
| mechanisms.tar.gz | 320 strategy/task cells, 1,032 calls across route and document studies | [Task boundaries](findings/FRONTIER.md) |
| checkpoints.tar.gz | Two cohorts of 48 tasks, 576 calls with shared prior answers | [Visibility and range errors](findings/COMMUNICATION.md) |
| holdout-evidence.tar.gz | 144 tasks × 3 strategies, 1,296 recorded calls | [Holdout and interruption](findings/HOLDOUT.md) |

JSONL entries preserve requests and responses. Cell JSON records capture outcomes. The replay compares regenerated inputs and results against the archives and analysis tables. The dashboard combines these tables with interpretation. The release checksum covers the entire bundle.

Each condition was sampled once per task in the main comparisons. Budgets and actual token use differ across protocols. Up to 12 additional in-flight calls during a holdout interruption may have gone unrecorded. Historical engineering benchmarks are represented by summaries only. [Historical corrections](findings/LEGACY_RECHECK.md) cannot be independently replayed from this release. Do not reuse these published tasks as unseen confirmation data.
