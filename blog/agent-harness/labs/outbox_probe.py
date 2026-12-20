"""Simulate lost sender acknowledgement after a title notification is observed."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from eidos_runtime.db.storage import SessionStore
from eidos_runtime.runtime.events import RuntimeEvents


class LostAcknowledgement(RuntimeError):
    pass


def probe(fail: bool) -> dict:
    with TemporaryDirectory(prefix="eidos-outbox-") as temp:
        root = Path(temp).resolve()
        workspace = root / "workspace"
        workspace.mkdir()
        seen = []

        def receive(message):
            if message["method"] == "session/titleUpdated":
                params = message["params"]
                seen.append({"title": params["title"], "hasEventId": "eventId" in params})

        store = SessionStore(root / "state")
        store.initialize()
        try:
            session = store.create_session(str(workspace))
            store.begin_title_generation_committed(session["id"])
            mutation = store.finish_title_generation_committed(session["id"], "one-title")
            event_ids = [e["eventId"] for e in mutation.events
                         if e["eventType"] == "session.title_updated"]
            assert len(event_ids) == 1
            mark = store.mark_outbox_delivered

            def intercept(event_id):
                if fail and event_id == event_ids[0]:
                    assert len(seen) == 1  # Notification already returned normally.
                    raise LostAcknowledgement
                mark(event_id)

            with patch.object(store, "mark_outbox_delivered", intercept):
                try:
                    RuntimeEvents(receive, store=store).deliver_pending()
                except LostAcknowledgement:
                    assert fail
            pending = store.pending_outbox_count()
            before = len(seen)
        finally:
            store.close()

        store = SessionStore(root / "state")
        store.initialize()
        try:
            RuntimeEvents(receive, store=store).deliver_pending()
            stored = store.database.connection().execute(
                "SELECT count(*) FROM events WHERE event_type='session.title_updated'"
            ).fetchone()[0]
            return {
                "fault": fail, "storedTitleEvents": stored, "beforeRestart": before,
                "pendingBeforeRestart": pending, "observations": seen,
                "pendingAfterRetry": store.pending_outbox_count(),
            }
        finally:
            store.close()


if __name__ == "__main__":
    print(json.dumps([probe(False), probe(True)], indent=2))
