#!/usr/bin/env python3
"""Render the research dashboard from committed analysis JSON files."""

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(name):
    with (ROOT / "analysis" / name).open(encoding="utf-8") as f:
        return json.load(f)


def pp(x):
    value = (Decimal(str(x)) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{value:.1f} 个百分点"


def interval(bounds):
    return f"{pp(bounds[0]).split()[0]} 至 {pp(bounds[1])}"


def main():
    route = read("route_confirm.json")["results"]
    block = read("blocking.json")["metrics"]["joint"]
    ledger = read("holdout.json")
    holdout = ledger["arms"]
    limits = ledger["paired"]["blind_vs_free"]["measures"]["strict"]["paired_stratified_bootstrap"]["ci95"]
    msg = read("message.json")
    focus = read("focus.json")
    audits = read("checkpoint_audit.json")
    audit_msg, audit_focus = audits["message"], audits["focus"]
    policy = read("policy_results.json")

    print("""# 研究看板

**已完成静态条件下的研究，无在途实验。** [离线复验](HANDOFF.md) · [研究边界](AGENTS.md)

## 目标

在静态、无执行反馈条件下，找出分工、消息与状态交接在哪些任务结构下有帮助、失效或尚不可分辨，并报告成本和交接错误。现有结论只适用于已测配置和任务族。

## 关键结果

| 问题 / 状态 | 直观对照 | 当前判断 | 限制与证据 |
|---|---|---|---|""")

    r = route["packaged"]
    integ = route["integrated"]
    print(f"| 10 步独立路径：直接拼接有条件性收益 | 单体 {r['free']}/48，分工后整合 {integ['arm_pass']}/48，原样拼接 {r['arm_pass']}/48 | 直接拼接比单体高 {pp(r['difference'])}，95% 区间 {interval(r['ci95'])}。整合比单体高 {pp(integ['difference'])}，区间 {interval(integ['ci95'])} | 直接拼接不证明沟通能力。分工臂独立采样。见 [跨机制结论](findings/FRONTIER.md)、[配对统计](analysis/route_confirm.json)、[交接审计](analysis/handoff_audit.json) |")
    print(f"| 22 步长链：分段有条件性收益 | 完整路径 {int(block['full_path']*20)}/20，分段传状态 {int(block['blocked']*20)}/20 | 分段高 {pp(block['paired_difference'])}，95% 区间 {interval(block['ci95'])} | 可见链长度和状态交接同时变化，无法拆分各自作用。见 [分段分析](analysis/blocking.json)、[跨机制结论](findings/FRONTIER.md) |")

    free, shared, blind = (holdout[k] for k in ("free", "shared", "blind"))
    fpass, spass, bpass = (v["strict"]["joint"]["passes"] for v in (free, shared, blind))
    ftok, stok, btok = (v["cost_and_calls"]["tokens"]["average"] for v in (free, shared, blind))
    print(f"| 账本与库存：准确率收益未分辨，成本差异清楚 | 单体 {fpass}/144、{ftok:.0f} token/题，共享分工 {spass}/144、{stok:.0f}，隔离分工 {bpass}/144、{btok:.0f} | 隔离比单体高 {pp((bpass-fpass)/144)}，95% 区间 {interval(limits)}。共享和隔离分别少生成 {100*(1-stok/ftok):.1f}%、{100*(1-btok/ftok):.1f}% | 两类模拟任务，每题每组一次。准确率区间仍容许小幅收益或伤害。见 [独立验证](findings/HOLDOUT.md)、[统计 JSON](analysis/holdout.json) |")

    a, b = msg["stats"], focus["stats"]
    delta1 = msg["sent_vs"]["hidden"]
    delta2 = focus["sent_vs"]["hidden"]
    print(f"| 同伴消息：净效应尚未分辨 | 全题生产中间值：可见 {a['sent']['passed']}/48、隐藏 {a['hidden']['passed']}/48，前半段生产：可见 {b['sent']['passed']}/48、隐藏 {b['hidden']['passed']}/48 | 两批可见减隐藏分别 {pp((a['sent']['passed']-a['hidden']['passed'])/48)}、{pp((b['sent']['passed']-b['hidden']['passed'])/48)}。95% 区间分别 {interval(delta1['ci'])}、{interval(delta2['ci'])} | 两批题目与提示不同，不能跨批作因果比较。见 [交流复核](findings/COMMUNICATION.md)、[第一批](analysis/message.json)、[第二批](analysis/focus.json)、[返回审计](analysis/checkpoint_audit.json) |")

    print(f"\n### 越界计数\n\n第一批可见 {audit_msg['invalid']['sent']} 次、隐藏 {audit_msg['invalid']['hidden']} 次。第二批可见 {audit_focus['invalid']['sent']} 次、隐藏 {audit_focus['invalid']['hidden']} 次。可见组越界计数较少，同时范围内错误更多。聚合数字不能确认同题错误转化，也不能归因于消息传播。")

    pind, pdep = policy["independent"], policy["interdependent"]
    print(f"\n### 规则文档边界\n\n| 对照 | 结果 | 解释与证据 |\n|---|---|---|\n| 独立来源 | 单体和隔离均 {pind['free_exact']}/{pind['n']}，差 {pp(pind['paired_gain'])} | 接近天花板，不能据此推断复杂文档任务。见 [规则文档结果](findings/POLICY.md)、[分析 JSON](analysis/policy_results.json) |\n| 条件覆盖 | 单体 {pdep['free_exact']}/{pdep['n']}，隔离 {pdep['isolated_exact']}/{pdep['n']}。隔离减单体为 {pp(pdep['paired_gain'])}，95% 区间 {interval(pdep['paired_gain_ci95'])} | 单次少 1 题，样本不足以判断一般效果 |\n")

    print("""
## 当前状态

- **已支持**：独立答案可以直接保留，超长依赖链可尝试拆段并传递状态。
- **未证实**：同伴身份本身提高正确率，账本与库存任务中的隔离准确率优势。
- **反例边界**：整合可能改坏正确答案。中间值错误与终点错误的关系尚不能归因为消息传播。规则文档样本接近天花板，不能代表复杂任务。

历史工程任务进一步限定外推范围。早期首交从 EvalPlus 12/12 到跨语言 10/20、数据库 4/8、真实仓库修复 2/6，其中两题未提交。这些小样本来自旧配置，不能与新确认集直接比较，也不是统一难度标尺。见 [历史边界说明](findings/FRONTIER.md) 和 [历史派生表](analysis/baseline_map.json)。

## 下一步

若继续研究，可用新冻结协议验证非天花板任务，并预先分开测语义正确、接口有效、交接错误与生成成本。消息研究可在固定输出范围后复验可见与隐藏条件。长链研究可区分状态交接与缩短链长的作用。保持配对任务分析并报告缺失、token、调用和区间，不重跑已有确认样本。""")


if __name__ == "__main__":
    main()
