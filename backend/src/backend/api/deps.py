import os
import uuid
from typing import AsyncIterator

from fastapi import Depends, HTTPException, Path, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import decode_access_token
from backend.db.session import AsyncSessionLocal
from backend.middleware.rate_limit import rate_limit
from backend.models import User, WorkspaceMember

DEV_USER_ID = uuid.UUID(os.getenv("DEV_USER_ID", "11111111-1111-1111-1111-111111111111"))

bearer_scheme = HTTPBearer(auto_error=False)


async def get_dev_user_id() -> uuid.UUID:
    return DEV_USER_ID


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated")
    try:
        user_id = decode_access_token(credentials.credentials)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token")
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user not found")
    return user


async def chat_rate_limit(request: Request, user_id: uuid.UUID = Depends(get_current_user)) -> None:
    client_ip = _client_ip(request)
    rate_limit(f"chat:{user_id}:{client_ip}", int(os.getenv("RATE_LIMIT_CHAT_PER_MINUTE", "20")), 60.0)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def login_rate_limit(request: Request) -> None:
    rate_limit(f"login:{_client_ip(request)}", int(os.getenv("RATE_LIMIT_LOGIN_PER_MINUTE", "10")), 60.0)


def register_rate_limit(request: Request) -> None:
    rate_limit(f"register:{_client_ip(request)}", int(os.getenv("RATE_LIMIT_REGISTER_PER_MINUTE", "10")), 60.0)


async def require_workspace_member(
    workspace_id: uuid.UUID = Path(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    member = (
        (
            await db.execute(
                select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id)
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="not a workspace member")
    return user
