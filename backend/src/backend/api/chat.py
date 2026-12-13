import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import create_chat_provider, create_embedding_provider
from backend.api.deps import chat_rate_limit, get_db, require_workspace_member
from backend.models import Conversation, DocumentChunk, Message, User, Workspace
from backend.services.chat import RAGChatService
from backend.services.rerank import create_reranker
from backend.services.retrieval import RetrievedChunk, RetrievalService

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["chat"])


class ChatRequest(BaseModel):
    query: str
    conversation_id: Optional[uuid.UUID] = None
    top_k: int = Field(default=5, ge=1)


class ChatResponse(BaseModel):
    answer: str
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    citations: list[dict]
    sources: list[dict]
    usage: Optional[dict] = None


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    workspace_id: uuid.UUID,
    payload: ChatRequest,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
    chat_rate_limit: None = Depends(chat_rate_limit),
) -> ChatResponse:
    service = RAGChatService(
        retrieval=RetrievalService(provider=create_embedding_provider(), top_k=payload.top_k, reranker=create_reranker()),
        chat=create_chat_provider(),
        temperature=0.2,
        max_tokens=1024,
    )
    try:
        return await service.answer(
            db,
            workspace_id=workspace_id,
            user_id=member.id,
            query=payload.query,
            conversation_id=payload.conversation_id,
            top_k=payload.top_k,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail="knowledge service unavailable") from error


@router.get("/conversations")
async def list_conversations(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> list[dict]:
    result = await db.execute(
        select(Conversation).where(Conversation.workspace_id == workspace_id, Conversation.user_id == member.id).order_by(
            Conversation.updated_at.desc()
        )
    )
    conversations = result.scalars().all()
    response: list[dict] = []
    for conversation in conversations:
        messages = (
            (
                await db.execute(
                    select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at, Message.role, Message.id)
                )
            )
            .scalars()
            .all()
        )
        response.append(
            {
                "id": conversation.id,
                "workspace_id": conversation.workspace_id,
                "user_id": conversation.user_id,
                "title": conversation.title,
                "created_at": conversation.created_at,
                "updated_at": conversation.updated_at,
                "messages": [
                    {
                        "id": m.id,
                        "conversation_id": m.conversation_id,
                        "role": m.role,
                        "content": m.content,
                        "citations": m.citations,
                        "usage": m.usage,
                        "created_at": m.created_at,
                    }
                    for m in messages
                ],
            }
        )
    return response


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID,
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> dict:
    conversation = (
        (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.workspace_id == workspace_id,
                    Conversation.user_id == member.id,
                )
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    messages = (
        (
            await db.execute(
                select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at, Message.role, Message.id)
            )
        )
        .scalars()
        .all()
    )
    return {
        "id": conversation.id,
        "workspace_id": conversation.workspace_id,
        "user_id": conversation.user_id,
        "title": conversation.title,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
        "messages": [
            {
                "id": m.id,
                "conversation_id": m.conversation_id,
                "role": m.role,
                "content": m.content,
                "citations": m.citations,
                "usage": m.usage,
                "created_at": m.created_at,
            }
            for m in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> dict:
    conversation = (
        (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.workspace_id == workspace_id,
                    Conversation.user_id == member.id,
                )
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    await db.execute(delete(Message).where(Message.conversation_id == conversation_id))
    await db.delete(conversation)
    await db.commit()
    return {"detail": "deleted"}


@router.post("/search")
async def search_chunks(
    workspace_id: uuid.UUID,
    query: str,
    top_k: int = Query(default=5, ge=1),
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> list[dict]:
    retrieval = RetrievalService(provider=create_embedding_provider(), top_k=top_k, reranker=create_reranker())
    try:
        chunks, _ = await retrieval.search(db, workspace_id=workspace_id, query=query)
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail="knowledge service unavailable") from error
    return [
        {
            "chunk_id": str(chunk.chunk_id),
            "document_id": str(chunk.document_id),
            "document_filename": chunk.document_filename,
            "chunk_index": chunk.chunk_index,
            "page_number": chunk.page_number,
            "content": chunk.content,
            "similarity_score": chunk.similarity_score,
            "metadata": chunk.metadata,
        }
        for chunk in chunks
    ]
