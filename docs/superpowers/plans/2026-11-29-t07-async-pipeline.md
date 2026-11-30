# T07 Async Pipeline Execution and Observability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An ingest request creates one idempotent, durably enqueued run that references its immutable snapshot, executes in the Celery worker through one stage runner (persisted attempt rows, gap-free events, bounded retries, checkpoints, cancel, reconciler recovery), streams its progress over replayable SSE, and is driven from a run setup wizard and a live run view; upload auto-starts a run.

**Architecture:** `app/ingestion/pipeline.py` holds all orchestration as functions (`plan`, `create_run`, `launch_run`, `dispatch`, `reconcile`, `claim_run`, `run_stages`, `run_stage`, `transition`, `append_event`, `cancel_run`, `retry_run`, `backoff_delay`); `app/api/runs.py` holds the routes; `app/worker.py` holds the task. SQLite is the only authority; Redis carries run ids.

**Tech Stack:** FastAPI 0.165.0 (native `fastapi.sse`), Celery 5.7.0 + Redis, SQLAlchemy 2.1, Alembic (hand-written), Next.js 16, react-query, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t07-async-pipeline-design.md` (its "my call" choices win over the ticket's wording where they differ). Ticket: `docs/tickets/T07-async-pipeline-observability.md` (AC1-AC14).

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline; `grep -n "def "` and reuse before writing one), no duplication, no patches (no band-aid try/except, flags, sleeps), delete what is unused. Classes only for ORM models, Pydantic schemas, `TransientStageError`, `RunCancelled`, `StageContext`, `StageResult`. No factories, managers, registries, abstract bases.
- Backend commands on this Mac: `arch -arm64 ~/.local/bin/uv run ...`. Python 3.12. Verify every library API against the pinned version (celery 5.7.0, fastapi 0.165.0, starlette 1.10.0, redis 8.2.0, httpx 0.29.0, kombu as locked) before use; the repo has no local `.venv` until `cd backend && uv sync --frozen`.
- One status writer: `transition()`. One event writer: `append_event()`. Every state change and its event commit in one `write_with_retry` transaction. No transaction is open during a stage call, `send_task`, or any network call. CPU work stays in the worker; blocking calls from async code go through `asyncio.to_thread`.
- Migration `0005_pipeline_runs.py`, `down_revision = "0004_config"`, hand-written `op.create_table`, no batch mode, triggers last. Triggers must abort `INSERT OR REPLACE` as well as UPDATE (lesson from T06).
- Errors: domain functions raise `ApiError` directly; error JSON on runs and stage rows is `{code, message, correlation_id}`, never a stack trace or `str(exc)`; secrets never in events, errors, logs.
- Tests: every test has a one-line docstring, every file a module docstring. Unit tests in `backend/tests/unit` (no DB server, no network), integration in `backend/tests/integration` (file SQLite, real Redis on a dedicated DB index flushed per test). A concurrency or recovery test must run the real processes it claims to cover (a real `uvicorn` API subprocess and a real `celery -A app.worker worker` subprocess), reusing one spawn helper extracted into `tests/integration/conftest.py` (also used by `test_concurrent_writers.py`), never two copies of a script.
- Compose in a worktree: every compose command uses its own project name (default = directory name); never `-p openrag` or `COMPOSE_PROJECT_NAME=openrag`. QA stack: `API_PORT=8100 WEB_PORT=3200`, with `APP_ENV=test RAG_TEST_STAGES=1` in that stack's `.env`; never commit a `.env`.
- Each implementer makes one commit per task (the frontend tasks may make two), adding only files that task touched.
- Backend check (end of every backend task): `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q`. Integration check: `docker compose exec worker uv run pytest tests/integration -m integration -k "<selector>"` (or host `pytest -m integration` with redis and chroma from compose).
- Frontend check (end of every frontend task): `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`.
- Frontend rules: reuse `PageHeader`, `SplitPane`, `ConfirmDialog`, `StatusBadge`, `StageTimeline`, `MetricCard`, `EmptyState`, `ErrorState`, `StatusAnnouncer`, `Skeleton`, `Tabs`, `JsonViewer`, `PromptVersionSelect`, `useMediaQuery`, `useSelectedKb`, `apiFetch`; real data only; loading, empty, processing, success, error (correlation id + retry) states; keyboard, visible focus, reduced motion, status announcements; no horizontal overflow at 1440, 1024, 390. A UI task states the mockup element it matches (`docs/mockups/pipeline-original.svg`), not only token names.

## Review Focus

Inputs the listed tests alone would not catch; each is pinned in the owning task.
1. `INSERT OR REPLACE` into `pipeline_events` with a colliding id or `(run_id, sequence)` must abort (Task 1).
2. A repeated Idempotency-Key returns 200 even while the run is running; the same key with different inputs is 409, never a silent other run (Tasks 2, 5).
3. Event sequences stay unique and gap-free with the API and the worker writing at once; a reader never sees N+1 before N (Tasks 2, 5).
4. Editing a prompt or config after launch changes nothing the worker reads (Task 3, with the real worker in Task 4).
5. Retry keeps run id, snapshot id and hash; completed stages are not re-run; the failed stage is attempt 2 (Task 3).
6. A cancelled run is never resurrected by redelivery or the reconciler (Tasks 3, 4).
7. The SSE stream ends only when the run's status (read before the events) is terminal and no event is left; after Retry a reconnecting client stays attached (Task 5).
8. Upload and run creation are atomic: a failed snapshot leaves no document and no file (Task 5).
9. A snapshot field that feeds a hash or key derives from the same resolved config the snapshot stores (nothing in T07 may re-derive config outside `create_snapshot`) (Tasks 2, 3).
10. `RAG_TEST_STAGES` cannot be enabled outside `APP_ENV=test` (Task 1).

## File Structure

| File | Responsibility |
|---|---|
| `backend/migrations/versions/0005_pipeline_runs.py` | four tables, constraints, `pipeline_events` triggers |
| `backend/app/models.py` | `PipelineRun`, `StageExecution`, `PipelineEvent`, `Outbox`; `Document.latest_run` column_property |
| `backend/app/config.py`, `.env.example`, `compose.yaml` | pipeline settings, validators, worker `--concurrency` / `--max-memory-per-child` |
| `backend/app/worker.py` | settings-driven Celery config, `run_pipeline` task |
| `backend/app/ingestion/pipeline.py` | all orchestration (section above) |
| `backend/app/ingestion/fake_stages.py` | test stages, registered only with `RAG_TEST_STAGES` |
| `backend/app/api/runs.py`, `backend/app/main.py` | routes, router include, reconcile loop in lifespan |
| `backend/app/api/documents.py`, `backend/app/pipeline_config.py` | auto-ingest hook, `latest_default_version`, 202 + `run_id`, `latest_run` |
| `frontend/src/lib/runs.ts`, `frontend/src/app/runs/[id]/*`, `frontend/src/app/pipeline/*`, `frontend/src/lib/nav.ts`, `frontend/src/app/documents/*`, `frontend/src/lib/documents.ts` | screens |
| `frontend/e2e/stack/run-setup.spec.ts`, `run-view.spec.ts`, `frontend/playwright.config.ts` | Playwright on the real stack |
| `docs/{decisions,limitations,architecture}.md` | records |

## AC to Task Map

| AC | Task(s) |
|---|---|
| AC1, AC1b | 2 (function level), 5 (HTTP, real processes) |
| AC2 | 2 (outbox state), 4 (real worker, Redis repointed) |
| AC3 | 3 (in process), 4 (real worker) |
| AC4, AC5, AC6, AC7 | 3 |
| AC8, AC9 | 4 |
| AC10 | 5 |
| AC11 | 5 (backend, T04 tests to 202), 6 (UI) |
| AC12 | 7 (wizard), 6 (live view, reload replay) |
| AC13 | 6 |
| AC14 | 5 (real API + real worker), 2 (sequence uniqueness) |
| Card: stable identifiers, artifact persistence, timestamps, execution history | 2, 3, 5 |

---

### Task 1: Migration 0005, models, settings, Celery config

**Files:**
- Create: `backend/migrations/versions/0005_pipeline_runs.py`
- Modify: `backend/app/models.py`, `backend/app/config.py`, `backend/app/worker.py`, `.env.example`, `compose.yaml` (worker command flags, optional env passthrough), `docs/architecture.md` (table notes only if columns differ)
- Test: `backend/tests/integration/test_migrations.py` (extend), `backend/tests/integration/test_pipeline_immutability.py` (new), `backend/tests/unit/test_config.py` (extend)

**Interfaces:**
- Produces: ORM `PipelineRun`, `StageExecution`, `PipelineEvent`, `Outbox` (columns per spec section 4 and `docs/architecture.md` T07 table; `status` CHECKs; `cancel_requested` bool); `Settings.pipeline_stage_max_attempts=3, pipeline_backoff_base_s=2, pipeline_backoff_cap_s=60, pipeline_heartbeat_interval_s=10, pipeline_stale_run_s=60, pipeline_outbox_grace_s=10, pipeline_run_max_attempts=3, pipeline_max_run_s=14400, celery_visibility_timeout_s=15000, pipeline_reconcile_interval_s=15, pipeline_sse_poll_s=0.5, worker_concurrency=2, worker_max_memory_kb=1500000`; a Settings validator `pipeline_stale_run_s >= 3 * pipeline_heartbeat_interval_s`; celery app configured from settings.
- Consumes: T01 `Settings` (the test-switch validator already exists), T03 naming convention.

- [ ] **Step 1: Write failing tests** (docstring each): migrations `test_0005_upgrade_downgrade_roundtrip`, `test_alembic_check_clean_after_0005`, extend the batch-alter trigger-survival test for `pipeline_events` triggers; `test_pipeline_immutability.py`: raw `UPDATE` on `pipeline_events` aborts, `INSERT OR REPLACE` with a colliding `id` and with a colliding `(run_id, sequence)` aborts, a plain `DELETE` through the run's FK cascade still works (documents stay deletable), unique `(run_id, stage, attempt)` and `idempotency_key` reject duplicates; unit: stale-threshold validator rejects `stale < 3 x heartbeat`, `RAG_TEST_STAGES=true` with `APP_ENV=production` raises (and with `test` is accepted), celery conf reads the settings (`visibility_timeout`, `task_time_limit == pipeline_max_run_s`, soft limit 60 s lower, publish retry bounded).
- [ ] **Step 2: Run** unit tests and the integration check; expected FAIL.
- [ ] **Step 3: Implement** the migration (named constraints, indexes `pipeline_runs(document_version_id)`, `(status, heartbeat_at)`, `stage_executions(run_id)`, `outbox(run_id)`, `pipeline_events` triggers `no_update` and `no_replace` last), the ORM classes, settings and validator, `worker.py` settings (drop the hardcoded 14400; add `broker_connection_timeout` and a bounded `task_publish_retry_policy` so a publish with Redis down fails in about 3 s; re-verify the exact Celery 5.7 and kombu Redis timeout keys in the docs and record any that could not be verified in the commit message), compose worker command `celery -A app.worker worker --loglevel=info --concurrency=${WORKER_CONCURRENCY:-2} --max-memory-per-child=${WORKER_MAX_MEMORY_KB:-1500000}`, `.env.example` entries.
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS, `alembic check` clean.
- [ ] **Step 5: Commit** `feat(pipeline): migration 0005, run models, settings, celery config`.

---

### Task 2: Launch, outbox, events, claim (the durable core)

**Files:**
- Create: `backend/app/ingestion/pipeline.py`
- Modify: `backend/app/pipeline_config.py` (add `latest_default_version(session) -> ConfigVersion` using `_latest`)
- Test: `backend/tests/unit/test_pipeline_core.py` (new: `plan`, event sequence allocation on in-memory SQLite, claim outcomes), `backend/tests/integration/test_pipeline_launch.py` (new)

**Interfaces:**
- Produces in `pipeline.py`: `PIPELINE_ORDER`, `STAGES` (empty dict here), `plan() -> list[str]`, `append_event(session, run_id, event_type, payload) -> int`, `transition(session, run_id, from_statuses, to, **fields) -> bool` (conditional UPDATE, document and version status per spec, terminal and `run.retrying` events), `create_run(session, *, document_version_id, config_version_id, prompt_version_ids=None, idempotency_key, diagnostic=None) -> tuple[PipelineRun, bool]` (runs inside the caller's transaction, never commits; spec section 8 steps 1 to 4), `launch_run(*, same args) -> tuple[PipelineRun, bool]` (no session; `write_with_retry(create_run)` then `dispatch`), `dispatch(outbox_id) -> bool` (`celery_app.send_task("app.run_pipeline", args=[run_id], task_id=f"{run_id}:{outbox_id}")` outside any transaction; success marks the row `sent` and stores `celery_task_id`; `kombu.exceptions.OperationalError` leaves it `pending`, bumps `attempts`, logs a warning with the run id, returns False), `claim_run(run_id) -> bool`.
- Consumes: Task 1 models and settings, T06 `create_snapshot`, T03 `write_with_retry`; `from app.worker import celery_app` at module top (the task body in `worker.py` imports pipeline lazily).

- [ ] **Step 1: Write failing tests.** Unit: `plan()` returns only `upload` for an empty registry and filters and orders registered names; `append_event` allocates `1..n` per run independently; claim: pending and retrying succeed once, running, completed, failed and cancelled fail. Integration (docstring each): AC1 `launch_run` twice with one key returns `(run, True)` then `(run, False)` with one run, one snapshot, one outbox row, one `run.created` event (sequence 1); key reused with a different config version raises 409 `idempotency_key_conflict`; AC1b same inputs new key raises 409 `run_in_progress` with `details.run_id`, different config version creates a second run; the `upload` stage row is `completed` and the other planned rows `pending`; AC2 (state level) with the broker unreachable `launch_run` returns, outbox is `pending`, `attempts` incremented, the run `pending`; AC14 part: 10 threads call `create_run` with distinct keys concurrently on a file DB, no `database is locked`, all sequences per run unique; events and run row commit together (a forced rollback after `append_event` leaves neither); document and version status become `processing` only on claim.
- [ ] **Step 2: Run** expected FAIL.
- [ ] **Step 3: Implement** per spec sections 7 (`plan`, `append_event`, `transition`, `claim_run`) and 8 (`create_run`, `launch_run`, `dispatch`). Log lines are key=value text with `run_id` and `document_id`. Do not add the stage runner or reconciler yet.
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(pipeline): launch_run, outbox dispatch, events, claim`.

---

### Task 3: Stage runner, checkpoints, retry, cancel, task, test stages

**Files:**
- Modify: `backend/app/ingestion/pipeline.py` (add `StageContext`, `StageResult`, `TransientStageError`, `RunCancelled`, `backoff_delay`, `run_pipeline_task`, `run_stages`, `run_stage`, `cancel_run`, `retry_run`, heartbeat thread, the `RAG_TEST_STAGES` registration), `backend/app/worker.py` (task `app.run_pipeline`)
- Create: `backend/app/ingestion/fake_stages.py`
- Test: `backend/tests/unit/test_pipeline_retry.py` (new), `backend/tests/integration/test_pipeline_runner.py` (new)

**Interfaces:**
- Produces: spec section 7 contract exactly: `StageContext(run_id, document_version_id, attempt, snapshot, checkpoint, artifact_dir, emit, check_cancelled, save_checkpoint)` and `StageResult(counts, artifact_refs, checkpoint=None)` frozen dataclasses; `backoff_delay(n, base, cap) -> float` (equal jitter, bounded by cap); `run_pipeline_task(run_id)` (claim, heartbeat thread in `try/finally`, `run_stages`); `cancel_run(run_id) -> PipelineRun`, `retry_run(run_id) -> PipelineRun` (spec section 7 semantics and 409 codes `run_terminal`, `run_not_retryable`; `retry_run` adds an outbox row and calls `dispatch` after commit); `FAKE_STAGES` with `partition`, `chunk`, `embed` and the control-file protocol of spec section 11.
- Consumes: Task 2 functions only. No new status or event writer.

- [ ] **Step 1: Write failing tests.** Unit (docstring each): `backoff_delay` stays within `[d/2, d]` and never exceeds the cap, doubles until the cap; a transient error is retried, a `ValueError` is not, exhaustion at `pipeline_stage_max_attempts` produces `retries_exhausted` (use a pure in-memory drive of the retry loop or the integration DB; no sleeps, patch the delay). Integration, in process with `STAGES` monkeypatched per test and a file SQLite DB: AC3 launch a run, edit the config profile (new version) and archive/re-pin a prompt, run `run_pipeline_task`, the stage's recorded view equals the snapshot values; AC4 three stages give one row each with status, counts, duration, artifact refs and events with strictly increasing, gap-free sequences; AC5 transient twice then success gives rows `retrying, retrying, completed`, backoff called with 1 and 2, run `completed`; non-transient gives exactly one row, run `failed`, `error.code == "stage_failed"`, correlation id present, no traceback or `str(exc)` in the error; AC6 retry a failed run: same `run_id`, same `snapshot_id` and hash, completed stages not re-run (call counters), failed stage attempt 2, `run.retrying` event, checkpoint of the failed attempt visible in `ctx.checkpoint`; AC7 cancel while running (stage loops on `check_cancelled`) ends `cancelled`, in-flight row `cancelled`, later stages stay `pending` and never start, `run.cancelled` emitted; cancel on `pending` cancels directly and a later `run_pipeline_task` exits at the claim; cancel on completed is 409 `run_terminal`; checkpoint saved with `save_checkpoint` is the next attempt's `ctx.checkpoint`; heartbeat thread updates `heartbeat_at` during a long stage and stops after; documents' status follows the run.
- [ ] **Step 2: Run** expected FAIL.
- [ ] **Step 3: Implement** per spec section 7: one row-selection rule, in-memory attempt loop, no catch-all around the runner, artifacts atomically written by the fake stages under `ctx.artifact_dir` with refs `{kind, path, sha256, bytes}`. Register `FAKE_STAGES` into `STAGES` at import only when `get_settings().rag_test_stages`. The task in `worker.py` imports `run_pipeline_task` inside the function body with a one-line comment (import cycle).
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(pipeline): stage runner, retries, checkpoints, cancel, celery task`.

---

### Task 4: Reconciler, lifespan loop, real worker and process-level recovery tests

**Files:**
- Modify: `backend/app/ingestion/pipeline.py` (add `reconcile`), `backend/app/main.py` (lifespan task), `backend/tests/integration/conftest.py` (extract the API-subprocess spawn helper from `test_concurrent_writers.py`, add a worker-subprocess helper and a per-test Redis DB flush), `backend/tests/integration/test_concurrent_writers.py` (use the shared helper)
- Create: `backend/tests/integration/test_pipeline_recovery.py`
- Test: as listed

**Interfaces:**
- Produces: `reconcile() -> dict(enqueued, requeued, failed)` per spec section 8 (outbox grace, stale `running` runs: cancelled when `cancel_requested`, `failed/worker_lost` at the attempt bound, otherwise orphaned stage rows `failed/worker_lost`, run `retrying` with `attempt+1`, `run.retrying {reason}`, new outbox row, dispatch); lifespan task `asyncio.create_task` looping `await asyncio.to_thread(reconcile)` every `pipeline_reconcile_interval_s`, cancelled on shutdown.
- Consumes: Tasks 1 to 3. Fixtures spawn: API on a free port and a worker (`celery -A app.worker worker --concurrency=2 --pool=prefork`) against a tmp SQLite file and Redis DB index 9, with `APP_ENV=test RAG_TEST_STAGES=1`, short `PIPELINE_STALE_RUN_S`, `PIPELINE_HEARTBEAT_INTERVAL_S`, `PIPELINE_OUTBOX_GRACE_S` env values.

- [ ] **Step 1: Research first (record in the commit message; findings go to `docs/decisions.md` in Task 8).** On a scratch run with the real worker: (a) set `CELERY_VISIBILITY_TIMEOUT_S=5` with a 12 s fake stage and confirm Redis redelivers and the claim stops the duplicate; (b) `kill -9` the worker child mid-stage with `task_reject_on_worker_lost` and confirm there is no redelivery loop (the redelivered message fails its claim; the attempt bound ends recovery); (c) cancel then kill and confirm the reconciler cancels instead of requeueing; (d) confirm engine disposal in `worker_process_init` is enough with the prefork pool. Quote measured values; write "UNVERIFIED" for anything not run.
- [ ] **Step 2: Write failing tests** (docstring each), using the real processes: AC2 start the API with an unreachable `REDIS_URL`, POST ingest returns 202 within a few seconds, outbox `pending`; start the worker, repoint with a second API/`reconcile()` call under the real broker, assert the outbox row is enqueued once (`sent`, one task) and the run completes; AC8 launch a run whose `embed` fake stage sleeps with checkpoints, `kill -9` the worker, restart it, wait past the stale threshold, run `reconcile()`, and assert `attempt` incremented, the orphaned row `failed/worker_lost`, resumption from the saved checkpoint and `completed`; with `pipeline_run_max_attempts` reached the run ends `failed` with `error.code == "worker_lost"`; cancel requested then worker killed: reconciler marks `cancelled`, never requeues; AC9 send the same `app.run_pipeline` task twice with a slow stage on a 2-process worker and assert each stage has exactly one executed row and no duplicated event sequences; AC3 again through the real worker with the prompt edited after enqueue (worker-side artifact shows snapshot values); `reconcile()` is idempotent when called twice in a row (no second enqueue); a live heartbeat that lands first is not requeued.
- [ ] **Step 3: Run** expected FAIL.
- [ ] **Step 4: Implement** `reconcile` and the lifespan loop; keep helper count minimal (conditional UPDATEs through `transition`).
- [ ] **Step 5: Run** the backend check and the integration check (these tests need redis; run inside the worker container or against compose redis); expected PASS.
- [ ] **Step 6: Commit** `feat(pipeline): reconciler, lifespan loop, process-level recovery tests`.

---

### Task 5: API routes, SSE, auto-ingest on upload

**Files:**
- Create: `backend/app/api/runs.py`
- Modify: `backend/app/main.py` (router), `backend/app/api/documents.py` (202 + `run_id`, `create_run` inside `add_document`'s transaction, `dispatch` after commit, `DocumentIngested` schema, `latest_run` on `DocumentOut`), `backend/app/models.py` (`Document.latest_run` column_property), `backend/tests/integration/test_documents_api.py` and `test_upload_atomicity.py` (201 to 202, add `run_id` assertions)
- Test: `backend/tests/integration/test_runs_api.py` (new), `backend/tests/integration/test_pipeline_sse.py` (new, real API + real worker)

**Interfaces:**
- Produces: routes per spec section 9 (`POST /documents/{doc_id}/ingest` with `Idempotency-Key` `Header(min_length=1, max_length=128)`; `GET /pipeline-runs/{id}`, `/stages`, `/events`; `POST /pipeline-runs/{id}/retry`, `/cancel`; `GET /documents/{doc_id}/runs`), schemas `IngestIn`, `RunAccepted`, `RunOut`, `StageOut`, `RunPage`; SSE handler per spec section 9 (`status` read before `events`, `ServerSentEvent(data, event, id=str(sequence))`, ends on terminal status and empty batch); `DocumentOut.latest_run: {id, status} | None`; upload and sample routes `status_code=202` returning `{document, version, run_id}`.
- Consumes: `launch_run`, `create_run`, `dispatch`, `cancel_run`, `retry_run`, `latest_default_version`; verify `fastapi.sse` symbols exist in the installed 0.165.0 before coding.

- [ ] **Step 1: Write failing tests** (docstring each). API (TestClient, file DB, real Redis, in-process stages): AC1 two POSTs with one key return 202 then 200 with the same `run_id`, one run, one snapshot, one outbox row; missing key 422 envelope, key over 128 chars 422; unknown document 404, version of another document 404, unknown config 404, invalid prompt selector 422; AC1b 409 `run_in_progress` with `details.run_id`, different config version 202; same key different inputs 409; `GET` run returns `snapshot_id` and `snapshot_hash`; `/stages` ordered by plan then attempt; retry 202 and 409 paths; cancel 202 and 409; `GET /documents/{id}/runs` newest first across versions with `total`; OpenAPI contains every route and `text/event-stream` for `/events`; AC11 upload and sample return 202 with `run_id`, T04's 409, 413, 415, 422 unchanged, `latest_run` present on list and detail, run exists atomically with the document (a forced snapshot failure leaves no document row and no file; Review Focus 8). SSE (`test_pipeline_sse.py`, real uvicorn + real worker, `httpx` streaming): AC10 read events 1 to 5, disconnect, reconnect with `Last-Event-ID: 5` and receive 6 to the end with no duplicates and no gaps; a fresh client gets 1 to the end; the stream closes after the terminal event; after a user Retry a client connecting with the last terminal id stays attached and receives the new events; non-integer `Last-Event-ID` is 422; response headers include `Cache-Control: no-cache` and `X-Accel-Buffering: no`; AC14 10 concurrent API reads and ingest POSTs while the worker writes a run: no 5xx, no `database is locked`, sequences unique per run.
- [ ] **Step 2: Run** expected FAIL.
- [ ] **Step 3: Implement** the routes as thin sync handlers over `pipeline.py` functions and one `RunOut` assembler (reused by every route that returns a run); the SSE reader is two small sync functions run through `asyncio.to_thread`. Auto-ingest passes `idempotency_key=f"upload:{version_id}"` and the `default` profile's latest revision. Update T04's expectations and docs of the response (`docs/limitations.md` entry waits for Task 8).
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(pipeline): run routes, SSE replay, auto-ingest on upload`.

---

### Task 6: Live run view, Documents status and reprocess

**Files:**
- Create: `frontend/src/lib/runs.ts`, `frontend/src/lib/runs.test.ts`, `frontend/src/app/runs/[id]/page.tsx`, `frontend/src/app/runs/[id]/run-view.tsx`, `frontend/src/app/runs/[id]/stage-detail.tsx`
- Modify: `frontend/src/lib/documents.ts` (`DocCreated.run_id`, `Doc.latest_run`), `frontend/src/app/documents/page.tsx` (replace the "Not started" cell with the Ingestion badge linking to `/runs/{id}`), `frontend/src/app/documents/document-detail.tsx` (Reprocess), `frontend/src/app/documents/upload-dialog.tsx` and the sample button (announce "Run started", link to the run), `frontend/src/lib/nav.ts` (flip `enabled` for Pipeline Explorer `/pipeline` only, in Task 7)
- Test: `frontend/src/lib/runs.test.ts` (Vitest)

**Interfaces:**
- Produces: types `Run`, `RunStage`, `RunEvent`; `getRun`, `getRunStages`, `retryRun`, `cancelRun`, `listDocumentRuns`, `launchRun(documentId, body, key)`; pure functions `latestPerStage(stages, plan)`, `applyEvents(state, events)` (dedupe by `sequence`, latest `chunk.progress` per stage); hook `useRunStream(runId)` (`EventSource` on `/api/v1/pipeline-runs/{id}/events`, invalidates `["run", id]` and `["run-stages", id]` on `stage.updated` and terminal events, closes on terminal); `/runs/[id]` page.
- Mockup match (`docs/mockups/pipeline-original.svg`): the title "Document ingestion" (20px bold text at y=56) with the filename, version and page subtitle (y=74) and the status pill (`<rect x=643 y=43 w=98 h=24>` "Processing") as `StatusBadge`; the four metric rects (134x57 at y=91, label above a 21px bold value) as `MetricCard`s showing real stage `counts` totals, "-" when no stage reported the count, never a guess; the "Pipeline execution" caption (12px bold, y=174) above the existing `StageTimeline` (tiles 88x48, glyph over label, completed `#163c33/#347b64`, running `#173a53/#38bdf8`, pending `#202b3a/#344153`); the "Partition output" panel is replaced by the selected stage's detail (attempt history, counts, duration, artifact refs, error with correlation id). Cancel opens `ConfirmDialog`; Retry button on the failed stage and on the run header when failed or cancelled.

- [ ] **Step 1: Research first (record the result for `docs/decisions.md`).** On the worktree compose stack (`API_PORT=8100 WEB_PORT=3200`, test stages on) open an `EventSource` through the Next `/api/v1` rewrite to a running fake run and measure time to first event and whether events arrive incrementally. If buffered, set `compress: false` in `frontend/next.config.ts` and re-measure; if still buffered, keep the polling fallback and note it for `docs/limitations.md`.
- [ ] **Step 2: Write failing Vitest tests** (docstring each): `applyEvents` ignores duplicates and out-of-order replays, keeps the highest `sequence`, keeps the latest `chunk.progress` per stage; `latestPerStage` picks the highest attempt and keeps plan order.
- [ ] **Step 3: Implement** the lib, hook and screens with skeleton, empty (unknown run id: `EmptyState` with a link to Documents), processing (real counts and progress), success, and error (`ErrorState` with correlation id and retry) states; polling every 2 s only while non-terminal and the stream is closed; `StatusAnnouncer` messages for stage and run changes; responsive (stacked below 768, timeline scrolls inside its own container, no page overflow). Documents: two separate badges (Upload, Ingestion), Reprocess calls `createVersion` then routes to `/pipeline?document=<id>&version=<new>`.
- [ ] **Step 4: Run** the frontend check; expected PASS. Screenshot `/runs/<id>` at 1440, 1024, 390 against the stack and compare to the mockup rows named above.
- [ ] **Step 5: Commit** `feat(runs-ui): live run view, documents ingestion status`.

---

### Task 7: Run setup wizard

**Files:**
- Create: `frontend/src/app/pipeline/page.tsx`, `frontend/src/app/pipeline/run-wizard.tsx`
- Modify: `frontend/src/lib/nav.ts` (`enabled: true` for the Pipeline Explorer item, nothing else), `frontend/src/lib/runs.ts` (`previewSnapshot` wrapper over `POST /snapshots/preview`), `frontend/src/lib/nav.test.ts` if it enumerates enabled items
- Test: `frontend/src/lib/runs.test.ts` (idempotency-key reuse rule), `frontend/src/lib/nav.test.ts`

**Interfaces:**
- Produces: `/pipeline` wizard: sections Document and version (documents of the selected KB via `listDocuments`, versions from `getDocument`), Configuration (profile and version from T06 `listProfiles`/`listConfigVersions`), Prompts (`PromptVersionSelect` per purpose, default from the config's selectors), Resolved snapshot preview (debounced `POST /snapshots/preview` with `kind: "ingestion"`, shown in `JsonViewer` with the hash and `index_variant_key`), primary "Start run" button. Query `?document=&version=` preselects. Success navigates to `/runs/{run_id}`; 409 `run_in_progress` shows a link to `details.run_id`; 422 shows field messages.
- Consumes: Task 6 `launchRun`, T06 and T05 libs. Layout: split panes at 1280+, tabs for 768-1279, stacked below 768 (reuse `SplitPane`, `useMediaQuery`).
- Rule pinned by a test: one idempotency key per distinct input state (document version, config version, prompt map); the key is regenerated only when an input changes, so double clicks and resubmits of the same form hit the server with the same key (200 same run).

- [ ] **Step 1: Write failing Vitest tests** (docstring each): key stays stable for identical inputs and changes when any input changes; nav test expects exactly the ticket-delivered screens enabled.
- [ ] **Step 2: Implement** the wizard with skeleton, empty (no documents: next action "Upload a document"; no versions), error and pending states; Start run is disabled while the preview or the launch request is pending and while preview has errors; announce "Run started".
- [ ] **Step 3: Run** the frontend check; expected PASS. Walk the wizard against the stack manually once (Reprocess from Documents, confirm preview, submit) and screenshot at 1440 and 390.
- [ ] **Step 4: Commit** `feat(runs-ui): run setup wizard`.

---

### Task 8: Playwright on the stack, docs

**Files:**
- Create: `frontend/e2e/stack/run-setup.spec.ts`, `frontend/e2e/stack/run-view.spec.ts`
- Modify: `frontend/playwright.config.ts` (projects `stack-runs` and `stack-runs-mobile`, serial, matched to the two specs), `docs/decisions.md`, `docs/limitations.md`, `docs/architecture.md`, `README.md` (only if it lists screens)

**Interfaces:**
- Consumes: the whole feature through the real compose stack on `WEB_PORT` with `APP_ENV=test RAG_TEST_STAGES=1` in the QA `.env`; the `compose` helper from `e2e/stack/compose.ts`; the control files of `fake_stages` written through an API-side helper the spec controls (a bind or `docker compose exec` `tee` into `<storage_root>/test-stages/`).
- Produces: nothing for later tasks. Specs (header comment states the purpose; document and profile names carry a per-run id):
  - `run-setup.spec.ts`: `test("wizard preview shows the resolved snapshot and starting navigates to the run")` (AC12); `test("double click on Start run creates one run")` (AC12, AC1); `test("409 run_in_progress links to the existing run")` (AC1b); `test("Reprocess opens the wizard on the new version")`; `test("layout at 1440 and 390 has no horizontal overflow")`.
  - `run-view.spec.ts`: `test("upload auto-starts a run and the timeline updates from the stream")` (AC11, AC4); `test("reload shows the same state")` (AC12 replay, AC10); `test("a failing stage shows its error, correlation id and Retry, and Retry completes the run")` (AC13, AC6); `test("Cancel asks for confirmation then ends the run cancelled")` (AC13, AC7); `test("Documents shows Upload and Ingestion as separate statuses")` (AC11); `test("restarting the worker mid-run still completes the run")` (AC8, via `compose("restart","worker")`); `test("layout at 1440 and 390 has no horizontal overflow")`.

- [ ] **Step 1: Write the specs** and the two projects; run `npx playwright test e2e/stack/run-setup.spec.ts e2e/stack/run-view.spec.ts` against the stack (temp `.env` with `API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_TEST_STAGES=1`, `docker compose up -d --wait --build`, project name = worktree directory); expected FAIL on anything not yet matching the UI.
- [ ] **Step 2: Fix** only real defects found, in the file that owns them (no test-only code in the app beyond `fake_stages`).
- [ ] **Step 3: Write docs.** `decisions.md`: settings defaults and reasons; single-owner stale rule and the claim difference from the ticket; reconciler in the API lifespan instead of beat; `launch_run` without a session; SSE by SQLite polling; `run.retrying` event; measured "Research first" results from Tasks 4 and 6 (visibility redelivery, `reject_on_worker_lost`, cancel not resurrected, rewrite buffering). `limitations.md`: only `upload` stage until T08 (documents become `ready` when the run completes); SQLite single-writer limit with worker concurrency; run directories not cleaned; deleting a document during a run uncoordinated; per-emit write cost; SSE through the Next proxy outcome; test stages are test-only. `architecture.md`: the stage registry contract (`StageContext`, `StageResult`, `emit`, `save_checkpoint`, `check_cancelled`, artifact directory and atomic write rule, error codes, event types) so T08 to T11 register a function without touching the runner.
- [ ] **Step 4: Run all checks:** backend check, integration check, frontend check, `cd frontend && npx playwright test` (all projects, against the worktree stack), the ticket's verification `curl` steps (202, 200 same run, stages, SSE with `Last-Event-ID: 3`, cancel, retry, Redis stopped then ingest returns 202 and the outbox drains after `start redis`), a `sqlite3` check that no key material appears in `run_snapshots`, `pipeline_events` or `stage_executions`, then `docker compose down` (`-v` only after `docker compose ls` confirms the project is the worktree's).
- [ ] **Step 5: Commit** `test(pipeline): Playwright on the stack; docs`.

---

## Self-review (drift check against the card and ticket)

- Card words: background execution (Tasks 3, 4); stage orchestration (3); progress reporting (3 events, 6 UI); SSE updates (5, 6); execution history (stage rows, runs per document: 3, 5, 6); timestamps (columns, 1, 3); cancellation (3, 5, 6); bounded retries (3 stage budget, 4 run budget); checkpointing (3); failure recovery (4); artifact persistence (3 refs and atomic files); idempotent execution (2, 5); stable execution identifiers (2); every run references its immutable snapshot (2, FK RESTRICT in 1).
- Ticket scope bullets all mapped: Celery wiring (1, 3), tables (1), `launch_run` and reconciler (2, 4), runner/registry/checkpoints/backoff/cancel (3), API (5), auto-ingest (5), UI (6, 7), Documents status and reprocess (6). DoD items: registry contract documented (8), test-stage flag cannot enable in production (1), research findings recorded (4, 6, 8), Documents shows real status and reprocess (6).
- Nothing added beyond the ticket except: `run.retrying` event, `idempotency_key_conflict` 409, `latest_run` on documents, control-file test stages, a lifespan reconcile loop (the reconciler host the ticket asks to be chosen). Each is a my-call in the spec.
