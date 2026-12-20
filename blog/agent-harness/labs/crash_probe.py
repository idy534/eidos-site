"""Interrupt only a disposable child in a temporary Eidos workspace.

Run from an Eidos checkout with its locked dependencies and PYTHONPATH=runtime.
Uses a fixed patch and a scripted model. Never supply an existing directory.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from eidos_runtime.db.storage import SessionStore
from eidos_runtime.model.client import ModelResponse, ModelToolCall, ScriptedModel
from eidos_runtime.runtime.approval import ApprovalDecision
from eidos_runtime.runtime.engine import RuntimeEngine
from eidos_runtime.runtime.fault_injection import injected_faults

CRASH = 72
POINTS = ("tool_block", "after_intent", "tool_late_result", "next_sample", "normal")


def child(root: Path, cut: str) -> None:
    work = root / "workspace"
    work.mkdir()
    store = SessionStore(root / "state")
    store.initialize()
    try:
        session = store.create_session(str(work))
        run, _ = store.create_run(session["id"], "新增 receipt.txt，写入 once。")
        (root / "run-id").write_text(run["id"])
        original = store.begin_durable_intent

        class StopAt:
            def hit(self, point: str) -> None:
                if point == cut:
                    os._exit(CRASH)  # Only in the child. Skip Python shutdown handlers.

        stop = StopAt()

        def intent(*args, **kwargs):
            result = original(*args, **kwargs)
            stop.hit("after_intent")
            return result

        class Model(ScriptedModel):
            def complete(self, *args, **kwargs):
                if self.contexts:
                    stop.hit("next_sample")
                return super().complete(*args, **kwargs)

        text = "*** Begin Patch\n*** Add File: receipt.txt\n+once\n*** End Patch"
        call = ModelToolCall("add-receipt", "apply_patch", {"patch": text})
        model = Model([ModelResponse(tool_calls=(call,)), ModelResponse(text="已写入。")])
        with injected_faults(stop), patch.object(store, "begin_durable_intent", intent):
            RuntimeEngine(store, model, lambda _message: None,
                          request_approval=lambda *_: ApprovalDecision("approve")).run(
                              run["id"], threading.Event())
    finally:
        store.close()


def probe(cut: str) -> dict:
    with TemporaryDirectory(prefix="eidos-cut-") as temp:
        root = Path(temp).resolve()
        process = mp.get_context("spawn").Process(target=child, args=(root, cut))
        process.start()
        process.join(60)
        if process.is_alive():
            process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join()
            raise TimeoutError(cut)
        expected = 0 if cut == "normal" else CRASH
        if process.exitcode != expected:
            raise RuntimeError(f"Did not reach {cut}: child exit code {process.exitcode}")
        run_id = (root / "run-id").read_text()
        target = root / "workspace" / "receipt.txt"

        def read_target():
            return target.read_text() if target.is_file() else None

        before = read_target()
        store = SessionStore(root / "state")
        store.initialize()
        try:
            run = store.read_run(run_id)
            db = store.database.connection()
            intent = db.execute("SELECT status FROM durable_intents").fetchall()
            tool = db.execute("SELECT status,result_json FROM tool_calls").fetchall()
            flags = db.execute(
                "SELECT reconciliation_required,side_effects_may_exist FROM runs WHERE id=?",
                (run_id,),
            ).fetchone()
            observed = {
                "cut": cut, "beforeRecovery": before, "afterRecovery": read_target(),
                "run": run["status"], "intents": [row[0] for row in intent],
                "tools": [[status, json.loads(result)["code"] if result else None]
                          for status, result in tool],
                "reconciliation": bool(flags[0]),
                "effectsPossible": bool(flags[1]),
            }
            if cut == "next_sample" and run["status"] == "queued":
                claimed = store.claim_next_run_committed()
                assert claimed is not None and claimed.value["id"] == run_id
                followup = ScriptedModel([ModelResponse(text="继续完成答复。")])
                RuntimeEngine(store, followup, lambda _message: None).run(run_id, threading.Event())
                observed["continued"] = {
                    "run": store.read_run(run_id)["status"],
                    "toolCount": db.execute("SELECT count(*) FROM tool_calls").fetchone()[0],
                    "visibleResults": [item["name"] for item in followup.contexts[0]
                                       if item.get("type") == "tool_result"],
                    "file": read_target(),
                }
            return observed
        finally:
            store.close()


if __name__ == "__main__":
    print(json.dumps([probe(point) for point in POINTS], ensure_ascii=False, indent=2))
