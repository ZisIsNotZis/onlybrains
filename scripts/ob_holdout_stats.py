#!/usr/bin/env python3
"""Deterministic summaries for the frozen 144-task OnlyBrains holdout."""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ARMS = ("free", "shared", "blind")
IDS = tuple(range(144))
EXPECTED_CELLS = {(i, arm) for i in IDS for arm in ARMS}


def vector(value: Any, size: int) -> bool:
    return type(value) is list and len(value) == size and all(type(x) is int for x in value)


def read_records(directory: Path) -> list[dict[str, Any]]:
    records = []
    for path in sorted(directory.glob("*.json")):
        with path.open(encoding="utf-8") as f:
            row = json.load(f)
        if not isinstance(row, dict):
            raise ValueError(f"{path.name}: expected one JSON object")
        row = dict(row)
        row["_source"] = path.name
        records.append(row)
    return records


def validate(records: list[dict[str, Any]]) -> None:
    required = {"id", "family", "length", "variant", "target", "truth", "arm", "first", "second",
                "final", "semantic", "tokens", "prompt", "seconds", "calls", "failures", "truncated"}
    errors: list[str] = []
    cells: Counter[tuple[int, str]] = Counter()
    ground: dict[int, tuple[Any, ...]] = {}
    strata: dict[tuple[str, int, int], set[int]] = defaultdict(set)
    for r in records:
        src = r.get("_source", "<record>")
        miss = required - r.keys()
        if miss:
            errors.append(f"{src}: missing fields {sorted(miss)}")
            continue
        ident, arm = r["id"], r["arm"]
        if type(ident) is not int or ident not in IDS or arm not in ARMS:
            errors.append(f"{src}: invalid id/arm {ident!r}/{arm!r}")
            continue
        cells[(ident, arm)] += 1
        if not isinstance(r["family"], str) or not r["family"] or type(r["length"]) is not int or type(r["variant"]) is not int:
            errors.append(f"{src}: family must be text and length/variant integers")
            continue
        if not vector(r["target"], 4) or not vector(r["truth"], 4):
            errors.append(f"{src}: target and truth must each be four integers")
        key = (r["family"], r["length"], r["variant"])
        strata[key].add(ident)
        gt = (r["family"], r["length"], r["variant"], tuple(r["target"]) if vector(r["target"], 4) else None,
              tuple(r["truth"]) if vector(r["truth"], 4) else None)
        if ident in ground and ground[ident] != gt:
            errors.append(f"{src}: inconsistent ground truth/stratum for id {ident}")
        ground[ident] = gt
        prior_size = 8 if arm == "free" else 4
        for field in ("first", "second"):
            if r[field] is not None and not vector(r[field], prior_size):
                errors.append(f"{src}: {field} must be null or {prior_size} integers for {arm}")
        for field in ("final", "semantic"):
            if r[field] is not None and not vector(r[field], 8):
                errors.append(f"{src}: {field} must be null or eight integers")
        for field in ("tokens", "prompt", "calls", "failures", "truncated"):
            if type(r[field]) is not int or r[field] < 0:
                errors.append(f"{src}: {field} must be a nonnegative integer")
        if type(r["seconds"]) not in (int, float) or r["seconds"] < 0:
            errors.append(f"{src}: seconds must be a nonnegative number")
    dup = sorted((i, a, n) for (i, a), n in cells.items() if n > 1)
    missing = sorted(EXPECTED_CELLS - set(cells))
    if dup:
        errors.append(f"duplicate cells {dup}")
    if missing:
        errors.append(f"missing cells {missing}")
    if len(ground) != 144:
        errors.append(f"expected ground truth for 144 ids, found {len(ground)}")
    if strata and any(len(ids) != 6 for ids in strata.values()):
        errors.append("each family x length x variant stratum must contain exactly six ids")
    if errors:
        raise ValueError("; ".join(errors))


