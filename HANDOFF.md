# OnlyBrains 交接

研究已交付，无在途实验，无须继续调用模型。先读 [研究目标](AGENTS.md)、[交流归因](findings/COMMUNICATION.md) 和 [难度与交接](findings/FRONTIER.md)。同伴传话未显示稳定增益，直接拼接的收益不能归因于交流。旧报告中评分器异常和缺失见[重审](findings/LEGACY_RECHECK.md)。

## 从干净检出复验

Python 3.11 或更新版本。重新建立本机虚拟环境，旧环境不可跨目录依赖。以下命令只使用合成实验记录，不发起模型请求。只在全新检出解包，已有 runs 请保留。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install requests pytest
mkdir -p runs/p2/holdout
tar xzf analysis/holdout-evidence.tar.gz -C runs/p2/holdout
tar xzf analysis/mechanisms.tar.gz
tar xzf analysis/checkpoints.tar.gz
.venv/bin/python scripts/ob_holdout_audit.py | diff analysis/holdout_audit.json -
.venv/bin/python scripts/ob_handoff_audit.py | diff analysis/handoff_audit.json -
.venv/bin/python scripts/ob_message.py | diff analysis/message.json -
.venv/bin/python scripts/ob_focus.py | diff analysis/focus.json -
.venv/bin/python -m pytest -q
```

四个 diff 均应无输出。未来另立课题时先选能够区分解释的任务，独立冻结数据、预算、评分与反例。不要覆盖已记录实验。公开版仅含作者自制任务、研究代码、合成记录和必要派生结论。旧基准、个人会话、初期原始资料及部署配置留在本机，旧结论不替代独立复验。公开研究脚本通过 ONLYBRAINS_BASE_URL 与 ONLYBRAINS_API_KEY 从环境取配置，离线复验无需设置。

