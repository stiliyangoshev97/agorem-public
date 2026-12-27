"""Shared graph state for contract_review. TypedDict(total=False): nodes return partial updates.

No DB here; the service pre-loads the document text and invokes the compiled graph. The document text is
already sanitised + length-capped + delimiter-fenced by the service before it enters any prompt.
"""

from __future__ import annotations

from typing import Any, TypedDict


class ContractReviewState(TypedDict, total=False):
    document_text: str          # the sanitised, capped, brought-in contract text (upload-extracted or pasted)

    # extractor outputs
    detected_type: str
    extracted: list[dict[str, Any]]   # [{component, clause_excerpt, excerpt_location}]

    # evaluator outputs (raw, pre-verification)
    components_raw: list[dict[str, Any]]

    # verifier outputs (grounded + closed-set coerced)
    components: list[dict[str, Any]]

    # score node outputs (deterministic code)
    balance_score: int | None        # 0-100, OPERATOR-ONLY (never serialised to a client)
    overall_band: str
    axes: list[dict[str, Any]]

    # writer outputs
    headline: str
    plain_summary: str

    # the assembled, client-facing display schema (what the service persists + returns)
    result: dict[str, Any]

    error: str