def score(value: Any, expected: list[int]) -> dict[str, Any]:
    parsed = vector(value, 8)
    if not parsed:
        return {"parsed": False, "joint": False, "intended": False, "actual": False}
    return {"parsed": True, "joint": value == expected,
            "intended": value[:4] == expected[:4], "actual": value[4:] == expected[4:]}


def prior_joint(r: dict[str, Any]) -> bool | None:
    first, second = r["first"], r["second"]
    target, truth = r["target"], r["truth"]
    if first is None or second is None:
        return None
    expected = target + truth
    if r["arm"] == "free":
        return second == expected
    return first == target and second == truth


def metric_summary(rows: list[dict[str, Any]], field: str) -> dict[str, Any]:
    parsed = [r["scores"][field] for r in rows if r["scores"][field]["parsed"]]
    out: dict[str, Any] = {"n": len(rows), "missing": len(rows) - len(parsed), "parsed": len(parsed)}
    for component in ("joint", "intended", "actual"):
        passes = sum(x[component] for x in parsed)
        out[component] = {"passes": passes, "rate": passes / len(rows) if rows else None,
                          "conditional_on_parse_rate": passes / len(parsed) if parsed else None}
    return out


def arm_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for r in sorted(records, key=lambda x: x["id"]):
        expected = r["target"] + r["truth"]
        rows.append({"id": r["id"], "family": r["family"], "length": r["length"], "variant": r["variant"],
                     "scores": {"strict": score(r["final"], expected), "semantic": score(r["semantic"], expected)},
                     "missing": [f for f in ("first", "second", "final", "semantic") if r[f] is None],
                     "prior_joint_correct": prior_joint(r), "tokens": r["tokens"], "prompt": r["prompt"],
                     "seconds": r["seconds"], "calls": r["calls"], "failures": r["failures"],
                     "truncated": r["truncated"]})
    out = {"n": len(rows), "strict": metric_summary(rows, "strict"),
           "semantic": metric_summary(rows, "semantic"),
           "missing": {field: sum(field in r["missing"] for r in rows)
                       for field in ("first", "second", "final", "semantic")}}
    costs = {}
    for field in ("tokens", "prompt", "seconds", "calls", "failures", "truncated"):
        values = [r[field] for r in rows]
        costs[field] = {"sum": sum(values), "average": sum(values) / len(values) if values else None}
    out["cost_and_calls"] = costs
    prior_available = [r for r in rows if r["prior_joint_correct"] is not None]
    final_by_id = {r["id"]: r["scores"]["strict"]["joint"] for r in rows}
    correct_retained = sum(r["prior_joint_correct"] and final_by_id[r["id"]] for r in prior_available)
    correct_lost = sum(r["prior_joint_correct"] and not final_by_id[r["id"]] for r in prior_available)
    recovered = sum((not r["prior_joint_correct"]) and final_by_id[r["id"]] for r in prior_available)
    out["prior_joint_to_final_strict"] = {"n": len(prior_available), "retained": correct_retained,
                                          "lost": correct_lost, "recovered": recovered,
                                          "prior_missing": len(rows) - len(prior_available)}
    strata: dict[str, Any] = {}
    keys = sorted({(r["family"], r["length"], r["variant"]) for r in rows})
    for family, length, variant in keys:
        sub = [r for r in rows if (r["family"], r["length"], r["variant"]) == (family, length, variant)]
        strata[f"{family}|{length}|{variant}"] = {"n": len(sub),
            "strict_joint_passes": sum(r["scores"]["strict"]["joint"] for r in sub),
            "strict_joint_rate": sum(r["scores"]["strict"]["joint"] for r in sub) / len(sub)}
    out["strict_joint_by_stratum"] = strata
    out["rows"] = rows
    return out


def exact_binomial(a: list[bool], b: list[bool]) -> dict[str, Any]:
    n01 = sum(not x and y for x, y in zip(a, b))
    n10 = sum(x and not y for x, y in zip(a, b))
    n = n01 + n10
    if not n:
        p = 1.0
    else:
        k = min(n01, n10)
        p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)
    return {"discordant_a_fail_b_pass": n01, "discordant_a_pass_b_fail": n10,
            "discordant_n": n, "two_sided_exact_p": p}


