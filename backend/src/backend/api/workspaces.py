import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_current_user, get_db, require_workspace_member
from backend.models import Conversation, Document, Message, User, Workspace, WorkspaceMember

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class WorkspaceCreate(BaseModel):
    name: str


class WorkspaceRename(BaseModel):
    name: str


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


def _to_read(workspace: Workspace) -> WorkspaceRead:
    return WorkspaceRead(id=workspace.id, name=workspace.name, created_at=workspace.created_at, updated_at=workspace.updated_at)


async def _get_owner_workspace(db: AsyncSession, workspace_id: uuid.UUID, user: User) -> Workspace:
    member = (
        (
            await db.execute(
                select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id)
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="not a workspace member")
    if member.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="only workspace owners can perform this action")
    workspace = (await db.execute(select(Workspace).where(Workspace.id == workspace_id))).scalar_one_or_none()
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="workspace not found")
    return workspace


@router.post("", response_model=WorkspaceRead)
async def create_workspace(payload: WorkspaceCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> WorkspaceRead:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="workspace name required")
    workspace = Workspace(name=name)
    db.add(workspace)
    await db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db.commit()
    return _to_read(workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
async def rename_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceRename,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceRead:
    workspace = await _get_owner_workspace(db, workspace_id, user)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="workspace name required")
    workspace.name = name
    await db.commit()
    await db.refresh(workspace)
    return _to_read(workspace)


@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    workspace = await _get_owner_workspace(db, workspace_id, user)
    await db.delete(workspace)
    await db.commit()
    return {"detail": "deleted"}


@router.get("", response_model=list[WorkspaceRead])
async def list_workspaces(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[WorkspaceRead]:
    result = await db.execute(
        select(Workspace).join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id).where(
            WorkspaceMember.user_id == user.id
        )
    )
    workspaces = result.scalars().all()
    return [_to_read(workspace) for workspace in workspaces]


@router.get("/{workspace_id}/usage")
async def get_workspace_usage(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    member: User = Depends(require_workspace_member),
) -> dict:
    result = await db.execute(
        select(Message.usage)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == member.id,
            Message.role == "assistant",
        )
    )
    totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "requests": 0}
    for row in result.all():
        usage = row[0]
        if not usage:
            continue
        totals["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        totals["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        totals["total_tokens"] += int(usage.get("total_tokens") or 0)
        totals["requests"] += 1

    document_result = await db.execute(
        select(Document.usage).where(Document.workspace_id == workspace_id, Document.uploaded_by == member.id)
    )
    for row in document_result.all():
        usage = row[0]
        if not usage:
            continue
        totals["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        totals["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        totals["total_tokens"] += int(usage.get("total_tokens") or 0)

    return totals
