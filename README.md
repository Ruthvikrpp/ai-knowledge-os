# KnowledgeOS

AI-powered personal knowledge management and RAG platform.

## Overview

KnowledgeOS lets users upload documents (PDF/DOCX/Markdown), automatically builds a searchable vector index, and answers natural-language questions over their corpus with cited sources.

## Features

- **Hybrid retrieval**: pgvector cosine vector search fused with PostgreSQL full-text (tsvector) search via Reciprocal Rank Fusion (RRF, k=60), then reranked (NVIDIA NIM reranker with deterministic fallback).
- **Grounded chat**: answers are generated from retrieved chunks only; citations map answers back to source documents/chunks.
- **Background ingestion**: uploads return `202 Accepted`; FastAPI background tasks (isolated DB session per task) chunk + embed + store documents. Failures persist `status="failed"` with a safe error; uploads interrupted by a restart are marked failed on startup instead of staying `pending` forever.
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
    B->>DB: Insert Document (status=pending)
    B->>B: Background task: status=processing, chunk + embed + store
    B->>DB: Update status=completed (or failed + error)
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
- **Auth**: `JWT_SECRET` (required in production; local dev fallback), `JWT_EXPIRE_MINUTES`, `DEV_USER_ID`
- **Runtime**: `ENVIRONMENT` (default `development`; set to `production` in production deployments)
- **CORS**: `CORS_ORIGINS`
- **NVIDIA NIM**: `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `NVIDIA_EMBEDDING_MODEL` (default `nvidia/nemotron-3.5-embed-1b`), `NVIDIA_EMBEDDING_DIMENSIONS` (default `1536`), `NVIDIA_CHAT_MODEL` (default `nvidia/nemotron-3.5-bolt-e4b`)
- **RAG**: `RAG_TOP_K`, `RAG_CONTEXT_MAX_CHARS`
- **Chat**: `CHAT_TEMPERATURE`, `CHAT_MAX_TOKENS`
- **Rerank**: `RERANK_ENABLED`, `RERANK_TOP_N`
- **Rate limits**: `RATE_LIMIT_LOGIN_PER_MINUTE` (default 10), `RATE_LIMIT_CHAT_PER_MINUTE` (default 20)
- **Storage**: `STORAGE_DIR`

### Provider models

KnowledgeOS uses the NVIDIA NIM OpenAI-compatible API. Defaults are verified against the live NIM catalog:

- Embeddings: `nvidia/nemotron-3.5-embed-1b`, `input_type=passage|query`, `dimensions=1536`
- Chat: `nvidia/nemotron-3.5-bolt-e4b`

Check the key and models without touching application data:

```bash
curl -s https://integrate.api.nvidia.com/v1/models -H "Authorization: Bearer $NVIDIA_API_KEY" | head
curl -s https://integrate.api.nvidia.com/v1/embeddings \
  -H "Content-Type: application/json" -H "Authorization: Bearer $NVIDIA_API_KEY" \
  -d '{"model":"nvidia/nemotron-3.5-embed-1b","input":["ping"],"input_type":"query","dimensions":1536}'
```

NVIDIA retires models on a schedule; a `410 Gone` means the configured model ID is no longer served. Override `NVIDIA_EMBEDDING_MODEL`, `NVIDIA_CHAT_MODEL`, and `NVIDIA_EMBEDDING_DIMENSIONS` in `.env` to switch, then re-upload documents.

The embedding model is part of the vector contract. Chunks embedded with a different (for example retired) model remain in the database and are still searchable via full-text search, but their cosine similarity against new query vectors is not meaningful. There is no automatic re-embedding: re-upload the source documents to rebuild their vectors with the current model.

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

## Troubleshooting

- `410 Gone` from NVIDIA NIM: the configured model was retired. List current models, set `NVIDIA_EMBEDDING_MODEL` / `NVIDIA_CHAT_MODEL`, and re-upload documents.
- Document stuck `pending`/`processing` after a restart: the backend marks interrupted uploads `failed` with `ingestion_interrupted` on the next startup. Re-upload the file.
- Document `failed`: the document row shows a safe error such as `ingestion_failed: UnsupportedFileError`; the backend log has the underlying cause.
- `/health` returns 503: inspect `checks.database` and `checks.pgvector`.
- Chat or search returns `502 knowledge service unavailable`: the embedding or chat provider is unavailable or misconfigured. Verify `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, and the model IDs.
- Production auth fails to start: `ENVIRONMENT=production` requires a non-empty `JWT_SECRET`.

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
