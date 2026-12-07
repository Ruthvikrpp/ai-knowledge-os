# KnowledgeOS

AI-powered personal knowledge management and RAG platform.

## Tech Stack

- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS + pnpm
- **Backend:** Python + FastAPI + SQLAlchemy (async) + Alembic + pgvector
- **Database:** PostgreSQL 16 (pgvector)

## Backend

Python environment managed by [uv](https://docs.astral.sh/uv/) (Python 3.13).

```bash
cd backend
uv run uvicorn backend.main:app --reload
```

## Frontend

```bash
cd frontend
pnpm run dev
```

## Infrastructure

PostgreSQL + pgvector via Docker Compose.

```bash
cp .env.example .env   # then set POSTGRES_PASSWORD
docker compose up -d
docker compose ps
docker compose exec postgres pg_isready -U knowledge_os -d knowledge_os
docker compose exec postgres psql -U knowledge_os -d knowledge_os -c "SELECT extname FROM pg_extension WHERE extname = 'vector';"
docker compose down
```

## Configuration

Environment variables (root `.env`):

- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` — database credentials
- `NVIDIA_API_KEY` — NVIDIA API key from <https://build.nvidia.com/settings/api-keys>
- `NVIDIA_BASE_URL` — NVIDIA NIM base URL (default `https://integrate.api.nvidia.com/v1`)
- `NVIDIA_EMBEDDING_MODEL` — embedding model (default `nvidia/llama-3.2-nv-embedqa-1b-v2`)
- `NVIDIA_EMBEDDING_DIMENSIONS` — embedding dimensions (default `1536`)
- `NVIDIA_CHAT_MODEL` — chat model
- `STORAGE_DIR` — document storage directory (default `backend/storage`)
- `DEV_USER_ID` — local development identity user UUID

## Database migrations

```bash
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

## Documents

Upload endpoint: `POST /workspaces/{workspace_id}/documents` (multipart; PDF/DOCX/MD; max 20 MB).

Development identity: a fixed local dev user (`DEV_USER_ID`) is used until Milestone 6 replaces it with real authentication.

## RAG & Chat

- `POST /workspaces/{workspace_id}/chat` — body `{ "query": "...", "conversation_id": "...", "top_k": 5 }`; runs retrieval + grounded generation, persists turns, returns answer + citations + conversation metadata.
- `GET /workspaces/{workspace_id}/conversations` — list conversations (most recent activity first).
- `GET /workspaces/{workspace_id}/conversations/{conversation_id}` — conversation details + message history with citations.
- `DELETE /workspaces/{workspace_id}/conversations/{conversation_id}` — delete conversation + messages.
- `POST /workspaces/{workspace_id}/search` — semantic search returning ranked chunks + scores (no LLM).

## Tests

```bash
cd backend
uv run pytest
```
