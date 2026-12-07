import uuid

import pytest
from sqlalchemy import select

from backend.models import Conversation, Document, DocumentChunk, Message, User, Workspace
from backend.services.chat import ChatResponse, RAGChatService
from backend.services.context import build_context, build_messages, parse_citations
from backend.services.retrieval import RetrievedChunk, RetrievalService


class FakeRetrieval:
    def __init__(self, chunks) -> None:
        self.chunks = chunks

    def embed(self, texts, input_type: str = "passage") -> list[list[float]]:
        return [[0.1] * 1536 for _ in texts]

    async def search(self, db, *, workspace_id, query) -> list[RetrievedChunk]:
        return list(self.chunks)


class FakeChat:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def create_completion(self, messages, temperature: float, max_tokens: int) -> str:
        return self.answer


def _chunk(document_id, filename: str = "doc.pdf") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_filename=filename,
        chunk_index=0,
        page_number=3,
        content="relevant content",
        similarity_score=0.9,
        metadata={},
    )


def test_context_builds_source_markers_and_citations() -> None:
    context, sources = build_context([_chunk(uuid.uuid4(), "notes.md")])
    assert "[Source 1: notes.md" in context
    assert sources[0]["chunk_index"] == 0
    assert sources[0]["score"] == 0.9


def test_context_budget_truncates() -> None:
    chunks = [_chunk(uuid.uuid4(), f"doc{i}.pdf") for i in range(10)]
    context, sources = build_context(chunks, max_context_chars=50)
    assert len(context) <= 50


def test_build_messages_includes_context() -> None:
    messages = build_messages("what?", "ctx", [{"role": "user", "content": "hi"}])
    assert messages[0]["role"] == "system"
    assert any(m["role"] == "user" and "ctx" in m["content"] for m in messages)


def test_parse_citations_maps_markers() -> None:
    answer = "Based on [Source 1: doc.pdf, p. 2] the answer is here."
    citations = parse_citations(answer, [_chunk(uuid.uuid4(), "doc.pdf")])
    assert len(citations) == 1
    assert citations[0]["document_filename"] == "doc.pdf"


async def test_chat_fallback_no_context(db_session, user, workspace) -> None:
    retrieval = FakeRetrieval([])
    chat = FakeChat("I could not find relevant information in the provided documents.")
    service = RAGChatService(retrieval=retrieval, chat=chat, temperature=0.2, max_tokens=1024)

    response = await service.answer(
        db_session,
        workspace_id=workspace.id,
        user_id=user.id,
        query="what is it?",
    )

    assert response.sources == []
    assert response.citations == []
    assert response.answer


async def test_chat_flow_persists_messages_and_citations(db_session, user, workspace) -> None:
    retrieval = FakeRetrieval([_chunk(uuid.uuid4(), "doc.pdf")])
    chat = FakeChat("Answer based on [Source 1: doc.pdf, p. 2] here.")
    service = RAGChatService(retrieval=retrieval, chat=chat, temperature=0.2, max_tokens=1024)

    response = await service.answer(
        db_session,
        workspace_id=workspace.id,
        user_id=user.id,
        query="what is it?",
    )

    assert isinstance(response, ChatResponse)
    assert response.answer == "Answer based on [Source 1: doc.pdf, p. 2] here."
    assert len(response.sources) == 1
    assert len(response.citations) == 1

    conversation = (
        (
            await db_session.execute(select(Conversation).where(Conversation.id == response.conversation_id))
        )
    ).scalar_one_or_none()
    assert conversation is not None
    messages = (
        (
            await db_session.execute(select(Message).where(Message.conversation_id == conversation.id))
        )
        .scalars()
        .all()
    )
    assert len(messages) == 2
    assistant = [m for m in messages if m.role == "assistant"][0]
    assert assistant.citations is not None and len(assistant.citations) == 1
    user_msg = [m for m in messages if m.role == "user"][0]
    assert user_msg.content == "what is it?"
