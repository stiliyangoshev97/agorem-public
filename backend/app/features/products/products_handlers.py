"""Pluggable product handlers: slug -> (input model + an async runner). Adding a runnable product = a
registry entry (+ optional agent graph + migration seed). Handlers are pure functions of input (+ Claude);
no DB, no cross-user state. A handler raises HandlerError (or any exception) on failure; the service marks
the run failed and the charge STANDS (no-auto-refund drain-protection, 0.97.0), never crediting back.

HANDLERS is the registry seam, empty by design: no product is currently wired into the generic run path
(AI Agreements runs through its own feature/page, not this map). The next runnable product registers its
(input_model, runner) here; until then the service returns a clean "cannot be run right now" 404 for any
slug without a handler.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


class HandlerError(Exception):
    """A product handler could not produce a valid result; the run is marked failed and the charge stands
    (no auto-refund, 0.97.0)."""


@dataclass(frozen=True)
class ProductHandler:
    input_model: type[BaseModel]
    run: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]  # (validated_input) -> output


HANDLERS: dict[str, ProductHandler] = {}
