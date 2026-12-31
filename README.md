# OnlyBrains

Research question: when does static-only multi-agent work help a small model solve difficult tasks, and when do extra roles, communication, or recomputation add cost without improving the result?

**Current answer and evidence map:** [Cross-mechanism findings](findings/FRONTIER.md). The completed studies support conditional benefits for independent, directly composable paths and for splitting long dependency chains into shorter steps. They do not establish a general multi-agent advantage. On the 144-task ledger and inventory holdout, role separation did not show a robust accuracy gain over the single-agent baseline. Read the task-specific limits and counterexamples before applying either result elsewhere.

## Start here

- [Project goal, current research boundaries, and recovery notes](AGENTS.md)
- [Communication and private memory](findings/COMMUNICATION.md)
- [Offline reproduction](HANDOFF.md)
- [Cross-mechanism findings and independent replications](findings/FRONTIER.md)
- [144-task ledger and inventory holdout](findings/HOLDOUT.md)
- [Historical score corrections](findings/LEGACY_RECHECK.md)

## Experimental condition

Subjects receive static file operations, private memory, peer messages, and a submission action. They do not receive shell, Python, a compiler, web access, or dynamic test feedback. The evaluator runs separately. Findings are specific to the recorded task families, model alias, budgets, and protocols. The serving alias `default` does not identify an immutable weight revision.

## Reproduction and evidence

Raw run records are retained under `runs/` when available. Derived tables and analyses are under `analysis/`, with interpretations in `findings/`. Follow each finding's protocol and evidence links. Do not overwrite frozen inputs or existing run records. The analysis and project pages distinguish exploratory work, confirmation sets, corrected scores, and incomplete attempts.

The accepted scope is research evidence under these static conditions. Product adoption, real-user benefit, and performance on arbitrary open-ended work have not been established.
