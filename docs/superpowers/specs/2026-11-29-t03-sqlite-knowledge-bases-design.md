# T03 design: SQLite persistence and knowledge bases

Ticket: `docs/tickets/T03-sqlite-knowledge-bases.md` (ACs 1-17). Autonomous card: no questions were asked; each assumption reads "my call: ... - why: ...". Where this doc and the ticket differ, the ticket and the plan's cross-ticket table win.

## Intent
Give every later ticket one safe way to read and write SQLite (API and Celery worker share one file), and deliver the first real entity end to end: knowledge bases (KB) created, renamed, listed, deleted from the UI. The owner wants a showcase: small, functions-first, no layers. Success: AC1-17 pass, and T04+ add a table by writing one model and one migration.

## Goals / non-goals / anti-goals
- Goals: `db.py` (engine, pragmas, session helper, bounded retry, readiness probe), `models.py` (`Base`, `KnowledgeBase`), Alembic baseline, 5 KB routes, `/ready` sqlite check, KB screen + header selector + `useSelectedKb`, nav item enabled, `docs/architecture.md` Data model, decisions/limitations entries, tests.
- Non-goals: documents, versions, counts (T04), prompts (T05), configs/snapshots (T06), runs/events (T07), chunks, indexes, chats, eval tables (later owners). They are documented only. No `knowledge_bases.config` (D19). No backup tooling (T19). No auth, no soft delete.
- Anti-goals: a repository/manager/factory/UoW layer; a generic CRUD helper; auto-migrating at API start; a pre-check-then-insert uniqueness test (racy); `time.sleep` or flags to make tests pass; a `kb_count`/document column "for later"; fake rows in the UI.

## Constraints
SQLAlchemy 2 + Alembic + SQLite WAL on the local `app_data` volume; sync `def` handlers (threadpool); no network I/O inside a transaction; engine lazy per process; migrations only in the compose `migrate` service; T01 error envelope; T02 components; real data only; Python 3.12.

## Approaches
**A. Sync SQLAlchemy 2 + Alembic, `isolation_level=None` plus a `begin` event.** pysqlite stops emitting its own BEGIN; the event emits `BEGIN IMMEDIATE` for write sessions and plain `BEGIN` for reads. One module owns it. Matches S7's recommendation and the Celery worker (sync anyway).
**B. Async (aiosqlite) engine.** Event loop friendly, but aiosqlite is a thread per connection anyway, Celery needs a second sync engine, and Alembic needs a sync one: two engines to keep consistent. Rejected.
**C. Sync, `connect_args={"autocommit": False}` (3.12 driver autocommit) with `BEGIN IMMEDIATE` issued by hand in each writer.** Fewer events but every writer must remember it; one forgotten call reintroduces `SQLITE_BUSY_SNAPSHOT`. Rejected.
**BEGIN IMMEDIATE placement.** (1) listener on every transaction: simple, but reads would then queue behind writers and defeat WAL. (2) explicit `session.execute(text("BEGIN IMMEDIATE"))` in handlers: forgettable. (3) chosen: `session_scope(write=...)`; writes tag their connection with an execution option, the `begin` listener reads it.
my call: A + (3) - why: one place enforces the invariant, reads stay concurrent under WAL, and S7 measured deferred-begin-after-read failing instantly (300 of 600 short transactions lost at 30000 ms) while IMMEDIATE lost none.

