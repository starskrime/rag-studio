# T03 — SQLite Persistence and Knowledge Bases

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T01, T02

## Objective
Build the persistence foundation (engine, pragmas, Alembic, busy-retry write helper, conventions), deliver knowledge-base lifecycle end to end (API, screen, header selector), and document the complete data model so every later ticket adds its tables consistently. Without a safe single-writer discipline shared by API and worker, later tickets would hit `database is locked` under real use.

## Context
- §17 (SQLite sole metadata store; WAL, foreign_keys, busy_timeout; short write transactions; bounded contention retries; single-writer limits documented), §6 (persistence model, migrations, FKs, timestamps, indexes), §7 (`/knowledge-bases` routes, pagination, errors), §5 (Knowledge Bases screen), §19 (selector in header, URL-addressable selections), §9 (no DB transaction during external calls).
- Plan decisions: D4 (per-ticket migrations; T03 documents the full model, creates only `knowledge_bases`), D8 (functions first), D9. Research: `docs/research/backend-libraries.md` section 7, risk 8, 9; spike items S7 and S8 in `docs/spike.md` (T01) set the busy-timeout and retry defaults.

## Scope
1. `backend/app/db.py`: lazy per-process engine, pragmas on every connection, `session_scope`, FastAPI session dependency, `write_with_retry`, readiness probe, `dispose_engine`.
2. `backend/app/models.py`: `Base` with naming convention, `KnowledgeBase` ORM model, timestamp columns convention.
3. Alembic in `backend/migrations/` (`env.py`, baseline revision creating `knowledge_bases`), `backend/alembic.ini`, compose one-shot `migrate` service; api and worker wait for `service_completed_successfully`.
4. KB API (`backend/app/api/knowledge_bases.py`): list, create, get, patch, delete.
5. `/ready` gains a `sqlite` check.
6. Frontend: Knowledge Bases screen at `/knowledge-bases`, the header KB selector filling the T02 `selector` slot, `useSelectedKb()` hook, nav item enabled (Knowledge Bases).
7. `docs/architecture.md` "Data model" section (full planned schema), `docs/decisions.md` and `docs/limitations.md` entries.

## Out of scope
- Documents, versions and KB document counts: T04. Prompt tables: T05. Config profiles/snapshots: T06. Runs, stages, events, outbox, worker task bodies: T07. Chunks: T09. Search representations: T10. Index variants and the index half of the selector: T11. Retrieval runs: T14. Conversations/messages/citations: T15. Datasets: T16. Experiments and evaluation results: T17/T18.
- Deleting a KB's files (T04) and vector collections (T11): T03's delete removes the row; T04 and T11 extend the delete handler. Child tables created by later tickets must declare `ondelete="CASCADE"` to `knowledge_bases.id` where the spec says data belongs to the KB.
- Backup/restore procedure and crash-recovery audit: T19. A KB-level `config` column (spec §6 lists it): deliberately not created (plan D19). Effective configuration lives only in `config_profiles` (T06); there is no per-KB default pointer. Auto-ingest uses the latest revision of the `default` profile, and the run wizard selects any version explicitly.

## Dependencies
T01 (compose, config, error envelope, `/ready` shape, spike findings S7/S8), T02 (AppShell selector slot, `ConfirmDialog`, `EmptyState`, `ErrorState`, `apiFetch`, nav config, Playwright setup).

## Technical implementation guidance

### Libraries & native APIs
SQLAlchemy 2.x ORM (`DeclarativeBase`, `Mapped`, `mapped_column`, `sessionmaker`, `event.listens_for(engine, "connect")`), `sqlite3` via pysqlite, Alembic (`op.batch_alter_table`, `render_as_batch=True`, `alembic check` for drift), FastAPI sync (`def`) endpoints (threadpool), Pydantic v2 schemas (`model_config = ConfigDict(from_attributes=True)`).
- Pragmas on every connect: `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=<ms>`, `synchronous=NORMAL`. Foreign keys are a silent no-op inside a transaction, so set them in the connect listener while the driver is in autocommit.
- Transactions: Python 3.12 allows `connect_args={"autocommit": False}`; the alternative is the documented `isolation_level=None` plus `begin` event recipe. Write transactions must begin with `BEGIN IMMEDIATE`, because in WAL a deferred read-then-write transaction fails instantly with `SQLITE_BUSY_SNAPSHOT` and `busy_timeout` does not apply. Pick the approach in Research first and keep it in `db.py` only.
- `write_with_retry(fn, *, attempts=5)`: each attempt opens a new `session_scope` (a retry must restart the transaction), calls `fn(session)`, commits; on `sqlalchemy.exc.OperationalError` whose message contains `database is locked` or `database table is locked` it sleeps `min(0.05 * 2**n, 1.0) + jitter` and retries; after the last attempt raises `DatabaseBusy`. Never wrap external (OpenAI/Chroma/Redis) calls inside `fn`.

