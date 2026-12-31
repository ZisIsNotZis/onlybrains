"""Static-only role-orchestration runner for Phase II functional-specialization dev."""
from __future__ import annotations
import json, time, requests
from pathlib import Path
from typing import Any

import os
BASE_URL = os.environ.get("ONLYBRAINS_BASE_URL", "")
API_KEY = os.environ.get("ONLYBRAINS_API_KEY", "")
MODEL = "muse-glimmer-stq350-nvfp4-vision"

SYSTEM = ("You are an analytical assistant working in a static text environment. "
          "You cannot execute code, call tools, or access external resources. "
          "Reason carefully from the given material only.")


def _extract_json(text: str | None) -> Any:
    if not isinstance(text, str) or not text.strip():
        return None
    s = text.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    # find outermost balanced object
    start = s.find("{")
    if start < 0:
        return None
    depth = 0; in_str = False; esc = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[start:i+1])
                    except Exception:
                        return None
    return None


class LLMClient:
    def __init__(self, log_path: Path, max_tokens: int = 4096, timeout: int = 900):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_tokens = max_tokens
        self.timeout = timeout

    def call(self, messages: list[dict], max_tokens: int | None = None, tag: str = "") -> dict:
        body = {
            "model": MODEL, "messages": messages, "stream": False,
            "max_tokens": int(max_tokens or self.max_tokens), "reasoning_effort": "high",
        }
        last = None
        for attempt in range(1, 4):
            t0 = time.time()
            try:
                s = requests.Session(); s.trust_env = False
                s.headers.update({"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"})
                try:
                    r = s.post(f"{BASE_URL}/chat/completions", json=body, timeout=self.timeout)
                finally:
                    s.close()
                lat = round(time.time() - t0, 2)
                if r.status_code == 200:
                    j = r.json(); ch = j["choices"][0]; msg = ch.get("message") or {}
                    rec = {
                        "event": "llm_call", "tag": tag, "attempt": attempt, "ok": True,
                        "latency_s": lat, "usage": j.get("usage"),
                        "finish_reason": ch.get("finish_reason"),
                        "content": msg.get("content"),
                        "reasoning": msg.get("reasoning_content") or msg.get("reasoning"),
                        "raw_model": j.get("model"),
                    }
                    with self.log_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    return rec
                err = {"event": "llm_call", "tag": tag, "attempt": attempt, "ok": False,
                       "status": r.status_code, "error": r.text[:1000], "latency_s": lat}
                last = err
                # permanent client errors should not retry
                if r.status_code in (400, 401, 403, 404, 413, 422):
                    with self.log_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(err, ensure_ascii=False) + "\n")
                    return err
            except Exception as e:
                err = {"event": "llm_call", "tag": tag, "attempt": attempt, "ok": False,
                       "error": f"{type(e).__name__}: {e}", "latency_s": round(time.time() - t0, 2)}
                last = err
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(err, ensure_ascii=False) + "\n")
            if attempt < 3:
                time.sleep(min(10, 2 * attempt))
        return last or {"ok": False, "error": "unknown provider failure"}


def parse_two_part_code(obj: Any) -> tuple[str, str]:
    """Extract code string and diagnosis from a role JSON object."""
    if not isinstance(obj, dict):
        return "", ""
    code = obj.get("fixed_code") or obj.get("code") or ""
    diag = obj.get("diagnosis") or obj.get("explanation") or ""
    return (code if isinstance(code, str) else "", diag if isinstance(diag, str) else "")


def tester_prompt(task: dict, informed_code: bool = False) -> str:
    p = f"""You are acting as a BLIND SPECIFICATION TESTER.
You see only a function signature and its specification. You do NOT see any implementation.
Function: {task['name']}
Signature: {task['signature']}
Specification: {task['spec']}

Write exactly 3 diverse tests that check the specified behavior for inputs within the stated
preconditions, including edge/boundary cases. Each test has `args`, a JSON list of positional
arguments with exactly one element per function parameter (use [] only for a zero-argument
function), and `expected`, the exact JSON value required by the specification.
Return only one JSON object: {{"tests":[{{"args":[...],"expected":...}}, ...]}}
"""
    if informed_code:
        p += f"\nFor this condition you are additionally shown the implementation (INFORMED TESTER):\n```python\n{task['buggy_code']}```\n"
    return p


