"""Smoke test for the Info feature: the open, no-email clickable Q&A. Offline, PASS/FAIL, exits 1.

Run from backend/ AFTER `alembic upgrade head`: .venv/bin/python -m scripts.smoke_info
The Q&A needs no AI. (The scoped RAG chatbot + its OpenAI-embedding corpus were removed; Agorem is
Anthropic-only.)
"""

from __future__ import annotations

import asyncio
import sys

import httpx

from app.core.rate_limit import limiter
from app.main import app

_failures: list[str] = []
_BANNED = ("—", "–", "―", "--")  # em, en, bar, double hyphen


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f' - {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


def _no_banned(text: str) -> bool:
    return not any(b in (text or "") for b in _BANNED)


async def run() -> None:
    limiter.enabled = False
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # ── questions ──
        r = await client.get("/api/info/questions")
        check("GET questions -> 200", r.status_code == 200, str(r.status_code))
        en = r.json().get("questions", []) if r.status_code == 200 else []
        check("returns curated questions", len(en) >= 5, str(len(en)))
        slugs = [q["slug"] for q in en]
        check("includes the core questions", {"what-is-agorem", "how-it-works", "what-does-it-cost", "who-is-behind"} <= set(slugs), str(slugs))
        check("ordered (what-is-agorem first)", slugs and slugs[0] == "what-is-agorem", str(slugs[:2]))
        check("every question has question + answer_md", all(q.get("question") and q.get("answer_md") for q in en))
        check("every answer is dash-free", all(_no_banned(q["answer_md"]) and _no_banned(q["question"]) for q in en))

        contact = next((q for q in en if q["slug"] == "how-to-contact"), {})
        check("FAQ has a contact entry", bool(contact), str(slugs))
        check("contact answer carries contact@agorem.app", "contact@agorem.app" in contact.get("answer_md", ""), contact.get("answer_md", "")[:80])

        cost = next((q for q in en if q["slug"] == "what-does-it-cost"), {})
        answer = cost.get("answer_md", "")
        # The clickable FAQ is operator content: since the pivot, the cost answer states the model + the
        # public subscription price.
        check("cost answer states the model (credits + subscription)", "credit" in answer.lower() and "subscription" in answer.lower(), answer[:80])
        check("cost answer states the public price", "9.99" in answer, answer[:80])
        check("cost answer is product-company (no studio language)", not any(w in answer.lower() for w in ("custom", "a build", "scoped")), answer[:80])


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL info CHECKS PASSED")


if __name__ == "__main__":
    main()
