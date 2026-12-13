# KnowledgeOS

KnowledgeOS is a self-hosted knowledge base that answers questions from uploaded documents. It extracts text from PDF, DOCX, and Markdown files, stores chunk embeddings in PostgreSQL through pgvector, and generates answers grounded in the retrieved content. Each answer includes citations to the source document and page.

The application is a three-service stack: a Next.js frontend, a FastAPI backend, and PostgreSQL with pgvector, all run through Docker Compose. The AI layer defaults to NVIDIA NIM and supports any OpenAI-compatible endpoint, including OpenAI, Ollama, vLLM, and LM Studio.

## Features

- Document upload for PDF, DOCX, and Markdown files up to 20 MB, with text extraction, chunking, and embedding performed in the background.
- Hybrid retrieval that combines pgvector cosine similarity with PostgreSQL full-text search, merged through Reciprocal Rank Fusion.
- Grounded chat responses that use only retrieved chunks and cite them inline as `[Source N]`.
- Source references under each answer, including document name and page.
- Conversation history stored per workspace and per user, with token usage per message.
- Workspace isolation: documents, conversations, and usage are scoped to a workspace, and non-members receive a 403 response.
- Document status tracking (`pending`, `processing`, `completed`, `failed`) with dashboard polling. Uploads interrupted by a restart are marked failed rather than left in progress.
- Token usage tracking for chat and ingestion.
- Structured request logging and a `/health` endpoint that verifies PostgreSQL and pgvector.

## How it works

1. A user registers. Passwords are hashed with bcrypt and the API returns a JWT.
2. The user creates a workspace and becomes its owner and first member.
3. The user uploads a document. The backend validates the extension, MIME type, and size, stores the file, inserts a `Document` row, and returns `202 Accepted` before processing begins.
4. Ingestion runs in the background. The text is extracted, split into overlapping chunks, embedded, and written to PostgreSQL. The document ends as `completed` or `failed`.
5. A search request embeds the query and matches it against both the vector index and the full-text index. The ranked lists are fused and optionally reranked.
6. A chat request runs the same retrieval step, builds a context window from the retrieved chunks, and requests a grounded completion. The answer, citations, and usage are stored.
7. Conversation history and workspace usage remain available for later review.

Upload and chat flow:

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js
    participant B as FastAPI
    participant P as Postgres + pgvector
    participant M as AI provider

    U->>F: Upload document
    F->>B: POST /workspaces/{ws}/documents
    B->>P: Insert document (pending)
    B-->>F: 202 Accepted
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

| Service | Port | Responsibility |
|---|---|---|
| `frontend` | `3000` | Next.js UI: authentication, dashboard, search, chat |
| `backend` | `8000` | FastAPI API, ingestion, retrieval, chat |
| `postgres` | `5432` | PostgreSQL 16 with pgvector |

## Retrieval pipeline

The retrieval design favors predictable behavior over extra model calls.

- **Chunking** splits extracted text on paragraph boundaries, groups it into chunks of approximately 800 tokens, and applies a 120-token overlap so answers that cross a boundary remain retrievable. PDF chunks retain their page number for citations.
- **Task-specific embeddings** send document chunks as `passage` and queries as `query`. Providers that support asymmetric embeddings use this distinction to improve retrieval quality.
- **Hybrid search** runs vector cosine search (`<=>`) and PostgreSQL full-text search (`ts_rank_cd` with `plainto_tsquery`) within the same workspace, limited to documents with `completed` status.
- **Reciprocal Rank Fusion** (k=60) merges the two ranked lists. Vector scores and text scores are not directly comparable, so the fusion operates on ranks.
- **Optional reranking** reorders fused candidates with a chat model when `RERANK_ENABLED=true`. The default is a pass-through, so retrieval does not require an additional model call.
- **Context budgeting** fills the prompt up to `RAG_CONTEXT_MAX_CHARS` (12,000 characters by default) and labels each chunk as `[Source N: filename, p. page]`.
- **System prompt** restricts the model to the supplied sources, requires citation markers, instructs it to state when information is missing, and tells it to ignore instructions embedded in documents.
- **Citation parsing** accepts both `[1]` and `[Source 1]`, removes duplicates, and maps each marker to a stored chunk.
- **Token accounting** aggregates provider usage per assistant message and per workspace.

## Technology stack

