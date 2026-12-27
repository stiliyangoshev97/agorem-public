"""Suggested questions follow the source base: seeded for the first source, cleared when the base empties.

The chips the public room offers are the visitor's first read of what the assistant knows. If they outlive
the sources that produced them, every chip resolves to "I do not have that information" and the room reads as
broken. So: the first source of an EMPTY base seeds them (one bundled Haiku call), removing the LAST source
clears them, and while any source remains the list stays owner-curated and is never auto-overwritten.

The embedder and the suggester are faked, so these run offline and free; the DB, the credit charge, the row
lock, and the settle path are all real.
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.db.models.product import Product
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.knowledge_assistant import knowledge_assistant_service as ka
from app.features.knowledge_assistant.constants import KNOWLEDGE_ASSISTANT_SLUG
from app.features.knowledge_assistant.knowledge_assistant_repository import KnowledgeAssistantRepository
from app.features.knowledge_assistant.knowledge_assistant_service import KnowledgeAssistantService
from tests.credits_helpers import grant, set_subscription_status

EMBED_DIM = 1536


class SuggesterSpy:
    """Counts every suggester call and echoes the sample it was given, so a test can prove both how many
    times the LLM ran and which content it ran on."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def __call__(self, sample_text: str, *, count: int) -> list[str]:
        self.calls.append(sample_text)
        topic = "airbnb" if "airbnb" in sample_text.lower() else "agorem"
        return [f"Question {i + 1} about {topic}" for i in range(count)]


@pytest.fixture
def fake_embed_and_suggest(monkeypatch):
    """Swap the two paid calls inside the embed path: OpenAI embeddings and the Haiku suggester."""

    async def fake_embed(texts, **_kwargs):
        return [[0.0] * (EMBED_DIM - 1) + [float(i + 1)] for i in range(len(texts))]

    async def fake_classify(_text: str) -> str:
        return "ok"

    spy = SuggesterSpy()
    monkeypatch.setattr(ka, "guarded_embed", fake_embed)
    monkeypatch.setattr(ka, "classify_source_text", fake_classify)
    monkeypatch.setattr(ka, "generate_suggested_questions", spy)
    return spy


@pytest_asyncio.fixture(autouse=True)
async def live_product():
    """`products` is a preserved seed table, so force the real catalogue row live for the test and put its
    original lifecycle back afterwards."""
    async with async_session_factory() as session:
        product = (await session.execute(select(Product).where(Product.slug == KNOWLEDGE_ASSISTANT_SLUG))).scalar_one()
        before = (product.status, product.is_active)
        product.status, product.is_active = "live", True
        await session.commit()
    yield
    async with async_session_factory() as session:
        product = (await session.execute(select(Product).where(Product.slug == KNOWLEDGE_ASSISTANT_SLUG))).scalar_one()
        product.status, product.is_active = before
        await session.commit()


async def _owner(make_user) -> User:
    uid = await make_user()
    await grant(uid, 500)
    await set_subscription_status(uid, "active")
    async with async_session_factory() as session:
        return await session.get(User, uid)


async def _service(session) -> KnowledgeAssistantService:
    return KnowledgeAssistantService(
        KnowledgeAssistantRepository(session),
        credits=CreditsService(CreditsRepository(session)),
    )


async def _add(user: User, text: str) -> None:
    async with async_session_factory() as session:
        svc = await _service(session)
        await svc.add_source(user=user, file=None, text=text)


async def _remove(user: User, source_id: str) -> None:
    async with async_session_factory() as session:
        svc = await _service(session)
        await svc.remove_source(user=user, source_id=source_id)


async def _questions(user: User) -> list[str]:
    async with async_session_factory() as session:
        repo = KnowledgeAssistantRepository(session)
        assistant = await repo.get_assistant_for_user(user.id, fresh=True)
        if assistant is None:  # no source ever added, so the row does not exist yet
            return []
        return [q["text"] for q in (assistant.suggested_questions or [])]


async def _source_ids(user: User) -> list[str]:
    async with async_session_factory() as session:
        repo = KnowledgeAssistantRepository(session)
        assistant = await repo.get_assistant_for_user(user.id, fresh=True)
        sources = await repo.list_sources(assistant.id)
        return [str(s.id) for s in sources]


