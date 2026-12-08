import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from backend.api.auth import router as auth_router
from backend.api.chat import router as chat_router
from backend.api.documents import router as documents_router
from backend.api.workspaces import router as workspaces_router
from backend.db.session import AsyncSessionLocal
from backend.middleware.logging import RequestLoggingMiddleware

app = FastAPI(title="KnowledgeOS")

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    checks: dict[str, str] = {}
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'"))
            checks["pgvector"] = "ok" if result.scalar() is not None else "missing"
    except Exception:
        checks["pgvector"] = "unavailable"
    return {"status": "ok" if all(check == "ok" for check in checks.values()) else "degraded", "checks": checks}


app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(workspaces_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
