# T03 SQLite Persistence and Knowledge Bases Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One safe SQLite access path shared by API and worker, plus knowledge-base create/rename/list/delete end to end (API, screen, header selector), with the full data model documented.

**Architecture:** `db.py` (functions only) owns the engine, pragmas, `BEGIN IMMEDIATE` for write scopes, bounded lock retry and the readiness probe. `models.py` holds `Base` and `KnowledgeBase`. Alembic runs only in a compose `migrate` one-shot. KB routes are sync handlers in one file; the UI is one page plus a header selector driven by `?kb=`.

**Tech Stack:** SQLAlchemy 2, Alembic, pysqlite (WAL), FastAPI sync handlers, Pydantic v2, pytest; Next.js 16 App Router, react-query, Radix (shadcn), Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t03-sqlite-knowledge-bases-design.md`. Ticket: `docs/tickets/T03-sqlite-knowledge-bases.md` (ACs 1-17; the ticket and `docs/implementation-plan.md` cross-ticket table win over the spec). Rules: `AGENTS.md`, `docs/tickets/README.md`.

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline), no duplication (grep `def ` and reuse), no patches (no band-aid try/except, flags, sleeps), delete what is unused. No repository/manager/factory/generic-CRUD layer. Classes only for ORM models, Pydantic schemas, `DatabaseBusy`.
- Python 3.12; backend commands on this Mac use `arch -arm64 ~/.local/bin/uv run ...`.
- Env/config names: `SQLITE_PATH=/data/app.db`, `SQLITE_BUSY_TIMEOUT_MS=30000`, `DB_WRITE_RETRIES=5` (S7: 0 locked at 30000 ms in all IMMEDIATE cells; 5000 ms failed for queues over 5 s). Add to `config.py`, `.env.example`, compose `x-app-env`.
- Pool `pool_size=5, max_overflow=5, pool_pre_ping=False`; engine lazy per process (`lru_cache`), never at import; `dispose_engine()` called from Celery `worker_process_init`.
- Pragmas on every connection while in autocommit: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout`, `synchronous=NORMAL`. `isolation_level=None` plus a `begin` listener: `BEGIN IMMEDIATE` for write scopes, plain `BEGIN` for reads.
- No network I/O inside a session transaction. Migrations only via `alembic upgrade head` in the `migrate` service; api and worker `depends_on: migrate: service_completed_successfully`.
- Naming convention on `Base.metadata`; table conventions: `id TEXT` uuid4, UTC `DateTime(timezone=True)` set in Python, enums String + named CHECK, every FK has `ondelete` and an index, named uniques.
- `knowledge_bases`: `id`, `name` (trimmed 1-80), `name_key` (`name.strip().casefold()`, `uq_knowledge_bases_name_key`), `description` (<=500, null), `created_at`, `updated_at`. No `config` column (D19).
- Errors: T01 envelope (`ApiError`), codes `knowledge_base_name_taken` (409), `knowledge_base_not_found` (404), `database_busy` (503 + `Retry-After: 1`).
- Frontend: reuse T02 components (`PageHeader`, `EmptyState`, `ErrorState`, `ConfirmDialog`, `Skeleton`, `StatusAnnouncer`, `apiFetch`), real data only, no fake rows, no horizontal page overflow at 390 px.
- Every test has a one-line docstring stating its purpose. Unit tests in `backend/tests/unit` (temp files, no services); integration tests in `backend/tests/integration` (file DB, marker applied by that folder's conftest).
- Do not commit unless the executing owner says so; steps say "stage nothing" where a commit would normally go.

## Review Focus

Not exercised by the ticket's own tests; each is pinned in the owning task.
1. Names that normalise oddly: `ß` vs `SS` (casefold gives `ss`) must collide; 80 chars plus surrounding spaces is accepted, 81 after trim is 422; a non-string `name` (`123`) or malformed JSON is 422, never 500 (Task 2).
2. `q` containing `%`, `_` or `\` must match literally, not as wildcards (Task 2).
3. `offset` beyond `total` returns an empty page with the true `total`, not an error (Task 2).
4. PATCH that sends the KB's own unchanged name returns 200 and does not 409 on itself (Task 2).
5. A stale `?kb=` while the API is down shows the error state, not "knowledge base not found"; deleting a KB that is not selected leaves the selection alone (Task 4).

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/db.py` | engine, listeners, `session_scope`, deps, `write_with_retry`, `check_sqlite`, `dispose_engine`, `DatabaseBusy` |
| `backend/app/models.py` | `Base`, `name_key()`, `KnowledgeBase` |
| `backend/app/api/knowledge_bases.py` | schemas, 5 routes, `get_kb_or_404` |
| `backend/alembic.ini`, `backend/migrations/env.py`, `versions/0001_knowledge_bases.py` | migrations |
| `backend/app/{config,errors,worker,main}.py`, `api/health.py`, `compose.yaml`, `.env.example`, `backend/Dockerfile`, `backend/pyproject.toml` | wiring |
| `frontend/src/app/knowledge-bases/page.tsx`, `kb-form-dialog.tsx` | screen |
| `frontend/src/components/kb-selector.tsx`, `hooks/use-selected-kb.ts` | selector |
| `frontend/src/components/ui/{dialog,input,textarea,label,popover}.tsx` | shadcn primitives (CLI) |
| `frontend/e2e/stack/knowledge-bases.spec.ts` | Playwright on the real stack |
| `docs/architecture.md` (new), `docs/decisions.md`, `docs/limitations.md` | docs |

Integration services (T01 docs / `.github/workflows/ci.yml`): `docker run -d -p 6379:6379 redis:8.12.0`, `docker run -d -p 8001:8000 chromadb/chroma:1.5.9`, then `REDIS_URL=redis://localhost:6379/0 CHROMA_PORT=8001`. Remove them after (`docker rm -f`). Only `/ready` assertions need them; the SQLite tests run on a temp file.

---

### Task 1: DB layer, models base, Alembic baseline, `/ready` sqlite, compose migrate

**Files:**
- Create: `backend/app/db.py`, `backend/app/models.py`, `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/script.py.mako`, `backend/migrations/versions/0001_knowledge_bases.py`
- Modify: `backend/pyproject.toml` (add `sqlalchemy`, `alembic`; `uv lock`), `backend/app/config.py`, `backend/app/errors.py`, `backend/app/worker.py`, `backend/app/api/health.py`, `backend/Dockerfile` (copy `alembic.ini`, `migrations` into both targets), `compose.yaml`, `.env.example`, `backend/tests/conftest.py`
- Test: `backend/tests/unit/{test_db_pragmas,test_db_transactions,test_write_retry,test_name_key}.py`, `backend/tests/integration/test_migrations.py`, `backend/tests/integration/test_ready.py` (extend)

**Interfaces:**
- Consumes: `Settings`/`get_settings` (config.py), `ApiError`/`install_error_handling` (errors.py), `_run`/`Check` (health.py).
- Produces:
  - `config.Settings`: `sqlite_path: str = "/data/app.db"`, `sqlite_busy_timeout_ms: int = 30000`, `db_write_retries: int = 5`.
  - `db.DatabaseBusy(Exception)`; `db.get_engine() -> Engine`; `db.dispose_engine() -> None`
  - `db.session_scope(write: bool = False) -> ContextManager[Session]` (`expire_on_commit=False`; commit on exit, rollback on error)
  - `db.get_session() -> Iterator[Session]`, `db.get_write_session() -> Iterator[Session]` (FastAPI deps)
  - `db.write_with_retry(fn: Callable[[Session], T], *, attempts: int | None = None) -> T` (default `settings.db_write_retries`; tests patch `app.db.time.sleep`, no extra seam)
  - `db.check_sqlite(path: str) -> tuple[bool, str]` (ok, detail); `health.py` wraps it into `Check` so db.py never imports health.
  - `models.Base` (naming convention), `models.name_key(name: str) -> str`, `models.KnowledgeBase`.
  - Fixture `sqlite_env(tmp_path, monkeypatch)` in `tests/conftest.py`: sets `SQLITE_PATH` to a temp file, clears `get_settings` and `get_engine` caches, disposes after. Reused by every DB test.

- [ ] **Step 1: Research proof (write first, throwaway until Step 3 passes).** In `test_db_transactions.py` write `test_write_scope_emits_begin_immediate_and_read_scope_plain_begin`: attach a `before_cursor_execute` listener on `get_engine()`, run one `session_scope(write=True)` and one `session_scope()` that each execute a SELECT, assert the logged statements are `BEGIN IMMEDIATE` and `BEGIN` respectively. This proves `session.connection(execution_options={"write": True})` sets the option before the `begin` event fires. Spec fallback if it does not: an `engine.execution_options(write=True)` view over the same pool, still inside `db.py`.
- [ ] **Step 2: Write the remaining failing unit tests.**
  - `test_db_pragmas.py`: `test_every_pooled_connection_has_pragmas` (open 6 concurrent connections: `foreign_keys==1`, `journal_mode=="wal"`, `busy_timeout==settings value`); `test_foreign_key_violation_is_rejected` (test-only parent/child tables created via a local `Base`-free `text` DDL, insert orphan child -> `IntegrityError`).
  - `test_db_transactions.py`: `test_exception_rolls_back_write_scope`, `test_read_scope_does_not_block_writer` (read scope open while a write scope commits, WAL).
  - `test_write_retry.py` (patch `app.db.time.sleep`, collect delays): `test_retries_only_lock_errors` (`database is locked` and `database table is locked` retried; `OperationalError("no such table")` raised unchanged after 1 call), `test_backoff_is_bounded` (each delay in `[min(0.05*2**n,1.0), +0.05]`), `test_each_attempt_is_a_fresh_transaction` (fn sees a new session each attempt, first attempt's writes rolled back), `test_raises_database_busy_after_last_attempt` (calls == attempts).
  - `test_name_key.py`: `test_name_key_trims_and_casefolds` (`" Ä "`==`"ä"`; `"ß"`==`"SS".casefold()`), `test_name_key_is_not_ascii_only` (`"ÄPFEL"` -> `"äpfel"`).
- [ ] **Step 3: Run `cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/unit -q`.** Expected: FAIL (modules missing).
- [ ] **Step 4: Implement.** `config.py` fields above. `db.py` per the Interfaces and Global Constraints: `connect` listener sets pragmas in autocommit; `begin` listener runs `BEGIN IMMEDIATE` iff `conn.get_execution_options().get("write")` else `BEGIN`; `session_scope(write)` calls `session.connection(execution_options={"write": True})` first for writes; `write_with_retry` retries only `OperationalError` whose message contains `database is locked` / `database table is locked`, sleeps `min(0.05 * 2**n, 1.0) + random.uniform(0, 0.05)`, raises `DatabaseBusy` after the last; `check_sqlite(path)` returns `(ok, detail)`: file reachable, `foreign_keys=1`, `journal_mode=wal`, `alembic_version` == `ScriptDirectory.from_config(...).get_current_head()`; detail `revision <head>, wal` on success, otherwise names the mismatch (`revision <db|none> != head <head>`, `foreign_keys off`, `journal_mode <x>`). `models.py`: `Base` with `naming_convention` (ix/uq/ck/fk/pk), `name_key`, `KnowledgeBase` (`Mapped`/`mapped_column`, UUID default via `uuid.uuid4().hex`-style string with hyphens, UTC timestamps set in Python). `errors.py`: one `DatabaseBusy` handler returning 503 `database_busy` through `_respond` with header `Retry-After: 1` (extend `_respond` with an optional `headers` arg, no second response builder). `worker.py`: `@worker_process_init.connect` calls `dispose_engine()`. `health.py`: `"sqlite": _run("sqlite", check_sqlite_wrapper, settings.sqlite_path)` where the wrapper turns `(ok, detail)` into `Check`. Add deps in `pyproject.toml` and run `uv lock`.
- [ ] **Step 5: Alembic.** `alembic.ini` (`script_location = migrations`, no URL), `env.py`: URL from `get_settings().sqlite_path`, `target_metadata=Base.metadata`, `render_as_batch=True`, creates the DB's parent directory, disables `foreign_keys` outside the transaction for batch rebuilds, an unknown DB revision fails with a one-line message naming the revision. Generate `versions/0001_knowledge_bases.py` with `alembic revision --autogenerate -m knowledge_bases --rev-id 0001_knowledge_bases` against an empty temp DB, review by hand (named pk/uq, no unnamed constraints). chmod the DB file to 0600 in `env.py` after upgrade.
- [ ] **Step 6: Integration tests.** `test_migrations.py`: `test_upgrade_downgrade_upgrade_and_no_drift` (upgrade head, table + `pk_knowledge_bases`/`uq_knowledge_bases_name_key` exist, downgrade base, upgrade head, `alembic check` exit 0), `test_unknown_revision_fails_with_clear_message` (stamp a bogus revision, upgrade raises/exit non-zero with the revision in the message). Extend `test_ready.py`: `test_ready_reports_sqlite_revision_and_wal` (migrated file -> `checks.sqlite == {"ok": true, "detail": "revision 0001_knowledge_bases, wal"}`), `test_ready_flags_unmigrated_file` (empty file -> 503, detail contains `!= head`). These need redis/chroma/worker only for the other checks; assert only the `sqlite` key.
- [ ] **Step 7: Compose and docs wiring.** `migrate` service (api image, `command: alembic upgrade head`, `restart: "no"`, `volumes: app_data:/data`, env `SQLITE_PATH`), `depends_on` on `api` and `worker` with `service_completed_successfully`; `SQLITE_PATH`, `SQLITE_BUSY_TIMEOUT_MS`, `DB_WRITE_RETRIES` in `x-app-env` and `.env.example`. Dockerfile copies `alembic.ini` and `migrations`.
- [ ] **Step 8: Own check.** Start services as in "Integration services" above, then:
  `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q && REDIS_URL=redis://localhost:6379/0 CHROMA_PORT=8001 arch -arm64 ~/.local/bin/uv run pytest -m integration -q`
  Also `docker compose config -q` passes. Expected: all green. `docker rm -f` the throwaway containers. Do not commit.

---

### Task 2: Knowledge base API

**Files:**
- Create: `backend/app/api/knowledge_bases.py`, `backend/tests/integration/test_knowledge_bases_api.py`
- Modify: `backend/app/main.py` (include router under `/api/v1`), `backend/tests/integration/conftest.py` (add `kb_client` fixture over `sqlite_env`, migrated via `alembic upgrade head`)

**Interfaces:**
- Consumes: `db.get_session`, `db.get_write_session`, `db.write_with_retry`, `models.KnowledgeBase`, `models.name_key`, `ApiError`.
- Produces: `knowledge_bases.router`; schemas `KnowledgeBaseIn {name: str (strip, 1-80), description: str | None (<=500)}`, `KnowledgeBasePatch` (all optional, `model_validator` rejects an empty body, `description: None` clears), `KnowledgeBaseOut {id, name, description, created_at, updated_at}` (`from_attributes`), `KnowledgeBasePage {items, total, limit, offset}`; `get_kb_or_404(session: Session, kb_id: str) -> KnowledgeBase` (raises `ApiError("knowledge_base_not_found", ..., 404)`, message never lists other KBs); routes as in the ticket. Writers run through `write_with_retry`; duplicates decided from `IntegrityError` naming `uq_knowledge_bases_name_key`, mapped to `ApiError("knowledge_base_name_taken", ..., 409)`. List: `ORDER BY created_at DESC, id`; `q` matches `name_key LIKE %escaped(name_key(q))% ESCAPE '\'`.

- [ ] **Step 1: Write failing tests** in `test_knowledge_bases_api.py` (TestClient on a migrated temp file DB), each with a one-line docstring:
  - `test_create_trims_and_returns_uuid_and_equal_timestamps` (AC4), `test_data_survives_a_new_app_on_the_same_file` (rebuild client, GET returns it)
  - `test_duplicate_name_is_409_case_insensitive_with_envelope` (`papers`/`PAPERS`; `error.code`, `correlation_id`) and `test_eszett_collides_with_ss` (Review Focus 1)
  - `test_name_boundaries` (80 chars padded with spaces -> 201; 81 -> 422 naming `name`; blank -> 422; `{"name": 123}` -> 422; raw invalid JSON -> 422; description 501 -> 422; no row created in any 422)
  - `test_pagination_has_no_repeats_and_stable_total` (3 KBs, limit=2 pages; `limit=0`, `201`, `offset=-1` -> 422), `test_offset_beyond_total_returns_empty_page_with_total` (Review Focus 3)
  - `test_q_is_a_case_insensitive_substring_and_wildcards_are_literal` (`pap`; names `100%`, `a_b`, `axb`; `q=%` matches only `100%`, `q=a_b` only `a_b`; Review Focus 2)
  - `test_patch_rename_conflict_leaves_original` (409), `test_patch_case_only_rename_and_same_name_ok_and_updates_updated_at` (Review Focus 4), `test_patch_empty_body_is_422`, `test_patch_null_description_clears`
  - `test_delete_then_get_and_second_delete_are_404` (AC9), `test_unknown_id_message_does_not_name_other_kbs`
  - `test_two_threads_creating_same_name_yield_one_201_one_409` (threading.Barrier; each thread its own client call)
- [ ] **Step 2: Run** `cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/integration/test_knowledge_bases_api.py -m integration -q`. Expected: FAIL (404 routes).
- [ ] **Step 3: Implement** `api/knowledge_bases.py` and wire the router. One shared `get_kb_or_404`; handlers call the session directly; no generic CRUD helper. `updated_at = datetime.now(UTC)` set in PATCH only.
- [ ] **Step 4: Run the file again.** Expected: PASS.
- [ ] **Step 5: Grep review** `grep -rn "requests\.\|httpx\|openai\|redis\|chroma" backend/app/api/knowledge_bases.py backend/app/db.py` returns nothing inside a session scope; note it in the final report.
- [ ] **Step 6: Own check.** Same command as Task 1 Step 8 (ruff check, ruff format --check, `pytest -q`, `-m integration`) with throwaway redis/chroma running. Expected: green. Do not commit.

---

### Task 3: Concurrency and recovery integration tests

**Files:**
- Create: `backend/tests/integration/test_concurrent_writers.py`, `backend/tests/integration/_writer.py` (a tiny script run by `subprocess`: inserts N rows through `write_with_retry`, used by the two-process and killed-writer tests)
- Modify: `backend/app/db.py` only if a test exposes a defect (fix the root cause).

**Interfaces:**
- Consumes: `write_with_retry`, `session_scope`, `KnowledgeBase`, `kb_client`/`sqlite_env`, `DatabaseBusy` handler.
- Produces: nothing for later tasks; proves AC10/AC11 and the failure-recovery requirement.

- [ ] **Step 1: Write failing tests** (each with a purpose docstring; busy timeout and retries shortened via env in the subprocess/client, e.g. `SQLITE_BUSY_TIMEOUT_MS=200`, `DB_WRITE_RETRIES=2`):
  - `test_two_processes_200_inserts_each_lose_nothing` (AC11: 400 rows, both exit 0, stderr has no `database is locked`)
  - `test_held_lock_gives_503_with_retry_after_then_succeeds_after_release` (AC10: a raw `sqlite3` connection holds `BEGIN IMMEDIATE`; POST -> 503 `database_busy`, `Retry-After: 1`, zero rows; release; same POST -> 201)
  - `test_killed_writer_leaves_no_partial_row_and_db_is_readable` (SIGKILL a subprocess inside an open write transaction after flushing a row; count is 0 and a GET works)
  - `test_patch_waits_for_a_short_lock_and_succeeds` (lock released after 100 ms with the 200 ms timeout: PATCH returns 200, ticket edge case)
  Do not use sleeps to sequence: use `Event`/pipe handshakes with the subprocess.
- [ ] **Step 2: Run** `cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/integration/test_concurrent_writers.py -m integration -q`. Expected: FAIL first (file missing), then PASS after Step 3.
- [ ] **Step 3: Implement the helper script and tests**; fix `db.py` at the root if any test fails (never loosen the assertion).
- [ ] **Step 4: Own check.** Same command as Task 1 Step 8, run three times in a row for flakiness (`-m integration -q` x3). Expected: green each time. Do not commit.

---

### Task 4: Knowledge Bases screen, header selector, `useSelectedKb`

**Files:**
- Create: `frontend/src/app/knowledge-bases/page.tsx`, `frontend/src/app/knowledge-bases/kb-form-dialog.tsx`, `frontend/src/components/kb-selector.tsx`, `frontend/src/hooks/use-selected-kb.ts`, `frontend/src/hooks/use-selected-kb.test.ts`, shadcn `ui/{dialog,input,textarea,label,popover}.tsx` (via `npx shadcn@latest add dialog input textarea label popover`, then lint-clean)
- Modify: `frontend/src/lib/api.ts` (+ `api.test.ts`), `frontend/src/lib/nav.ts` (Knowledge Bases `enabled: true`, add `hrefWithKb(href, kbId)`), `frontend/src/components/nav-list.tsx` (keep `kb` on links), `frontend/src/app/layout.tsx` (pass `<Suspense><KbSelector/></Suspense>` to `AppShell`'s `selector`)

**Interfaces:**
- Consumes: `apiFetch`, `ApiError`, T02 components, `AppShell selector` slot.
- Produces:
  - `api.ts`: `type Kb = {id; name; description: string | null; created_at; updated_at}`, `type KbPage = {items: Kb[]; total; limit; offset}`, `listKbs(params: {q?: string; limit?: number; offset?: number}) => Promise<KbPage>`, `createKb(body: {name: string; description?: string | null})`, `updateKb(id: string, body: Partial<{name: string; description: string | null}>)`, `deleteKb(id: string) => Promise<void>`. Query key `["kbs", ...]`, every mutation invalidates `["kbs"]`.
  - `use-selected-kb.ts`: `resolveKbStatus(kbId: string | null, query: {isPending: boolean; isError: boolean; items: Kb[] | undefined}): "none" | "loading" | "error" | "found" | "missing"` (pure, exported for Vitest) and `useSelectedKb(): {kbId: string | null; kb: Kb | undefined; status: ReturnType<typeof resolveKbStatus>; select(id: string): void; clear(): void}` using `useSearchParams` + `router.replace`, preserving other params.

- [ ] **Step 1: Write failing Vitest tests.**
  - `api.test.ts`: `listKbs builds the query string and omits empty params`, `deleteKb resolves on 204`, `createKb surfaces the 409 envelope as ApiError with code knowledge_base_name_taken`.
  - `use-selected-kb.test.ts`: `resolveKbStatus` cases: no id -> `none`; pending -> `loading`; error -> `error` (Review Focus 5: a stale id with a failed query is `error`, not `missing`); id absent from a loaded list -> `missing`; present -> `found`. `hrefWithKb keeps kb and existing params` in `nav.test.ts`.
- [ ] **Step 2: Run** `cd frontend && npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** api functions, `resolveKbStatus`/`useSelectedKb`, `hrefWithKb` (used by `NavList`; one place builds hrefs).
- [ ] **Step 4: Implement the screen** per the spec UI section: `PageHeader` + Create; debounced (250 ms) search resetting offset; table (name, description truncated, created time with ISO in tooltip) inside its own `overflow-x-auto`; Previous/Next pager with `total`; states: `Skeleton` rows with `aria-busy`, `EmptyState` with Create (no KBs), `EmptyState` "No match" with Clear (query), `ErrorState` with correlation id and Retry; `StatusAnnouncer` for create/rename/delete. `KbFormDialog` is one component for create and rename: 80/500 counters, submit disabled while pending, `knowledge_base_name_taken` shown under the name field, other `ApiError` in an inline alert, dialog stays open on error. Delete uses `ConfirmDialog` naming the KB; on success clear `?kb=` only if the deleted id equals the selected id (Review Focus 5).
- [ ] **Step 5: Implement `KbSelector`**: popover listing `listKbs({limit: 200})`, "Manage knowledge bases" link, note "refine in Knowledge Bases" when `total > 200`; stale id shows a not-found banner (status `missing`) or `ErrorState` compact (status `error`) with a link to `/knowledge-bases`, never auto-picks another KB. Selecting writes `?kb=`; `nav.ts` flips only the Knowledge Bases `enabled`.
- [ ] **Step 6: Own check.** `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`. Expected: green. Open the existing Playwright UI projects' navigation spec if it asserts Knowledge Bases is disabled: update that assertion (real change in behaviour, not a patch). Do not commit.

---

### Task 5: Playwright on the real stack, and docs

**Files:**
- Create: `frontend/e2e/stack/knowledge-bases.spec.ts`, `docs/architecture.md`
- Modify: `docs/decisions.md`, `docs/limitations.md`, `frontend/playwright.config.ts` (add a `stack-mobile` project at 390 px for this spec only, same dependency pattern as `stack`), `README.md`/`AGENTS.md` only if a command changed

**Interfaces:**
- Consumes: the whole stack on :3000/:8000, `compose.ts` helper (`stop`/`start`).
- Produces: AC13-16 evidence; AC17 doc.

- [ ] **Step 1: Write the spec** (desktop 1440 and mobile 390; unique names per run, created KBs deleted in `afterEach` through the API, never relying on seed data), tests:
  - `empty state then create, duplicate shows the error under the name field and keeps the dialog open` (skip the empty assertion when other KBs exist; assert skeleton via a held route like `settings.spec.ts`)
  - `rename updates the table without reload`
  - `selecting writes ?kb=, survives reload, nav links keep kb`
  - `a stale kb id shows the not-found banner with a link and picks nothing`
  - `deleting the selected KB clears kb; deleting another KB keeps the selection`
  - `stopping api shows ErrorState with a correlation id and Retry recovers` (restart in `afterEach`, no `-v`)
  - `no horizontal page overflow at the project's width` (`document.documentElement.scrollWidth <= innerWidth`)
- [ ] **Step 2: Docs.** `docs/architecture.md`: Data model section with a Mermaid ER diagram and one table per owner ticket (columns, keys, FK `ondelete`, uniques/indexes) for every spec §6/§17 table listed in the spec's "Data model section" paragraph (take columns from spec §6/§17, `docs/implementation-plan.md` and each ticket file; no `TBD`), D10 (no `elements`), D19, the conventions from Global Constraints, the rule "no DB transaction across external calls", and the cascade owner of each table from `knowledge_bases.id`. `decisions.md`: transaction approach (`isolation_level=None` + begin listener, `write` execution option) and why, 30000 ms with the S7 evidence, pool 5+5 with reason, no `config` column, `name_key` casefold in Python. `limitations.md`: single writer, local volume only, copy `-wal`/`-shm` with the file, no backup until T19, 200-item selector cap.
- [ ] **Step 3: Local stack run.** From the repo root: `cp .env.example .env` (if `.env` exists, copy it aside and restore it afterwards), `./start.sh -d` (or `docker compose up -d --build --wait`), then `docker compose ps` shows `migrate` exited 0 and api/worker healthy; run the ticket's curl verification list (AC4-9, 12) and record results in the final report; `curl -s localhost:8000/api/v1/ready` shows `checks.sqlite.ok`. `docker compose restart api` and confirm data persists (AC4).
- [ ] **Step 4: Own check.** `cd frontend && npx playwright test e2e/stack/knowledge-bases.spec.ts && npm run lint && npm run typecheck && npm test && npm run build`, then the backend gate from Task 1 Step 8 once more. Expected: all pass. Afterwards delete the temp `.env` created in Step 3 and run `docker compose down` (without `-v`). Do not commit.

---

## Self-Review

- Spec coverage: db.py contract, models, Alembic, compose migrate, KB API, `/ready`, UI (screen, selector, `?kb`, nav), docs and the unit/integration/Playwright lists map to Tasks 1-5. AC1/3/12 T1, AC4-9 T2, AC10-11 T3, AC13-16 T4/T5, AC17 T5, AC2 positive case T5 Step 3.
- Types consistent: `check_sqlite -> tuple[bool, str]` wrapped in health; `write_with_retry`, `get_kb_or_404`, `resolveKbStatus`, `hrefWithKb` names match across tasks.
- Proportion: signatures and test names only.

**Gap:** the AC2 negative case (a failing `migrate` keeps api down) is not planned as a test; Task 5 Step 3 should run it once by hand (`docker compose run --rm -e SQLITE_PATH=/nonexistent/x.db migrate`, expect non-zero exit) and record it.
