"""Pydantic models for Matching.

Client-facing responses expose only the matched products' own approved copy (title, one-liner, cost),
never any internal field. The product-tag catalogue the matcher reads is built in the service from the
live products; there is no controlled vocabulary to clamp anymore.
"""

from __future__ import annotations

from pydantic import BaseModel


class MatchedProduct(BaseModel):
    slug: str
    title: str
    what: str
    cost_credits: int


class AccountMatchesResponse(BaseModel):
    products: list[MatchedProduct]
    # False only for an owner who has never run a diagnostic; the frontend uses it to show an
    # invitation instead of the misleading "nothing fits yet" line. True whenever products is non-empty.
    has_diagnostic: bool = False
