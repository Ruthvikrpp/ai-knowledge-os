import pytest
from httpx import ASGITransport, AsyncClient

from backend.main import app
from backend.api.deps import get_db


@pytest.fixture
async def override_get_db(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    yield
    app.dependency_overrides.clear()


async def test_health_returns_200(override_get_db, db_session) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        assert response.json()["checks"]["database"] == "ok"
        assert response.json()["checks"]["pgvector"] == "ok"
