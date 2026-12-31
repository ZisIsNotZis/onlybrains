"""Replay archived static requests without reading or writing the local runs tree."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

import ob_blocking as blocking
import ob_complexity as complexity
import ob_confirm_routes as routes
import ob_focus
import ob_holdout as api
import ob_message
import ob_policy as policy
import ob_policy_analyze as policy_stats

DATA = complexity.ROOT / "analysis"


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"Replay mismatch: {label}")


def load(archive, suffix):
    records = {}
    with tarfile.open(DATA / archive) as bundle:
        for member in bundle:
            if not member.isfile() or not member.name.endswith(suffix):
                continue
            path = Path(member.name).relative_to("runs/p2")
            if path in records:
                raise ValueError(f"Duplicate record: {path}")
            records[path] = [json.loads(line) for line in bundle.extractfile(member)]
    return records


def replay(root):
    raw = load("mechanisms.tar.gz", ".jsonl")
    raw.update(load("checkpoints.tar.gz", ".jsonl"))
    cells = load("mechanisms.tar.gz", ".json")
    calls = {}

    def recorded(path, messages, *args):
        key = path.relative_to(root)
        step = args[-1]
        index = calls.get(key, 0)
        row = raw[key][index]
        check((row["step"], row["messages"]), (step, messages), key)
        check((row["ok"], row["model"], row["finish"]), (True, "default", "stop"), key)
        calls[key] = index + 1
        return row

    with contextlib.ExitStack() as stack:
        def replace(module, attr, value):
            stack.enter_context(patch.object(module, attr, value))

        replace(api, "request", recorded)
        replace(policy, "request", recorded)
        for module in (blocking, complexity, routes):
            replace(module, "OUT", root / module.OUT.name)
        for name in ("blocking", "complexity", "route_confirm", "policy"):
            (root / name / "cells").mkdir(parents=True)
        for key, (cell,) in cells.items():
            seed, arm = cell["seed"], cell["arm"]
            if key.parts[0] == "blocking":
                blocking.run_cell(seed, arm)
            elif key.parts[0] == "complexity":
                complexity.run_cell(cell["level"], seed, arm)
            elif key.parts[0] == "route_confirm":
                routes.cell(seed, arm)
            else:
                policy.run(root / "policy", seed, cell["kind"], arm)
            result = json.loads((root / key).read_text())
            if key.parts[0] == "policy" and "complete" not in cell:
                check(result.pop("complete"), True, key)
            check(result, cell, key)

        for module in (ob_message, ob_focus):
            replace(module, "D", root / module.D.name)
            for seed in module.SEEDS:
                module.run(seed)
        check(calls, {k: len(v) for k, v in raw.items()}, "unused raw records")
        check((len(cells), sum(calls.values())), (320, 1032 + 576), "archive totals")
        print("Verified 1,608 requests and 320 mechanism cells")

        replace(policy_stats, "OUT", root / "policy")
        replace(policy_stats, "AD", root)
        with contextlib.redirect_stdout(io.StringIO()):
            policy_stats.main()
        for name in ("policy_results.json", "policy_cells.csv", "policy_summary.csv"):
            check((root / name).read_bytes(), (DATA / name).read_bytes(), name)
        for module, name in ((complexity, "complexity_results"), (routes, "route_confirm"),
                             (blocking, "blocking")):
            check(json.loads(json.dumps(module.analyze())),
                  json.loads((DATA / f"{name}.json").read_text()), name)
        print("Verified complexity, route, blocking and policy summaries")


def verify_reports(work):
    # Run original CLI audits in separate interpreters. Frozen modules set different
    # global generation budgets on import, so sharing one interpreter changes checks.
    for folder in ("scripts", "onlybrains"):
        shutil.copytree(DATA.parent / folder, work / folder,
                        ignore=shutil.ignore_patterns("__pycache__", ".*"))
    manifests = Path("experiments/phase_ii")
    (work / manifests).mkdir(parents=True)
    for name in ("HOLDOUT", "MESSAGE", "FOCUS"):
        manifest = manifests / f"{name}.sha256"
        shutil.copyfile(DATA.parent / manifest, work / manifest)
        for line in (DATA.parent / manifest).read_text().splitlines():
            digest, path = line.split()
            source = DATA.parent / path
            check(hashlib.sha256(source.read_bytes()).hexdigest(), digest, path)
            shutil.copyfile(source, work / path)
    (work / "analysis").mkdir()
    for name in ("holdout.json", "holdout_resume.json", "checkpoints.tar.gz"):
        shutil.copyfile(DATA / name, work / "analysis" / name)
    for name in ("holdout-evidence", "mechanisms", "checkpoints"):
        dest = work / "runs/p2/holdout" if name == "holdout-evidence" else work
        with tarfile.open(DATA / f"{name}.tar.gz") as bundle:
            for member in bundle:
                path = Path(member.name)
                if not member.isfile() or path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"Unexpected archive entry: {path}")
                target = dest / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as output:
                    shutil.copyfileobj(bundle.extractfile(member), output)
    for name in ("holdout_stats", "holdout_audit", "handoff_audit", "message", "focus",
                 "checkpoint_audit"):
        report = "holdout" if name == "holdout_stats" else name
        actual = subprocess.check_output([sys.executable, f"scripts/ob_{name}.py"], cwd=work)
        check(json.loads(actual), json.loads((DATA / f"{report}.json").read_text()), name)
        print(f"Verified {report}")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Replay requires enabled assertions")
    with tempfile.TemporaryDirectory() as directory:
        replay(Path(directory) / "replay")
        verify_reports(Path(directory) / "reports")
