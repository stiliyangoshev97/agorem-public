"""Sentry never leaves with a credential, and the dangerous defaults stay off.

The Sentry Python defaults would ship this app's secrets: `include_local_variables=True` puts the raw
request and body into every stack frame, `max_request_body_size='medium'` attaches request bodies, and
the bearer credentials in `/ask/<token>` and `/sign/<token>` ride in `request.url`. The end-to-end proof
(a real crash through a capturing transport) lives in `scripts/verify_sentry_backend.py`, which needs its
own process because `sentry_sdk.init` mutates global state. These tests pin the two halves that can be
checked without an init: the URL/event scrubber, and the exact config values a careless edit could flip.
"""

from __future__ import annotations

from app.core.observability import _scrub_event, _scrub_url, build_init_kwargs


class TestScrubUrl:
    def test_redacts_knowledge_assistant_room_token(self):
        assert _scrub_url("https://api.example.com/api/knowledge-assistant/ask/SECRETTOKEN") == (
            "https://api.example.com/api/knowledge-assistant/ask/[redacted]"
        )

    def test_redacts_signing_token(self):
        assert _scrub_url("https://api.example.com/api/agreements/sign/SECRETTOKEN") == (
            "https://api.example.com/api/agreements/sign/[redacted]"
        )

    def test_keeps_the_unlock_suffix_after_the_token(self):
        assert _scrub_url("/api/knowledge-assistant/ask/SECRETTOKEN/unlock") == (
            "/api/knowledge-assistant/ask/[redacted]/unlock"
        )

    def test_drops_query_and_hash(self):
        assert _scrub_url("/api/agreements/sign/SECRET?t=SECRETQUERY#frag") == "/api/agreements/sign/[redacted]"

    def test_leaves_a_templated_placeholder_alone_so_grouping_survives(self):
        # The FastAPI integration names the transaction with the template; it is not a real value.
        assert _scrub_url("/api/knowledge-assistant/ask/{token}") == "/api/knowledge-assistant/ask/{token}"

    def test_a_url_without_a_credential_is_untouched(self):
        assert _scrub_url("/api/health") == "/api/health"

    def test_non_string_is_returned_as_is(self):
        assert _scrub_url(None) is None


class TestScrubEvent:
    def test_scrubs_request_url_and_drops_query_string(self):
        event = {
            "request": {
                "url": "https://api.example.com/api/knowledge-assistant/ask/SECRETTOKEN",
                "query_string": "t=SECRETQUERY",
            }
        }
        out = _scrub_event(event, {})
        assert out["request"]["url"].endswith("/ask/[redacted]")
        assert "query_string" not in out["request"]
        assert "SECRETTOKEN" not in str(out)
        assert "SECRETQUERY" not in str(out)

    def test_scrubs_breadcrumb_urls(self):
        event = {
            "breadcrumbs": {
                "values": [{"data": {"url": "/api/agreements/sign/SECRETTOKEN", "http.url": "/ask/SECRET2"}}]
            }
        }
        out = _scrub_event(event, {})
        assert "SECRETTOKEN" not in str(out)
        assert "SECRET2" not in str(out)

    def test_scrubs_span_description_and_url_data(self):
        event = {
            "spans": [
                {
                    "description": "GET /api/knowledge-assistant/ask/SECRETTOKEN",
                    "data": {"http.url": "https://x/api/agreements/sign/SECRET2"},
                }
            ]
        }
        out = _scrub_event(event, {})
        assert "SECRETTOKEN" not in str(out)
        assert "SECRET2" not in str(out)

    def test_an_event_with_nothing_sensitive_survives(self):
        event = {"request": {"url": "/api/health"}, "level": "error"}
        assert _scrub_event(event, {})["request"]["url"] == "/api/health"


class TestInitKwargs:
    """The config values that keep secrets out. Any flip here is a regression a reviewer must justify."""

    def setup_method(self):
        self.kwargs = build_init_kwargs("https://x@o1.ingest.de.sentry.io/1")

    def test_pii_is_off(self):
        assert self.kwargs["send_default_pii"] is False

    def test_frame_locals_are_off(self):
        # The single biggest leak: locals carry the request object, the body, the room token.
        assert self.kwargs["include_local_variables"] is False

    def test_request_bodies_are_never_captured(self):
        assert self.kwargs["max_request_body_size"] == "never"

    def test_the_scrubber_runs_on_errors_and_transactions(self):
        assert self.kwargs["before_send"] is _scrub_event
        assert self.kwargs["before_send_transaction"] is _scrub_event

    def test_integrations_are_an_allowlist_so_the_ai_ones_can_never_arm(self):
        # Auto-enabling OFF means Anthropic/OpenAI/LangChain/LangGraph never activate; the explicit list
        # holds only the web/DB/HTTP integrations whose libraries the app already imports at boot.
        assert self.kwargs["auto_enabling_integrations"] is False
        names = {type(i).__name__ for i in self.kwargs["integrations"]}
        assert names == {
            "StarletteIntegration",
            "FastApiIntegration",
            "SqlalchemyIntegration",
            "AsyncPGIntegration",
            "HttpxIntegration",
        }

    def test_the_ai_integration_modules_are_never_imported(self):
        # The memory half of the allowlist call: merely importing these sentry modules drags the OpenAI
        # SDK and langchain into memory at boot (~35 MB the app loads lazily). Nothing in the app or this
        # suite imports them, so their absence here proves the config keeps them out.
        import sys

        for module in (
            "sentry_sdk.integrations.anthropic",
            "sentry_sdk.integrations.openai",
            "sentry_sdk.integrations.langchain",
            "sentry_sdk.integrations.langgraph",
        ):
            assert module not in sys.modules, f"{module} was imported; the boot memory tax is back"
