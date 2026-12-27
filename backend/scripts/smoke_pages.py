"""Smoke test for the pages feature: GET /api/site/config. PASS/FAIL, exits 1 on failure.

Run from backend/: .venv/bin/python -m scripts.smoke_pages
In-process (httpx ASGITransport); reads app_settings from the local DB (DATABASE_URL must point at it).
"""

from __future__ import annotations

import asyncio
import sys

import httpx

from app.main import app

_failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f': {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


async def run() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/site/config")
        check("site config: 200", r.status_code == 200, str(r.status_code))
        body = r.json() if r.status_code == 200 else {}
        check(
            "site config: is_operator is a bool",
            isinstance(body.get("is_operator"), bool),
            str(body),
        )
        check(
            "site config: announcement + maintenance present",
            isinstance(body.get("announcement"), dict) and isinstance(body.get("maintenance"), dict),
            str(body),
        )
        social = body.get("social")
        check(
            "site config: social present (facebook/x/linkedin keys)",
            isinstance(social, dict) and {"facebook", "x", "linkedin"} <= set(social),
            str(body),
        )
        check(
            "site config: the operator-only llm guard never leaks publicly",
            "llm" not in body,
            str(body),
        )


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL pages CHECKS PASSED")


if __name__ == "__main__":
    main()
