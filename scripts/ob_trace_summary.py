#!/usr/bin/env python3
"""Summarize paired trace-development JSON records using only the standard library."""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ARMS = ("shared", "blind", "free")
FIELDS = ("first", "second", "final")


def vector_pass(value: Any, expected: Any) -> bool:
    return isinstance(value, list) and isinstance(expected, list) and value == expected


def element_accuracy(value: Any, expected: Any) -> float:
    """Accuracy over expected positions. Missing vectors/positions count as wrong."""
    if not isinstance(expected, list) or not expected:
        return 0.0
    if not isinstance(value, list):
        return 0.0
    return sum(i < len(value) and value[i] == item for i, item in enumerate(expected)) / len(expected)


def load_records(paths: list[str]) -> list[dict[str, Any]]:
    records = []
    for path in sorted(set(paths)):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                batch = data
            elif isinstance(data, dict) and isinstance(data.get("records"), list):
                batch = data["records"]
            else:
                batch = [data]
            for index, item in enumerate(batch):
                if not isinstance(item, dict):
                    raise ValueError(f"{path}: item {index} is not an object")
                item = dict(item)
                item["_source"] = path
                records.append(item)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc
    return records


def record_metrics(rec: dict[str, Any]) -> dict[str, Any]:
    target, truth = rec.get("target"), rec.get("truth")
    out: dict[str, Any] = {}
    for field, expected in (("first", target), ("second", truth), ("final", truth)):
        value = rec.get(field)
        out[field] = {
            "missing": value is None,
            "exact": vector_pass(value, expected),
            "element_accuracy": element_accuracy(value, expected),
        }
    second_ok = out["second"]["exact"]
    final_ok = out["final"]["exact"]
    out["recovered_vs_second"] = bool(rec["arm"]!="free" and final_ok and not second_ok)
    out["lost_vs_second"] = bool(second_ok and not final_ok)
    return out


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def exact_mcnemar(a: list[bool], b: list[bool]) -> dict[str, Any]:
    pairs = [(x, y) for x, y in zip(a, b)]
    n01 = sum(not x and y for x, y in pairs)
    n10 = sum(x and not y for x, y in pairs)
    n = n01 + n10
    if n == 0:
        p = 1.0
    else:
        k = min(n01, n10)
        p = min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n))
    return {"n": len(pairs), "discordant_a_fail_b_pass": n01,
            "discordant_a_pass_b_fail": n10, "two_sided_exact_p": p}


def bootstrap_ci(diffs: list[float], seed: int, iterations: int = 20000) -> dict[str, Any]:
    if not diffs:
        return {"n": 0, "mean_difference": None, "ci95": [None, None]}
    rng = random.Random(seed)
    n = len(diffs)
    samples = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(iterations))
    lo = samples[int(0.025 * (iterations - 1))]
    hi = samples[int(0.975 * (iterations - 1))]
    return {"n": n, "mean_difference": mean(diffs), "ci95": [lo, hi]}


def arm_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for rec in sorted(records, key=lambda x: (str(x.get("task")), str(x.get("_source", "")))):
        m = record_metrics(rec)
        rows.append({
            "task": rec.get("task"), "source": rec.get("_source"),
            "missing": [f for f in FIELDS if m[f]["missing"]],
            "first": m["first"], "second": m["second"], "final": m["final"],
            "recovered_vs_second": m["recovered_vs_second"],
            "lost_vs_second": m["lost_vs_second"],
            "tokens": rec.get("tokens"), "prompt": rec.get("prompt"),
            "seconds": rec.get("seconds"), "calls": rec.get("calls"),
        })
    metric_summary = {}
    for field in FIELDS:
        metric_summary[field] = {
            "n": len(rows), "missing": sum(field in r["missing"] for r in rows),
            "exact_passes": sum(r[field]["exact"] for r in rows),
            "exact_rate": mean([float(r[field]["exact"]) for r in rows]),
            "element_accuracy": mean([r[field]["element_accuracy"] for r in rows]),
        }
    costs = {}
    for field in ("tokens", "prompt", "seconds", "calls"):
        vals = [r[field] for r in rows if isinstance(r[field], (int, float))]
        costs[field] = {"n": len(vals), "total": sum(vals), "mean": mean(vals)}
    return {
        "n_rows": len(rows), "missing_by_field": {f: metric_summary[f]["missing"] for f in FIELDS},
        "metrics": metric_summary,
        "recovered_vs_second": sum(r["recovered_vs_second"] for r in rows),
        "lost_vs_second": sum(r["lost_vs_second"] for r in rows),
        "cost": costs, "rows": rows,
    }


def paired_comparison(records: list[dict[str, Any]], arm_a: str, arm_b: str, seed: int) -> dict[str, Any]:
    by = defaultdict(dict)
    for rec in records:
        if rec.get("arm") in (arm_a, arm_b):
            by[rec.get("task")][rec["arm"]] = record_metrics(rec)["final"]["exact"]
    common = [(task, vals[arm_a], vals[arm_b]) for task, vals in by.items()
              if arm_a in vals and arm_b in vals]
    common.sort(key=lambda row: str(row[0]))
    diffs = [float(b) - float(a) for _, a, b in common]
    mc = exact_mcnemar([a for _, a, _ in common], [b for _, _, b in common])
    return {"arms": [arm_a, arm_b], "paired_bootstrap": bootstrap_ci(diffs, seed),
            "mcnemar": mc, "tasks": [{"task": t, "a_exact": a, "b_exact": b} for t, a, b in common]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="runs/p2/trace_dev",
                        help="directory containing trace JSON files (default: runs/p2/trace_dev)")
    parser.add_argument("--seed", type=int, default=20261230, help="bootstrap RNG seed")
    args = parser.parse_args()
    root = Path(args.directory)
    paths = [str(root)] if root.is_file() else glob.glob(str(root / "**" / "*.json"), recursive=True)
    try:
        records = load_records(paths)
        invalid = [r for r in records if r.get("arm") not in ARMS]
        if invalid:
            raise ValueError(f"records have unknown/missing arm: {len(invalid)}")
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    arms = {arm: arm_summary([r for r in records if r["arm"] == arm]) for arm in ARMS}
    for row in arms["free"]["rows"]:
        row["missing"] = [key for key in row["missing"] if key=="final"]
        row["first"] = row["second"] = None
    for field in ("first","second"):
        arms["free"]["metrics"][field] = None
        arms["free"]["missing_by_field"][field] = None
    arms["free"]["recovered_vs_second"] = arms["free"]["lost_vs_second"] = None
    for arm in ARMS:
        exposed = [r for r in records if r["arm"]==arm and r["target"]!=r["truth"]]
        arms[arm]["discrepant"] = len(exposed)
        arms[arm]["intended_intrusions"] = sum(r["final"]==r["target"] for r in exposed)
    paired = {
        "blind_vs_free": paired_comparison(records, "free", "blind", args.seed + 2),
        "blind_vs_shared": paired_comparison(records, "shared", "blind", args.seed),
        "free_vs_shared": paired_comparison(records, "shared", "free", args.seed + 1),
    }
    result = {"input": str(root), "n_records": len(records), "arms": arms, "paired": paired}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
