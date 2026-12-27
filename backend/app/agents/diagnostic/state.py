"""Shared graph state for the diagnostic: the single evolving picture of the business.

`shared_memory` and `covered_topics` are persisted verbatim as JSONB on the session, so the same
object the agents reason over is what Stiliyan reads later. State is a TypedDict(total=False):
nodes return partial updates that LangGraph merges. No DB lives in the state or the nodes.
"""

from __future__ import annotations

from typing import Any, TypedDict

# The seven-topic backbone. Fixed in code; changing it is a BRD change (SPEC: The Diagnostic).
TOPIC_KEYS: tuple[str, ...] = (
    "business",
    "repetitive_work",
    "who_and_hours",
    "process_steps",
    "tools",
    "info_location",
    "value_of_solving",
)

# Safety backstop so the interview can never loop forever; the agent normally finishes on coverage.
MAX_INTERVIEW_TURNS = 14


class DiagnosticState(TypedDict, total=False):
    """Everything the Interviewer reads and writes. Persisted fields: shared_memory, covered_topics.

    There is no Evaluator/Writer/verdict anymore: once the interview completes, the service runs the
    matcher and assembles the report deterministically (see the matching feature), so the only graph
    here is the interview.
    """

    # The shared, evolving business picture: {"topics": {topic_key: understanding}, "notes": str}.
    shared_memory: dict[str, Any]
    # Which of the seven topics are sufficiently covered: {topic_key: bool}.
    covered_topics: dict[str, bool]
    # The conversation so far: [{"role": "interviewer" | "visitor", "content": str}].
    transcript: list[dict[str, str]]
    latest_answer: str
    turn_count: int
    # Returning-visitor continuity: a compact, sanitised summary of this identity's recent diagnostics,
    # built by the service and injected into the initial state (signed-in interviews). Declared here so
    # LangGraph keeps it (it drops keys not in the TypedDict).
    prior_context: str

    # Interviewer outputs.
    next_question: str
    question_key: str | None
    interview_complete: bool
    # True when the latest answer was genuinely unintelligible (gibberish): the service holds the same
    # question and counts a strike (0.137.0). False on the opening turn and on any sensible answer.
    answer_unclear: bool

    # Internal (graceful degradation; never surfaced raw).
    error: str


def empty_memory() -> dict[str, Any]:
    """A fresh shared memory: an empty per-topic picture plus a free-notes slot."""
    return {"topics": {}, "notes": ""}


def empty_covered() -> dict[str, bool]:
    return {key: False for key in TOPIC_KEYS}


def uncovered_topics(covered: dict[str, bool]) -> list[str]:
    """Topic keys not yet satisfied, in backbone order."""
    return [key for key in TOPIC_KEYS if not covered.get(key)]


def all_covered(covered: dict[str, bool]) -> bool:
    return all(covered.get(key) for key in TOPIC_KEYS)
