import uuid
from typing import Optional

import pytest
from sqlalchemy import select

from backend.models import Document, DocumentChunk, User, Workspace
from backend.services.retrieval import RetrievalService, RetrievedChunk


class FakeEmbeddingProvider:
    dimensions = 1536

    def __init__(self, vector=None) -> None:
        self.vector = vector or [0.1] * 1536

    def embed_with_usage(self, texts, input_type: str = "passage") -> tuple[list[list[float]], Optional[dict]]:
        return [list(self.vector) for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}


async def _insert_document(db_session, user_id, workspace_id: uuid.UUID, status: str = "completed") -> Document:
    document = Document(
        workspace_id=workspace_id,
        uploaded_by=user_id,
        filename=f"doc-{uuid.uuid4().hex[:8]}.pdf",
        content_type="application/pdf",
        file_size=10,
        storage_path="/tmp/placeholder",
        status=status,
    )
    db_session.add(document)
    await db_session.flush()
    return document


async def test_search_returns_completed_chunks(db_session, user, workspace) -> None:
    document = await _insert_document(db_session, user.id, workspace.id, status="completed")
    db_session.add(
        DocumentChunk(
            document_id=document.id,
            chunk_index=0,
            content="first chunk",
            page_number=1,
            token_count=10,
            metadata={},
            embedding=[0.1] * 1536,
        )
    )
    db_session.add(
        DocumentChunk(
            document_id=document.id,
            chunk_index=1,
            content="second chunk",
            page_number=2,
            token_count=12,
            metadata={},
            embedding=[0.9] * 1536,
        )
    )
    await db_session.flush()

    retrieval = RetrievalService(provider=FakeEmbeddingProvider(), top_k=5, min_score=None)
    chunks, _ = await retrieval.search(db_session, workspace_id=workspace.id, query="anything")
    assert len(chunks) == 2
    assert all(isinstance(chunk, RetrievedChunk) for chunk in chunks)


async def test_search_excludes_incomplete_documents(db_session, user, workspace) -> None:
    document = await _insert_document(db_session, user.id, workspace.id, status="processing")
    db_session.add(DocumentChunk(document_id=document.id, chunk_index=0, content="processing chunk", embedding=[0.1] * 1536))
    await db_session.flush()

    retrieval = RetrievalService(provider=FakeEmbeddingProvider(), top_k=5, min_score=None)
    assert (await retrieval.search(db_session, workspace_id=workspace.id, query="anything"))[0] == []


async def test_search_is_workspace_isolated(db_session, user, workspace) -> None:
    other_workspace = Workspace(id=uuid.uuid4(), name=f"Other {uuid.uuid4().hex[:6]}")
    db_session.add(other_workspace)
    await db_session.flush()
    document = await _insert_document(db_session, user.id, other_workspace.id)
    db_session.add(DocumentChunk(document_id=document.id, chunk_index=0, content="other chunk", embedding=[0.1] * 1536))
    await db_session.flush()

    retrieval = RetrievalService(provider=FakeEmbeddingProvider(), top_k=5, min_score=None)
    assert (await retrieval.search(db_session, workspace_id=workspace.id, query="anything"))[0] == []


async def test_search_top_k_and_min_score(db_session, user, workspace) -> None:
    for index in range(3):
        document = await _insert_document(db_session, user.id, workspace.id)
        db_session.add(DocumentChunk(document_id=document.id, chunk_index=index, content=f"chunk {index}", embedding=[0.1] * 1536))
    await db_session.flush()

    retrieval = RetrievalService(provider=FakeEmbeddingProvider(), top_k=2, min_score=None)
    assert len((await retrieval.search(db_session, workspace_id=workspace.id, query="anything"))[0]) <= 2

    retrieval_min = RetrievalService(provider=FakeEmbeddingProvider(), top_k=5, min_score=5.0)
    assert (await retrieval_min.search(db_session, workspace_id=workspace.id, query="anything"))[0] == []
