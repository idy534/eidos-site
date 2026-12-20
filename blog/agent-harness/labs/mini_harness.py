"""One disposable job, one fixed file, one process. Python 3.11+, stdlib only.

This is a teaching example, not Eidos. It runs trusted callbacks, not arbitrary
model code. It has no production sandbox, worker concurrency or network calls.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Action:
    tool: str
    value: str = ""
    key: str = ""   # Logical operation ID for a write, scoped to this job.


class PowerCut(Exception):
    """Stop the exercise at a known boundary; no real process is killed."""


class Lab:
    def __init__(self):
        self.temp = TemporaryDirectory(prefix="harness-lesson-")
        self.root = Path(self.temp.name)
        self.target = self.root / "answer.txt"
        self.db = self.connect()
        self.db.executescript("""
            CREATE TABLE job(status TEXT, claim TEXT, accepted INTEGER);
            INSERT INTO job VALUES ('running', NULL, NULL);
            CREATE TABLE calls(id TEXT PRIMARY KEY, value TEXT, phase TEXT);
            CREATE TABLE events(seq INTEGER PRIMARY KEY, note TEXT);
        """)

    def connect(self):
        return sqlite3.connect(self.root / "state.sqlite")

    def close(self):
        self.db.close()
        self.temp.cleanup()

    def note(self, message):
        self.db.execute("INSERT INTO events(note) VALUES (?)", (message,))

    def snapshot(self):
        status, claim, accepted = self.db.execute("SELECT * FROM job").fetchone()
        return {
            "status": status,
            "claim": claim,
            "accepted": None if accepted is None else bool(accepted),
            "calls": dict(self.db.execute("SELECT id, phase FROM calls ORDER BY id")),
            "observations": [r[0] for r in self.db.execute("SELECT note FROM events ORDER BY seq")],
        }

    def end(self, status, claim=None):
        # This exercise defines one acceptance rule, independent of model text.
        accepted = None
        if status == "succeeded":
            accepted = self.target.is_file() and self.target.read_bytes() == b"42"
        with self.db:
            changed = self.db.execute(
                "UPDATE job SET status=?, claim=?, accepted=? WHERE status='running'",
                (status, claim, accepted),
            )
            if changed.rowcount:
                self.note(status)
        return self.snapshot()

    def reopen(self):
        self.db.close()
        self.db = self.connect()
        with self.db:
            pending = self.db.execute("UPDATE calls SET phase='unknown' WHERE phase='intent'")
            if pending.rowcount:
                self.db.execute("UPDATE job SET status='interrupted' WHERE status='running'")
                self.note("inspect before taking any further action")
        return self.snapshot()

    def run(self, model, approve, *, cut=None, budget=5):
        if "intent" in self.snapshot()["calls"].values():
            return self.reopen()
        for _ in range(budget):
            state = self.snapshot()
            if state["status"] != "running":
                return state
            action = model(tuple(state["observations"]))
            if self.snapshot()["status"] != "running":   # Discard a late reply.
                return self.snapshot()
            if not isinstance(action, Action) or not isinstance(action.value, str):
                return self.end("invalid")
            if action.tool == "finish" and not action.key:
                return self.end("succeeded", action.value)
            if action.tool == "read" and not action.value and not action.key:
                text = self.target.read_text() if self.target.is_file() else "<missing>"
                with self.db:
                    self.note("read " + text)
                continue
            if (action.tool != "write" or not isinstance(action.key, str)
                    or not action.key.strip() or len(action.key) > 64
                    or action.value not in {"42", "24", "142"}):
                return self.end("invalid")
            old = self.db.execute("SELECT value, phase FROM calls WHERE id=?",
                                  (action.key,)).fetchone()
            if old:
                if old != (action.value, "written"):
                    return self.end("conflict")
                with self.db:
                    self.note("reused " + action.key)
                continue
            permitted = approve(action)
            if self.snapshot()["status"] != "running":
                return self.snapshot()
            if permitted is not True:
                return self.end("denied")
            with self.db:
                self.db.execute("INSERT INTO calls VALUES (?, ?, 'intent')",
                                (action.key, action.value))
                self.note("intent " + action.key)
            if cut == "before":
                raise PowerCut
            self.target.write_bytes(action.value.encode())
            if cut == "after":
                raise PowerCut
            if self.target.read_bytes() != action.value.encode():
                return self.reopen()
            with self.db:
                self.db.execute("UPDATE calls SET phase='written' WHERE id=?", (action.key,))
                self.note("wrote " + action.key)
        return self.end("budget_exhausted")


def scripted(*actions):
    queue = iter(actions)
    return lambda _observations: next(queue)


def demo():
    examples = {}
    for case in ("correct", "incorrect", "rejected", "before", "after"):
        lab = Lab()
        try:
            proposal = Action("write", "24" if case == "incorrect" else "42", "w1")
            model = scripted(proposal, Action("read"), Action("finish", "done"))
            try:
                result = lab.run(model, lambda _: case != "rejected", cut=case)
            except PowerCut:
                result = lab.reopen()
            result["disk"] = lab.target.read_text() if lab.target.is_file() else None
            examples[case] = result
        finally:
            lab.close()
    return examples


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