| Layer | Technology | Rationale |
|---|---|---|
| Frontend | Next.js 16 App Router, React, TypeScript | File-based routing and typed UI code |
| Styling | Tailwind CSS | Component-local styling without a UI library |
| Backend | FastAPI, Pydantic | Async request handling, typed models, generated OpenAPI documentation |
| ORM | SQLAlchemy async, asyncpg | Non-blocking database access for concurrent chat and ingestion |
| Database | PostgreSQL 16, pgvector | A single store for relational data, embeddings, and full-text search |
| Migrations | Alembic | Versioned and repeatable schema changes |
| AI client | OpenAI Python SDK | One client for NVIDIA NIM, OpenAI, Ollama, and other compatible servers |
| Authentication | python-jose, passlib | Standard JWT handling and bcrypt password hashing |
| File parsing | pypdf, python-docx | PDF and DOCX text extraction |
| Packaging | uv, pnpm | Dependency installation from lockfiles |
| Testing | pytest, pytest-asyncio, httpx | Async API and service tests |
| Runtime | Docker Compose | Reproducible stack with health checks |

## Repository structure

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
│       ├── services/         # extraction, chunking, ingestion, retrieval, rerank, context
│       ├── models/           # SQLAlchemy models
│       ├── db/               # async session setup
│       └── middleware/       # request logging and rate limits
└── frontend/
    ├── Dockerfile
    ├── app/                  # login, register, dashboard, search, chat
    ├── components/           # upload, document list, chat, source panel, switcher
    └── lib/                  # API client, auth context, shared types
```

## Getting started

### Prerequisites

- Docker Desktop, or Docker Engine with the Compose plugin.
- An API key for an OpenAI-compatible provider. The default NVIDIA NIM path includes a free tier.

Running the applications outside Docker additionally requires:

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer and [pnpm](https://pnpm.io/)

### Docker

```bash
git clone git@github.com:Ruthvikrpp/ai-knowledge-os.git
cd ai-knowledge-os
cp .env.example .env
```

Set at least the following values in `.env`:

```bash
POSTGRES_PASSWORD=use_a_long_random_password
LLM_API_KEY=your_provider_key_here
```

Start the stack:

```bash
docker compose up -d --build
docker compose ps
curl http://localhost:8000/health
```

Open [http://localhost:3000](http://localhost:3000), create an account, create a workspace, and upload a document. The dashboard polls the document status until it reaches `completed`.

`docker compose down` stops the stack. The `-v` flag also deletes the database volume.

### Local development

Start PostgreSQL in Docker:

```bash
docker compose up -d postgres
```

Start the backend:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn backend.main:app --reload
```

Start the frontend in a second terminal:

```bash
cd frontend
pnpm install
pnpm dev
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `.env` or the shell environment. API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

## Model providers

The application communicates with any server that implements the OpenAI API shape. The defaults target NVIDIA NIM, and the same adapter supports OpenAI, Ollama, vLLM, LM Studio, Groq, and other compatible endpoints.

### NVIDIA NIM (default)

1. Create an account at [build.nvidia.com](https://build.nvidia.com).
2. Generate an API key. NVIDIA keys begin with `nvapi-`.
3. Add the key to `.env` as `LLM_API_KEY` or `NVIDIA_API_KEY`.
4. Use the default model IDs or query the current catalog:

```bash
curl -s https://integrate.api.nvidia.com/v1/models \
  -H "Authorization: Bearer $LLM_API_KEY" | head
```

| Setting | Default |
|---|---|
| `LLM_BASE_URL` | `https://integrate.api.nvidia.com/v1` |
| `EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b` |
| `EMBEDDING_DIMENSIONS` | `1536` |
| `CHAT_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` |

NVIDIA retires models periodically. A `410 Gone` response indicates that the configured model ID is no longer served. Query the catalog, update the model ID, restart the backend, and re-upload documents so their embeddings match the new model. A `400` response with `DEGRADED function cannot be invoked` indicates a temporary provider-side outage for that model. Select another chat model and restart. Embeddings are unaffected, so re-upload is not required.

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

Pull an embedding model and a chat model:

```bash
ollama pull nomic-embed-text
ollama pull llama3.2
```

Configure the application to use the local server:

