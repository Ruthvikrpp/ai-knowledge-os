import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import EmbeddingProvider
from backend.models import Document, DocumentChunk
from backend.services import chunking, extraction, storage
from backend.services.chunking import Chunk


class DocumentIngestionService:
    def __init__(self, provider: EmbeddingProvider, storage_dir: str) -> None:
        self.provider = provider
        self.storage_dir = Path(storage_dir)
        self.chunker = chunking.Chunker(chunk_size=800, overlap=120)

    async def process(self, db: AsyncSession, *, document: Document, file_data: bytes) -> None:
        document.status = "processing"
        await db.flush()
        try:
            segments = extraction.extract_text(document.filename, document.content_type, file_data)
            chunks = self.chunker.chunk(segments)
            vectors, usage = self.provider.embed_with_usage([chunk.content for chunk in chunks], input_type="passage") if chunks else ([], None)
            await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
            for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
                db.add(
                    DocumentChunk(
                        document_id=document.id,
                        chunk_index=index,
                        content=chunk.content,
                        page_number=chunk.page_number,
                        token_count=chunk.token_count,
                        metadata=chunk.metadata,
                        embedding=vector,
                    )
                )
            document.status = "completed"
            document.error = None
            document.usage = usage
            await db.commit()
        except Exception as error:
            document.status = "failed"
            document.error = f"ingestion_failed: {type(error).__name__}"
            await db.flush()
            await db.commit()
            await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
            await db.commit()
            storage.delete_file(document.storage_path)
            raise

    async def ingest(
        self,
        db: AsyncSession,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        filename: str,
        content_type: str,
        file_size: int,
        file_data: bytes,
    ) -> Document:
        storage_path = storage.save_file(file_data, filename)
        document = Document(
            workspace_id=workspace_id,
            uploaded_by=user_id,
            filename=filename,
            content_type=content_type,
            file_size=file_size,
            storage_path=storage_path,
            status="uploaded",
        )
        db.add(document)
        await db.flush()
        await self.process(db, document=document, file_data=file_data)
        return document