## `db.py` contract (functions only, no classes except `DatabaseBusy`)
- `get_engine()` (`lru_cache`, built on first use, never at import): `sqlite:///{SQLITE_PATH}`, `isolation_level=None`, `timeout=SQLITE_BUSY_TIMEOUT_MS/1000`, `pool_size=5, max_overflow=5, pool_pre_ping=False`. my call: small pool - why: SQLite has one writer; a 40-thread pool only adds connections queued on the file lock, and 5+5 covers concurrent readers. Record in decisions.md.
- `connect` listener: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout`, `synchronous=NORMAL`, set while the driver is in autocommit (FK pragma is a no-op inside a transaction). `begin` listener: `BEGIN IMMEDIATE` when `conn.get_execution_options().get("write")`, else `BEGIN`.
- `session_scope(write: bool = False)`: context manager; `Session(engine, expire_on_commit=False)`; for write calls `session.connection(execution_options={"write": True})` first; commit on exit, rollback on error. Builder must prove (SQL log test) the option is set before the begin event fires; fallback is a `Session.after_begin`-free design using `engine.execution_options(write=True)` as a second `Engine` view sharing the pool (still one module).
- `get_session()` FastAPI dependency (read session) and `get_write_session()` for mutating routes; both are plain generator functions over `session_scope`.
- `write_with_retry(fn, *, attempts=settings.db_write_retries)`: each attempt is a new `session_scope(write=True)`; retry only `OperationalError` whose text contains `database is locked` / `database table is locked`; sleep `min(0.05 * 2**n, 1.0) + random.uniform(0, 0.05)`; after the last attempt raise `DatabaseBusy`. Other errors propagate unchanged.
- `check_sqlite(path, head) -> Check`-style probe: opens a read session, returns `(ok, detail)`; ok only if file reachable, `foreign_keys=1`, `journal_mode=wal`, and `alembic_version` equals the script head (read via `ScriptDirectory`, no DB write).
- `dispose_engine()`: `get_engine().dispose()` and clear the cache; `worker.py` calls it from `worker_process_init`.
- `DatabaseBusy(Exception)`; `errors.py` maps it to 503 `database_busy` + `Retry-After: 1` through the existing handler registry (one handler, no new envelope code).
Config (`config.py`, `.env.example`): `SQLITE_PATH=/data/app.db`, `SQLITE_BUSY_TIMEOUT_MS=30000` (S7: 0 locked at 30000 ms in all 14 IMMEDIATE cells, 5000 ms failed for queues over 5 s; cite S7 in decisions.md), `DB_WRITE_RETRIES=5`.
my call: default 30000 ms and retries layered on top - why: the timeout absorbs queueing; retries cover the rare residual lock error, and the 503 is the honest end of a bounded wait.

## Migrations
`backend/alembic.ini`, `backend/migrations/env.py` (URL from settings, `render_as_batch=True`, `target_metadata=Base.metadata`, foreign keys off outside the transaction for batch rebuilds, clear error on an unknown revision), `versions/0001_knowledge_bases.py` (revision id `0001_knowledge_bases`, generated by `--autogenerate`, reviewed). Naming: `NNNN_<table_or_change>.py`, one linear chain, each ticket appends its own. `Base.metadata.naming_convention` names pk/uq/fk/ck/ix so batch ops and `alembic check` are stable. Compose: one-shot `migrate` runs `alembic upgrade head`; `api` and `worker` `depends_on: migrate: service_completed_successfully`. Nothing else migrates.

## `knowledge_bases`
| column | type | notes |
|---|---|---|
| id | TEXT PK `pk_knowledge_bases` | uuid4 string |
| name | TEXT NOT NULL | trimmed display name, 1-80 |
| name_key | TEXT NOT NULL | `name.strip().casefold()`; `uq_knowledge_bases_name_key` |
| description | TEXT NULL | max 500 |
| created_at, updated_at | DateTime(timezone=True) NOT NULL | UTC, set in Python (`datetime.now(UTC)`), `updated_at` set on PATCH |
No CHECK on lengths (Pydantic owns them). my call: `name_key` computed in one function `name_key(name)` used by create and patch - why: SQLite `lower()` is ASCII-only, and one function keeps the rule single-sourced. No separate index on `created_at` (list is small; revisit when counts matter).
Conventions for later tables go in architecture.md: `id TEXT` uuid4, UTC timestamps, enum = String + named CHECK, every FK has `ondelete` and an index, named uniques.

## KB API (`api/knowledge_bases.py`, prefix `/api/v1`, sync handlers, Pydantic v2 schemas in the same file)
| route | success | errors |
|---|---|---|
| `GET /knowledge-bases?limit=50&offset=0&q=` | 200 `{items,total,limit,offset}`, order `created_at DESC, id`; `q` substring on `name_key` (casefolded) | 422 limit not 1-200, offset < 0 |
| `POST` `{name, description?}` | 201 `KnowledgeBaseOut` | 409 `knowledge_base_name_taken`, 422 |
| `GET /{id}` | 200 | 404 `knowledge_base_not_found` |
| `PATCH /{id}` any of name, description (null clears) | 200 | 404, 409, 422 on `{}` |
| `DELETE /{id}` | 204 | 404 |
Writes go through `write_with_retry`; a duplicate is decided from the `IntegrityError` on `uq_knowledge_bases_name_key`, never a pre-check, so two racing creates yield one 201 and one 409. `q` escapes `%`/`_` (LIKE with `escape`). Not-found text never lists other KBs. `get_kb_or_404(session, id)` is the one shared lookup (used by get, patch, delete, and by T04+ routes).
Delete now: removes the row; later tables FK `ondelete=CASCADE`. T04 extends the handler to remove stored files before commit; T11 removes Chroma collections. my call: `DELETE` is idempotent-looking but second call returns 404 (AC9) - why: the ticket says so. my call: no `If-Match`/ETag on PATCH - why: single-user tool, last write wins, `updated_at` shown.

## `/ready`
`checks.sqlite` added in `health.py` via the existing `_run("sqlite", check_sqlite, ...)` pattern (thread, 5 s cap). Detail on success `revision <head>, wal`; on failure names the mismatch (`revision <db> != head <head>`, `foreign_keys off`, `journal_mode delete`). Settings page already lists checks dynamically, so no UI change.

## UI
- `nav.ts`: Knowledge Bases `enabled: true`; nothing else.
- `src/app/knowledge-bases/page.tsx` ("use client", react-query like Settings): `PageHeader` with Create button; search input (debounced 250 ms, drives `q`, resets offset); table (name, description truncated, created time relative with full ISO in a tooltip) with row actions Rename and Delete; simple Previous/Next pager showing `total`. Table scrolls inside its own `overflow-x-auto` container; at 390 px rows stay tables (my call - why: the ticket asks for in-container scroll).
- States: loading = `Skeleton` rows with `aria-busy`; empty (no KB, no query) = `EmptyState` with Create; empty search = `EmptyState` "No match" with Clear; error = `ErrorState` with correlation id + Retry; mutation announcements via `StatusAnnouncer`.
- Create/Rename: one `KbFormDialog` component (name + description, 80/500 counters, submit disabled while pending, 409 shown under the name field, other `ApiError` in an inline alert; dialog stays open on error). Needs shadcn `dialog` and `input`/`textarea`/`label` primitives (not generated by T02; add them with the shadcn CLI, Radix style). my call: one dialog for both modes - why: avoids duplicated form code.
- Delete: existing `ConfirmDialog` naming the KB; on success, if it was selected, clear `kb` from the URL.
- Selector (`kb-selector.tsx`, passed to `AppShell`'s `selector` slot from the root layout): `useQuery` over `GET /knowledge-bases?limit=200`; a `Select`-style popover (Radix) listing KBs, plus "Manage knowledge bases" link. `useSelectedKb()` reads/writes `?kb=` with `useSearchParams` + `router.replace`, returns `{kbId, kb, status: "none"|"loading"|"found"|"missing", select, clear}`. A stale id shows a not-found banner with a link to `/knowledge-bases`, never auto-picks another. `NavList` keeps `kb` on links (extend `nav-list.tsx` href building; `?kb` survives reload so no localStorage). The selector is wrapped in `Suspense` (Next requires it for `useSearchParams`). my call: cap the selector list at 200 and show "refine in Knowledge Bases" beyond - why: a searchable combobox adds a dependency for an edge case.
- `lib/api.ts` gains typed `listKbs/createKb/updateKb/deleteKb` only (reuses `apiFetch`); no new fetch layer. Query keys `["kbs", {q, offset}]`, invalidated by every mutation.

## Data model section for `docs/architecture.md`
Mermaid ER diagram plus one table per owner ticket with columns, keys, FK `ondelete`, uniques/indexes. Covers every spec §6/§17 table: knowledge_bases (T03); documents, document_versions (T04); prompts, prompt_versions, prompt_defaults (T05); config_profiles, config_versions, run_snapshots (T06); pipeline_runs, stage_executions, pipeline_events (+ outbox) (T07); artifacts (T08); chunks (T09); search_representations (T10); index_variants, index_variant_documents, index_records, kb_chat_selection, variant_references (T11); retrieval_runs (T14); conversations, messages, citations (T15); evaluation_datasets, dataset_versions, evaluation_cases (T16); experiments, experiment_variants, evaluation_runs, evaluation_results, experiment_events (T17/T18). D10: no `elements` table; D19: no `knowledge_bases.config`. Marks ownership of each cascade from `knowledge_bases.id`. States the conventions above, and the rule "no DB transaction across external calls". The builder takes column details from spec §6/§17, the cross-ticket table and each ticket file, and writes `TBD by T0x` nowhere: if a ticket pins a column it is listed, otherwise the table is listed with its spec-given columns.

## Tests (each with a one-line purpose docstring)
Unit (`backend/tests/unit`, temp-file SQLite, no services):
- `test_db_pragmas.py`: every pooled connection has fk=1, wal, busy_timeout; a violating child row (test-only table) is rejected.
- `test_db_transactions.py`: SQL log shows `BEGIN IMMEDIATE` for write scopes and `BEGIN` for reads; rollback on exception.
- `test_write_retry.py`: retries only lock errors, backoff within bounds (sleep patched at the module seam), fresh transaction per attempt, `DatabaseBusy` after the last, other errors untouched.
- `test_name_key.py`: casefold of `Ä`/`ä`, trim, whitespace-only rejected by schema.
Integration (`backend/tests/integration`, file DB, `-m integration`):
- `test_migrations.py`: upgrade, downgrade base, upgrade; `alembic check` no drift; unknown revision gives a clear failure.
- `test_knowledge_bases_api.py` (TestClient): CRUD, validation 422, 404, 409, pagination without repeats, `q` incl. `%`, envelope + correlation id, two threads creating the same name give exactly one 201, `/ready` sqlite ok and mismatch on an unmigrated file.
- `test_concurrent_writers.py`: two processes x 200 `write_with_retry` inserts give 400 rows; held `BEGIN IMMEDIATE` beyond a short timeout (env) gives 503 `database_busy` + `Retry-After`, no partial row, success after release; killed writer leaves no partial row; new app on same file reads old data.
Playwright (`frontend/e2e/knowledge-bases.spec.ts`, desktop 1440 and mobile 390 projects, real stack, run locally per the T02 decision): empty state, create, duplicate error under the field, rename, select (`?kb=`), reload keeps selection, stale `kb` banner, delete with confirm clears selection, API stopped shows ErrorState with correlation id, no horizontal overflow. Tests clean up the KBs they create (unique names), never rely on seed data.

## Left to the builder
Verify the execution-option-before-begin ordering (Research first); pick `Mapped` typing details; exact Radix dialog/popover markup and spacing against spec §19 tokens; the `?kb` plumbing inside `nav-list.tsx`; compose `healthcheck`/`depends_on` edits; `.env.example` rows; chmod 0600 of the DB file at migrate time; docs entries (decisions: transaction approach, 30000 ms with S7 evidence, pool 5+5, no `config` column; limitations: single writer, local volume only, copy `-wal`/`-shm` with the file); a grep review that no session is open around network calls.

## Acceptance map
AC1 `test_migrations`; AC2 compose verification (`docker compose ps`, failing migrate); AC3 `test_db_pragmas`; AC4-9 `test_knowledge_bases_api` + curl script; AC10-11 `test_concurrent_writers`; AC12 api test + curl; AC13-16 Playwright (+ ErrorState with API stopped); AC17 review of architecture.md against the list above.
