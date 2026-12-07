# Milestone 6 — Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the approved Milestone 6 frontend (auth flow, workspace/document dashboard, chat UI with citations, UI states) and complete Milestone 6 end-to-end verification.

**Architecture:** Client-heavy Next.js App Router app in `frontend/` consuming the existing FastAPI REST API. A central fetch wrapper (`apiFetch`) attaches the JWT from localStorage as a Bearer token and redirects to `/login` on 401. Auth state via React context. Workspace-scoped features live under `/dashboard` and `/chat/[workspaceId]`.

**Tech Stack:** Next.js 16.5.0 (App Router; `params` is a Promise → `await params`), React 19, TypeScript strict, Tailwind 4, ESLint 9 + eslint-config-next. No new frontend dependencies.

**Spec:** M6 task spec (user-approved design, 2026-12-07)

## Global Constraints

- No new frontend dependencies (no form/state/toast libraries).
- Real JWT auth only — no static/dev token fallback (user decision).
- Token stored in localStorage; `Authorization: Bearer <token>` via centralized client; on 401 clear token and redirect to `/login`.
- Document status polling: only while at least one doc in active workspace has status `uploaded` or `processing`; stop when all are `completed` or `failed`.
- Cross-workspace unauthorized access must return consistent `403`/`404`.
- Backend contract pins: statuses `uploaded|processing|completed|failed`; upload multipart field name `file`; chat body `{query, conversation_id?, top_k?}`; chat response `{answer, conversation_id, message_id, citations, sources}`; citations carry `document_filename`, `page_number`, `score`, `excerpt`.

## Review Focus

1. Token expiry mid-session → 401 handling clears token and redirects to `/login` without crashing the UI.
2. Upload error paths: unsupported type (400), too large (413), unauthenticated (401), forbidden (403).
3. Polling termination: stops only on all-terminal statuses; no infinite polling.
4. Citation rendering: assistant answer must map `[Source N]` markers to source fields.
5. Empty states: no workspaces / no documents / no conversations.

---

## Tasks

### Task 1: Frontend API client + auth context + types

**Files:**
- Create: `frontend/lib/types.ts`
- Create: `frontend/lib/api-client.ts`
- Create: `frontend/lib/auth-context.tsx`
- Modify: `frontend/app/layout.tsx`

**Interfaces:**
- Produces: `apiFetch<T>(path, init?): Promise<T>`; `AuthProvider`, `useAuth()` returning `{ user, token, ready, login, register, logout }`; shared types `User`, `Workspace`, `DocumentRead`, `Conversation`, `Message`, `Citation`, `Source`.
- Task 2 consumes: `useAuth()`; Task 3/4 consume: `apiFetch` + `token`.

- [ ] **Step 1: Add shared API types** in `frontend/lib/types.ts` (User, Workspace, DocumentRead, Conversation, Message, Citation, Source, ChatRequest/ChatResponse shapes).

- [ ] **Step 2: Add `apiFetch` client** in `frontend/lib/api-client.ts`: reads token from localStorage key `knowledgeos_token`; attaches `Authorization: Bearer`; JSON body or `FormData`; on `401` clears token and redirects to `/login`.

- [ ] **Step 3: Add auth context provider** in `frontend/lib/auth-context.tsx`: `AuthProvider` + `useAuth` with `{ user, token, ready, login, register, logout }`; `ready` true after initial `/auth/me` check.

- [ ] **Step 4: Wire provider** into `frontend/app/layout.tsx` (client provider wrapping children; body already flex-col).

**Verification:** `pnpm exec tsc --noEmit` passes for new lib files.

### Task 2: Auth pages, root redirect, dashboard auth guard

**Files:**
- Create: `frontend/app/login/page.tsx`
- Create: `frontend/app/register/page.tsx`
- Create: `frontend/app/dashboard/page.tsx` (initial shell: guard + redirect)
- Modify: `frontend/app/page.tsx` (redirect to `/dashboard` or `/login`)

**Interfaces:**
- Consumes: Task 1 context (`useAuth`, `apiFetch`).
- Produces: login/register forms calling `apiFetch("/auth/login", ...)` / `apiFetch("/auth/register", ...)`; authed user persisted via context; unauth → redirect to `/login`.

- [ ] **Step 1: Build login page** — email/password form, submit → `login()`, on success set user; link to `/register`.

- [ ] **Step 2: Build register page** — email/password (+ optional display name), submit → `register()`; link to `/login`.

- [ ] **Step 3: Add dashboard guard** — client component: if `!ready` show loading; if no user → `router.replace("/login")`; else render dashboard content.

- [ ] **Step 4: Rewrite root page** — client-side redirect: user → `/dashboard`, else → `/login`.

**Verification:** `pnpm exec tsc --noEmit` + `pnpm run lint` clean.

### Task 3: Workspace switcher + document dashboard (upload/list/delete/polling)

