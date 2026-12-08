import os
import re
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from backend.ai import ChatProvider, create_chat_provider

if TYPE_CHECKING:
    from backend.services.retrieval import RetrievedChunk


@runtime_checkable
class Reranker(Protocol):
    def rerank(self, query: str, chunks: list["RetrievedChunk"], top_n: int) -> list["RetrievedChunk"]:
        ...


def reciprocal_rank_fusion(rankings: list[list["RetrievedChunk"]], k: int = 60) -> list["RetrievedChunk"]:
    if not rankings:
        return []
    scores: dict = {}
    by_id: dict = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)
            by_id[chunk.chunk_id] = chunk
    return sorted(by_id.values(), key=lambda chunk: scores[chunk.chunk_id], reverse=True)


class PassthroughReranker:
    def rerank(self, query: str, chunks: list["RetrievedChunk"], top_n: int) -> list["RetrievedChunk"]:
        return list(chunks)[:top_n]


class NIMReranker:
    def __init__(self, chat: ChatProvider, top_n: int = 5) -> None:
        self.chat = chat
        self.top_n = top_n

    def rerank(self, query: str, chunks: list["RetrievedChunk"], top_n: int) -> list["RetrievedChunk"]:
        if not chunks:
            return []
        try:
            response = self.chat.create_completion(
                messages=[
                    {"role": "system", "content": "You are a relevance ranking service. Return the indexes of the best chunks, as a comma-separated list of integers."},
                    {
                        "role": "user",
                        "content": f"Query: {query}\n" + "\n---\n".join(f"{index}: {chunk.content}" for index, chunk in enumerate(chunks)),
                    },
                ],
                temperature=0.0,
                max_tokens=64,
            )
            answer_text = response.answer or ""
            indexes = sorted({int(value) for value in re.findall(r"\d+", answer_text) if 0 <= int(value) < len(chunks)})
            if not indexes:
                return chunks[:top_n]
            return [chunks[index] for index in indexes][:top_n]
        except Exception:
            return chunks[:top_n]


def create_reranker() -> "Reranker":
    enabled = os.getenv("RERANK_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    top_n = int(os.getenv("RERANK_TOP_N", "5"))
    if not enabled:
        return PassthroughReranker()
    return NIMReranker(chat=create_chat_provider(), top_n=top_n)
