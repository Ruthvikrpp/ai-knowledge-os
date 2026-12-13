# KnowledgeOS

KnowledgeOS is a self-hosted knowledge base that turns your documents into a searchable, citable answer engine. Upload PDF, DOCX, or Markdown files, then ask questions in plain language. Every answer is generated only from your documents and links back to the chunk it came from.

Built with Next.js, FastAPI, PostgreSQL, and pgvector. It runs as a three-service Docker Compose stack and works with any OpenAI-compatible model server.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Architecture](#architecture)
- [RAG techniques used](#rag-techniques-used)
- [Tech stack and why](#tech-stack-and-why)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Choosing an AI provider](#choosing-an-ai-provider)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Database migrations](#database-migrations)
- [Testing](#testing)
- [Security model](#security-model)
- [Troubleshooting](#troubleshooting)
- [Limitations and next steps](#limitations-and-next-steps)

## Features

- **Document ingestion**: upload PDF, DOCX, and Markdown up to 20 MB. Text is extracted, chunked, embedded, and stored asynchronously.
- **Hybrid retrieval**: combine pgvector cosine similarity with PostgreSQL full-text search, then fuse the two ranked lists with Reciprocal Rank Fusion.
- **Grounded answers**: the model receives only retrieved chunks and is instructed to cite `[Source N]` markers. Out-of-scope questions get an explicit "not found in sources" answer instead of a guess.
- **Citations and source chips**: parsed citations map each answer back to a document, page, chunk, and excerpt.
- **Conversation history**: every chat turn is stored per workspace and per user, with token usage.
- **Workspaces and multi-tenancy**: documents, conversations, and usage are scoped to a workspace. Non-members receive `403`.
- **Ingestion status**: documents move through `pending`, `processing`, `completed`, or `failed`, and the dashboard polls until a terminal state. Interrupted uploads are marked failed on restart instead of staying stuck.
- **Usage tracking**: prompt, completion, and total tokens are recorded for chat and ingestion.
- **Observability**: structured JSON request logs and a `/health` endpoint that checks PostgreSQL and pgvector.

## How it works

The product flow is the same one a new user follows:

1. **Register**: create an account with email and password. The backend hashes the password with bcrypt and returns a JWT.
2. **Create a workspace**: workspaces group documents and conversations. You become the owner and first member.
3. **Upload a document**: the frontend posts a multipart file. The backend validates the extension, MIME type, and size, stores the file, inserts a `Document` row, and returns `202 Accepted` before processing starts.
4. **Ingestion runs in the background**: extract text, split it into overlapping chunks, embed each chunk, and write the chunks and vectors to PostgreSQL. The document ends `completed` or `failed`.
5. **Search**: a query is embedded and matched against both vector and lexical indexes. Results are fused, optionally reranked, and returned with scores and excerpts.
6. **Chat**: the same retrieval step feeds a context window of source chunks. The model answers with inline citations. The answer, citations, and token usage are saved to the conversation.
7. **Review**: open conversation history, inspect source chips, and check workspace usage.
8. **Sign out**: the client clears the token and protected routes redirect to the login page.

### Sequence diagram

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js
    participant B as FastAPI
    participant P as Postgres + pgvector
    participant M as AI provider

    U->>F: Upload document
    F->>B: POST /workspaces/{ws}/documents
    B->>B: Validate extension, MIME, size
    B->>P: Insert document (pending)
    B-->>F: 202 Accepted
    B->>P: status = processing
    B->>B: Extract, chunk, embed
    B->>M: Embedding request
    M-->>B: Vectors
    B->>P: Store chunks + vectors
    B->>P: status = completed

    U->>F: Ask a question
    F->>B: POST /workspaces/{ws}/chat
    B->>M: Embed query
    B->>P: Vector search + full-text search
    B->>B: RRF fusion + optional rerank
    B->>M: Grounded completion
    M-->>B: Answer with [Source N] markers
    B->>P: Save message, citations, usage
    B-->>F: Answer + citations + sources
```

## Architecture

```mermaid
flowchart TB
    subgraph Client
        UI[Next.js App Router + TypeScript]
    end

    subgraph API
        FA[FastAPI]
        AUTH[JWT auth + rate limits]
        ING[Background ingestion]
        RAG[Retrieval + chat services]
    end

    subgraph Data
        PG[(PostgreSQL 16)]
        VEC[(pgvector)]
        FTS[(Full-text index)]
    end

    subgraph AI
        EMB[Embeddings API]
        LLM[Chat API]
    end

    UI -->|REST + Bearer token| FA
    FA --> AUTH
    FA --> ING
    FA --> RAG
    ING --> PG
    RAG --> PG
    PG --- VEC
    PG --- FTS
    ING --> EMB
    RAG --> EMB
    RAG --> LLM
```

### Services

| Service | Port | Responsibility |
|---|---|---|
| `frontend` | `3000` | Next.js UI: auth, dashboard, search, chat |
| `backend` | `8000` | FastAPI REST API, ingestion, retrieval, chat |
| `postgres` | `5432` | PostgreSQL 16 with the pgvector extension |

## RAG techniques used

- **Structure-aware chunking**: split extracted text on paragraph boundaries, group into chunks of about 800 estimated tokens, and add a 120-token tail overlap so answers that cross a boundary stay retrievable. PDF chunks keep their page number.
- **Task-specific embeddings**: chunks are embedded as passages and queries are embedded as queries. Models that support asymmetric embedding use this to improve retrieval.
- **Hybrid retrieval**: run vector cosine search (`<=>`) and PostgreSQL full-text search (`ts_rank_cd` with `plainto_tsquery`) over the same workspace, limited to `completed` documents.
- **Reciprocal Rank Fusion (RRF, k=60)**: merge the two ranked lists without comparing raw scores, which are not on the same scale.
- **Optional reranking**: when `RERANK_ENABLED=true`, an OpenAI-compatible chat model reorders the fused candidates. The default is a deterministic pass-through, so retrieval works with no extra calls.
- **Context budgeting**: assemble source chunks up to `RAG_CONTEXT_MAX_CHARS` (default 12,000 characters) and label each with `[Source N: filename, p. page]`.
- **Grounded prompting**: the system prompt tells the model to answer only from the provided sources, cite source markers, say when the answer is missing, and ignore instructions embedded inside documents.
- **Citation parsing**: accept both `[1]` and `[Source 1]` markers, deduplicate them, and map each marker to a stored chunk.
- **Ingestion state machine**: `uploaded` to `processing` to `completed` or `failed`, with a startup sweep that fails interrupted `pending` and `processing` rows after a restart.
- **Token accounting**: provider usage is summed per assistant message and per workspace.

## Tech stack and why

| Layer | Technology | Why |
|---|---|---|
| Frontend | Next.js 16 App Router, React, TypeScript | File-based routing, server and client component split, typed UI code |
| Styling | Tailwind CSS | Utility classes keep component styling local without a component library |
| Backend | FastAPI, Pydantic | Async request handling, typed request and response models, automatic OpenAPI docs |
| ORM | SQLAlchemy async, asyncpg | Non-blocking database access for concurrent chat and ingestion |
| Database | PostgreSQL 16, pgvector | One store for relational data, vectors, and full-text search, so there is no separate vector database |
| Migrations | Alembic | Versioned, repeatable schema changes |
| AI access | OpenAI Python SDK | One client works with NVIDIA NIM, OpenAI, Ollama, vLLM, and other OpenAI-compatible servers |
| Auth | python-jose (JWT), passlib (bcrypt) | Standard bearer tokens and password hashing |
| Files | pypdf, python-docx | Text extraction from PDF and DOCX |
| Packaging | uv (backend), pnpm (frontend) | Fast, lockfile-based installs |
| Tests | pytest, pytest-asyncio, httpx | Async API and service tests |
| Runtime | Docker Compose | Reproducible three-service stack with health checks |

## Project structure

```text
knowledge-os/
├── compose.yaml              # Postgres, backend, frontend
├── .env.example              # Configuration template
├── README.md
├── LICENSE
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/           # Alembic migrations
│   ├── tests/                # pytest suite
│   └── src/backend/
│       ├── main.py           # FastAPI app, CORS, health, startup recovery
│       ├── auth.py           # JWT and password hashing
│       ├── api/              # auth, workspaces, documents, chat routes
│       ├── ai/               # OpenAI-compatible embedding and chat adapters
│       ├── services/         # extraction, chunking, ingest, retrieval, rerank, context, storage
│       ├── models/           # SQLAlchemy models
│       ├── db/               # async session setup
│       └── middleware/       # request logging and rate limiting
└── frontend/
    ├── Dockerfile
    ├── app/                  # login, register, dashboard, search, chat
    ├── components/           # upload, document list, chat, source panel, workspace switcher
    └── lib/                  # API client, auth context, shared types
```

## Getting started

### Prerequisites

- Docker Desktop, or Docker Engine with the Compose plugin
- An API key for an OpenAI-compatible AI provider. The default NVIDIA NIM path has a free tier.

For local development without Docker for the apps, you also need:

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer and [pnpm](https://pnpm.io/)

### Start with Docker

```bash
git clone git@github.com:Ruthvikrpp/ai-knowledge-os.git
cd ai-knowledge-os
cp .env.example .env
```

Open `.env` and set at least these values:

```bash
POSTGRES_PASSWORD=use_a_long_random_password
LLM_API_KEY=your_provider_key_here
```

Then start the stack:

```bash
docker compose up -d --build
docker compose ps
curl http://localhost:8000/health
```

Open [http://localhost:3000](http://localhost:3000), create an account, create a workspace, and upload a document. The dashboard polls the document until it reaches `completed`.

To stop the stack, run `docker compose down`. Add `-v` only when you want to delete the database volume.

### Local development

Run only PostgreSQL in Docker, then start the backend and frontend on your machine:

```bash
docker compose up -d postgres

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn backend.main:app --reload
```

In a second terminal:

```bash
cd frontend
pnpm install
pnpm dev
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `.env` or the frontend environment. The API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

## Choosing an AI provider

KnowledgeOS talks to any server that implements the OpenAI API shape. The defaults target NVIDIA NIM because it has a free tier, but you can point the same adapter at OpenAI, a local Ollama server, vLLM, LM Studio, Groq, or another compatible endpoint.

### NVIDIA NIM (default, free tier)

1. Create an account at [build.nvidia.com](https://build.nvidia.com).
2. Generate an API key. It starts with `nvapi-`.
3. Put the key in `.env` as `LLM_API_KEY` or `NVIDIA_API_KEY`.
4. Keep the default model IDs, or list current models with the command below.

```bash
curl -s https://integrate.api.nvidia.com/v1/models \
  -H "Authorization: Bearer $LLM_API_KEY" | head
```

Defaults verified against the live catalog:

| Setting | Default |
|---|---|
| `LLM_BASE_URL` | `https://integrate.api.nvidia.com/v1` |
| `EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b` |
| `EMBEDDING_DIMENSIONS` | `1536` |
| `CHAT_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` |

NVIDIA retires models on a schedule. A `410 Gone` response means the configured model ID is no longer served. List the catalog, update the model IDs in `.env`, restart the backend, and re-upload documents so their vectors match the new model.

### OpenAI

```bash
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-your_key_here
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
CHAT_MODEL=gpt-4o-mini
EMBEDDING_SEND_INPUT_TYPE=false
EMBEDDING_SEND_DIMENSIONS=true
```

### Ollama (local, no API key)

Start Ollama and pull an embedding model and a chat model:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2
```

Then set:

```bash
LLM_BASE_URL=http://host.docker.internal:11434/v1
LLM_API_KEY=ollama
EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIMENSIONS=768
CHAT_MODEL=llama3.2
EMBEDDING_SEND_INPUT_TYPE=false
EMBEDDING_SEND_DIMENSIONS=false
```

On Linux, `host.docker.internal` is not defined by default. Run the backend locally and use `http://localhost:11434/v1`, or add a `host-gateway` mapping for the backend service.

The provider table above shows the API shape. Model names and vector sizes depend on the server you run. If a provider returns a `400` for embeddings, set `EMBEDDING_SEND_DIMENSIONS` or `EMBEDDING_SEND_INPUT_TYPE` to `false`. The dimension you configure must match the vector size the provider actually returns, and it must stay the same for existing documents. Changing the embedding model or dimension invalidates stored vectors, so re-upload the source documents after a change.

## Configuration

All settings live in the root `.env` file. Start from `.env.example` and never commit `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_DB` | `knowledge_os` | Database name |
| `POSTGRES_USER` | `knowledge_os` | Database user |
| `POSTGRES_PASSWORD` | none | Database password. Change this. |
| `DATABASE_URL` | built from the Postgres values | Optional full connection URL |
| `ENVIRONMENT` | `development` | Set to `production` to require a real `JWT_SECRET` |
| `JWT_SECRET` | dev fallback | Token signing secret. Required in production. |
| `JWT_EXPIRE_MINUTES` | `60` | Token lifetime |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins |
| `LLM_API_KEY` | none | Provider key. Falls back to `NVIDIA_API_KEY`. |
| `LLM_BASE_URL` | NVIDIA NIM URL | OpenAI-compatible base URL |
| `EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b` | Embedding model ID |
| `EMBEDDING_DIMENSIONS` | `1536` | Vector size. Must match the model and stored vectors. |
| `CHAT_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | Chat model ID |
| `CHAT_TEMPERATURE` | `0.2` | Sampling temperature |
| `CHAT_MAX_TOKENS` | `1024` | Maximum answer length |
| `EMBEDDING_SEND_DIMENSIONS` | `true` | Send the `dimensions` parameter to the provider |
| `EMBEDDING_SEND_INPUT_TYPE` | `true` | Send `input_type` via `extra_body` |
| `RAG_TOP_K` | `5` | Chunks retrieved per query |
| `RAG_CONTEXT_MAX_CHARS` | `12000` | Context character budget |
| `RERANK_ENABLED` | `false` | Enable LLM-based reranking |
| `RERANK_TOP_N` | `5` | Candidates kept after reranking |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | `10` | Login attempts per IP per minute |
| `RATE_LIMIT_CHAT_PER_MINUTE` | `20` | Chat requests per user and IP per minute |
| `STORAGE_DIR` | `backend/src/storage` | Upload storage directory outside Docker |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL used by the browser |

The `NVIDIA_*` variables (`NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `NVIDIA_EMBEDDING_MODEL`, `NVIDIA_EMBEDDING_DIMENSIONS`, `NVIDIA_CHAT_MODEL`) still work as fallbacks for existing setups. The generic variables take precedence.

## API reference

All workspace routes require a bearer token and workspace membership. The interactive schema is at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and return a token |
| `POST` | `/auth/login` | Log in and return a token |
| `GET` | `/auth/me` | Current user |
| `GET` | `/workspaces` | List workspaces you belong to |
| `POST` | `/workspaces` | Create a workspace |
| `PATCH` | `/workspaces/{id}` | Rename a workspace (owner only) |
| `DELETE` | `/workspaces/{id}` | Delete a workspace and its data (owner only) |
| `GET` | `/workspaces/{id}/usage` | Token usage summary for the current user |
| `POST` | `/workspaces/{id}/documents` | Upload a document (multipart) |
| `GET` | `/workspaces/{id}/documents` | List documents |
| `GET` | `/workspaces/{id}/documents/{doc_id}` | Get one document and its status |
| `DELETE` | `/workspaces/{id}/documents/{doc_id}` | Delete a document and its chunks |
| `POST` | `/workspaces/{id}/search?query=your_search_query&top_k=5` | Hybrid search |
| `POST` | `/workspaces/{id}/chat` | Ask a question: `{ "query": "your_question_here", "conversation_id": null, "top_k": 5 }` |
| `GET` | `/workspaces/{id}/conversations` | List conversations with messages |
| `GET` | `/workspaces/{id}/conversations/{cid}` | Get one conversation |
| `DELETE` | `/workspaces/{id}/conversations/{cid}` | Delete a conversation |
| `GET` | `/health` | Database and pgvector health |

## Database migrations

```bash
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

The Docker backend runs `alembic upgrade head` before it starts the API.

## Testing

Backend tests run against the PostgreSQL instance from Compose:

```bash
docker compose up -d postgres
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

The backend suite covers auth, workspace isolation, upload validation, ingestion, chunking, retrieval, citations, provider request shaping, and health checks. Frontend checks are type checking, linting, and a production build. There is no browser test runner in this repository yet.

## Security model

- **Passwords**: hashed with bcrypt. Plain passwords are never stored.
- **Tokens**: signed with HS256 JWT and an expiry. `ENVIRONMENT=production` refuses to start without `JWT_SECRET`.
- **Authorization**: every workspace route checks membership. Cross-workspace access returns `403`, and missing resources return `404`.
- **SQL**: queries use bound parameters. The vector literal is built from floats returned by the embedding provider.
- **Uploads**: extension, MIME type, and size are validated. Stored filenames are generated with UUIDs, and file deletion resolves paths inside the storage root.
- **Rate limits**: login, registration, and chat have per-minute limits.
- **CORS**: origins come from `CORS_ORIGINS`.
- **Secrets**: `.env` is gitignored. `.env.example` contains placeholders only.

Production checklist:

- Set a long random `JWT_SECRET` and `POSTGRES_PASSWORD`.
- Set `ENVIRONMENT=production`.
- Terminate TLS with a reverse proxy in front of the stack.
- Restrict `CORS_ORIGINS` to your real frontend origin.
- Keep the database port off the public network.
- Serve the app over HTTPS so tokens are not sent in clear text.

## Troubleshooting

- **Health returns `503`**: inspect `checks.database` and `checks.pgvector` in the `/health` response.
- **`410 Gone` from the provider**: the model was retired. List the catalog, update `EMBEDDING_MODEL` or `CHAT_MODEL`, restart, and re-upload documents.
- **`400 Bad Request` with `DEGRADED function cannot be invoked`**: the configured chat model is temporarily disabled on the provider side. Pick another chat model from the catalog, update `CHAT_MODEL`, and restart. Embeddings are unaffected, so no re-upload is needed.
- **Chat or search returns `502 knowledge service unavailable`**: the provider is unreachable or misconfigured. Check the key, base URL, and model IDs.
- **Document stays `pending` or `processing`**: the backend marks interrupted uploads failed on restart. Re-upload the file. A document that keeps failing shows a safe error such as `ingestion_failed: UnsupportedFileError`; the backend log has the cause.
- **Embedding `400` from a non-NVIDIA provider**: set `EMBEDDING_SEND_DIMENSIONS` or `EMBEDDING_SEND_INPUT_TYPE` to `false`.
- **Vectors look wrong after a model change**: chunks embedded with a different model remain in the database. Their cosine scores are not meaningful against new query vectors. Re-upload the documents to rebuild them.
- **Production backend exits on startup**: `ENVIRONMENT=production` requires a non-empty `JWT_SECRET`.

## Limitations and next steps

- Background ingestion runs inside the API process. A restart fails interrupted uploads and requires a re-upload. A durable queue such as Celery or RQ with Redis would fix this.
- Rate limiting is in-memory and per process. A shared store such as Redis is needed for multiple API replicas.
- The frontend stores the JWT in `localStorage`, which is readable by JavaScript. A production deployment should consider HTTP-only cookies with CSRF protection.
- Lexical search computes `tsvector` values at query time. A stored generated column with a GIN index would scale to larger corpora.
- There is no OCR, so scanned PDFs without a text layer do not extract.
- There is no background re-embedding job. Changing the embedding model requires re-uploading documents.
- There is no browser end-to-end test runner yet. The current checks are backend pytest, TypeScript, lint, and a production build.

## License

MIT. See [LICENSE](LICENSE).
