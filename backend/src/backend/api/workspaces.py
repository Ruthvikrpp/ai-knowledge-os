import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_current_user, get_db
from backend.models import User, Workspace, WorkspaceMember

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class WorkspaceCreate(BaseModel):
    name: str


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


def _to_read(workspace: Workspace) -> WorkspaceRead:
    return WorkspaceRead(id=workspace.id, name=workspace.name, created_at=workspace.created_at, updated_at=workspace.updated_at)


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


@router.get("", response_model=list[WorkspaceRead])
async def list_workspaces(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[WorkspaceRead]:
    result = await db.execute(
        select(Workspace).join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id).where(
            WorkspaceMember.user_id == user.id
        )
    )
    workspaces = result.scalars().all()
    return [_to_read(workspace) for workspace in workspaces]