### Constraints
- No repository/manager classes. Endpoint handlers call the session directly; shared logic is plain functions.
- Engine is created lazily per process (never at import time) so Celery prefork children do not inherit pooled connections; `worker.py` registers a `worker_process_init` handler calling `dispose_engine()`.
- API handlers are sync functions; no blocking DB call inside `async def`.
- Migrations run in exactly one place (the `migrate` compose service, `alembic upgrade head`); the API and worker never auto-migrate.
- Convention for all later tables (documented in architecture.md and enforced by `Base.metadata.naming_convention`): `id TEXT` primary key (uuid4 string unless a ticket defines a deterministic ID); `created_at`/`updated_at` timezone-aware UTC (`DateTime(timezone=True)`, serialized ISO-8601 with `Z`); enums as `String` plus named CHECK (`native_enum=False, create_constraint=True, name=...`); JSON columns with `JSON`; every FK has `ondelete` set and an index; unique constraints and idempotency keys are named.

### Data contracts
`knowledge_bases`: `id TEXT PK`, `name TEXT NOT NULL`, `name_key TEXT NOT NULL` (name stripped and `casefold()`ed in Python because SQLite `lower()` is ASCII-only; constraint `uq_knowledge_bases_name_key`), `description TEXT NULL`, `created_at`, `updated_at`.
Schema `KnowledgeBaseOut`: `{id, name, description, created_at, updated_at}`.
- `GET /api/v1/knowledge-bases?limit=50&offset=0&q=` → 200 `{"items":[KnowledgeBaseOut],"total":int,"limit":int,"offset":int}`, ordered by `created_at DESC, id`; `limit` 1–200; `q` is a case-insensitive substring match on `name`.
- `POST /api/v1/knowledge-bases` body `{"name":"Transformer papers","description":"optional"}` → 201 `KnowledgeBaseOut`. `name` is trimmed, 1–80 chars, not blank; `description` ≤ 500 chars. Duplicate `name_key` → 409 `knowledge_base_name_taken` (decided from the `IntegrityError`, not a pre-check, so concurrent creates cannot both succeed).
- `GET /api/v1/knowledge-bases/{id}` → 200 or 404 `knowledge_base_not_found`.
- `PATCH /api/v1/knowledge-bases/{id}` body with any of `name`, `description` (null clears description) → 200; empty body → 422; duplicate → 409; renaming only the case of its own name is allowed.
- `DELETE /api/v1/knowledge-bases/{id}` → 204; 404 when missing.
- `DatabaseBusy` → 503 `database_busy` with `Retry-After: 1`. All errors use the T01 envelope.
- `/ready` adds `checks.sqlite`: `{"ok":true,"detail":"revision <head>, wal"}`; not ok when the file is unreachable, foreign keys are off, the journal mode is not WAL or the Alembic revision differs from head.

### Persistence
SQLite file at `SQLITE_PATH` on the shared `/data` volume (same host, local volume only). Backup is T19, but never copy the file without its `-wal`/`-shm` siblings (document in limitations.md).

### Configuration options
`SQLITE_PATH=/data/app.db`, `SQLITE_BUSY_TIMEOUT_MS` and `DB_WRITE_RETRIES=5`; the default busy timeout comes from spike S7 (record the measured rationale in `docs/decisions.md`; do not guess). Add to `.env.example` and `config.py`.

### Edge cases
Unicode and mixed-case names (`Ä` vs `ä` collide via `casefold`); names with only whitespace; very long names; concurrent create of the same name from two requests; PATCH while another writer holds the lock; deleting the KB currently selected in the browser (selector must clear itself); reading a KB id from a stale URL (404 state with next action); `limit` out of range → 422; migration run against a DB at an unknown revision (fail with a clear message); DB file missing on first start (migrate creates it).

