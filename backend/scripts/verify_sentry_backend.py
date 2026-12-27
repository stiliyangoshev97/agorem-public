"""@fileoverview Falsifiable proof that a crash on a token-bearing request leaks nothing to Sentry.

The Sentry Python defaults are dangerous for this app: `include_local_variables=True` puts the raw
request, the body, and the room token into every stack frame; `max_request_body_size='medium'` attaches
request bodies; and the URL path carries bearer credentials (`/ask/<token>`, `/sign/<token>`). This
runs the REAL config from `app.core.observability` (via `build_init_kwargs`, so it cannot drift from
production) against a real FastAPI crash, captures the exact envelope the transport would send, and
asserts every secret is absent.

    python scripts/verify_sentry_backend.py            # hardened config, MUST be clean (exit 0)
    python scripts/verify_sentry_backend.py --falsify  # Sentry defaults, MUST leak (proves the test bites)

The two runs are separate processes on purpose: `sentry_sdk.init` mutates global state (the Starlette
patch, the frame-locals machinery), so one init per process is the only honest way to compare.
"""

from __future__ import annotations

import json
import os
import sys

# The DSN must be present before the app settings are read; both host and key are placeholders, and
# the capturing transport below means nothing ever leaves this process.
PROBE_DSN = "https://probe0000000000000000000000000000@o0000000000000000.ingest.de.sentry.io/1"
os.environ.setdefault("SENTRY_DSN", PROBE_DSN)

import sentry_sdk  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from sentry_sdk.transport import Transport  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from app.core.observability import build_init_kwargs  # noqa: E402

FALSIFY = "--falsify" in sys.argv

# Secrets assembled at runtime so they are never source literals: `include_source_context` captures the
# lines of THIS file around a frame, and a literal here would show up as a false leak that says nothing
# about whether the runtime request data escaped.
ROOM_TOKEN = "SECRET" + "ROOMTOKEN" + "123"
QUERY = "SECRET" + "QUERY" + "456"
BEARER = "SECRET" + "BEARER" + "789"
COOKIE = "SECRET" + "COOKIE" + "000"
BODY = "UNLIMITED " + "LIABILITY CLAUSE"

_envelopes: list[object] = []


class _Capturing(Transport):
    """Stores what would be sent instead of sending it. A payload reaching here proves it left the SDK."""

    def __init__(self) -> None:  # noqa: D401 - deliberately skips Transport.__init__ (no DSN parse)
        pass

    def capture_envelope(self, envelope) -> None:
        for item in envelope.items:
            _envelopes.append(item.payload.json if item.payload.json is not None else str(item.payload.get_bytes()))

    def flush(self, *args, **kwargs) -> None:
        pass

    def kill(self) -> None:
        pass


def _init() -> None:
    if FALSIFY:
        # Sentry's own defaults, no scrubber: the leak the real config exists to prevent.
        sentry_sdk.init(dsn=PROBE_DSN, transport=_Capturing(), traces_sample_rate=0.0)
    else:
        kwargs = build_init_kwargs(PROBE_DSN)
        kwargs["transport"] = _Capturing()
        sentry_sdk.init(**kwargs)


def _build_app() -> FastAPI:
    app = FastAPI()

    @app.post("/api/knowledge-assistant/ask/{token}")
    async def ask(token: str, request: Request):  # noqa: ANN202 - a probe route
        _body = await request.body()  # a local that the defaults would capture
        raise RuntimeError("boom in the ask route")

    return app


def main() -> int:
    _init()
    client = sentry_sdk.get_client()

    ai_active = [
        name
        for name in (type(i).__name__ for i in client.integrations.values())
        if any(w in name.lower() for w in ("anthropic", "openai", "langchain", "langgraph"))
    ]

    TestClient(_build_app(), raise_server_exceptions=False).post(
        f"/api/knowledge-assistant/ask/{ROOM_TOKEN}?t={QUERY}",
        headers={"authorization": f"Bearer {BEARER}", "cookie": f"sid={COOKIE}"},
        content=BODY.encode(),
    )
    sentry_sdk.flush()

    blob = json.dumps(_envelopes)
    secrets = {
        "room token (bearer credential)": ROOM_TOKEN,
        "query string": QUERY,
        "bearer header": BEARER,
        "cookie": COOKIE,
        "request body (contract text)": BODY,
    }
    leaked = [label for label, value in secrets.items() if value in blob]

    print(f"mode            : {'FALSIFY (Sentry defaults)' if FALSIFY else 'REAL config'}")
    print(f"envelopes seen  : {len(_envelopes)}")
    print(f"AI integrations : {ai_active or 'none active'}")
    for label, value in secrets.items():
        print(f"  {'LEAK' if value in blob else 'ok  '}  {label}")

    if FALSIFY:
        ok = len(leaked) > 0
        print("\nfalsify expects leaks:", "PASS (the test bites)" if ok else "FAIL (harness proves nothing)")
        return 0 if ok else 1

    failures = []
    if leaked:
        failures.append(f"{len(leaked)} secret(s) reached the envelope: {', '.join(leaked)}")
    if not _envelopes:
        failures.append("no envelope was captured, so nothing was actually asserted")
    if ai_active:
        failures.append(f"AI integrations still active (would capture prompts): {', '.join(ai_active)}")

    if failures:
        print("\nFAIL")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nall checks passed: the crash reported, and no credential, body, header, or prompt integration leaked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
