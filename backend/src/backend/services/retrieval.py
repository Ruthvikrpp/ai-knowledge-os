import uuid
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import EmbeddingProvider
from backend.services.rerank import PassthroughReranker, Reranker, reciprocal_rank_fusion


@dataclass
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_filename: str
    chunk_index: int
    page_number: Optional[int]
    content: str
    similarity_score: float
    metadata: dict


class RetrievalService:
    def __init__(
        self,
        provider: EmbeddingProvider,
        top_k: int = 5,
        min_score: Optional[float] = None,
        reranker: Optional[Reranker] = None,
    ) -> None:
        self.provider = provider
        self.top_k = top_k
        self.min_score = min_score
        self.reranker = reranker

    def _to_chunk(self, row, similarity: float) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            document_filename=row["document_filename"],
            chunk_index=row["chunk_index"],
            page_number=row["page_number"],
            content=row["content"],
            similarity_score=similarity,
            metadata=row["metadata"] or {},
        )

    async def _vector_search(self, db: AsyncSession, *, workspace_id: uuid.UUID, query: str) -> tuple[list[RetrievedChunk], Optional[dict]]:
        vectors, vector_usage = self.provider.embed_with_usage([query], input_type="query")
        vector = vectors[0]
        vector_literal = "[" + ", ".join(str(float(value)) for value in vector) + "]"
        result = await db.execute(
            text(
                """
                SELECT dc.id AS chunk_id, dc.document_id, d.filename AS document_filename,
                       dc.chunk_index, dc.page_number, dc.content, dc.metadata,
                       1 - (dc.embedding <=> CAST(:vector AS vector)) AS similarity_score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                WHERE d.workspace_id = :workspace_id AND d.status = 'completed'
                ORDER BY dc.embedding <=> CAST(:vector AS vector)
                LIMIT :top_k
                """
            ),
            {"vector": vector_literal, "workspace_id": str(workspace_id), "top_k": self.top_k},
        )
        chunks: list[RetrievedChunk] = []
        for row in result.mappings().all():
            similarity = float(row["similarity_score"]) if row["similarity_score"] is not None else 0.0
            if self.min_score is not None and similarity < self.min_score:
                continue
            chunks.append(self._to_chunk(row, similarity))
        return chunks, vector_usage

    async def _lexical_search(self, db: AsyncSession, *, workspace_id: uuid.UUID, query: str) -> list[RetrievedChunk]:
        result = await db.execute(
            text(
                """
                SELECT dc.id AS chunk_id, dc.document_id, d.filename AS document_filename,
                       dc.chunk_index, dc.page_number, dc.content, dc.metadata,
                       ts_rank_cd(to_tsvector('english', dc.content), plainto_tsquery('english', :query)) AS score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                WHERE d.workspace_id = :workspace_id AND d.status = 'completed'
                  AND to_tsvector('english', dc.content) @@ plainto_tsquery('english', :query)
                ORDER BY score DESC
                LIMIT :top_k
                """
            ),
            {"query": query, "workspace_id": str(workspace_id), "top_k": self.top_k},
        )
        chunks: list[RetrievedChunk] = []
        for row in result.mappings().all():
            chunks.append(self._to_chunk(row, float(row["score"]) if row["score"] is not None else 0.0))
        return chunks

    async def search(
        self,
        db: AsyncSession,
        *,
        workspace_id: uuid.UUID,
        query: str,
    ) -> tuple[list[RetrievedChunk], Optional[dict]]:
        vector_hits, vector_usage = await self._vector_search(db, workspace_id=workspace_id, query=query)
        lexical_hits = await self._lexical_search(db, workspace_id=workspace_id, query=query)
        fused = reciprocal_rank_fusion([vector_hits, lexical_hits])
        if self.reranker is not None:
            fused = self.reranker.rerank(query, fused, top_n=self.top_k)
        return fused[: self.top_k], vector_usage