### Research first
- Which transaction approach gives `BEGIN IMMEDIATE` for writes, `BEGIN` deferred for reads, on Python 3.12 + SQLAlchemy 2.1 + pysqlite? Prove it by logging emitted SQL in a test and by asserting that a held writer blocks until `busy_timeout`.
- `timeout` connect arg vs `PRAGMA busy_timeout`: which one actually applies (use SQLAlchemy docs: URL query `?timeout=`); verify behavior.
- Spike S7 results: busy timeout, retry bounds, whether the Compose volume (and macOS bind mount) behaves with WAL; if WAL fails on the Docker volume, record the fallback decision before continuing (D11 does not apply; this needs no key).
- Alembic `render_as_batch`, named constraints (Alembic 1.20 warns on dropped unnamed CHECKs), disabling `PRAGMA foreign_keys` during migrations outside a transaction, and that `alembic check` works with this `env.py`.
- QueuePool sizing against the FastAPI threadpool (default 40 threads) versus SQLite single-writer: set `pool_size`/`max_overflow` deliberately and record why.
- Celery prefork: confirm `worker_process_init` disposal is enough (UNVERIFIED in research, source: Superset/Pyramid patterns).

### Security & reliability
ORM-only queries, no string-built SQL. Strict Pydantic bounds on inputs. SQLite file mode 0600 inside the container; never served as a static file. Short write transactions, no network I/O inside them. `database_busy` is surfaced as a retryable 503, never swallowed. The error message for unknown ids does not reveal other KBs.

## Acceptance criteria
1. Given an empty `app.db`, when `alembic upgrade head` runs, then `knowledge_bases` exists with named PK/UQ constraints, and `alembic downgrade base` followed by `upgrade head` succeeds; `alembic check` reports no model/migration drift.
2. Given the stack starts, when the `migrate` service has not finished, then `api` and `worker` do not start; after it exits 0 both become healthy; if migration fails the stack shows `migrate` exited non-zero and api stays down.
3. Given any pooled connection, when `PRAGMA foreign_keys`, `PRAGMA journal_mode` and `PRAGMA busy_timeout` are read, then they return 1, `wal` and the configured value on every connection.
4. Given `POST /knowledge-bases {"name":"  Papers  "}`, then 201, `name` is `Papers`, `id` is a UUID string, and `created_at == updated_at` in UTC; the row survives an API container restart (`GET` returns it).
5. Given a KB named `Papers`, when `POST {"name":"papers"}` or `"PAPERS"` is sent, then 409 `knowledge_base_name_taken` with the envelope and correlation ID.
6. Given blank or 81-char `name`, or description over 500 chars, then 422 `validation_error` naming the field; no row is created.
7. Given 3 KBs, when `GET ?limit=2&offset=0` then `?limit=2&offset=2` run, then pages contain 2 and 1 items, `total` is 3 in both, and no item repeats; `q=pap` returns only matching names; `limit=0` or `201` → 422.
8. Given a KB, when `PATCH` renames it to an existing other name, then 409 and the original is unchanged; when it changes only the case of its own name, then 200 and `updated_at` increases; `PATCH {}` → 422; `PATCH {"description":null}` clears it.
9. Given `DELETE /knowledge-bases/{id}`, then 204, a following `GET` is 404 `knowledge_base_not_found`, and a second `DELETE` is 404.
10. Given another connection holds `BEGIN IMMEDIATE` longer than the busy timeout, when `POST` runs, then the helper retries up to `DB_WRITE_RETRIES`, the response is 503 `database_busy` with `Retry-After`, no partial row exists, and once the lock is released the same request succeeds.
11. Given two OS processes each performing 200 `write_with_retry` inserts into the same file DB, when both finish, then 400 rows exist, none were lost and no unhandled `database is locked` error escaped.
12. Given the DB is migrated, when `/ready` is called, then `checks.sqlite.ok` is true with the head revision; given the DB file is replaced by an unmigrated empty file, then 503 and `checks.sqlite.detail` names the revision mismatch.
13. UI: Given no KBs, when `/knowledge-bases` loads, then a skeleton then `EmptyState` with a Create action; after creating one, the table shows name, description, created time; the submit button is disabled while the request is pending; a duplicate name shows the 409 message under the name field without closing the dialog.
14. UI: Given a KB row, when the user renames it, then the table updates without reload; when the user deletes it, then `ConfirmDialog` names the KB, Cancel changes nothing, Confirm removes it and, if it was the selected KB, clears the selection.
15. UI: Given two KBs, when the user selects one in the header selector, then the URL has `?kb=<id>`, the selection survives page reload and resizing between 1440/1024/390, nav links keep `kb`, and a stale `kb` id shows a not-found state with a link to Knowledge Bases (never silently picks another KB).
16. UI: Given the API is stopped, then the Knowledge Bases screen shows `ErrorState` with correlation ID and Retry; no horizontal overflow at 390px (table scrolls inside its container).
17. Given `docs/architecture.md`, then its Data model section lists every spec §6 and §17 table with columns, keys, FK `ondelete`, uniques/indexes, owner ticket and an ER diagram (D10: no `elements` table), and states the conventions above.