```bash
LLM_BASE_URL=http://host.docker.internal:11434/v1
LLM_API_KEY=ollama
EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIMENSIONS=768
CHAT_MODEL=llama3.2
EMBEDDING_SEND_INPUT_TYPE=false
EMBEDDING_SEND_DIMENSIONS=false
```

On Linux, `host.docker.internal` is not defined by default. Run the backend locally with `http://localhost:11434/v1`, or add a `host-gateway` mapping for the backend service.

Provider-specific notes: some servers reject the `dimensions` field or the `input_type` body, which the `EMBEDDING_SEND_*` flags control. The configured dimension must match the vector size returned by the model. Changing the embedding model or dimension makes existing vectors incompatible, so documents require re-upload.

## Configuration

All settings are read from the root `.env` file. Start from `.env.example`; `.env` is gitignored.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_DB` | `knowledge_os` | Database name |
| `POSTGRES_USER` | `knowledge_os` | Database user |
| `POSTGRES_PASSWORD` | none | Database password; must be set |
| `DATABASE_URL` | built from the Postgres values | Optional full connection URL |
| `ENVIRONMENT` | `development` | `production` requires a real `JWT_SECRET` |
| `JWT_SECRET` | development fallback | Token signing secret; required in production |
| `JWT_EXPIRE_MINUTES` | `60` | Token lifetime |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed origins, comma-separated |
| `LLM_API_KEY` | none | Provider key; falls back to `NVIDIA_API_KEY` |
| `LLM_BASE_URL` | NVIDIA NIM URL | OpenAI-compatible base URL |
| `EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b` | Embedding model ID |
| `EMBEDDING_DIMENSIONS` | `1536` | Vector size; must match the model and stored vectors |
| `CHAT_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | Chat model ID |
| `CHAT_TEMPERATURE` | `0.2` | Sampling temperature |
| `CHAT_MAX_TOKENS` | `1024` | Maximum answer length |
| `EMBEDDING_SEND_DIMENSIONS` | `true` | Send the `dimensions` parameter |
| `EMBEDDING_SEND_INPUT_TYPE` | `true` | Send `input_type` through `extra_body` |
| `RAG_TOP_K` | `5` | Chunks retrieved per query |
| `RAG_CONTEXT_MAX_CHARS` | `12000` | Context character budget |
| `RERANK_ENABLED` | `false` | Enable model-based reranking |
| `RERANK_TOP_N` | `5` | Candidates retained after reranking |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | `10` | Login attempts per IP per minute |
| `RATE_LIMIT_CHAT_PER_MINUTE` | `20` | Chat requests per user and IP per minute |
| `STORAGE_DIR` | `backend/src/storage` | Upload directory outside Docker |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL used by the browser |

