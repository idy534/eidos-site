"""Observe one real Eidos Runtime loop, with a scripted model and private workspace.

Run from a matching Eidos checkout with PYTHONPATH=runtime. No model API is used.
Only the facts used in the lesson are exported. Generated IDs never leave the job.
"""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from eidos_runtime.db.storage import SessionStore
from eidos_runtime.model.client import ModelResponse, ModelToolCall, ScriptedModel
from eidos_runtime.runtime.approval import ApprovalDecision
from eidos_runtime.runtime.engine import RuntimeEngine


def step(call_id, tool, **arguments):
    return ModelResponse(tool_calls=(ModelToolCall(call_id, tool, arguments),))


def observe():
    with TemporaryDirectory(prefix="eidos-read-write-read-") as temp:
        root = Path(temp).resolve()
        work = root / "work"
        work.mkdir()
        store = SessionStore(root / "state")
        store.initialize()
        try:
            session = store.create_session(str(work))
            run, _ = store.create_run(session["id"], "检查 receipt.txt，若不存在就写入一行 once，再读取。")
            run_id = run["id"]
            model = ScriptedModel([
                step("check", "read_file", path="receipt.txt"),
                step("add", "apply_patch", patch="*** Begin Patch\n*** Add File: receipt.txt\n+once\n*** End Patch"),
                step("confirm", "read_file", path="receipt.txt"),
                ModelResponse(text="已检查。"),
            ])
            lifecycle = []
            engine = RuntimeEngine(
                store, model, lambda _: None, lifecycle_observer=lifecycle.append,
                request_approval=lambda *_: ApprovalDecision("approve"),
            )
            engine.run(run_id, Event())
            db = store.database.connection()
            steps = list(db.execute(
                "SELECT s.id, s.ordinal, s.status, a.ordinal, a.status, a.tool_call_count "
                "FROM steps s JOIN model_attempts a ON a.step_id=s.id "
                "WHERE s.run_id=? ORDER BY s.creation_seq, a.ordinal", (run_id,),
            ))
            attempts = []
            for row, context in zip(steps, model.contexts, strict=True):
                attempts.append({
                    "step": row[1], "stepStatus": row[2],
                    "attempt": row[3], "attemptStatus": row[4],
                    "toolCount": row[5],
                    "visibleResults": [i["name"] for i in context if i.get("type") == "tool_result"],
                })
            tools = []
            for call_id, name, index, status, result, intent in db.execute(
                "SELECT t.provider_call_id,t.tool_name,t.model_step_index,t.status,t.result_json,d.status "
                "FROM tool_calls t JOIN items i ON i.id=t.item_id "
                "LEFT JOIN durable_intents d ON t.id=d.tool_call_id "
                "WHERE i.run_id=? ORDER BY i.ordinal", (run_id,),
            ):
                facts = json.loads(result)
                tools.append({"id": call_id, "name": name, "modelStep": index,
                              "status": status, "outcome": facts["outcome"],
                              "code": facts["code"], "intent": intent})
            return {
                "run": store.read_run(run_id)["status"],
                "segments": db.execute("SELECT count(*) FROM execution_segments WHERE run_id=?",
                                       (run_id,)).fetchone()[0],
                "attempts": attempts, "tools": tools, "stages": [e.stage.value for e in lifecycle],
                "bytes": list((work / "receipt.txt").read_bytes()),
            }
        finally:
            store.close()


if __name__ == "__main__":
    print(json.dumps(observe(), indent=2))