AGOREM = "Agorem is a product company. Stiliyan Goshev founded it."
AIRBNB = "The host of this Airbnb is Anna. Check in is at three in the afternoon."


class TestSeeding:
    async def test_first_source_seeds_questions(self, make_user, fake_embed_and_suggest):
        user = await _owner(make_user)
        assert await _questions(user) == []
        await _add(user, AGOREM)
        assert await _questions(user) == [f"Question {i} about agorem" for i in range(1, 6)]
        assert len(fake_embed_and_suggest.calls) == 1

    async def test_second_source_never_overwrites_a_curated_list(self, make_user, fake_embed_and_suggest):
        """While a source remains, the questions are the owner's. A later add must not silently rewrite them."""
        user = await _owner(make_user)
        await _add(user, AGOREM)
        await _add(user, AIRBNB)
        assert await _questions(user) == [f"Question {i} about agorem" for i in range(1, 6)]
        assert len(fake_embed_and_suggest.calls) == 1


class TestClearingOnEmptyBase:
    async def test_removing_the_last_source_clears_the_questions(self, make_user, fake_embed_and_suggest):
        """The regression: chips that outlive their base can only ever decline."""
        user = await _owner(make_user)
        await _add(user, AGOREM)
        [source_id] = await _source_ids(user)
        await _remove(user, source_id)
        assert await _questions(user) == []

    async def test_removing_a_non_last_source_keeps_the_questions(self, make_user, fake_embed_and_suggest):
        user = await _owner(make_user)
        await _add(user, AGOREM)
        await _add(user, AIRBNB)
        first, _second = await _source_ids(user)
        await _remove(user, first)
        assert await _questions(user) == [f"Question {i} about agorem" for i in range(1, 6)]

    async def test_emptying_then_adding_regenerates_for_the_new_content(self, make_user, fake_embed_and_suggest):
        """Remove every source, add an Airbnb text, get Airbnb questions."""
        user = await _owner(make_user)
        await _add(user, AGOREM)
        for source_id in await _source_ids(user):
            await _remove(user, source_id)
        await _add(user, AIRBNB)
        assert await _questions(user) == [f"Question {i} about airbnb" for i in range(1, 6)]
        assert len(fake_embed_and_suggest.calls) == 2
        assert "airbnb" in fake_embed_and_suggest.calls[1].lower()
        assert "agorem" not in fake_embed_and_suggest.calls[1].lower()

    async def test_emptying_a_multi_source_base_clears_the_questions(self, make_user, fake_embed_and_suggest):
        user = await _owner(make_user)
        await _add(user, AGOREM)
        await _add(user, AIRBNB)
        for source_id in await _source_ids(user):
            await _remove(user, source_id)
        assert await _questions(user) == []


class TestRetrievalFallbacksTrackTheSeededValues:
    """The in-code fallbacks fire only when an app_settings row is missing. If they lag the migrations, a
    fresh environment silently runs the retrieval settings that three migrations were written to fix."""

    async def test_fallbacks_match_the_live_settings(self):
        async with async_session_factory() as session:
            repo = KnowledgeAssistantRepository(session)
            assert int(await repo.get_setting("knowledge_retrieval_top_k")) == ka._DEF["knowledge_retrieval_top_k"]
            assert float(await repo.get_setting("knowledge_retrieval_max_distance")) == ka._DEF_MAX_DISTANCE

    def test_fallbacks_match_the_spec(self):
        assert ka._DEF["knowledge_retrieval_top_k"] == 10  # SPEC: raised from 6 in migration 0072
        assert ka._DEF_MAX_DISTANCE == 0.90  # SPEC: raised from 0.55 in migrations 0054 then 0055


class TestReplaceSource:
    async def test_replacing_the_only_source_regenerates_for_the_new_content(
        self, make_user, fake_embed_and_suggest
    ):
        """Replace removes then adds. On a single-source base that empties it, so the questions follow the
        replacement rather than describing content that is gone."""
        user = await _owner(make_user)
        await _add(user, AGOREM)
        [source_id] = await _source_ids(user)
        async with async_session_factory() as session:
            svc = await _service(session)
            await svc.replace_source(user=user, source_id=source_id, file=None, text=AIRBNB)
        assert await _questions(user) == [f"Question {i} about airbnb" for i in range(1, 6)]