def stratified_bootstrap(diffs_by_stratum: dict[tuple[str, int, int], list[float]],
                         seed: int, reps: int = 10000) -> dict[str, Any]:
    if not diffs_by_stratum or any(not values for values in diffs_by_stratum.values()):
        return {"n_strata": len(diffs_by_stratum), "replicates": reps, "mean_difference": None,
                "ci95": [None, None]}
    keys = sorted(diffs_by_stratum)
    means = [sum(diffs_by_stratum[k]) / len(diffs_by_stratum[k]) for k in keys]
    rng = random.Random(seed)
    boot = []
    for _ in range(reps):
        total = 0.0
        for key in keys:
            values = diffs_by_stratum[key]
            n = len(values)
            total += sum(values[rng.randrange(n)] for _ in range(n)) / n
        boot.append(total / len(keys))
    boot.sort()
    lo = boot[int(0.025 * (reps - 1))]
    hi = boot[int(0.975 * (reps - 1))]
    return {"n_strata": len(keys), "replicates": reps, "mean_difference": sum(means) / len(means), "ci95": [lo, hi]}


def pair_summary(records: list[dict[str, Any]], arm_a: str, arm_b: str, seed: int) -> dict[str, Any]:
    by = {(r["id"], r["arm"]): r for r in records}
    common = sorted(set(r["id"] for r in records))
    strata: dict[int, tuple[str, int, int]] = {}
    for ident in common:
        row = by[(ident, arm_a)]
        strata[ident] = (row["family"], row["length"], row["variant"])
    measures = {}
    for idx, metric in enumerate(("strict", "semantic")):
        a = [score(by[(i, arm_a)]["final"] if metric == "strict" else by[(i, arm_a)]["semantic"],
                   by[(i, arm_a)]["target"] + by[(i, arm_a)]["truth"])["joint"] for i in common]
        b = [score(by[(i, arm_b)]["final"] if metric == "strict" else by[(i, arm_b)]["semantic"],
                   by[(i, arm_b)]["target"] + by[(i, arm_b)]["truth"])["joint"] for i in common]
        grouped: dict[tuple[str, int, int], list[float]] = defaultdict(list)
        for ident, x, y in zip(common, a, b):
            grouped[strata[ident]].append(float(x) - float(y))
        measures[metric] = {"discordance": exact_binomial(a, b),
                            "discordant_ids": [ident for ident, x, y in zip(common, a, b) if x != y],
                            "paired_stratified_bootstrap": stratified_bootstrap(grouped, seed + idx)}
    grouped_tokens: dict[tuple[str, int, int], list[float]] = defaultdict(list)
    for ident in common:
        grouped_tokens[strata[ident]].append(float(by[(ident, arm_a)]["tokens"] - by[(ident, arm_b)]["tokens"]))
    measures["generation_tokens"] = {"paired_stratified_bootstrap": stratified_bootstrap(grouped_tokens, seed + 2)}
    return {"arms": [arm_a, arm_b], "difference_sign": "first_arm_minus_second_arm",
            "n_paired": len(common), "measures": measures}


def analyze(records: list[dict[str, Any]], seed: int = 1442026) -> dict[str, Any]:
    validate(records)
    return {"n_records": len(records),
            "arms": {arm: arm_summary([r for r in records if r["arm"] == arm]) for arm in ARMS},
            "paired": {"blind_vs_free": pair_summary(records, "blind", "free", seed),
                       "shared_vs_free": pair_summary(records, "shared", "free", seed + 10),
                       "blind_vs_shared": pair_summary(records, "blind", "shared", seed + 20)}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="runs/p2/holdout/cells")
    parser.add_argument("--seed", type=int, default=1442026)
    args = parser.parse_args()
    try:
        result = analyze(read_records(Path(args.directory)), args.seed)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
