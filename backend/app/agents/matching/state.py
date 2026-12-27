"""State for the product-matcher graph. TypedDict(total=False); every field a node uses is declared.

Inputs (`topics`: the seven prose understandings; `catalogue`: the live products as {slug, tags}) are
injected by the matching service; the single output (`matches`) is the validated list of product slugs
the business fits. No DB here; the service pre-loads the picture + the catalogue.
"""

from __future__ import annotations

from typing import Any, TypedDict


class MatchState(TypedDict, total=False):
    topics: dict[str, Any]            # shared_memory["topics"]: the seven prose understandings
    catalogue: list[dict[str, Any]]   # live products: [{"slug": str, "tags": list[str]}]
    matches: list[str]                # the validated slugs the business fits (the only output)