**Files:**
- Modify: `frontend/app/dashboard/page.tsx` (add workspace switcher + doc list)
- Create: `frontend/components/WorkspaceSwitcher.tsx` (workspace dropdown + create new)
- Create: `frontend/components/DocumentUpload.tsx` (drag-drop zone + file input, multipart POST)
- Create: `frontend/components/DocumentList.tsx` (table/list w/ status polling + delete)

**Interfaces:**
- Consumes: Task 1 `apiFetch`/`useAuth`; Task 2 guard.
- Produces: workspace list from `GET /workspaces`, create via `POST /workspaces {name}`; documents from `GET /workspaces/{id}/documents`, upload via `POST /workspaces/{id}/documents` with `FormData` field `file`, delete via `DELETE .../documents/{docId}`.

- [ ] **Step 1: Workspace switcher** — list user's workspaces, create new (prompt/name input), set active workspace (state in context or URL). Plan: active workspace id in context + default first.

- [ ] **Step 2: Upload zone** — drag-drop + `<input type="file">`, allowed ext `.pdf|.docx|.md`, client-side size check ≤ 20MB, POST via `apiFetch` with `FormData`.

- [ ] **Step 3: Document list + polling** — poll `GET .../documents` via interval while any doc status ∈ {`uploaded`, `processing`}; stop when all ∈ {`completed`, `failed`}; show filename/type/size/chunks?/upload date — chunks not exposed by API; keep to API fields (filename, content_type, file_size, status, error, created_at, updated_at).

- [ ] **Step 4: Delete** — `DELETE .../documents/{id}` → remove from list.

**Verification:** `pnpm exec tsc --noEmit` clean.

### Task 4: Chat UI (sidebar conversations, thread, citations, sources panel)

**Files:**
- Create: `frontend/app/chat/[workspaceId]/page.tsx`
- Create: `frontend/components/ChatSidebar.tsx`
- Create: `frontend/components/ChatThread.tsx` (messages + input + inline citations)
- Create: `frontend/components/SourcesPanel.tsx`

**Interfaces:**
- Consumes: Task 1 client; chat response shape.
- Produces: conversations `GET /workspaces/{id}/conversations`, create via chat-with-no-conversation (`POST /chat {query, conversation_id?}` creates server-side), delete via `DELETE /conversations/{cid}`; messages from conversation; send via `POST /chat`.

- [ ] **Step 1: Chat sidebar** — list conversations for workspace, select, delete.

- [ ] **Step 2: Chat thread + input** — message list (user/assistant), input box, send → `apiFetch` chat; store conversation_id from response.

- [ ] **Step 3: Inline citations** — render assistant answer, extract `[Source N: ...]` markers? Simpler: server returns `citations` array; display them per answer turn (assistant message citations).

- [ ] **Step 4: Sources panel** — show `sources` array: filename, page_number, score, excerpt.

**Verification:** `pnpm exec tsc --noEmit` clean.

### Task 5: UI states (skeletons/spinners, empty states, error banners/toasts)

**Files:** Modify existing components/pages created in Tasks 3–4.

**Interfaces:** none new.

- [ ] **Step 1: Loading skeletons** for document list & conversations.

- [ ] **Step 2: Empty states** (no workspace / no documents / no conversations).

- [ ] **Step 3: Error banners/toasts** — inline error display for upload/chat failures; auto-clear patterns.

**Verification:** `pnpm run lint` + `pnpm exec tsc --noEmit`.

### Task 6: Verification + final M6 report

**Files:** none.

- [ ] **Step 1:** Backend: `uv run alembic upgrade head`, `uv run pytest` (expect 26 passing).

- [ ] **Step 2:** Frontend: `pnpm run lint`, `pnpm exec tsc --noEmit`, `pnpm run build`.

- [ ] **Step 3:** Final M6 report: what was built, files changed, verification results, known limitations.

---

## Self-Review (completed during planning)

1. **Spec coverage:** all M6 requirements mapped to tasks (auth T1–2, dashboard T3, chat T4, states T5, verify T6). Backend half already done in prior session.
2. **Step scan:** each step is one action with a checkable result; frontend tasks use typecheck/lint/build as verification instead of unit tests (no new deps, no test runner in frontend).
3. **Type consistency:** `apiFetch<T>` generic + context shape defined in Task 1 consumed identically in Tasks 2–5.
4. **Review focus:** five risk areas covered by task steps above.
5. **Proportion:** plan lists tasks/steps, not code — bodies deferred to implementers.

## Open Questions

None blocking — design approved by user (real JWT flow, no dev token fallback, polling rules, 403/404 consistency).

---

I'm using the writing-plans skill to create the implementation plan.

Plan complete and saved to `docs/superpowers/plans/2026-12-07-milestone6-frontend.md`. Please review the plan. Which execution approach would you prefer?

- **Subagent-driven** — a fresh subagent implements each task and a fresh reviewer checks it before the next one starts, then a whole-branch review at the end.
- **Native** — I implement every task myself in this session, then one fresh reviewer on the most capable model checks the whole branch.

For this plan I recommend **native**, because the tasks are tightly coupled through the Task 1 API client/context interfaces and share frontend state conventions. Does the plan capture what you want, and which approach should we use?
