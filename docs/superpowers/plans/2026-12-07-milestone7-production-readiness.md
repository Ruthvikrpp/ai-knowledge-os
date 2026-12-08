# Milestone 7 — Production Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the verified Milestone 6 codebase into production readiness: hybrid search with reranking, background document processing, observability/usage tracking, security isolation + rate limiting tests, Dockerized deployment, and updated README.

**Architecture:** Retain the existing FastAPI + pgvector + Next.js structure; add hybrid retrieval (pgvector cosine + Postgres full-text via RRF) with a reranker abstraction; move ingestion into FastAPI `BackgroundTasks` with per-task DB sessions; add JSON logging middleware, DB-aware `/health`, token usage JSONB on messages + workspace usage endpoint; add in-memory rate limiter; add multi-stage Dockerfiles + compose services; update README.

**Tech Stack:** FastAPI/SQLAlchemy async/Alembic/asyncpg/pgvector/Postgres (pgvector/pgvector:pg16); NVIDIA NIM providers; Next.js 16.5 App Router + TS + Tailwind; uv + pytest; pnpm; Docker Compose. No new AI/RAG libraries beyond existing (openai SDK already used).

**Spec:** M7 task requirements (user-approved design, 2026-12-07) implemented on top of M6 commit `5da8403` (Alembic head `2382c73b3016`).

## Global Constraints

- No Redis / external broker (M7 decision): FastAPI `BackgroundTasks` with async task functions + isolated `AsyncSessionLocal` per task; local pytest must stay runnable without external brokers.
- No new AI/RAG libraries beyond existing; NVIDIA NIM rerank via existing OpenAI-compatible chat client.
- Hybrid search scoped to `documents.status = "completed"` within workspace.
- Reranker default: deterministic pass-through/fallback when disabled or unconfigured; enabled via env (`RERANK_ENABLED`, `RERANK_TOP_N`).
- Rate limits configurable via env (`RATE_LIMIT_LOGIN_PER_MINUTE`, `RATE_LIMIT_CHAT_PER_MINUTE`), generous defaults, easily overridable in tests.
- Background failures must set document `status="failed"` + error info; dashboard surfaces it.

## Review Focus

1. Background task failure paths (session lifecycle, status update, file cleanup) — not covered by prior ingestion tests.
2. RRF + rerank ordering correctness (candidate fusion then top_k) — not covered by existing retrieval tests.
3. Usage tracking write path (assistant message usage) and workspace usage aggregation — not covered by existing tests.
4. Rate limiter correctness under defaults/overrides — not covered.
5. Docker/compose config validity (`docker compose config`) — not covered.

---

## Tasks

### Task 1: Hybrid retrieval + reranker + GIN migration

**Files:**
- Create: `backend/src/backend/services/rerank.py`
- Modify: `backend/src/backend/services/retrieval.py` (hybrid + RRF + rerank)
- Modify: `backend/src/backend/ai/provider.py` (reranker protocol/factory), `backend/src/backend/ai/nvidia.py` (NIM rerank impl)
- Create: `backend/migrations/versions/<rev>_add_document_chunks_tsv_gin.py` (down_revision `2382c73b3016`)
- Modify: `backend/src/backend/services/chat.py` (consume reranked top_k)

**Interfaces:**
- Produces: `Reranker` protocol (`rerank(query, chunks, top_n) -> list[RetrievedChunk]`), `create_reranker()`, `RetrievalService(provider, top_k, reranker=None)` with hybrid search returning top_n reranked chunks; `reciprocal_rank_fusion(rankings, k=60) -> list[RetrievedChunk]`.
- Consumes: M6 `RetrievedChunk`; `create_embedding_provider()`.

- [ ] **Step 1: Write failing tests** — RRF fusion function + rerank fallback (fake reranker) + retrieval returns reranked top_k.

- [ ] **Step 2: Run test to verify it fails** — `uv run pytest tests/test_rag.py -q` → FAIL (no fusion/rerank yet).

