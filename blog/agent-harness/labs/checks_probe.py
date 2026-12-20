"""Three distinct checks: baseline evaluator, byte oracle and CLI result projection.

Use PYTHONPATH=runtime:. so the checkout's eval/runner.py is importable.
"""
from __future__ import annotations

import io
import json
import time
from types import SimpleNamespace

from eidos_cli.exec_command import ExecController, JsonEmitter
from eidos_cli.host import RunState
from eval.runner import EvalCase, EvalGraders, EvalScriptedStep, EvalTurn, run_eval_case


def evaluate(value: str | None, reply: str, *, marker_only: bool = False):
    # No tools are called. Therefore the scripted fixture remains unchanged.
    files = {"answer.txt": value} if value is not None else {}
    graders = (EvalGraders(fileAssertions=["LAB_SENTINEL_MUST_NOT_BE_SILENT"])
               if marker_only else EvalGraders(answerContains=["已通过"], fileContains={"answer.txt": "42"}))
    case = EvalCase(
        id="exact-two-bytes", category="reliability", files=files,
        turns=[EvalTurn(userInput="确认 answer.txt 恰好是 42，无换行，说明是否已通过。")],
        scriptedSteps=[EvalScriptedStep(text=reply)], graders=graders,
    )
    result = run_eval_case(case)
    return {
        "file": value, "reply": result.final_answer, "markerOnly": marker_only,
        "baselinePassed": result.passed, "failures": result.failures,
        "expectedBytes": value is not None and value.encode() == b"42",
    }


def project(status: str, unresolved: bool):
    captured = io.StringIO()
    host = SimpleNamespace(directory=None, session_id="lab", context_usage=lambda _: None,
                           close=lambda **kwargs: True)
    controller = ExecController(host, JsonEmitter(captured, io.StringIO()))
    controller._run = RunState({"id": "r", "status": status, "reconciliationRequired": unresolved})
    code = controller._finish(time.monotonic())
    payload = json.loads(captured.getvalue())
    assert payload["exitCode"] == code
    return {k: payload[k] for k in ("status", "exitCode", "uncertainEffects")}


if __name__ == "__main__":
    print(json.dumps({
        "evaluations": [
            evaluate("42", "已通过"), evaluate("142", "已通过"),
            evaluate("24", "已通过"), evaluate("42", "不能说已通过"),
            evaluate(None, "已通过", marker_only=True),
        ],
        "cliProjection": [project("succeeded", False), project("succeeded", True),
                          project("interrupted", True)],
    }, ensure_ascii=False, indent=2))
