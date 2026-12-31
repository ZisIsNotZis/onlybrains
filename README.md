# OnlyBrains

When does splitting a reasoning task help a small model? On 48 paired tasks with two independent ten-step paths, a single solver got **7/48** right. Specialists followed by a model integrator got **8/48**. Keeping both specialists’ answers directly got **30/48**.

The two specialist arms sampled separately. Within the integration arm, 23 answers were already correct. The integrator spoiled 19 and fixed 4. [Inspect the handoffs](analysis/handoff_audit.json) · [研究看板](DASHBOARD.md) · [Findings](findings/FRONTIER.md)

![Static reasoning results across path lengths and delivery strategies](analysis/frontier.png)

## Reproduce the result

Use Python 3.11+ on Linux. No GPU, model, API key or inference service is required. Download the [v1.0.0 research bundle](https://github.com/ZisIsNotZis/onlybrains/releases/tag/v1.0.0) or run these commands in an empty directory.

```sh
base=https://github.com/ZisIsNotZis/onlybrains/releases/download/v1.0.0
curl -fLO "$base/onlybrains-v1.0.0.tar.gz"
curl -fLO "$base/SHA256SUMS"
sha256sum -c SHA256SUMS
tar xzf onlybrains-v1.0.0.tar.gz
cd onlybrains-v1.0.0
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
