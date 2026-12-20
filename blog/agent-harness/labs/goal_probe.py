"""Reproduce the fixed-output Goal experiment from the Eidos repository root.

Run with: PYTHONPATH=runtime uv run --locked python <path-to-labs>/goal_probe.py
Only the model is scripted. No model API, credentials or desktop process are used.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from eidos_runtime.db.repositories.runs import RunRepository
from eidos_runtime.db.storage import SessionStore
from eidos_runtime.model.client import ModelResponse, ModelToolCall, ScriptedModel
from eidos_runtime.persistence.goals import GoalRepository
from eidos_runtime.protocol.methods import RunStartRequestDto
from eidos_runtime.runtime.engine import RuntimeEngine


def call(name: str, **args: object) -> ModelResponse:
    return ModelResponse(tool_calls=(ModelToolCall(f"call-{name}", name, args),))


def probe(content: bytes | None, scenario: str) -> dict:
    with TemporaryDirectory(prefix="eidos-goal-") as temp:
        root = Path(temp).resolve()
        workspace = root / "workspace"
        workspace.mkdir()
        target = workspace / "answer.txt"
        if content is not None:
            target.write_bytes(content)
        store = SessionStore(root / "state")
        store.initialize()
        try:
            session = store.create_session(str(workspace))["id"]
            goals = GoalRepository(store.database)
            runs = RunRepository(store.database)
            request = RunStartRequestDto(
                sessionId=session, userInput="确认 answer.txt 恰好是两个字节 42，无换行。",
                modelId="deepseek-v4.1-flash", goalMode=True, operationId=str(uuid4()),
            )

            def admit():
                return goals.admit_input(
                    request,
                    lambda connection: runs.create_run(
                        session, request.user_input, queued=True, model_id=request.model_id,
                        approval_mode=request.approval_mode, transaction_connection=connection,
                    ),
                    operation_request=request.model_dump(mode="json", by_alias=True),
                )

            run, _ = admit()
            run_id = run["id"]
            replayed, _ = admit()
            assert replayed["id"] == run_id
            claimed = runs.claim_next_run_committed()
            assert claimed is not None and claimed.value["id"] == run_id
            responses = []
            if scenario == "declare-first":
                responses.append(call("declare_outputs", outputs=[{"path": target.name}]))
            evidence = [{"requirement": request.user_input, "proof": "已核对，文件只有 42。"}]
            responses.append(call("update_goal", status="complete", summary="已检查。",
                                  evidence=[] if scenario == "no-evidence" else evidence))
            if scenario == "read-last":
                responses.append(call("read_file", path=target.name))
            responses.append(ModelResponse(text="检查结束。"))
            model = ScriptedModel(responses)
            RuntimeEngine(store, model, lambda _notification: None).run(run_id, threading.Event())
            goal = goals.view(session).goal
            db = store.database.connection()
            assert db.execute("SELECT count(*) FROM runs").fetchone()[0] == 1
            tools = db.execute(
                "SELECT t.tool_name,t.result_json FROM tool_calls t JOIN items i ON i.id=t.item_id "
                "WHERE i.run_id=? ORDER BY i.ordinal", (run_id,),
            )
            return {
                "case": scenario,
                "input": content.decode() if content is not None else None,
                "samples": len(model.contexts),
                "tools": [[name, json.loads(result)["code"]] for name, result in tools],
                "run": store.read_run(run_id)["status"],
                "goal": goal.status,
                "reason": goal.status_reason,
                "accepted": target.is_file() and target.read_bytes() == b"42",
            }
        finally:
            store.close()


if __name__ == "__main__":
    rows = [probe(data, mode) for mode in ("claim", "declare-first")
            for data in (b"42", b"24", None)]
    rows.extend(probe(b"42", mode) for mode in ("read-last", "no-evidence"))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
