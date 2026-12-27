"""The compiled contract_review graph (singleton at import).

    extract ─▶ (route) ─▶ decline ─▶ END
                  └─────▶ evaluate ─▶ verify ─▶ score ─▶ write ─▶ END

The route declines a non-contract before any component runs (the product biases toward an honest decline
over a confident wrong review). The service invokes this graph; it never touches nodes. A hard
model/parse failure raises ContractReviewError out of `ainvoke`, which the service marks `failed`; the
charge stands (the 0.97.0 no-auto-refund principle), reversible only by a manual operator grant.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.contract_review import nodes
from app.agents.contract_review.state import ContractReviewState


def _build_graph():
    graph = StateGraph(ContractReviewState)
    graph.add_node("extract", nodes.extract)
    graph.add_node("decline", nodes.decline)
    graph.add_node("evaluate", nodes.evaluate)
    graph.add_node("verify", nodes.verify)
    graph.add_node("score", nodes.score)
    graph.add_node("write", nodes.write)

    graph.add_edge(START, "extract")
    graph.add_conditional_edges(
        "extract", nodes.route_after_extract, {"decline": "decline", "evaluate": "evaluate"}
    )
    graph.add_edge("decline", END)
    graph.add_edge("evaluate", "verify")
    graph.add_edge("verify", "score")
    graph.add_edge("score", "write")
    graph.add_edge("write", END)
    return graph.compile()


contract_review_graph = _build_graph()
