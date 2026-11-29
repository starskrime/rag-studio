# T07 — Asynchronous pipeline execution and observability

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T04, T06 (T03, T05 transitively)

## Objective
Run ingestion in a Celery worker with durable enqueue, one common stage runner, persisted stage history and events, checkpoints, bounded retries, cooperative cancellation and a replayable SSE stream. Give the user a run setup wizard and a basic live run view. A committed run is never lost, and a repeated request never creates a second run.

## Context
Spec §3 (every run records config, status, timestamps, stage metrics, errors, artifact refs; nine stages exposed independently), §5 (statuses, event sequence IDs, replay), §7 (`POST /documents/{id}/ingest`, `/pipeline-runs/*`, 202), §8 (one orchestration place, `ingestion/pipeline.py`, CPU work in the worker), §9 (backoff, checkpoints, durable enqueue, no DB transaction during external calls), §17 (wizard, transactional snapshot before enqueue, worker reads only the snapshot, retry reuses it). Plan D5: T08 to T11 register the real stages; this ticket's tests use test stage functions. T06 provides `create_snapshot` and `POST /snapshots/preview`.

## Scope
- Celery app, worker task, Redis wiring, worker DB engine handling.
- Tables and migration: `pipeline_runs`, `stage_executions`, `pipeline_events`, `outbox`.
- `launch_run` (snapshot + run + upload stage row + outbox row in one transaction, then enqueue), the reconciler.
- The stage runner, stage registry, checkpoints, bounded retry with backoff, cancellation.
- API: `POST /documents/{id}/ingest`, `GET /pipeline-runs/{id}`, `GET /pipeline-runs/{id}/stages`, `GET /pipeline-runs/{id}/events` (SSE), `POST /pipeline-runs/{id}/retry`, `POST /pipeline-runs/{id}/cancel`, list of runs per document.
- Auto-ingest on upload (hook into T04's upload and sample routes using the latest revision of the `default` config profile), so those routes return `202 {"document","version","run_id"}` instead of T04's 201 (the 409/413/415/422 errors are unchanged).
- UI: run setup wizard and a basic live run view using `StageTimeline`, with document status and reprocess wiring on the Documents screen.

## Out of scope
Real stage logic (partition T08, chunk and classify T09, summarize T10, prepare_documents, embed, index, validate T11). Full Pipeline Explorer, element inspector and snapshot viewer (T12). Chunk preview panel inside the wizard (T09). Upload validation, storage, dedupe (T04). Configuration and snapshot creation logic (T06). Vector reconciliation (T11). Backup and crash-recovery audit (T19).

## Dependencies
T04 (documents, document_versions, upload route, file storage), T06 (`create_snapshot`, config versions, selectors, `/snapshots/preview`), T03 (engine, `BEGIN IMMEDIATE`/busy-retry helper). Libraries: `celery[redis]` 5.7.0, FastAPI native SSE (`fastapi.sse.EventSourceResponse`, `ServerSentEvent`, 0.135+), redis server image from T01.

## Technical implementation guidance
### Libraries & native APIs
- Files: `backend/app/worker.py` (Celery app and the `run_pipeline(run_id)` task), `backend/app/ingestion/pipeline.py` (`PIPELINE_ORDER`, `STAGES` dict, `launch_run`, `run_stages`, `run_stage`, `reconcile`), `backend/app/api/runs.py`. No classes beyond ORM models and Pydantic schemas. One exception class, `TransientStageError`, marks retryable failures.
- Celery settings: `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, `broker_connection_retry_on_startup=True`, `broker_transport_options={"visibility_timeout": <above max run time>}`, `task_time_limit` and `task_soft_time_limit` from deployment config, worker started with `--max-memory-per-child`. Use `app.send_task(...)` for enqueue. Never use SQLite or Redis as authoritative status.
- SSE: `@router.get("/pipeline-runs/{id}/events", response_class=EventSourceResponse)` yielding `ServerSentEvent(data=..., event=..., id=str(sequence))`, reading `last_event_id: Annotated[int|None, Header()]`.
### Constraints
- Orchestration lives only in `pipeline.py`. `STAGES: dict[str, Callable[[StageContext], StageResult]]`; stage tickets add entries. A run executes `PIPELINE_ORDER` (upload, partition, chunk, classify, summarize, prepare_documents, embed, index, validate) filtered to registered stages, so no placeholder stage ever appears. Until T08 lands, a launched product run therefore contains only the `upload` stage and completes; say so in `docs/limitations.md`.
- Stage function contract: receives the snapshot (read-only dict), run and version IDs, a `ctx.emit(event_type, payload)`, `ctx.check_cancelled()` and `ctx.checkpoint` (JSON from the previous attempt); returns counts, artifact refs and optional checkpoint. Stages never read config, prompts or settings outside the snapshot.
- No DB transaction is open during a stage's external or heavy call. Each state change is one short write transaction through the T03 retry helper.
- Worker write concurrency is bounded (worker concurrency from deployment config; document the SQLite single-writer limit).
### Data contracts
- Run scope (plan D15): one run ingests exactly one document version. A multi-document index is assembled by T11 from several runs that share an `index_variant_key`; the runner never handles several documents in one run.
- `launch_run(session, *, document_version_id, config_version_id, prompt_version_ids=None, idempotency_key, diagnostic=None)` is the only way to create a run; the ingest route, auto-ingest, T17's matrix and T18's baseline route all call it. `diagnostic` is passed to `create_snapshot` and is not accepted by any public request body.
- `pipeline_runs(id, document_version_id FK, snapshot_id FK, status, idempotency_key UNIQUE, attempt, cancel_requested, celery_task_id, created_at, started_at, finished_at, heartbeat_at, error JSON)`. Status values: pending, running, completed, failed, retrying, cancelled (skipped applies to stages only).
- `stage_executions(id, run_id FK, stage, attempt, status, counts JSON, artifact_refs JSON, checkpoint JSON, started_at, finished_at, duration_ms, error JSON)`, `UNIQUE(run_id, stage, attempt)`. Status values: pending, running, completed, skipped, failed, retrying, cancelled. The `upload` stage row is written as completed when the run is created, from the stored document, so upload and ingestion are shown separately.
- `pipeline_events(id, run_id FK, sequence, event_type, payload JSON, created_at)`, `UNIQUE(run_id, sequence)`; sequence is allocated inside the same write transaction (`max+1` under `BEGIN IMMEDIATE`). Types: `run.created`, `stage.updated` (stage, status, attempt, counts, error), `chunk.progress` (stage, done, total, failed, skipped), `run.completed`, `run.failed`, `run.cancelled`. Progress counts are real; no percentage is invented.
- `outbox(id, run_id FK, status pending|sent, attempts, created_at, sent_at)`.
- `POST /documents/{id}/ingest`: header `Idempotency-Key` (required, 422 if absent). Body `{document_version_id?, config_version_id, prompt_version_ids?: {purpose: id}}`. Returns 202 `{run_id, status, snapshot_id}`. The same key returns 200 with the existing run and creates no new rows. 404 for an unknown document, 409 `run_in_progress` with `details:{run_id}` only if a non-terminal run already exists for the same document version **and** the same snapshot hash (different configs may run concurrently, which T17's matrix needs), 422 for invalid selectors (delegated to T06 validation).
- `GET /documents/{id}/runs?limit&offset` lists runs of all versions of a document, newest first (Documents screen status and run history).
- `GET /pipeline-runs/{id}` returns run fields plus `snapshot_id`, `snapshot_hash`, document and version info. `GET .../stages` returns all attempts ordered. `POST .../retry` returns 202 for failed or cancelled runs (409 otherwise): same run ID and snapshot, `attempt+1`, resume at the first non-completed stage. `POST .../cancel` returns 202 and sets `cancel_requested`; 409 for terminal runs.
- SSE: with `Last-Event-ID: n`, replay stored events with `sequence > n` in order, then follow live. A fresh connection replays from 1. The stream ends after a terminal event. Heartbeat comments keep proxies open. Headers `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
### Persistence
- `launch_run` transaction: `create_snapshot` (T06) + insert run + upload stage row + `run.created` event + outbox row, then commit. Enqueue happens after the commit; then a second short transaction marks the outbox row `sent` and stores the task ID. Enqueue failure leaves the row `pending`.
- The reconciler (a function, run at API startup and periodically; choose Celery beat via `worker -B` or an API lifespan task, see Research) handles: (1) outbox rows pending for more than a grace period, which are enqueued; (2) runs `running` whose `heartbeat_at` is stale, which are requeued up to a bounded attempt count and then marked `failed` with `error.code="worker_lost"`.
- The worker claims a run with a conditional `UPDATE ... WHERE status IN (pending, retrying) OR (status='running' AND heartbeat stale)`; zero rows updated means another worker owns it, so the task exits without work. This neutralises `acks_late` and visibility-timeout duplicates.
- A completed stage whose `stage_executions` row is `completed` for this run is skipped on resume (checkpointing). Stages must be idempotent: stage functions write artifacts under run-scoped paths with atomic rename.
### Configuration options
Deployment config (not UI): stage max attempts, backoff base and cap, heartbeat interval, stale-run threshold (must exceed the heartbeat interval), outbox grace period, max run seconds, worker concurrency. Record chosen defaults and reasons in `docs/decisions.md`. UI-visible: nothing new; run behaviour comes from the snapshot.
### Edge cases
- Cancel during a running stage: the flag is checked by `ctx.check_cancelled()` at stage boundaries and between items; the run ends `cancelled` and the in-flight stage is marked cancelled. `revoke(terminate=True)` is not used.
- Cancel racing completion: whichever terminal status commits first wins; the other call returns 409.
- Retry of a stage whose artifacts are half-written: the stage re-runs from its last checkpoint or from scratch, and artifact writes are atomic.
- Duplicate task delivery for a running run is ignored (claim). Redis lost: outbox rows stay pending and the reconciler enqueues them when Redis returns.
- Transient errors retry with exponential backoff and jitter up to the max attempts, each attempt a new `stage_executions` row with status `retrying` then the outcome. Non-transient errors fail immediately.
- A prompt or config edited after enqueue must not change what the worker reads (the worker loads only `run_snapshots`).
### Research first
- Reproduce `acks_late` plus `visibility_timeout` redelivery with a long fake stage and confirm the claim logic stops the duplicate.
- Confirm `task_reject_on_worker_lost` behaviour with a killed child: no redelivery loop (bounded by the attempt counter). Check that a cancelled run is not resurrected after worker loss (flagged UNVERIFIED in research).
- Decide the reconciler host (`celery worker -B` single worker vs FastAPI lifespan task) after checking beat's behaviour in the Compose setup.
- Verify FastAPI's installed version supports `fastapi.sse` and `Header()` `Last-Event-ID`.
- Verify whether SSE passes through the Next.js rewrite unbuffered. The research recommends not relying on rewrites: connect the browser directly to the API origin (CORS) or use a Route Handler proxy, and test first-event latency. Fall back to polling `GET /pipeline-runs/{id}` plus `/stages` if the stream fails.
- Confirm engine disposal in `worker_process_init` is needed with the chosen pool (SQLAlchemy engines must not cross fork).
### Security & reliability
Validate that run, document and snapshot IDs belong together (scope validation even in single-user mode). Error JSON stores a code, a message and a correlation ID, never a stack trace with paths or payloads. Logs are structured with `run_id` and `document_id` and redact secrets. Idempotency keys are length-limited.

## Acceptance criteria
- AC1. Given a valid ingest request with `Idempotency-Key: k1`, when sent twice, then the first returns 202, the second returns 200 with the same `run_id`, and exactly one run, one snapshot and one outbox row exist.
- AC1b. Given a non-terminal run for a document version, when a request with a new `Idempotency-Key` but identical inputs arrives, then 409 `run_in_progress` names the existing `run_id`; when the request uses a different config version, then 202 and a second run starts.
- AC2. Given the DB commit succeeds but Redis is down, when `launch_run` is called, then the request still returns 202, the outbox row is `pending`, and after Redis returns the reconciler enqueues it once and the run completes.
- AC3. Given a run is enqueued and the prompt version selection or config profile is edited afterwards, when the worker executes a test stage that reads its inputs, then it sees only the snapshot values.
- AC4. Given three test stages, when the run executes, then `stage_executions` has one row per stage with status, counts, duration and artifact refs, and `pipeline_events` has strictly increasing sequences with no gaps.
- AC5. Given stage 2 raises `TransientStageError` twice then succeeds, then three attempts are recorded (retrying, retrying, completed), backoff waits are applied, and the run completes. Given a non-transient error, then exactly one attempt is recorded and the run is `failed` with the error code visible via the API.
- AC6. Given a failed run, when `POST /retry` is called, then the same `run_id` and `snapshot_id` are reused, completed stages are not re-executed, the failed stage runs with `attempt=2`, and the snapshot hash is unchanged.
- AC7. Given a running run, when `POST /cancel` is called, then the run ends `cancelled`, later stages never start, and `run.cancelled` is emitted. Cancelling a completed run returns 409.
- AC8. Given the worker process is killed mid-stage, when the stale threshold passes and the reconciler runs, then the run is requeued (bounded), resumes from the checkpoint and completes, or ends `failed` with `worker_lost` after the attempt bound.
- AC9. Given two deliveries of the same run task, when both execute, then the stages run once.
- AC10. Given an SSE client that disconnects after event 5, when it reconnects with `Last-Event-ID: 5`, then it receives events 6 to the end with no duplicates and no gaps. A fresh client receives all events from 1.
- AC11. Given a document uploaded through the UI, when the upload completes, then a run is created automatically and the response is 202 with `document`, `version` and `run_id` (T04's upload tests are updated to the new status in this ticket). Upload status and ingestion status are displayed separately.
- AC12. Given the wizard (UI), when the user picks a document version, config version and prompt versions, then the preview shows the resolved snapshot from `/snapshots/preview`, submit is disabled while the request is pending, and confirming navigates to `/runs/{id}` showing the live `StageTimeline` with real status, counts and durations. After a page reload the same state appears (replay).
- AC13. Given a failed run (UI), then the failed stage shows its error, correlation ID and a Retry button that calls the retry endpoint. Given a running run, a Cancel button asks for confirmation first.
- AC14. Given 10 concurrent worker writes and API reads, then no request fails with "database is locked" (busy retry helper) and sequences stay unique.

## Testing requirements
- Unit: backoff computation and retry classification (guards the retry bound). Event sequence allocation. Claim logic (conditional update outcomes). Stage-order filtering to registered stages.
- Integration (file-backed SQLite, real Redis, test stage functions registered by the test, mocked AI not needed): AC1 to AC10 and AC14, including the mandatory "editing a prompt after enqueue does not change worker input" and "retry preserves snapshot". Worker kill and restart recovery. Redis-down outbox. SSE reconnect through the real HTTP stack (`httpx` streaming with `Last-Event-ID`).
- API: status codes and schemas for every route, 409 and 422 paths, idempotency header enforcement, OpenAPI presence.
- Frontend E2E (`frontend/e2e/run-setup.spec.ts`, `run-view.spec.ts`): wizard happy path, duplicate-click protection, timeline updating from SSE, reload replay, retry button, at 1440 and 390 widths with no horizontal overflow. The E2E stack uses test stages behind `RAG_TEST_STAGES=1`, which the app refuses unless `APP_ENV=test` (T01); off by default.
- Failure recovery: stale-run reconciliation, pending outbox draining.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- The stage registry contract is documented in `docs/architecture.md` so T08 to T11 can register stages without editing the runner.
- The test-stage flag cannot enable in production compose.
- Redelivery, cancel and reconciler behaviour findings from "Research first" are recorded in `docs/decisions.md`.
- The Documents screen shows real run status and a working reprocess action.

## Verification steps
```bash
docker compose up -d --wait
cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/unit tests/integration -k "pipeline or run or sse or outbox" -q
curl -s -i -X POST localhost:8000/api/v1/documents/<docId>/ingest -H 'content-type: application/json' -H 'Idempotency-Key: demo-1' \
  -d '{"config_version_id":"<cfgVer>","prompt_version_ids":{"search_text":"<pv>"}}'     # 202 {run_id,...}
curl -s -i -X POST localhost:8000/api/v1/documents/<docId>/ingest -H 'content-type: application/json' -H 'Idempotency-Key: demo-1' -d '{"config_version_id":"<cfgVer>"}'   # 200, same run_id
curl -s localhost:8000/api/v1/pipeline-runs/<runId>/stages | jq '.[] | {stage,attempt,status,duration_ms}'
curl -N -H 'Last-Event-ID: 3' localhost:8000/api/v1/pipeline-runs/<runId>/events          # events id: 4.. only
curl -s -X POST localhost:8000/api/v1/pipeline-runs/<runId>/cancel -i                       # 202 or 409
curl -s -X POST localhost:8000/api/v1/pipeline-runs/<runId>/retry -i
docker compose stop redis && curl -s -X POST localhost:8000/api/v1/documents/<docId>/ingest -H 'Idempotency-Key: demo-2' -H 'content-type: application/json' -d '{"config_version_id":"<cfgVer>"}' -w '%{http_code}\n'   # 202
docker compose start redis    # run leaves pending within the reconciler interval
sqlite3 <db> "select status,count(*) from outbox group by 1;"
cd ../frontend && npx tsc --noEmit && npm run lint && npx playwright test e2e/run-setup.spec.ts e2e/run-view.spec.ts
```
UI path: Documents, upload the sample PDF (auto-ingest starts), open the run link, watch the timeline, reload the page and confirm the state is identical. Then Documents, Reprocess, walk the wizard, confirm the snapshot preview, submit, and click Cancel then Retry.
