"""The compiled invoice_extract graph (singleton at import).

    extract ─▶ END

One pure node reads ONE document with Claude vision and returns its candidate row (or a `failed`
sentinel). The service invokes this graph once per document via `ainvoke`; it never touches the node. A
single-node graph keeps the product on the same LangGraph seam as the other agents, so a future second
step (e.g. a line-item splitter) is an added node, not a rewrite.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents.invoice_extract import nodes
from app.agents.invoice_extract.state import InvoiceExtractState


def _build_graph():
    graph = StateGraph(InvoiceExtractState)
    graph.add_node("extract", nodes.extract)
    graph.add_edge(START, "extract")
    graph.add_edge("extract", END)
    return graph.compile()


invoice_extract_graph = _build_graph()
