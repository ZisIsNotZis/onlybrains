# OnlyBrains

OnlyBrains studies how far a small model can go on intrinsic cognition alone. With every external execution ability, dynamic observation and environment feedback removed, it keeps only static materials, memory and peer communication, and asks what complexity of work the model can still finish, where the capability limits, failure modes and transferable regularities lie. It is not a claim that models do not need tools, nor that multi-agent beats single-agent; splitting, messaging and handoff are later-stage means, not the definition of the project. This is a research repository, and what ships here is the offline-reproducible assets of those stage experiments.

One headline result: on 48 paired tasks with two independent ten-step paths, a single solver got **7/48** right. Specialists followed by a model integrator got **8/48**. Keeping both specialists’ answers directly got **30/48**.

The two specialist arms sampled separately. Within the integration arm, 23 answers were already correct. The integrator spoiled 19 and fixed 4. [Inspect the handoffs](analysis/handoff_audit.json) · [研究看板](DASHBOARD.md) · [Findings](findings/FRONTIER.md)

![Static reasoning results across path lengths and delivery strategies](analysis/frontier.png)

## Reproduce the result

Use Python 3.11+ on Linux. No GPU, model, API key or inference service is required. Clone the research repository and run the audit from its root.

```sh
git clone https://github.com/ZisIsNotZis/onlybrains.git
cd onlybrains
python3 -m venv .venv
.venv/bin/python -m pip install requests
.venv/bin/python scripts/ob_replay.py
```

After setup, replay runs offline. Look for `Verified 1,608 requests and 320 mechanism cells` and finally `Verified checkpoint_audit`. Print the checked two-call readouts in single-solver and direct-delivery order. Expect **7 30**.

```sh
.venv/bin/python -c 'import json; d=json.load(open("analysis/handoff_audit.json")); print(d["free"]["two_calls"], d["packaged"]["two_calls"])'
```

## What transfers?

Subjects saw static text without execution, web access or evaluator feedback. Direct delivery required no peer reading. [Message visibility](findings/COMMUNICATION.md) changed net successes by −1 and +3 in two separate cohorts. On [144 ledger and inventory tasks](findings/HOLDOUT.md), role separation reduced generation cost without a clear accuracy gain. These results depend on task structure and budgets. The serving alias cannot identify immutable weights.

[Data and limitations](DATA.md) · [复验说明](HANDOFF.md) · [Related approaches](AGENTS.md#相邻方法与选择) · [Changes](CHANGELOG.md) · [Feedback](CONTRIBUTING.md) · [Private reports](SECURITY.md) · [Rights](LICENSE)
