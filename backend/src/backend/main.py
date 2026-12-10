import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.auth import router as auth_router
from backend.api.chat import router as chat_router
from backend.api.deps import get_db
from backend.api.documents import router as documents_router
from backend.api.workspaces import router as workspaces_router
from backend.db.session import AsyncSessionLocal
from backend.middleware.logging import RequestLoggingMiddleware
from backend.models import Document


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Background ingestion does not survive a restart. Mark interrupted uploads as failed
    # instead of leaving them pending forever.
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(Document)
            .where(Document.status.in_(("pending", "processing")))
            .values(status="failed", error="ingestion_interrupted: server restarted before processing completed")
        )
        await session.commit()
    yield


app = FastAPI(title="KnowledgeOS", lifespan=lifespan)

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    checks: dict[str, str] = {}
    async with db as session:
        try:
            await session.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
        try:
            result = await session.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'"))
            checks["pgvector"] = "ok" if result.scalar() is not None else "missing"
        except Exception:
            checks["pgvector"] = "unavailable"
    status_value = "ok" if all(check == "ok" for check in checks.values()) else "degraded"
    return JSONResponse(status_code=200 if status_value == "ok" else 503, content={"status": status_value, "checks": checks})


app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(workspaces_router)
