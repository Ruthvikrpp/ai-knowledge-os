import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import AsyncSessionLocal
from backend.models import User, Workspace


@pytest.fixture
async def db_session() -> AsyncSession:
    from backend.db.session import AsyncSessionLocal, engine

    async with AsyncSessionLocal() as session:
        yield session
        await session.close()
        await engine.dispose()


@pytest.fixture
async def user(db_session: AsyncSession):
    user = User(id=uuid.uuid4(), email=f"test-{uuid.uuid4().hex[:8]}@knowledgeos.local", display_name="Test User")
    db_session.add(user)
    await db_session.flush()
    yield user
    await db_session.rollback()


@pytest.fixture
async def workspace(db_session: AsyncSession):
    workspace = Workspace(id=uuid.uuid4(), name=f"Test Workspace {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    yield workspace
    await db_session.rollback()