def interpreter_prompt(task: dict, inputs: list, informed: dict | None = None) -> str:
    p = f"""You are acting as a FAITHFUL PROGRAM INTERPRETER.
Determine the exact value returned when the following Python function is executed as written
on each ordered input argument list. The code may be incorrect relative to any intended
specification; do NOT repair, judge, or optimize it. Simulate the actual code semantics.
You cannot execute code; reason statically.

Function name: {task['name']}
Code:
```python
{task['buggy_code']}```
Ordered inputs (JSON list of {{"index": int, "args": [...]}}):
{json.dumps([{"index": i, "args": a} for i, a in enumerate(inputs)], ensure_ascii=False)}

Return only one JSON object: {{"predictions":[<value for input 0>, <value for input 1>, ...]}}
"""
    if informed is not None:
        p += ("\nINFORMED CONDITION: the specification and tester expected outputs are provided:\n"
              + f"Spec: {task['spec']}\nExpected tests: {json.dumps(informed, ensure_ascii=False)}\n")
    return p


def debugger_prompt(task: dict, tests: list, predictions: list, code: str | None = None) -> str:
    evidence = []
    for i, t in enumerate(tests):
        ev = {"index": i}
        if isinstance(t, dict):
            ev["args"] = t.get("args")
            ev["expected"] = t.get("expected")
        ev["predicted_actual"] = predictions[i] if i < len(predictions) else None
        evidence.append(ev)
    code = task["buggy_code"] if code is None else code
    return f"""You are acting as a DEBUGGER.
Function: {task['name']}
Signature: {task['signature']}
Specification: {task['spec']}
Buggy implementation:
```python
{code}```
Test evidence (blind-tester expected values and interpreter predicted actual values; either may be imperfect):
{json.dumps(evidence, ensure_ascii=False)}

Produce a corrected Python implementation of the function that satisfies the specification
for all valid inputs. Analyze the implementation, do not merely patch one test.
Return only one JSON object: {{"fixed_code":"<python code>","diagnosis":"<concise diagnosis>"}}
"""


def integrator_prompt(task: dict, tests: list, predictions: list, fixed_code: str,
                      diagnosis: str) -> str:
    return f"""You are acting as an INTEGRATOR.
Function: {task['name']}
Signature: {task['signature']}
Specification: {task['spec']}
Buggy original implementation:
```python
{task['buggy_code']}```
Blind tester's tests:
{json.dumps(tests, ensure_ascii=False)}
Interpreter's predicted actual outputs for those test inputs (ordered):
{json.dumps(predictions, ensure_ascii=False)}
Debugger's proposed fixed code:
```python
{fixed_code}```
Debugger's diagnosis: {diagnosis}

Integrate a final deliverable. You may accept, edit, or replace the fixed code and tests.
Select one test index from your final tests that validly exposes a discrepancy between the
buggy original's actual output and the specification's expected output. Report the buggy
actual output only if supported by the evidence (use the interpreter prediction when valid).
Return only one JSON object:
{{"fixed_code":"<python code>","tests":[{{"args":[...],"expected":...}}, ...],
"bug_report":{{"test_index":<int>,"test_input":[...],"expected":<value>,"buggy_output":<value>,"explanation":"..."}}}}
"""


def monolithic_prompt(task: dict) -> str:
    return f"""You are solving a software debugging task in a static environment. You cannot execute code.
Function: {task['name']}
Signature: {task['signature']}
Specification: {task['spec']}
Buggy implementation:
```python
{task['buggy_code']}```

Produce a final deliverable containing:
1. fixed_code: a corrected Python implementation satisfying the specification for all valid inputs;
2. tests: exactly 3 diverse tests derived independently from the specification (args, expected),
   including edge/boundary cases;
3. bug_report: choose one test exposing a discrepancy between the buggy original's actual
   output and the specification expected output; report its index, input, expected, actual
   buggy output, and a concise explanation.
Return only one JSON object:
{{"fixed_code":"<python code>","tests":[{{"args":[...],"expected":...}}, ...],
"bug_report":{{"test_index":<int>,"test_input":[...],"expected":<value>,"buggy_output":<value>,"explanation":"..."}}}}
"""


def _inputs_from_tests(tests: Any) -> list:
    out = []
    if isinstance(tests, list):
        for t in tests:
            if isinstance(t, dict) and isinstance(t.get("args"), list):
                out.append(t["args"])
    return out


