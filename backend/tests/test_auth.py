import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from backend.main import app
from backend.api.deps import get_db
from backend.auth import create_access_token
from backend.models import Conversation, Message, User, Workspace, WorkspaceMember

from backend.db.session import AsyncSessionLocal


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def _register(client: AsyncClient, email: str, password: str) -> str:
    response = await client.post("/auth/register", json={"email": email, "password": password, "display_name": "User"})
    assert response.status_code == 200
    return response.json()["access_token"]


async def test_register_login_and_me(override_get_db, db_session) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        email = f"auth-{uuid.uuid4().hex[:8]}@example.com"
        register = await client.post("/auth/register", json={"email": email, "password": "secret123"})
        assert register.status_code == 200
        token = register.json()["access_token"]
        assert token

        login = await client.post("/auth/login", json={"email": email, "password": "secret123"})
        assert login.status_code == 200

        bad_login = await client.post("/auth/login", json={"email": email, "password": "wrong"})
        assert bad_login.status_code == 401

        me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == email


async def test_me_requires_auth(override_get_db) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        me = await client.get("/auth/me")
        assert me.status_code == 401


async def test_protected_route_requires_auth(override_get_db) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/workspaces/00000000-0000-0000-0000-0000000000/documents")
        assert response.status_code == 401


async def test_cross_user_workspace_forbidden(override_get_db, db_session) -> None:
    owner = User(id=uuid.uuid4(), email=f"owner-{uuid.uuid4().hex[:8]}@example.com", display_name="Owner", password_hash="x")
    db_session.add(owner)
    await db_session.flush()
    workspace = Workspace(id=uuid.uuid4(), name=f"Secret Workspace {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=owner.id, role="owner"))
    await db_session.flush()
    workspace_id = workspace.id

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = await _register(client, f"other-{uuid.uuid4().hex[:8]}@example.com", "secret123")
        response = await client.get(f"/workspaces/{workspace_id}/conversations", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


async def test_document_not_found_returns_404(override_get_db, db_session) -> None:
    user = User(id=uuid.uuid4(), email=f"doc404-{uuid.uuid4().hex[:8]}@example.com", display_name="Doc User", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    workspace = Workspace(id=uuid.uuid4(), name=f"Doc WS {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/workspaces/{workspace.id}/documents/{uuid.uuid4()}", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 404


async def test_conversation_not_found_returns_404(override_get_db, db_session) -> None:
    user = User(id=uuid.uuid4(), email=f"conv404-{uuid.uuid4().hex[:8]}@example.com", display_name="Conv User", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    workspace = Workspace(id=uuid.uuid4(), name=f"Conv WS {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/workspaces/{workspace.id}/conversations/{uuid.uuid4()}", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 404


async def test_create_workspace_returns_200(override_get_db, db_session) -> None:
    user = User(id=uuid.uuid4(), email=f"ws-create-{uuid.uuid4().hex[:8]}@example.com", display_name="WS User", password_hash="x")
    db_session.add(user)
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/workspaces", json={"name": f"New WS {uuid.uuid4().hex[:6]}"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["name"]


async def test_workspace_usage_endpoint_sums_tokens(override_get_db, db_session) -> None:
    user = User(id=uuid.uuid4(), email=f"usage-{uuid.uuid4().hex[:8]}@example.com", display_name="Usage User", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    workspace = Workspace(id=uuid.uuid4(), name=f"Usage WS {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()
    conversation = Conversation(workspace_id=workspace.id, user_id=user.id, title="Usage Chat")
    db_session.add(conversation)
    await db_session.flush()
    db_session.add(Message(conversation_id=conversation.id, role="assistant", content="answer", citations=None, usage={"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}))
    await db_session.flush()

    token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/workspaces/{workspace.id}/usage", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["total_tokens"] == 7
        assert response.json()["requests"] == 1