- [ ] **Step 3: Implement** — GIN migration (`op.create_index(..., postgresql_ops={"content": "gin", "to_tsvector": "gin"}?)` — use `op.create_index('ix_document_chunks_tsv', 'document_chunks', func.to_tsvector('english', 'content'), unique=False, postgresql_using='gin')`; implementation `Op` with `postgresql_ops`. Implement vector + tsvector queries, RRF, rerank, top_n enforcement.

- [ ] **Step 4: Run tests to verify they pass**.

- [ ] **Step 5: Commit**.

### Task 2: Background document processing

**Files:**
- Modify: `backend/src/backend/api/documents.py`
- Modify: `backend/src/backend/services/ingestion.py`
- Create/Modify: background task function (in `backend/src/backend/api/documents.py` or `backend/src/backend/services/ingestion.py`).

**Interfaces:**
- Produces: upload endpoint returns `202` + `DocumentRead` (status `pending`); background task `process_document_task(document_id) -> None` (async, isolated session, sets processing/completed/failed, reuses ingestion logic).

- [ ] **Step 1: Write failing test** — upload endpoint returns 202 + background task updates status (via httpx ASGITransport + poll or direct task call).

- [ ] **Step 2: Run test to verify it fails**.

- [ ] **Step 3: Implement** — endpoint creates `Document(status="pending")` → `background.add_task(process_document_task, document_id)`; task loads doc, reads bytes, runs ingestion, updates status/error.

- [ ] **Step 4: Run tests to pass** (existing ingestion service tests + new background test).

- [ ] **Step 5: Commit**.

### Task 3: Logging middleware, /health upgrade, usage tracking, usage endpoint

**Files:**
- Create: `backend/src/backend/middleware/logging.py`
- Modify: `backend/src/backend/main.py` (middleware + /health)
- Modify: `backend/src/backend/models/conversations.py` (add `usage` JSONB nullable to Message), migration next head
- Modify: `backend/src/backend/services/chat.py` (store usage on assistant message), `backend/src/backend/ai/provider.py`/`nvidia.py` (usage return), `backend/src/backend/api/chat.py` (usage in response/message)
- Modify: `backend/src/backend/api/workspaces.py` (add `GET /workspaces/{ws}/usage`)

**Interfaces:**
- Produces: JSON request-logging middleware; enhanced `/health` with DB + pgvector checks; chat completion result carries `{answer, usage:{prompt_tokens, completion_tokens, total_tokens}}`; assistant message stores usage; workspace usage endpoint sums usage for member.

- [ ] **Step 1: Write failing tests** — logging middleware records request; usage endpoint aggregates; health checks.

- [ ] **Step 2: Run fail, **Step 3: implement**, **Step 4: pass**, **Step 5: commit**.

### Task 4: Security isolation tests + rate limiting

**Files:**
- Create: `backend/tests/test_security_isolation.py`
- Create/Modify: `backend/src/backend/middleware/ratelimit.py` or dependency
- Modify: `backend/src/backend/api/auth.py`, `backend/src/backend/api/chat.py` (apply dependency)

**Interfaces:**
- Produces: rate-limit dependency keyed by client IP + scope; `RATE_LIMIT_LOGIN_PER_MINUTE`, `RATE_LIMIT_CHAT_PER_MINUTE` env; tests for isolation + 401/expired JWT + upload filename validation + rate limit behavior.

- [ ] **Steps 1–5:** write failing tests (401/403/404 isolation, expired JWT, path traversal, rate limit) → implement → pass → commit.

### Task 5: Dockerized deployment

**Files:**
- Create: `backend/Dockerfile`, `frontend/Dockerfile`
- Modify: `compose.yaml` (add backend + frontend services, volumes, healthchecks, env_file)

**Interfaces:** none new.

- [ ] **Steps 1–5:** write failing check (`docker compose config` validation) → implement → pass (`docker compose config`) → commit.

### Task 6: README + architecture diagrams

**Files:** Modify `README.md`.

- [ ] **Steps 1–5:** write failing check (render Mermaid? just markdown lint-ish check) → update README → pass → commit.

### Task 7: Verification & final report

- [ ] Run full M7 verification suite and write final report.

---

## Self-Review (completed during planning)

1. **Spec coverage:** all 7 M7 requirements mapped to tasks; gaps: usage endpoint response shape, health check response shape left as implementer decisions.
2. **Step scan:** steps are single actions; frontend-type tasks skipped here (M7 is backend/infra heavy; no frontend changes required by spec except maybe status "pending" → frontend polling. Note: Task 2 must also update frontend `ACTIVE_STATUSES` to include `"pending"`.)
3. **Type consistency:** `sources` fix from M6 done; reranker interface must not break `RAGChatService` construction in chat endpoint.
4. **Review focus:** five risk areas covered by task steps above.
5. **Proportion:** plan lists tasks/steps, not bodies; implementation details in task steps where pinned.

## Open Questions (for partner review)

1. Usage tracking: JSONB on `messages` vs new table — plan assumes JSONB on messages (M6 already touched messages).
2. Health endpoint response shape: keep `{"status": "ok"}` vs add checks — implementer default: add checks, keep status ok when healthy.

---

I'm using the writing-plans skill to create the implementation plan.

Plan complete and saved to `docs/superpowers/plans/2026-12-07-milestone7-production-readiness.md`. Please review the plan. Which execution approach would you prefer?

- **Subagent-driven** — fresh subagent per task + fresh reviewer between tasks + branch review at end.
- **Native** — I implement every task myself in this session, then one fresh reviewer on the strongest model checks the whole branch.

For this plan I recommend **native**, because the tasks are tightly coupled (migration → retrieval → chat; background task → endpoint; usage → endpoint) and there are many interdependencies to keep consistent. Does the plan capture what you want, and which approach should we use?
