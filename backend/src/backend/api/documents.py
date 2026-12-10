import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.background import BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import create_embedding_provider
from backend.api.deps import get_db, require_workspace_member
from backend.db.session import AsyncSessionLocal
from backend.models import Document, DocumentChunk, User
from backend.services import storage
from backend.services.ingestion import DocumentIngestionService

router = APIRouter(prefix="/workspaces/{workspace_id}/documents", tags=["documents"])

DEV_USER_EMAIL = "dev@knowledgeos.local"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md"}
ALLOWED_MIME_TYPES = {"application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "text/markdown", "text/plain"}


async def process_document_task(document_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        document = (await session.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
        if document is None:
            return
        try:
            file_data = Path(document.storage_path).read_bytes()
            service = DocumentIngestionService(provider=create_embedding_provider(), storage_dir=str(storage.STORAGE_DIR))
            await service.process(session, document=document, file_data=file_data)
        except Exception as error:
            await session.rollback()
            current = (await session.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
            if current is not None:
                if current.status != "failed":
                    current.status = "failed"
                    current.error = f"task_failed: {type(error).__name__}"
                    await session.commit()
                storage.delete_file(current.storage_path)
            raise


class DocumentRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    uploaded_by: uuid.UUID
    filename: str
    content_type: Optional[str]
    file_size: Optional[int]
    storage_path: str
    status: str
    error: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


def _to_read(document: Document) -> DocumentRead:
    return DocumentRead(
        id=document.id,
        workspace_id=document.workspace_id,
        uploaded_by=document.uploaded_by,
        filename=document.filename,
        content_type=document.content_type,
        file_size=document.file_size,
        storage_path=document.storage_path,
        status=document.status,
        error=document.error,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


@router.post("", response_model=DocumentRead, status_code=202)
async def upload_document(
    workspace_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> DocumentRead:
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="file too large")
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="unsupported file type")
    if not filename.strip() or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="invalid filename")
    content_type = file.content_type or ""
    if content_type and content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail="unsupported file type")

    storage_path = storage.save_file(data, filename)
    document = Document(
        workspace_id=workspace_id,
        uploaded_by=member.id,
        filename=filename,
        content_type=content_type or "application/octet-stream",
        file_size=len(data),
        storage_path=storage_path,
        status="pending",
    )
    db.add(document)
    await db.flush()
    await db.commit()
    background_tasks.add_task(process_document_task, document.id)
    return _to_read(document)


@router.get("", response_model=list[DocumentRead])
async def list_documents(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> list[DocumentRead]:
    result = await db.execute(select(Document).where(Document.workspace_id == workspace_id))
    return [_to_read(doc) for doc in result.scalars().all()]


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(
    document_id: uuid.UUID,
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> DocumentRead:
    document = (
        (
            await db.execute(
                select(Document).where(Document.id == document_id, Document.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="document not found")
    return _to_read(document)


@router.delete("/{document_id}")
async def delete_document(
    document_id: uuid.UUID,
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> dict:
    document = (
        (
            await db.execute(
                select(Document).where(Document.id == document_id, Document.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="document not found")
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    await db.delete(document)
    await db.commit()
    storage.delete_file(document.storage_path)
    return {"detail": "deleted"}
