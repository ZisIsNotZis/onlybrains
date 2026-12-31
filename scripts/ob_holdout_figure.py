#!/usr/bin/env python3
"""Render a compact Chinese Studio chart from holdout summary JSON."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1280, 720
FONT_REGULAR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
BG = "#F4F6F8"
INK = "#172433"
MUTED = "#687789"
LINE = "#DCE3E9"
STRICT = "#187F86"
SEMANTIC = "#96C9C2"
ACCENT = "#D28540"
WHITE = "#FFFFFF"


def finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def validate(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or not isinstance(data.get("arms"), dict):
        raise ValueError("分析文件缺少 arms 汇总")
    if not data.get("n_records"):
        raise ValueError("分析文件为空或没有记录")
    for arm in ("shared", "blind", "free"):
        summary = data["arms"].get(arm)
        if not isinstance(summary, dict):
            raise ValueError(f"缺少 {arm} 条件")
        for kind in ("strict", "semantic"):
            joint = summary.get(kind, {}).get("joint", {})
            passes = joint.get("passes")
            # The arm-level summary's n is the denominator, not the nested rate field.
            denom = summary.get("n")
            if type(denom) is not int or denom <= 0 or type(passes) is not int or not (0 <= passes <= denom):
                raise ValueError(f"{arm} 的 {kind} 通过数不可用")
        token_avg = summary.get("cost_and_calls", {}).get("tokens", {}).get("average")
        if not finite_number(token_avg) or token_avg < 0:
            raise ValueError(f"{arm} 的平均生成 token 数不可用")
    paired = data.get("paired", {}).get("blind_vs_free", {})
    if paired and paired.get("arms") not in (["blind", "free"], ("blind", "free")):
        raise ValueError("blind_vs_free 的比较方向不匹配")
    if paired and paired.get("difference_sign") != "first_arm_minus_second_arm":
        raise ValueError("blind_vs_free 缺少正确的差值方向")
    return data


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size=size)


def rounded(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], radius: int, fill: str,
            outline: str | None = None, width: int = 1) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def percentage(passes: int, n: int) -> str:
    return f"{100 * passes / n:.1f}%"


def render(data: dict[str, Any], output: Path) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(image)
    d.text((64, 42), "小模型能同时看懂需求和程序吗？", font=font(34, True), fill=INK)
    d.text((66, 94), "144 道陌生账本与库存题　·　相同输出格式，每题三次调用", font=font(17), fill=MUTED)
    d.text((1210, 57), "ONLYBRAINS", font=font(13, True), fill=MUTED, anchor="ra")

    # Main pass-count panel
    rounded(d, (54, 142, 824, 660), 18, WHITE, LINE, 1)
    d.text((82, 166), "预期与实际同时正确", font=font(22, True), fill=INK)
    d.text((82, 202), "通过数 / 有效任务数", font=font(14), fill=MUTED)
    d.text((406, 218), "严格", font=font(15, True), fill=STRICT, anchor="mm")
    d.text((654, 218), "语义", font=font(15, True), fill="#5B8F88", anchor="mm")
    arms = (("shared", "共享分工"), ("blind", "隔离分工"), ("free", "自由单体"))
    bar_w, row_top, row_gap = 190, 256, 122
    for idx, (arm, label) in enumerate(arms):
        y = row_top + idx * row_gap
        summary = data["arms"][arm]
        n = summary["n"]
        d.text((84, y + 19), label, font=font(18, True), fill=INK)
        for j, kind in enumerate(("strict", "semantic")):
            x = 312 + j * 248
            part = summary[kind]["joint"]
            ratio = part["passes"] / n
            color = STRICT if kind == "strict" else SEMANTIC
            rounded(d, (x, y, x + bar_w, y + 18), 9, "#EAF0F2")
            if ratio > 0:
                rounded(d, (x, y, x + max(8, int(bar_w * ratio)), y + 18), 9, color)
            d.text((x, y + 31), f"{part['passes']} / {n}   {percentage(part['passes'], n)}",
                   font=font(15, True), fill=INK)
        if idx < 2:
            d.line((82, y + 93, 794, y + 93), fill="#EEF1F4", width=1)

    # Contrast panel
    rounded(d, (850, 142, 1226, 380), 18, WHITE, LINE, 1)
    d.text((878, 166), "隔离分工 − 自由单体", font=font(19, True), fill=INK)
    d.text((878, 202), "完整交付通过率差异", font=font(14), fill=MUTED)
    paired = data.get("paired", {}).get("blind_vs_free", {})
    boot = paired.get("measures", {}).get("strict", {}).get("paired_stratified_bootstrap", {}) if paired else {}
    delta, ci = boot.get("mean_difference"), boot.get("ci95")
    if finite_number(delta) and isinstance(ci, list) and len(ci) == 2 and all(finite_number(v) for v in ci):
        d.text((878, 244), f"{delta * 100:+.1f} 个百分点", font=font(30, True), fill=ACCENT)
        d.text((879, 298), f"配对 bootstrap 95% CI  {ci[0] * 100:+.1f} 至 {ci[1] * 100:+.1f}",
               font=font(13), fill=MUTED)
        d.text((879, 332), "正值表示隔离分工更高", font=font(13), fill=MUTED)
    else:
        d.text((878, 258), "暂不可计算", font=font(24, True), fill=MUTED)
        d.text((879, 304), "配对区间数据缺失", font=font(13), fill=MUTED)

    # Cost panel
    rounded(d, (850, 402, 1226, 660), 18, WHITE, LINE, 1)
    d.text((878, 426), "平均生成 token", font=font(19, True), fill=INK)
    d.text((878, 460), "实测总生成量 ÷ 任务数", font=font(13), fill=MUTED)
    for idx, (arm, label) in enumerate(arms):
        y = 504 + idx * 43
        avg = data["arms"][arm]["cost_and_calls"]["tokens"]["average"]
        d.text((879, y), label, font=font(14), fill=INK)
        d.text((1194, y), f"{avg:,.0f}", font=font(16, True), fill=INK, anchor="ra")
        if idx < 2:
            d.line((878, y + 32, 1196, y + 32), fill="#EEF1F4", width=1)
    d.text((64, 685), "严格校验提交格式，语义仅看唯一可辨的八个数。本轮 432 份最终提交全部符合格式。", font=font(12), fill=MUTED)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="PNG", optimize=True)


def main() -> int:
    if len(sys.argv) != 3:
        print("用法：ob_holdout_figure.py analysis/holdout.json 输出.png", file=sys.stderr)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            data = validate(json.load(f))
        render(data, Path(sys.argv[2]))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"图表未生成：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
