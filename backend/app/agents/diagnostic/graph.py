"""Compiled diagnostic graph (singleton at import). One graph over the shared state + pure nodes.

`interview_graph` runs one autonomous Interviewer turn per visitor answer (the human-in-the-loop is the
loop). There is no report graph anymore: once the interview completes, the service runs the matcher and
assembles the report deterministically from the matched products (see the matching feature + nodes).
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.diagnostic import nodes
from app.agents.diagnostic.state import DiagnosticState


def _build_interview_graph():
    graph = StateGraph(DiagnosticState)
    graph.add_node("interview_turn", nodes.interview_turn)
    graph.add_edge(START, "interview_turn")
    graph.add_edge("interview_turn", END)
    return graph.compile()


# Compiled once per process.
interview_graph = _build_interview_graph()
