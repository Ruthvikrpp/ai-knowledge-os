from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_db, get_current_user, login_rate_limit, register_rate_limit, require_workspace_member
from backend.auth import create_access_token, hash_password, verify_password
from backend.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    display_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=TokenResponse)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db), register_rate_limit: None = Depends(register_rate_limit)) -> TokenResponse:
    from fastapi.concurrency import run_in_threadpool

    existing = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="email already registered")
    user = User(email=payload.email, display_name=payload.display_name, password_hash=await run_in_threadpool(hash_password, payload.password))
    db.add(user)
    await db.flush()
    token = create_access_token(user.id)
    await db.commit()
    return TokenResponse(access_token=token)


@router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db), login_rate_limit: None = Depends(login_rate_limit)) -> TokenResponse:
    user = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if user is None or user.password_hash is None:
        raise HTTPException(status_code=401, detail="invalid credentials")
    from fastapi.concurrency import run_in_threadpool

    valid = await run_in_threadpool(verify_password, payload.password, user.password_hash)
    if not valid:
        raise HTTPException(status_code=401, detail="invalid credentials")
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me")
async def me(user=Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name}
