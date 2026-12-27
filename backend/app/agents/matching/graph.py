"""Compiled product-matcher graph (singleton at import).

    match ─▶ END

One node: it reads {topics, catalogue} and returns {matches: [slug, ...]} (validated against the
catalogue, with an internal deterministic keyword fallback). The matching service invokes it with the
business picture + the live catalogue and reads result["matches"]; it never touches node internals.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.matching import nodes
from app.agents.matching.state import MatchState


def _build_graph():
    graph = StateGraph(MatchState)
    graph.add_node("match", nodes.match)
    graph.add_edge(START, "match")
    graph.add_edge("match", END)
    return graph.compile()


# Compiled once per process.
matcher_graph = _build_graph()