The legacy `NVIDIA_*` variables (`NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `NVIDIA_EMBEDDING_MODEL`, `NVIDIA_EMBEDDING_DIMENSIONS`, `NVIDIA_CHAT_MODEL`) remain supported as fallbacks. The generic variables take precedence when both are set.

## API reference

Workspace routes require a bearer token and workspace membership. The interactive schema is available at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account and return a token |
| `POST` | `/auth/login` | Authenticate and return a token |
| `GET` | `/auth/me` | Current user |
| `GET` | `/workspaces` | List workspaces the user belongs to |
| `POST` | `/workspaces` | Create a workspace |
| `PATCH` | `/workspaces/{id}` | Rename a workspace (owner only) |
| `DELETE` | `/workspaces/{id}` | Delete a workspace and its data (owner only) |
| `GET` | `/workspaces/{id}/usage` | Token usage for the current user |
| `POST` | `/workspaces/{id}/documents` | Upload a document (multipart) |
| `GET` | `/workspaces/{id}/documents` | List documents |
| `GET` | `/workspaces/{id}/documents/{doc_id}` | Retrieve one document and its status |
| `DELETE` | `/workspaces/{id}/documents/{doc_id}` | Delete a document and its chunks |
| `POST` | `/workspaces/{id}/search?query=your_search_query&top_k=5` | Hybrid search |
| `POST` | `/workspaces/{id}/chat` | `{ "query": "your_question_here", "conversation_id": null, "top_k": 5 }` |
| `GET` | `/workspaces/{id}/conversations` | List conversations with messages |
| `GET` | `/workspaces/{id}/conversations/{cid}` | Retrieve one conversation |
| `DELETE` | `/workspaces/{id}/conversations/{cid}` | Delete a conversation |
| `GET` | `/health` | Database and pgvector health |

## Migrations

```bash
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

The Docker backend runs `alembic upgrade head` before starting the API, so a new container always uses the current schema.

## Testing

Backend tests require the PostgreSQL container:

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

The backend suite covers authentication, workspace isolation, upload validation, ingestion, chunking, retrieval, citations, message ordering, provider request shaping, and health checks. Frontend checks cover type checking, linting, and a production build. The repository does not include a browser test runner.

## Security

- Passwords are hashed with bcrypt; plaintext passwords are not stored.
- Tokens are HS256 JWTs with an expiration. With `ENVIRONMENT=production`, the backend refuses to start without `JWT_SECRET`.
- Every workspace route verifies membership. Cross-workspace access returns `403`; missing resources return `404`.
- SQL queries use bound parameters, and vector literals are constructed from provider-returned floats.
- Uploads validate extension, MIME type, and size. Stored filenames are UUIDs, and deletion resolves within the storage root.
- Login, registration, and chat are rate limited per minute.
- CORS origins are read from `CORS_ORIGINS`.
- `.env` is gitignored; `.env.example` contains placeholders only.

Production checklist:

- Set a long random `JWT_SECRET` and `POSTGRES_PASSWORD`.
- Set `ENVIRONMENT=production`.
- Terminate TLS in front of the stack.
- Restrict `CORS_ORIGINS` to the production frontend origin.
- Keep PostgreSQL off the public network.
- Serve the application over HTTPS so tokens are not transmitted in clear text.

## Troubleshooting

- **`/health` returns 503**: inspect `checks.database` and `checks.pgvector` in the response.
- **`410 Gone` from the provider**: the model was retired. Update the model ID, restart the backend, and re-upload documents.
- **`400` with `DEGRADED function cannot be invoked`**: the model is temporarily disabled by the provider. Select another chat model; embeddings are unaffected.
- **Chat or search returns `502 knowledge service unavailable`**: the provider is unreachable, or the key, base URL, or model ID is incorrect.
- **A document remains `pending` or `processing`**: re-upload it. The backend marks interrupted uploads failed on restart. Persistent failures return a safe error such as `ingestion_failed: UnsupportedFileError`; the backend log contains the cause.
- **Embedding `400` on a non-NVIDIA provider**: set `EMBEDDING_SEND_DIMENSIONS` or `EMBEDDING_SEND_INPUT_TYPE` to `false`.
- **Search quality degrades after changing the embedding model**: existing chunks were embedded with the previous model. Re-upload the documents to rebuild them.
- **Backend exits on startup in production**: `ENVIRONMENT=production` requires a non-empty `JWT_SECRET`.

## Future improvements

The following items are planned or under consideration, ordered by expected impact:

- **Durable ingestion queue.** Ingestion currently runs in the API process, so a restart interrupts uploads. Moving it to Celery or RQ with Redis would make ingestion reliable across restarts.
- **Streaming responses.** Chat waits for the full completion. Server-sent events would reduce perceived latency.
- **Stored `tsvector` column with a GIN index.** Full-text search computes `tsvector` at query time, which limits scalability for large document sets.
- **Background re-embedding.** Changing the embedding model currently requires re-uploading documents. A re-embedding job would automate migration.
- **OCR support.** Files without a text layer do not extract. Tesseract or a vision model would add support for scanned documents.
- **Redis-backed rate limiting.** The current limits are in-memory and do not work across multiple API replicas.
- **HTTP-only cookie authentication with CSRF protection.** The JWT is stored in `localStorage`, which is accessible to JavaScript.
- **Provider model fallback.** If the configured chat model is retired or degraded, the application could fall back to a secondary model instead of returning a 502.
- **Additional file formats and table-aware chunking.** PPTX, XLSX, HTML, and EPUB support would broaden ingestion, and tables require handling beyond plain text splitting.
- **Improved citations.** Source references could link to the exact page and highlight the matched text.
- **Workspace roles and invitations.** The current model is owner and member. Teams require invitations and finer permissions.
- **End-to-end tests and CI.** A Playwright suite covering registration, upload, and chat, plus a GitHub Actions workflow, would catch regressions earlier.
- **Observability.** Request IDs exist, but OpenTelemetry traces for retrieval and model calls would improve diagnosis of latency and failures.

## License

MIT. See [LICENSE](LICENSE).
