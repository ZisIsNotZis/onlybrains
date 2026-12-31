#!/usr/bin/env python3
"""Summarize the frozen 24-task paired incident-report development run."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ob_trace_summary import bootstrap_ci, exact_mcnemar

ARMS = ("shared", "blind", "free")
TASKS = tuple(range(24))
STRATA = {**{i: "12_transactions" for i in range(8)},
          **{i: "18_transactions" for i in range(8, 16)},
          **{i: "24_transactions" for i in range(16, 24)}}
COST_FIELDS = ("calls", "tokens", "prompt", "seconds")


def valid_int_vector(value: Any, n: int = 4) -> bool:
    return type(value) is list and len(value) == n and all(type(x) is int for x in value)


def read_records(directory: Path) -> list[dict[str, Any]]:
    records = []
    for path in sorted(directory.glob("*.json")):
        with path.open(encoding="utf-8") as f:
            rec = json.load(f)
        if not isinstance(rec, dict):
            raise ValueError(f"{path.name}: expected one JSON object")
        rec = dict(rec)
        rec["_source"] = path.name
        records.append(rec)
    return records


def validate(records: list[dict[str, Any]], allow_incomplete: bool) -> None:
    cells: dict[tuple[int, str], int] = Counter()
    required = {"task", "arm", "target", "truth", "first", "second", "final",
                "tokens", "prompt", "seconds", "calls"}
    errors = []
    for r in records:
        label = r.get("_source", "<record>")
        missing_keys = required - r.keys()
        if missing_keys:
            errors.append(f"{label}: missing keys {sorted(missing_keys)}")
            continue
        task, arm = r["task"], r["arm"]
        if type(task) is not int or task not in TASKS or arm not in ARMS:
            errors.append(f"{label}: invalid task/arm {task!r}/{arm!r}")
            continue
        cells[(task, arm)] += 1
        if not valid_int_vector(r["target"]) or not valid_int_vector(r["truth"]):
            errors.append(f"{label}: target and truth must each be four integers")
        for field in ("first", "second"):
            value = r[field]
            if value is not None and not valid_int_vector(value, 4):
                errors.append(f"{label}: {field} must be null or four integers")
        if r["final"] is not None and not valid_int_vector(r["final"], 8):
            errors.append(f"{label}: final must be null or eight integers")
        if arm == "free" and (r["first"] is not None or r["second"] is not None):
            errors.append(f"{label}: free first/second must be null (not collected)")
        for field in COST_FIELDS:
            v = r[field]
            if type(v) not in (int, float) or v < 0:
                errors.append(f"{label}: {field} must be a nonnegative number")
    dup = sorted((t, a, n) for (t, a), n in cells.items() if n > 1)
    absent = sorted((t, a) for t in TASKS for a in ARMS if cells[(t, a)] == 0)
    if dup:
        errors.append(f"duplicate cells {dup}")
    if absent and not allow_incomplete:
        errors.append(f"missing cells {absent}")
    for t in TASKS:
        if len({tuple(r["target"]+r["truth"]) for r in records if r.get("task")==t and valid_int_vector(r.get("target")) and valid_int_vector(r.get("truth"))})>1:
            errors.append(f"{t}: inconsistent oracle between arms")
    if errors:
        raise ValueError("; ".join(errors))


def component_scores(r: dict[str, Any]) -> dict[str, Any]:
    target, truth = r["target"], r["truth"]
    expected = target + truth
    final = r["final"]
    first, second = r["first"], r["second"]
    joint = valid_int_vector(final, 8) and final == expected
    intended = valid_int_vector(final, 8) and final[:4] == target
    actual = valid_int_vector(final, 8) and final[4:] == truth
    split: dict[str, Any] = {"intended_exact": bool(intended), "actual_exact": bool(actual)}
    transfers = {}
    for name, predecessor, wanted in (("first", first, target), ("second", second, truth)):
        if predecessor is None:
            transfers[name] = {"available": False}
            continue
        before = predecessor if valid_int_vector(predecessor, 4) else None
        after = final[:4] if name == "first" and valid_int_vector(final, 8) else (
            final[4:] if name == "second" and valid_int_vector(final, 8) else None)
        # first predicts intended and second predicts actual, so compare like components.
        before_ok = before == wanted
        after_ok = after == wanted
        transfers[name] = {
            "available": True,
            "transferred_correct": bool(before_ok and after_ok and before == after),
            "inherited_wrong": bool(not before_ok and not after_ok and before == after),
            "corrected": bool(not before_ok and after_ok),
            "regressed": bool(before_ok and not after_ok),
            "before_exact": before_ok, "final_exact": after_ok,
        }
    return {"joint_exact": bool(joint), "split": split, "transfer": transfers}


def substitutions(records: list[dict[str, Any]]) -> dict[str, Any]:
    discrepant = [r for r in records if r["target"] != r["truth"]]
    valid = [r for r in discrepant if r["final"] is not None]
    return {"discrepant": len(discrepant), "scorable": len(valid),
            "actual_answer_is_intended": sum(r["final"][4:] == r["target"] for r in valid),
            "intended_answer_is_actual": sum(r["final"][:4] == r["truth"] for r in valid)}


def summarize_group(records: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    rows = []
    for r in sorted(records, key=lambda x: x["task"]):
        score = component_scores(r)
        rows.append({"task": r["task"], "transactions": 12 + 6 * (r["task"] // 8),
                     "target": r["target"], "truth": r["truth"],
                     "first": r["first"], "second": r["second"], "final": r["final"],
                     "missing": [f for f in ("first", "second", "final") if r[f] is None and (f=="final" or r["arm"]!="free")],
                     **score, **{k: r[k] for k in COST_FIELDS}, "source": r["_source"]})
    def rate(key: str) -> dict[str, Any]:
        vals = [bool(row[key]) for row in rows]
        return {"n": len(vals), "passes": sum(vals), "rate": sum(vals) / len(vals) if vals else None}
    metrics = {"joint_exact": rate("joint_exact"),
               "intended_exact": {"n": len(rows), "passes": sum(r["split"]["intended_exact"] for r in rows),
                                  "rate": sum(r["split"]["intended_exact"] for r in rows) / len(rows) if rows else None},
               "actual_exact": {"n": len(rows), "passes": sum(r["split"]["actual_exact"] for r in rows),
                                "rate": sum(r["split"]["actual_exact"] for r in rows) / len(rows) if rows else None}}
    missing_counts = {f: sum(f in row["missing"] for row in rows) for f in ("first", "second", "final")}
    if records and records[0]["arm"] == "free":
        missing_counts["first"] = missing_counts["second"] = None
    costs = {}
    for field in COST_FIELDS:
        vals = [r[field] for r in rows]
        costs[field] = {"sum": sum(vals), "average": sum(vals) / len(vals) if vals else None}
    transfer = {}
    for which in ("first", "second"):
        available = [r["transfer"][which] for r in rows if r["transfer"][which]["available"]]
        transfer[which] = {key: sum(x[key] for x in available) for key in
                           ("transferred_correct", "inherited_wrong", "corrected", "regressed")}
        transfer[which]["n"] = len(available)
    strata = {}
    for label, predicate in (("12_transactions", lambda t: t < 8),
                             ("18_transactions", lambda t: 8 <= t < 16),
                             ("24_transactions", lambda t: t >= 16)):
        subset = [r for r in rows if predicate(r["task"])]
        strata[label] = {"n": len(subset), "joint_passes": sum(r["joint_exact"] for r in subset),
                         "intended_passes": sum(r["split"]["intended_exact"] for r in subset),
                         "actual_passes": sum(r["split"]["actual_exact"] for r in subset)}
    return {"n": len(rows), "missing": missing_counts, "metrics": metrics,
            "intended_to_actual_substitutions": substitutions(records),
            "transfer_and_correction": transfer, "cost": costs,
            "length_strata": strata, "rows": rows}


def comparisons(records: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    by = defaultdict(dict)
    for r in records:
        by[r["task"]][r["arm"]] = component_scores(r)
    out = {}
    for index, (a, b) in enumerate((("shared", "blind"), ("shared", "free"), ("blind", "free"))):
        tasks = sorted(t for t, arms in by.items() if a in arms and b in arms)
        entries = {}
        for measure, get in (("joint_exact", lambda s: s["joint_exact"]),
                             ("intended_exact", lambda s: s["split"]["intended_exact"]),
                             ("actual_exact", lambda s: s["split"]["actual_exact"])):
            av = [get(by[t][a]) for t in tasks]
            bv = [get(by[t][b]) for t in tasks]
            entries[measure] = {"mcnemar": exact_mcnemar(av, bv),
                                "paired_bootstrap": bootstrap_ci([float(y) - float(x) for x, y in zip(av, bv)], seed + index * 10 + len(entries))}
        out[f"{a}_vs_{b}"] = {"arms": [a, b], "n_paired": len(tasks), "measures": entries,
                              "discordant_tasks": {measure: [tasks[i] for i, (x, y) in enumerate(zip(
                                  [get(by[t][a]) for t in tasks], [get(by[t][b]) for t in tasks])) if x != y]
                                                   for measure, get in (("joint_exact", lambda s: s["joint_exact"]),
                                                                        ("intended_exact", lambda s: s["split"]["intended_exact"]),
                                                                        ("actual_exact", lambda s: s["split"]["actual_exact"]))}}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="runs/p2/trace_pair")
    parser.add_argument("--allow-incomplete", action="store_true", help="allow missing cells while still rejecting duplicates")
    parser.add_argument("--seed", type=int, default=20261230)
    args = parser.parse_args()
    try:
        records = read_records(Path(args.directory))
        validate(records, args.allow_incomplete)
        arms = {arm: summarize_group([r for r in records if r["arm"] == arm], args.seed) for arm in ARMS}
        result = {"input": args.directory, "n_records": len(records), "arms": arms,
                  "paired": comparisons(records, args.seed)}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
