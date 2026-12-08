import uuid
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai import ChatProvider, EmbeddingProvider
from backend.models import Conversation, Message, Workspace
from backend.services.context import build_context, build_messages, parse_citations
from backend.services.retrieval import RetrievalService, RetrievedChunk


@dataclass
class ChatResponse:
    answer: str
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    citations: list[dict]
    sources: list[dict]
    usage: Optional[dict] = None


class RAGChatService:
    def __init__(
        self,
        retrieval: RetrievalService,
        chat: ChatProvider,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        history_window: int = 10,
    ) -> None:
        self.retrieval = retrieval
        self.chat = chat
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.history_window = history_window

    async def answer(
        self,
        db: AsyncSession,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        query: str,
        conversation_id: Optional[uuid.UUID] = None,
        top_k: int = 5,
    ) -> ChatResponse:
        workspace = (await db.execute(select(Workspace).where(Workspace.id == workspace_id))).scalar_one_or_none()
        if workspace is None:
            raise LookupError("workspace not found")

        conversation = None
        if conversation_id is not None:
            conversation = (
                (
                    await db.execute(
                        select(Conversation).where(
                            Conversation.id == conversation_id,
                            Conversation.workspace_id == workspace_id,
                            Conversation.user_id == user_id,
                        )
                    )
                ).scalar_one_or_none()
            )
            if conversation is None:
                raise LookupError("conversation not found")

        is_new = conversation is None
        if is_new:
            conversation = Conversation(workspace_id=workspace_id, user_id=user_id, title=query[:60] or "New conversation")
            db.add(conversation)
            await db.flush()

        user_message = Message(conversation_id=conversation.id, role="user", content=query)
        db.add(user_message)
        await db.flush()

        history = (
            (
                await db.execute(
                    select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at, Message.id)
                )
            )
            .scalars()
            .all()
        )[-self.history_window :]

        chunks, retrieval_usage = await self.retrieval.search(db, workspace_id=workspace_id, query=query)

        context, sources = build_context(chunks)
        messages = build_messages(query=query, context=context, history=[{"role": m.role, "content": m.content} for m in history])
        completion = self.chat.create_completion(messages, temperature=self.temperature, max_tokens=self.max_tokens)
        answer = completion.answer
        usage: Optional[dict] = dict(completion.usage) if completion.usage else None
        if retrieval_usage:
            usage = dict(usage or {})
            usage["prompt_tokens"] = int(usage.get("prompt_tokens") or 0) + int(retrieval_usage.get("prompt_tokens") or 0)
            usage["completion_tokens"] = int(usage.get("completion_tokens") or 0)
            usage["total_tokens"] = int(usage.get("total_tokens") or 0) + int(retrieval_usage.get("total_tokens") or 0)
        citations = parse_citations(answer, chunks)

        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            citations=citations,
            usage=usage,
        )
        db.add(assistant_message)
        await db.flush()

        response = ChatResponse(
            answer=answer,
            conversation_id=conversation.id,
            message_id=assistant_message.id,
            citations=citations,
            sources=sources,
            usage=usage,
        )
        await db.commit()
        return response
