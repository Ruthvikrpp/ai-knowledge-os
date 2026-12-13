import uuid
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from backend.main import app
from backend.api.deps import get_db
from backend.auth import create_access_token
from backend.models import Conversation, Message, User, Workspace, WorkspaceMember


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def test_chat_provider_failure_returns_502(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    class _FakeEmbeddingProvider:
        dimensions = 1536

        def embed_with_usage(self, texts, input_type: str = "passage") -> tuple:
            return [[0.1] * 1536 for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}

    class _BrokenChatProvider:
        def create_completion(self, messages, temperature: float, max_tokens: int):
            raise RuntimeError("chat provider failed")

    monkeypatch.setattr("backend.api.chat.create_embedding_provider", lambda: _FakeEmbeddingProvider())
    monkeypatch.setattr("backend.api.chat.create_chat_provider", lambda: _BrokenChatProvider())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(f"/workspaces/{workspace.id}/chat", json={"query": "hello"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 502


async def test_search_provider_failure_returns_502(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    class _BrokenEmbeddingProvider:
        def embed_with_usage(self, texts, input_type: str = "passage"):
            raise RuntimeError("embedding provider failed")

    def _broken_provider_factory():
        return _BrokenEmbeddingProvider()

    monkeypatch.setattr("backend.api.chat.create_embedding_provider", _broken_provider_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(f"/workspaces/{workspace.id}/search", params={"query": "hello"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 502


async def test_conversation_orders_user_before_assistant_on_equal_timestamps(
    override_get_db, db_session, user, workspace
) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    conversation = Conversation(workspace_id=workspace.id, user_id=user.id, title="ordering")
    db_session.add(conversation)
    await db_session.flush()

    same_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add_all(
        [
            # Assistant id sorts before the user id, which previously made it render first.
            Message(id=uuid.UUID(int=2), conversation_id=conversation.id, role="user", content="question", created_at=same_time),
            Message(id=uuid.UUID(int=1), conversation_id=conversation.id, role="assistant", content="answer", created_at=same_time),
        ]
    )
    await db_session.flush()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.get(
            f"/workspaces/{workspace.id}/conversations/{conversation.id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert [message["role"] for message in response.json()["messages"]] == ["user", "assistant"]
