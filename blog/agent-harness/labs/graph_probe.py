"""A local LangGraph interrupt/resume experiment. No model or external calls.

Dependencies: langgraph==1.3.5, langgraph-checkpoint==4.4.1.
The list deliberately lives outside graph state so repeated calls are observable.
"""
from __future__ import annotations

from importlib.metadata import version
import json
import os
from typing import TypedDict

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGCHAIN_TRACING"] = "false"

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class State(TypedDict, total=False):
    task: str
    prepared: bool
    approved: bool


def trial(shape: str, decision: bool) -> dict:
    observations: list[str] = []

    def count(state: State):
        observations.append(state["task"])
        return {"prepared": True}

    def ask(_state: State):
        return {"approved": interrupt("continue?")}

    def combined(state: State):
        return {**count(state), **ask(state)}

    def after(state: State):
        reply = ask(state)
        if reply["approved"]:
            return {**reply, **count(state)}
        return reply

    builder = StateGraph(State)
    if shape == "separate":
        builder.add_node("prepare", count)
        builder.add_node("confirm", ask)
        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "confirm")
    else:
        builder.add_node("confirm", combined if shape == "same" else after)
        builder.add_edge(START, "confirm")
    builder.add_edge("confirm", END)
    app = builder.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "local-probe"}}
    first = app.invoke({"task": "token"}, config, durability="sync")
    assert len(first["__interrupt__"]) == 1
    first_count = len(observations)
    final = app.invoke(Command(resume=decision), config, durability="sync")
    assert final["approved"] is decision
    return {"shape": shape, "approve": decision, "callsAtPause": first_count,
            "callsAfterResume": len(observations)}


if __name__ == "__main__":
    print(json.dumps({
        "langgraph": version("langgraph"), "checkpoint": version("langgraph-checkpoint"),
        "cases": [trial(shape, decision) for shape in ("same", "separate", "after")
                  for decision in (True, False)],
    }, indent=2))