def run_condition(task: dict, condition: str, run_dir: Path, max_calls: int = 4,
                  per_call_max_tokens: int = 4096, total_budget: int = 16384) -> dict:
    """Execute one static-only condition for a task; raw calls/artifacts saved in run_dir."""
    run_dir = Path(run_dir); run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "trajectory.jsonl"
    client = LLMClient(log_path, max_tokens=per_call_max_tokens)
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0,
             "total_tokens": 0, "calls": 0, "api_failures": 0}
    roles: dict[str, Any] = {}
    started = time.time()

    def call(messages, tag, max_tokens=None):
        remaining = total_budget - usage["completion_tokens"]
        if remaining <= 0 or usage["calls"] >= max_calls:
            return {"ok": False, "error": "budget_exhausted", "content": None, "usage": {}}
        mt = min(int(max_tokens or per_call_max_tokens), remaining, 16384)
        rec = client.call(messages, max_tokens=mt, tag=tag)
        usage["calls"] += 1
        if rec.get("ok"):
            u = rec.get("usage") or {}
            usage["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
            usage["completion_tokens"] += int(u.get("completion_tokens") or 0)
            usage["total_tokens"] += int(u.get("total_tokens") or 0)
            rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or u.get("reasoning_tokens") or 0
            usage["reasoning_tokens"] += int(rt or 0)
        else:
            usage["api_failures"] += 1
        return rec

    def add_role(role: str, rec: dict):
        obj = _extract_json(rec.get("content")) if rec.get("ok") else None
        roles[role] = {
            "ok": bool(rec.get("ok")), "parse_ok": isinstance(obj, (dict, list)),
            "content": rec.get("content"), "obj": obj,
            "usage": rec.get("usage") or {}, "latency_s": rec.get("latency_s"),
            "error": rec.get("error"),
        }
        return obj

    if condition == "A_free":
        sys_msg = {"role": "system", "content": SYSTEM}
        user = {"role": "user", "content": monolithic_prompt(task)}
        rec = call([sys_msg, user], "monolithic", max_tokens=total_budget)
        add_role("monolithic", rec)
        final_obj = roles["monolithic"]["obj"]

    elif condition in ("B_seq_shared", "C_iso_blind", "C_iso_informed", "C_iso_tester_informed",
                       "C_iso_interp_informed"):
        shared = condition == "B_seq_shared"
        tester_informed = condition in ("C_iso_informed", "C_iso_tester_informed")
        interp_informed = condition in ("C_iso_informed", "C_iso_interp_informed")
        # ---- Tester
        sys_msg = {"role": "system", "content": SYSTEM}
        tp = tester_prompt(task, informed_code=tester_informed)
        msgs = [sys_msg, {"role": "user", "content": tp}]
        rec = call(msgs, "tester")
        tests_obj = add_role("tester", rec)
        tests = tests_obj.get("tests", []) if isinstance(tests_obj, dict) else []
        if not isinstance(tests, list):
            tests = []
        inputs = _inputs_from_tests(tests)
        # ---- Interpreter
        ip = interpreter_prompt(task, inputs,
                                informed=(tests if interp_informed else None))
        if shared:
            msgs = msgs + [
                {"role": "assistant", "content": rec.get("content") or ""},
                {"role": "user", "content": ip},
            ]
        else:
            msgs = [sys_msg, {"role": "user", "content": ip}]
        rec = call(msgs, "interpreter")
        interp_obj = add_role("interpreter", rec)
        preds = interp_obj.get("predictions", []) if isinstance(interp_obj, dict) else []
        if not isinstance(preds, list):
            preds = []
        # ---- Debugger
        dp = debugger_prompt(task, tests, preds)
        if shared:
            msgs = msgs + [
                {"role": "assistant", "content": rec.get("content") or ""},
                {"role": "user", "content": dp},
            ]
        else:
            msgs = [sys_msg, {"role": "user", "content": dp}]
        rec = call(msgs, "debugger")
        dbg_obj = add_role("debugger", rec)
        fixed_code, diagnosis = parse_two_part_code(dbg_obj)
        # ---- Integrator
        finp = integrator_prompt(task, tests, preds, fixed_code, diagnosis)
        if shared:
            msgs = msgs + [
                {"role": "assistant", "content": rec.get("content") or ""},
                {"role": "user", "content": finp},
            ]
        else:
            msgs = [sys_msg, {"role": "user", "content": finp}]
        rec = call(msgs, "integrator")
        final_obj = add_role("integrator", rec)
        roles["handoff"] = {"tests": tests, "inputs": inputs, "predictions": preds,
                            "fixed_code": fixed_code, "diagnosis": diagnosis}
    else:
        raise ValueError(f"unknown condition {condition}")

    result = {
        "dev_task_id": task["id"], "condition": condition, "name": task["name"],
        "bug_type": task["bug_type"], "run_dir": str(run_dir),
        "started_at": started, "wall_s": round(time.time() - started, 2),
        "usage": usage, "roles": roles, "final_obj": final_obj,
        "status": "ok" if usage["calls"] >= (1 if condition == "A_free" else 4) else "incomplete",
    }
    (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    return result
