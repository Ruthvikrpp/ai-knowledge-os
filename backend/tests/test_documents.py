import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from backend.api.deps import get_db
from backend.auth import create_access_token
from backend.main import app
from backend.models import WorkspaceMember
from backend.services import storage


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def test_upload_schedules_ingestion_background_task(override_get_db, db_session, user, workspace, monkeypatch) -> None:
    db_session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db_session.flush()

    processed: list[uuid.UUID] = []

    async def fake_task(document_id: uuid.UUID) -> None:
        processed.append(document_id)

    monkeypatch.setattr("backend.api.documents.process_document_task", fake_task)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        token = create_access_token(user.id)
        response = await client.post(
            f"/workspaces/{workspace.id}/documents",
            files={"file": ("note.md", b"hello world", "text/markdown")},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 202
    body = response.json()
    assert processed == [uuid.UUID(body["id"])]
    storage.delete_file(body["storage_path"])

    from sqlalchemy import delete

    from backend.models import Document

    await db_session.execute(delete(Document).where(Document.id == uuid.UUID(body["id"])))
    await db_session.commit()
