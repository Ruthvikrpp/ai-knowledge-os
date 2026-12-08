# KnowledgeOS

AI-powered personal knowledge management and RAG platform.

## Overview

KnowledgeOS lets users upload documents (PDF/DOCX/Markdown), automatically builds a searchable vector index, and answers natural-language questions over their corpus with cited sources.

## Features

- **Hybrid retrieval**: pgvector cosine vector search fused with PostgreSQL full-text (tsvector) search via Reciprocal Rank Fusion (RRF, k=60), then reranked (NVIDIA NIM reranker with deterministic fallback).
- **Grounded chat**: answers are generated from retrieved chunks only; citations map answers back to source documents/chunks.
- **Background ingestion**: uploads return `202 Accepted`; FastAPI background tasks (isolated DB session per task) chunk + embed + store documents; failures persist `status="failed"`.
- **Usage tracking**: token usage (LLM + embeddings) recorded per chat turn/ingestion, exposed via `GET /workspaces/{ws}/usage`.
- **Security & multi-tenancy**: JWT auth (bcrypt), workspace-scoped resources, cross-workspace access returns 403, upload validation (MIME/size/path-traversal), rate limits on auth and chat.
- **Observability**: JSON request-logging middleware (request_id, method, path, status, duration_ms, workspace_id), enhanced `/health` (DB + pgvector checks).

## Tech Stack

- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS + pnpm
- **Backend:** Python + FastAPI + SQLAlchemy (async) + Alembic + pgvector + LangChain-style RAG services
- **Database:** PostgreSQL 16 (pgvector)

## Architecture

### Ingestion

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as Backend
    participant DB as Postgres

    U->>F: Upload PDF/DOCX/MD
    F->>B: POST /workspaces/{ws}/documents (multipart)
    B->>B: Validate filename / MIME / size
    B->>DB: Insert Document (status=processing)
    B->>B: Background task: chunk + embed + store
    B->>DB: Update status=completed
```

### Hybrid retrieval + reranking

```mermaid
flowchart LR
    Q[Query] --> E[Embed query]
    E --> V[pgvector cosine search]
    E --> L[tsvector full-text search]
    V --> RRF[RRF fusion k=60]
    L --> RRF
    RRF --> RR[Reranker / NVIDIA NIM]
    RR --> TOP[Top-k results]
```

### Citations

```mermaid
flowchart LR
    R[Retrieved chunks + sources] --> A[Answer]
    A --> P[Parse source references]
    P --> C[Citations on answer]
```

## Getting Started

### Docker (full stack)

```bash
cp .env.example .env   # then set POSTGRES_PASSWORD and NVIDIA_API_KEY
docker compose up -d --build
docker compose ps
docker compose exec postgres pg_isready -U knowledge_os -d knowledge_os
docker compose exec postgres psql -U knowledge_os -d knowledge_os -c "SELECT extname FROM pg_extension WHERE extname = 'vector';"
docker compose down
```

Services: `postgres` (pgvector/pg16), `backend` (FastAPI + uvicorn + alembic on :8000), `frontend` (Next.js on :3000).

### Local development

```bash
docker compose up -d postgres   # database only
cd backend
uv run alembic upgrade head
uv run uvicorn backend.main:app --reload
cd ../frontend
pnpm run dev
```

## Configuration

Environment variables (root `.env`):

- **Database**: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (or `DATABASE_URL`)
- **Auth**: `JWT_SECRET`, `JWT_EXPIRE_MINUTES`, `DEV_USER_ID`
- **CORS**: `CORS_ORIGINS`
- **NVIDIA NIM**: `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `NVIDIA_EMBEDDING_MODEL`, `NVIDIA_EMBEDDING_DIMENSIONS`, `NVIDIA_CHAT_MODEL`
- **RAG**: `RAG_TOP_K`, `RAG_CONTEXT_MAX_CHARS`
- **Chat**: `CHAT_TEMPERATURE`, `CHAT_MAX_TOKENS`
- **Rerank**: `RERANK_ENABLED`, `RERANK_TOP_N`
- **Rate limits**: `RATE_LIMIT_LOGIN_PER_MINUTE` (default 10), `RATE_LIMIT_CHAT_PER_MINUTE` (default 20)
- **Storage**: `STORAGE_DIR`

## API Highlights

- `POST /auth/register`, `POST /auth/login`: JWT auth
- `GET /auth/me`: current user
- `POST /workspaces`: create workspace; `GET /workspaces/{ws}/usage`: token usage summary
- `POST /workspaces/{ws}/documents`: upload (multipart; PDF/DOCX/MD; max 20 MB) → `202 Accepted` (background processing)
- `POST /workspaces/{ws}/chat`: body `{ "query": "...", "conversation_id": "...", "top_k": 5 }`; returns answer + citations + usage
- `POST /workspaces/{ws}/search`: hybrid search (vector + tsvector + RRF + rerank)
- `GET /workspaces/{ws}/conversations`, `GET .../conversations/{id}`, `DELETE .../conversations/{id}`

## Database migrations

```bash
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

## Tests

```bash
cd backend
uv run pytest
```

Frontend checks:

```bash
cd frontend
pnpm exec tsc --noEmit
pnpm run lint
pnpm run build
```
