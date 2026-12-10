import uuid
from typing import Optional

import pytest
from sqlalchemy import select

from backend.models import Conversation, Document, DocumentChunk, Message, User, Workspace
from backend.services.chat import ChatResponse, RAGChatService
from backend.services.context import build_context, build_messages, parse_citations
from backend.services.rerank import NIMReranker, PassthroughReranker, reciprocal_rank_fusion
from backend.services.retrieval import RetrievedChunk, RetrievalService
from backend.ai.provider import CompletionResult


class FakeRetrieval:
    def __init__(self, chunks) -> None:
        self.chunks = chunks

    def embed(self, texts, input_type: str = "passage") -> list[list[float]]:
        return [[0.1] * 1536 for _ in texts]

    async def search(self, db, *, workspace_id, query) -> tuple[list, Optional[dict]]:
        return list(self.chunks), None


class FakeChat:
    def __init__(self, answer: str, usage: Optional[dict] = None) -> None:
        self.answer = answer
        self.usage = usage

    def create_completion(self, messages, temperature: float, max_tokens: int) -> CompletionResult:
        return CompletionResult(answer=self.answer, usage=self.usage)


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


def test_parse_citations_accepts_numeric_and_short_markers() -> None:
    answer = "Crew was Armstrong [1]. Launch date [Source 2] is confirmed. Repeated [1]."
    citations = parse_citations(answer, [_chunk(uuid.uuid4(), "doc.pdf"), _chunk(uuid.uuid4(), "other.pdf")])
    assert [citation["document_filename"] for citation in citations] == ["doc.pdf", "other.pdf"]


def test_reciprocal_rank_fusion_orders_by_overlap() -> None:
    first = _chunk(uuid.uuid4(), "one.pdf")
    second = _chunk(uuid.uuid4(), "two.pdf")
    third = _chunk(uuid.uuid4(), "three.pdf")
    fused = reciprocal_rank_fusion([[first, second], [second, third]], k=60)
    assert len(fused) == 3
    assert fused[0].chunk_id == second.chunk_id


def test_passthrough_reranker_respects_top_n() -> None:
    chunks = [_chunk(uuid.uuid4(), f"doc{i}.pdf") for i in range(4)]
    reranked = PassthroughReranker().rerank("query", chunks, top_n=2)
    assert len(reranked) == 2
    assert reranked[0].chunk_id == chunks[0].chunk_id


def test_nim_reranker_falls_back_on_error() -> None:
    class BrokenChat:
        def create_completion(self, messages, temperature: float, max_tokens: int) -> str:
            raise RuntimeError("rerank unavailable")

    reranker = NIMReranker(chat=BrokenChat(), top_n=3)
    chunks = [_chunk(uuid.uuid4(), f"doc{i}.pdf") for i in range(2)]
    assert len(reranker.rerank("query", chunks, top_n=3)) == 2


def test_nim_reranker_uses_completion_answer() -> None:
    class FakeChat:
        def __init__(self, indexes: str) -> None:
            self.indexes = indexes

        def create_completion(self, messages, temperature: float, max_tokens: int) -> CompletionResult:
            return CompletionResult(answer=self.indexes, usage={"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 5})

    reranker = NIMReranker(chat=FakeChat("1"), top_n=3)
    chunks = [_chunk(uuid.uuid4(), f"doc{i}.pdf") for i in range(2)]
    reranked = reranker.rerank("query", chunks, top_n=3)
    assert len(reranked) == 1
    assert reranked[0].chunk_id == chunks[1].chunk_id


class _EmbeddingFake:
    dimensions = 1536

    def embed_with_usage(self, texts, input_type: str = "passage") -> tuple[list[list[float]], Optional[dict]]:
        return [[0.1] * 1536 for _ in texts], {"prompt_tokens": 3 * len(texts), "completion_tokens": 0, "total_tokens": 3 * len(texts)}


async def test_retrieval_returns_at_most_top_k_with_reranker(db_session, user, workspace) -> None:
    retrieval = RetrievalService(provider=_EmbeddingFake(), top_k=2, reranker=PassthroughReranker())
    chunks, _ = await retrieval.search(db_session, workspace_id=workspace.id, query="anything")
    assert len(chunks) <= 2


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
    assert response.usage is None


async def test_chat_flow_persists_messages_and_citations(db_session, user, workspace) -> None:
    retrieval = FakeRetrieval([_chunk(uuid.uuid4(), "doc.pdf")])
    chat = FakeChat("Answer based on [Source 1: doc.pdf, p. 2] here.", usage={"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7})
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
    assert response.usage == {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}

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
    assert assistant.usage == {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}
    user_msg = [m for m in messages if m.role == "user"][0]
    assert user_msg.content == "what is it?"
