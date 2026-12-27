"""The sign limits are the operator's, and a schema rejection never speaks Pydantic to a signer.

A signer placed 27 signature marks on a contract and the submit came back with "List should have at most 20
items after validation, not 27". Two faults met there:

1. The signing UI enforced no cap at all, so it let him build a document the server would always refuse. The
   real limit is `aiagreements_placements_max` (10). He was never told, and the submit was the first he heard.
2. FastAPI's default 422 body is a list of Pydantic errors, and the SPA renders the first `msg` verbatim
   (`shared/api/client.ts`). Any request that reached the schema layer spoke Pydantic to the user.

Above 20 the schema backstop fired before the service, so the service's own plain "Too many signature marks."
never ran. Note the old backstop (20) was still ABOVE the operator cap (10), so an invariant test on that
relation would NOT have caught this bug; it is pinned below as hygiene, not as the cause. A literal beside a
tunable setting is the drift trap regardless: an operator raising `aiagreements_placements_max` past 20 would
have found the schema silently refusing.
"""

from __future__ import annotations

import pytest

from app.core.exceptions import ValidationException
from app.features.ai_agreements.ai_agreements_schemas import (
    ANNOTATIONS_BACKSTOP,
    PLACEMENTS_BACKSTOP,
    Placement,
    SignRequest,
)
from app.features.ai_agreements.ai_agreements_service import (
    _DEFAULT_ANNOTATIONS_MAX,
    _DEFAULT_PLACEMENTS_MAX,
    AiAgreementsService,
)
from app.db.session import async_session_factory
from sqlalchemy import text
from tests.auth_helpers import make_client


async def _setting(key: str) -> float:
    async with async_session_factory() as session:
        value = await session.scalar(text("select value::text from app_settings where key = :k"), {"k": key})
        return float(str(value).strip('"'))


class TestBackstopsSitAboveTheOperatorCaps:
    """Hygiene, not the cause of the reported bug. The schema layer is a cheap abuse guard, not the
    user-facing limit. A backstop at or below the operator's cap silently caps the setting and steals the
    service's plain message."""

    async def test_placements_backstop_is_above_the_live_operator_cap(self):
        assert PLACEMENTS_BACKSTOP > await _setting("aiagreements_placements_max")

    async def test_annotations_backstop_is_above_the_live_operator_cap(self):
        assert ANNOTATIONS_BACKSTOP > await _setting("aiagreements_annotations_max")

    def test_backstops_are_above_the_code_defaults(self):
        """The defaults fire when an app_settings row is missing, so they are a cap too."""
        assert PLACEMENTS_BACKSTOP > _DEFAULT_PLACEMENTS_MAX
        assert ANNOTATIONS_BACKSTOP > _DEFAULT_ANNOTATIONS_MAX

    def test_the_backstop_still_rejects_an_abusive_payload(self):
        """Above the backstop the schema does refuse, cheaply, before any service work."""
        one = {"page": 0, "x": 0.1, "y": 0.1, "w": 0.1, "h": 0.1}
        with pytest.raises(Exception):
            SignRequest(
                signer_name="Marco Rossi",
                signature_png="data:image/png;base64,iVBORw0KGgo=",
                placements=[one] * (PLACEMENTS_BACKSTOP + 1),
            )


class TestTheServiceOwnsTheUserFacingLimit:
    """The reported payload, 27 placements against an operator cap of 10. It must now pass the schema and be
    refused by the SERVICE, which speaks plainly and carries a stable code the UI can map."""

    @staticmethod
    def _service(settings: dict):
        class _FakeRepo:
            async def get_setting(self, key: str):
                return settings.get(key)

        service = object.__new__(AiAgreementsService)
        service._repo = _FakeRepo()
        return service

    @staticmethod
    def _placements(count: int) -> list[Placement]:
        return [Placement(page=0, x=0.1, y=0.1, w=0.2, h=0.1) for _ in range(count)]

    def test_the_schema_accepts_the_reported_27(self):
        """Previously `max_length=20` refused this before the service ever ran, and FastAPI rendered the
        refusal in Pydantic's words."""
        assert len(SignRequest(
            signer_name="Marco Rossi",
            signature_png="data:image/png;base64,iVBORw0KGgo=",
            placements=[{"page": 0, "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1}] * 27,
        ).placements) == 27

    async def test_the_service_refuses_27_with_its_own_plain_message(self):
        service = self._service({"aiagreements_placements_max": 10, "aiagreements_placement_min": 0.01})
        with pytest.raises(ValidationException) as exc:
            await service._validate_placements(self._placements(27), page_count_bound=None)
        assert exc.value.code == "too_many_placements"
        assert exc.value.detail == "Too many signature marks."

    async def test_the_service_accepts_exactly_the_operator_cap(self):
        service = self._service({"aiagreements_placements_max": 10, "aiagreements_placement_min": 0.01})
        assert len(await service._validate_placements(self._placements(10), page_count_bound=None)) == 10

    async def test_raising_the_operator_cap_now_takes_effect(self):
        """The whole point of moving the backstop above the setting: 30 was unreachable while it was 20."""
        service = self._service({"aiagreements_placements_max": 30, "aiagreements_placement_min": 0.01})
        assert len(await service._validate_placements(self._placements(27), page_count_bound=None)) == 27


class TestNoPydanticMessageEverReachesTheClient:
    """The exact leak the signer saw. FastAPI's default 422 body is a list of Pydantic errors and the SPA
    renders the first `msg` verbatim (`shared/api/client.ts`)."""

    async def test_a_bad_body_returns_one_calm_line_and_a_stable_code(self):
        async with make_client() as client:
            response = await client.post("/api/auth/login/request", json={"email": 12345})
        assert response.status_code == 422
        body = response.json()
        assert body["error"] == "invalid_request"
        assert isinstance(body["detail"], str)

    async def test_the_body_never_carries_pydantic_wording_or_field_paths(self):
        async with make_client() as client:
            response = await client.post("/api/auth/login/request", json={"email": 12345})
        raw = response.text.lower()
        for leak in ("should have at most", "after validation", "value_error", "type_error", "loc", "ctx", "body"):
            assert leak not in raw, f"the 422 body leaks {leak!r}: {response.text}"

    async def test_the_body_never_echoes_the_submitted_value(self):
        """FastAPI's default body carries `input`, the value that failed. On a login form that is the email;
        on a sign request it would be the placement coordinates. It never belongs in an error response."""
        async with make_client() as client:
            response = await client.post("/api/auth/login/request", json={"email": "leaked-value-not-an-email"})
        assert response.status_code == 422, "the probe must actually fail validation, or it proves nothing"
        assert "leaked-value-not-an-email" not in response.text

    async def test_the_detail_is_on_voice(self):
        """No dash of any kind, no exclamation: the same gate every client-facing string passes."""
        async with make_client() as client:
            response = await client.post("/api/auth/login/request", json={"email": 12345})
        detail = response.json()["detail"]
        assert isinstance(detail, str), f"detail must be one line, not {type(detail).__name__}: {detail!r}"
        assert not any(ch in detail for ch in ("—", "–", "―", "!"))
        assert "--" not in detail
