"""Compare a managed primary Git worktree with a second, shared Git checkout.

All paths, data and Git operations are confined to a fresh temporary directory.
The only model response is scripted. The two edits are made by the fixture.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
from uuid import uuid4

from eidos_runtime.application.checkpoints import CheckpointApplication
from eidos_runtime.application.errors import ApplicationError
from eidos_runtime.application.projects import ProjectApplication
from eidos_runtime.application.sessions import SessionApplication
from eidos_runtime.application.worktree_retention import WorktreeRetentionService
from eidos_runtime.db.storage import SessionStore
from eidos_runtime.git import WorktreeManager
from eidos_runtime.model.client import ModelResponse, ScriptedModel
from eidos_runtime.protocol.methods import SessionCreateRequestDto
from eidos_runtime.protocol.project_workspaces import ProjectCreateFoldersRequest, ProjectRootInput
from eidos_runtime.runtime.engine import RuntimeEngine


def repo(path: Path) -> Path:
    path.mkdir()
    (path / "version.txt").write_text("v1")
    for args in (["init", "-q", "-b", "main"], ["add", "version.txt"],
                 ["-c", "user.name=Lab", "-c", "user.email=lab@example.invalid",
                  "commit", "-qm", "v1"]):
        subprocess.run(["git", *args], check=True, cwd=path, capture_output=True)
    return path


def probe(root: Path) -> dict:
    api = repo(root / "api")
    web = repo(root / "web")
    store = SessionStore(root / "state")
    store.initialize()
    try:
        managed = root / "trees"
        manager = WorktreeManager(store.database, managed_root=managed)
        projects = ProjectApplication(manager.repository, create_project=manager.create_project)
        sessions = SessionApplication(store, scan_text=lambda value: value, worktree_manager=manager)
        project = projects.create_folders(ProjectCreateFoldersRequest(
            operationId=str(uuid4()), name="Two repositories", primaryRootId="api",
            roots=[ProjectRootInput(id="api", path=str(api)), ProjectRootInput(id="web", path=str(web))],
        ))
        session = sessions.create(SessionCreateRequestDto(projectId=project.id, executionMode="worktree")).root
        identity = store.workspace_for_session(session["id"])
        primary = identity.path.resolve(strict=True)
        secondary = identity.additional_roots[0].path.resolve(strict=True)
        if not primary.is_relative_to(managed) or secondary != web or primary == api:
            raise RuntimeError("Unexpected mapping. Refusing to edit or restore.")
        run, _ = store.create_run(session["id"], "检查两个目录。")
        retention = WorktreeRetentionService(store.database, manager)
        checkpoints = CheckpointApplication(store.database, manager, retention.snapshot_service)
        checkpoint = checkpoints.capture_run_checkpoint(run["id"])
        if checkpoint is None:
            raise RuntimeError("No checkpoint was recorded.")

        def files():
            return {key: (path / "version.txt").read_text()
                    for key, path in (("original_api", api), ("managed_api", primary), ("web", web))}

        result = {"mapping": {entry["id"]: bool(entry.get("shared")) for entry in session["roots"]},
                  "before": files()}
        (primary / "version.txt").write_text("v2")
        (secondary / "version.txt").write_text("v2")
        result["changed"] = files()
        try:
            checkpoints.rewind_checkpoint(session["id"], checkpoint.id)
        except ApplicationError as err:
            result["activeRewind"] = err.code
        else:
            raise AssertionError("An active Run should have blocked rewind.")
        model = ScriptedModel([ModelResponse(text="检查结束。")])
        RuntimeEngine(store, model, lambda _: None).run(run["id"], threading.Event())
        result["run"] = store.read_run(run["id"])["status"]
        checkpoints.rewind_checkpoint(session["id"], checkpoint.id)
        result["rewound"] = files()
        return result
    finally:
        store.close()


if __name__ == "__main__":
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            del os.environ[name]
    os.environ.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    with TemporaryDirectory(prefix="eidos-roots-") as folder:
        print(json.dumps(probe(Path(folder).resolve()), indent=2))
