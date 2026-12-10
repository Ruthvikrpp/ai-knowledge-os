import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from backend.main import app
from backend.api.deps import get_db
from backend.auth import create_access_token
from backend.models import User, Workspace, WorkspaceMember


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def _setup_owner_workspace(db_session, user: User) -> Workspace:
    workspace = Workspace(id=uuid.uuid4(), name=f"WS {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()
    return workspace


async def test_rename_workspace_returns_200(override_get_db, db_session, user) -> None:
    workspace = await _setup_owner_workspace(db_session, user)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.patch(f"/workspaces/{workspace.id}", json={"name": f"Renamed {uuid.uuid4().hex[:4]}"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["name"]


async def test_rename_workspace_rejects_empty_name(override_get_db, db_session, user) -> None:
    workspace = await _setup_owner_workspace(db_session, user)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.patch(f"/workspaces/{workspace.id}", json={"name": "   "}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 400


async def test_rename_workspace_forbidden_for_member(override_get_db, db_session, user, workspace) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="member"))
    await db_session.flush()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.patch(f"/workspaces/{workspace.id}", json={"name": "Nope"}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


async def test_delete_workspace_deletes_owned_workspace(override_get_db, db_session, user) -> None:
    workspace = await _setup_owner_workspace(db_session, user)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        delete_response = await client.delete(f"/workspaces/{workspace.id}", headers={"Authorization": f"Bearer {token}"})
        assert delete_response.status_code == 200
        list_response = await client.get("/workspaces", headers={"Authorization": f"Bearer {token}"})
        assert list_response.status_code == 200
        assert list_response.json() == []
