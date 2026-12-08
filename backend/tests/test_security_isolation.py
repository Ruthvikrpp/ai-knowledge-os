import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from jose import jwt as jose_jwt

from backend.main import app
from backend.api.deps import get_db
from backend.auth import create_access_token
from backend.middleware.rate_limit import rate_limiter
from backend.models import Conversation, User, Workspace, WorkspaceMember


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def _setup_foreign_workspace(db_session) -> Workspace:
    workspace = Workspace(id=uuid.uuid4(), name=f"Sec WS {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    return workspace


async def test_cross_workspace_chat_forbidden(override_get_db, db_session, user, workspace) -> None:
    foreign_workspace = await _setup_foreign_workspace(db_session)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(
            f"/workspaces/{foreign_workspace.id}/chat",
            json={"query": "hello"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403


async def test_cross_workspace_documents_forbidden(override_get_db, db_session, user, workspace) -> None:
    foreign_workspace = await _setup_foreign_workspace(db_session)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.get(f"/workspaces/{foreign_workspace.id}/documents", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


async def test_cross_workspace_search_forbidden(override_get_db, db_session, user, workspace) -> None:
    foreign_workspace = await _setup_foreign_workspace(db_session)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(f"/workspaces/{foreign_workspace.id}/search", params={"query": "hello"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


async def test_cross_workspace_conversation_forbidden(override_get_db, db_session, user, workspace) -> None:
    foreign_workspace = await _setup_foreign_workspace(db_session)
    conversation = Conversation(workspace_id=foreign_workspace.id, user_id=user.id, title="Cross Chat")
    db_session.add(conversation)
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/workspaces/{foreign_workspace.id}/conversations/{conversation.id}", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


async def test_expired_jwt_rejected(override_get_db, db_session, user, workspace) -> None:
    token = jose_jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) - timedelta(minutes=5), "iat": datetime.now(timezone.utc)},
        os.getenv("JWT_SECRET", "dev-local-jwt-secret-change-me"),
        algorithm="HS256",
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


async def test_tampered_jwt_rejected(override_get_db, db_session, user, workspace) -> None:
    token = create_access_token(user.id) + "x"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


async def test_upload_path_traversal_rejected(override_get_db, db_session, user, workspace) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(
            f"/workspaces/{workspace.id}/documents",
            files={"file": ("../evil.md", b"data", "text/markdown")},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400


async def test_workspace_search_returns_results(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    class _FakeEmbeddingProvider:
        dimensions = 1536

        def embed_with_usage(self, texts, input_type: str = "passage") -> tuple:
            return [[0.1] * 1536 for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}

    monkeypatch.setattr("backend.api.chat.create_embedding_provider", lambda: _FakeEmbeddingProvider())

    from backend.models import Document, DocumentChunk

    document = Document(workspace_id=workspace.id, uploaded_by=user.id, filename="doc.pdf", content_type="application/pdf", file_size=11, storage_path="/tmp/placeholder", status="completed")
    db_session.add(document)
    await db_session.flush()
    db_session.add(DocumentChunk(document_id=document.id, chunk_index=0, content="hello world", page_number=1, token_count=5, metadata={}, embedding=[0.1] * 1536))
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"/workspaces/{workspace.id}/search", params={"query": "hello", "top_k": 5}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert len(response.json()) == 1


async def test_upload_returns_202_and_schedules_task(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    async def _fake_task(document_id) -> None:
        return None

    monkeypatch.setattr("backend.api.documents.process_document_task", _fake_task)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(
            f"/workspaces/{workspace.id}/documents",
            files={"file": ("note.md", b"hello world", "text/markdown")},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 202
        assert response.json()["status"] == "pending"


async def test_chat_rate_limit_exceeded(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_CHAT_PER_MINUTE", "1")
    rate_limiter.reset()

    class _FakeEmbeddingProvider:
        dimensions = 1536

        def embed_with_usage(self, texts, input_type: str = "passage") -> tuple:
            return [[0.1] * 1536 for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}

    class _FakeChatProvider:
        def create_completion(self, messages, temperature: float, max_tokens: int):
            from backend.ai.provider import CompletionResult

            return CompletionResult(answer="ok")

    monkeypatch.setattr("backend.api.chat.create_embedding_provider", lambda: _FakeEmbeddingProvider())
    monkeypatch.setattr("backend.api.chat.create_chat_provider", lambda: _FakeChatProvider())

    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {token}"}
        first = await client.post(f"/workspaces/{workspace.id}/chat", json={"query": "hello"}, headers=headers)
        assert first.status_code == 200
        second = await client.post(f"/workspaces/{workspace.id}/chat", json={"query": "hello"}, headers=headers)
        assert second.status_code == 429


async def test_login_rate_limit_exceeded(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "1")
    rate_limiter.reset()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post("/auth/login", json={"email": user.email, "password": "secret123"})
        assert first.status_code in (200, 401)
        second = await client.post("/auth/login", json={"email": user.email, "password": "secret123"})
        assert second.status_code == 429