## Testing requirements
- Unit `test_db_pragmas.py`: pragmas hold on every pooled connection and a violating child row is rejected (test-only child table) — protects silent FK-off failure.
- Unit `test_write_retry.py`: retries only on lock errors, backs off within bounds, restarts the transaction, raises `DatabaseBusy` after the last attempt, never retries other `OperationalError`s.
- Unit `test_name_key.py`: casefold uniqueness for Unicode, trim rules — protects the duplicate rule.
- Integration `test_migrations.py`: upgrade/downgrade/upgrade and `alembic check` drift on a file DB — protects schema/migration agreement for all later tickets.
- API integration `test_knowledge_bases_api.py` (TestClient, file DB): CRUD, validation, 404, 409, pagination, `q`, envelope with correlation ID, concurrent duplicate create from two threads yields exactly one 201.
- Integration `test_concurrent_writers.py`: two processes × 200 inserts (AC11) and the held-lock 503 case (AC10), with a short busy timeout set via env — proves the single-writer safeguards.
- Failure recovery: build a new app on the same DB file after "restart" and read the data; a killed writer process mid-transaction leaves no partial row and the DB stays readable.
- Playwright `e2e/knowledge-bases.spec.ts` (desktop 1440 and mobile 390 projects): create → duplicate error → rename → select → reload keeps selection → delete with confirmation; checks no horizontal overflow. Uses the real API.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Migration created via `alembic revision --autogenerate`, reviewed by hand, and committed with a descriptive revision id; `render_as_batch` set.
- `docs/architecture.md` Data model section merged; `docs/decisions.md` records the transaction approach, busy-timeout default with its S7 evidence, pool size, and the omission of `knowledge_bases.config`; `docs/limitations.md` records the SQLite single-writer limit, local-volume-only rule and WAL sibling files.
- `nav.ts` `enabled:true` for Knowledge Bases; the other items unchanged.
- No code path performs network I/O while a session transaction is open (grep review noted in evidence).

## Verification steps
```bash
./start.sh   # other shell
docker compose ps                                  # migrate: exited (0); api, worker healthy
curl -s localhost:8000/api/v1/ready | python3 -m json.tool        # checks.sqlite ok, revision shown
curl -s -X POST localhost:8000/api/v1/knowledge-bases -H 'Content-Type: application/json' -d '{"name":"Papers","description":"demo"}'   # 201
curl -s -i -X POST localhost:8000/api/v1/knowledge-bases -H 'Content-Type: application/json' -d '{"name":"PAPERS"}'   # 409 knowledge_base_name_taken
curl -s -i -X POST localhost:8000/api/v1/knowledge-bases -H 'Content-Type: application/json' -d '{"name":"   "}'     # 422
curl -s 'localhost:8000/api/v1/knowledge-bases?limit=1&q=pap'     # one item, total 1
curl -s -X PATCH localhost:8000/api/v1/knowledge-bases/<id> -H 'Content-Type: application/json' -d '{"name":"Papers v2"}'   # 200
docker compose restart api && curl -s localhost:8000/api/v1/knowledge-bases   # data persists
curl -s -i -X DELETE localhost:8000/api/v1/knowledge-bases/<id>   # 204, repeat -> 404
cd backend && uv run alembic upgrade head && uv run alembic check
uv run pytest tests/unit tests/integration -q
cd ../frontend && npx playwright test e2e/knowledge-bases.spec.ts
```
UI click path: open Knowledge Bases → Create "Papers" → try "papers" again (inline error) → Rename → pick it in the header selector (URL gets `?kb=`) → reload → navigate to Settings and back (selection kept) → Delete with confirmation → selector clears.
