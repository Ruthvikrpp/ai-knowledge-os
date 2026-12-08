import uuid
from typing import Optional

import pytest
from sqlalchemy import select

from backend.models import Document, DocumentChunk, User, Workspace
from backend.services import storage
from backend.services.ingestion import DocumentIngestionService


class FakeEmbeddingProvider:
    dimensions = 1536

    def embed_with_usage(self, texts, input_type: str = "passage") -> tuple[list[list[float]], Optional[dict]]:
        return [[float(index) for index in range(self.dimensions)] for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}


@pytest.fixture
async def db_session():
    from backend.db.session import AsyncSessionLocal, engine

    async with AsyncSessionLocal() as session:
        yield session
        await session.close()
        await engine.dispose()


@pytest.fixture
async def user(db_session) -> User:
    user = User(id=uuid.uuid4(), email=f"test-{uuid.uuid4().hex[:8]}@knowledgeos.local", display_name="Test User")
    db_session.add(user)
    await db_session.flush()
    yield user
    await db_session.rollback()


@pytest.fixture
async def workspace(db_session) -> Workspace:
    workspace = Workspace(id=uuid.uuid4(), name=f"Test Workspace {uuid.uuid4().hex[:6]}")
    db_session.add(workspace)
    await db_session.flush()
    yield workspace
    await db_session.rollback()


async def _get_document(db_session, workspace_id, user_id) -> Document | None:
    result = await db_session.execute(
        select(Document).where(Document.workspace_id == workspace_id, Document.uploaded_by == user_id)
    )
    return result.scalar_one_or_none()


async def test_successful_ingestion(db_session, user, workspace) -> None:
    service = DocumentIngestionService(provider=FakeEmbeddingProvider(), storage_dir=str(storage.STORAGE_DIR))
    document = await service.ingest(
        db_session,
        workspace_id=workspace.id,
        user_id=user.id,
        filename="note.md",
        content_type="text/markdown",
        file_size=11,
        file_data=b"hello world",
    )

    assert document.status == "completed"
    chunks = (
        (await db_session.execute(select(DocumentChunk).where(DocumentChunk.document_id == document.id)))
        .scalars()
        .all()
    )
    assert len(chunks) >= 1
    for chunk in chunks:
        assert chunk.embedding is not None
        assert len(chunk.embedding) == 1536
    assert document.storage_path
    storage.delete_file(document.storage_path)


async def test_failed_ingestion_marks_failed_and_cleans_up(db_session, user, workspace) -> None:
    from backend.services.exceptions import UnsupportedFileError

    service = DocumentIngestionService(provider=FakeEmbeddingProvider(), storage_dir=str(storage.STORAGE_DIR))
    with pytest.raises(UnsupportedFileError):
        await service.ingest(
            db_session,
            workspace_id=workspace.id,
            user_id=user.id,
            filename="note.txt",
            content_type="text/plain",
            file_size=1,
            file_data=b"x",
        )

    document = await _get_document(db_session, workspace.id, user.id)
    assert document is not None
    assert document.status == "failed"
    assert document.error is not None
    chunks = (
        (await db_session.execute(select(DocumentChunk).where(DocumentChunk.document_id == document.id)))
        .scalars()
        .all()
    )
    assert chunks == []


async def test_process_marks_completed(db_session, user, workspace) -> None:
    service = DocumentIngestionService(provider=FakeEmbeddingProvider(), storage_dir=str(storage.STORAGE_DIR))
    document = Document(
        workspace_id=workspace.id,
        uploaded_by=user.id,
        filename="note.md",
        content_type="text/markdown",
        file_size=11,
        storage_path="/tmp/placeholder",
        status="pending",
    )
    db_session.add(document)
    await db_session.flush()

    await service.process(db_session, document=document, file_data=b"hello world")

    await db_session.refresh(document)
    assert document.status == "completed"


async def test_process_marks_failed(db_session, user, workspace) -> None:
    service = DocumentIngestionService(provider=FakeEmbeddingProvider(), storage_dir=str(storage.STORAGE_DIR))
    document = Document(
        workspace_id=workspace.id,
        uploaded_by=user.id,
        filename="note.txt",
        content_type="text/plain",
        file_size=1,
        storage_path="/tmp/placeholder",
        status="pending",
    )
    db_session.add(document)
    await db_session.flush()

    with pytest.raises(Exception):
        await service.process(db_session, document=document, file_data=b"x")

    await db_session.refresh(document)
    assert document.status == "failed"
