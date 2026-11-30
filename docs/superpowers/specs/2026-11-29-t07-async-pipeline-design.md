# T07 Async pipeline execution and observability: design

Date 2026-11-29. Ticket: `docs/tickets/T07-async-pipeline-observability.md` (AC numbers below are its). The kanban card is autonomous and questions are opted out, so every choice the owner did not state is marked "my call: ... why: ...". Where this doc and the ticket text differ, this doc wins (each difference is a my-call); the "Cross-ticket contracts" table in `docs/implementation-plan.md` wins over both.

Card (owner's words): "Implement background pipeline execution using the selected architecture. Support stage orchestration, progress reporting, SSE updates, execution history, timestamps, cancellation, bounded retries, checkpointing, failure recovery, and artifact persistence. Implement idempotent execution and stable execution identifiers. Every pipeline run must reference its immutable configuration snapshot."

Accept: (1) an ingest request (idempotent by key) creates one run that references its immutable snapshot, runs in the Celery worker through a common stage runner with persisted stage rows, gap-free events, bounded retries, checkpoints, cancel and reconciler recovery (AC1-AC10, AC14); (2) the SSE stream replays from `Last-Event-ID` with no gaps or duplicates; (3) the wizard and live run view show real stage progress with retry and cancel, and upload auto-starts a run (202 with `run_id`).

## 1. Intent

Invariants 4, 5, 14, 16. A run is the durable unit: one document version, one frozen snapshot, an append-only event log and one row per stage attempt. SQLite is the only source of truth; Redis carries a "go look at run X" message and nothing else. The runner is the only place that knows about retries, checkpoints, cancellation and ordering, so T08 to T11 add a function to a dict and nothing more.

## 2. Goals, non-goals, anti-goals

Goals
- `launch_run` / `create_run`: snapshot, run, planned stage rows, `run.created` event and outbox row in one write transaction; enqueue after commit.
- One stage runner (`run_stages`, `run_stage`) with persisted attempt rows, checkpoints, bounded backoff retry for `TransientStageError`, cooperative cancel, heartbeat.
- Reconciler: drains stale outbox rows, requeues or fails stale running runs.
- API: ingest, run, stages, events (SSE), retry, cancel, runs per document; upload and sample routes answer 202 with `run_id`.
- UI: run setup wizard (`/pipeline`), live run view (`/runs/[id]`), Documents status and reprocess.

Non-goals (owned elsewhere): real stage logic (T08 to T11), Pipeline Explorer, element and snapshot viewers (T12), chunk preview in the wizard (T09), vector reconciliation (T11), `artifacts` table (T08), crash-recovery audit and backup (T19), experiment matrix and baseline routes that call `launch_run` (T17, T18).

Anti-goals: Celery beat, Redis pub/sub or Redis-held state, a second status store, an event-sourcing framework, a stage base class or plugin registry, `revoke(terminate=True)`, per-item progress percentages invented by the runner, a "partition only" run mode (D16).

## 3. Constraints

- Functions first. New modules: `app/ingestion/pipeline.py` (all orchestration), `app/ingestion/fake_stages.py` (test stages, section 11), `app/api/runs.py` (routes). `app/worker.py` gains the task and the real settings. Classes: ORM models, Pydantic schemas, `TransientStageError`, `RunCancelled`, and two frozen dataclasses `StageContext` and `StageResult` (data carriers with no methods; the ticket's own stage contract needs named types).
- Writes only through `write_with_retry` (new transaction per attempt). No transaction is open while a stage, `send_task` or any other external call runs. Routes that touch the DB are sync `def`; the SSE handler is `async` and reads through `asyncio.to_thread`.
- CPU work stays in the worker: the API never runs a stage.
- Library facts verified against the pinned versions (uv.lock: celery 5.7.0, fastapi 0.165.0, starlette 1.10.0, redis 8.2.0, httpx 0.29.0): the fastapi 0.165.0 wheel contains `fastapi/sse.py` with `EventSourceResponse` (media type `text/event-stream`) and `ServerSentEvent` (fields `data`, `raw_data`, `event`, `id`, `retry`, `comment`); `fastapi/routing.py` of that wheel sets `Cache-Control: no-cache` and `X-Accel-Buffering: no` on SSE responses itself and emits a keep-alive comment every 15 s (`_PING_INTERVAL = 15.0`), so the route sets neither. Verified by reading the wheel (the repo has no local `.venv`); the SSE route test (Task 5) is the runtime confirmation. Celery 5.7.0 setting names used below are the documented ones; Task 2 re-checks them against the 5.7 docs.
- Secrets never reach events, error JSON, logs or snapshots (the snapshot is T06's; error JSON holds only code, message, correlation id).

## 4. Data model and migration

Migration `0005_pipeline_runs.py` (`down_revision = "0004_config"`), hand-written `op.create_table`, no batch mode, triggers last (a table rebuild drops them). IDs `models._new_id`, timestamps `UTCDateTime`, constraint names per the naming convention. Columns are exactly the ticket's / `docs/architecture.md` T07 table; additions are marked.

| table | notes |
|---|---|
| `pipeline_runs` | per ticket. `status` CHECK in (pending, running, completed, failed, retrying, cancelled). `cancel_requested` boolean default 0. `document_version_id` FK CASCADE indexed, `snapshot_id` FK RESTRICT, `UNIQUE(idempotency_key)`. Index `(status, heartbeat_at)` for the reconciler. |
| `stage_executions` | per ticket, `UNIQUE(run_id, stage, attempt)`, `run_id` FK CASCADE indexed, `stage` CHECK in the nine `PIPELINE_ORDER` names. |
| `pipeline_events` | per ticket, `UNIQUE(run_id, sequence)`, `run_id` FK CASCADE. Triggers: `no_update` and `no_replace` (abort an INSERT whose `id` or `(run_id, sequence)` already exists, so `INSERT OR REPLACE` cannot rewrite history). No delete trigger: deleting a document must still cascade. |
| `outbox` | per ticket (`id`, `run_id` FK CASCADE indexed, `status` pending or sent, `attempts`, `created_at`, `sent_at`). |

- my call: events are append-only by trigger, runs and stage rows are mutable (they are state, not history) - why: invariant 5 needs the event log to be trustworthy; status rows must change. Same lesson as T06: the replace trigger is tested with `INSERT OR REPLACE`.
- my call: one `outbox` row per enqueue request, not per run (launch, user retry and reconciler requeue each add one) - why: a single mechanism ("a pending outbox row means the run still needs a message") serves every enqueue and the reconciler needs no second query shape. A run therefore has one outbox row at creation (AC1) and more only after retries.
- my call: `stage_executions` rows for every planned stage are inserted at launch (`upload` completed, the others `pending`, attempt 1) - why: the timeline and `GET .../stages` show the plan from the first moment, the plan is frozen per run (a later registry change cannot reshape an old run), and no placeholder stage ever appears because the plan is `PIPELINE_ORDER` filtered to registered stages.
- my call: a stage's `attempt` is its sequential row number within the run (1, 2, 3 ...), covering both transient retries and user retries; `pipeline_runs.attempt` counts run executions (1 at launch, +1 per user retry or reconciler requeue) - why: it satisfies AC5 (three rows: retrying, retrying, completed) and AC6 (the failed stage runs as attempt 2) with one numbering rule.
- my call: `documents.status` and `document_versions.status` follow the run (running -> `processing`, completed -> `ready`, failed -> `failed`, cancelled -> `uploaded`), written in the same transaction as the run transition - why: Documents already shows these columns; no new status vocabulary. Until T08 lands a launched product run has only the `upload` stage and completes, so documents become `ready` immediately (stated in `docs/limitations.md`).
- Run scoped artifact files: stages write under `<storage_root>/runs/<run_id>/<stage>/` with write-to-temp then `os.replace`; the stage returns refs (`{kind, path (relative to storage_root), sha256, bytes}`) that the runner stores in `stage_executions.artifact_refs`. The `artifacts` table is T08's. Run directories are not removed by T07 (T08 owns artifact cleanup; limitation).

## 5. Deployment settings (`app/config.py`, env, no UI)

| field | default | why |
|---|---|---|
| `pipeline_stage_max_attempts` | 3 | two retries after the first try; AC5 shape |
| `pipeline_backoff_base_s` / `pipeline_backoff_cap_s` | 2 / 60 | exponential, equal jitter |
| `pipeline_heartbeat_interval_s` | 10 | cheap write, 6 per stale window |
| `pipeline_stale_run_s` | 60 | validated `>= 3 x heartbeat interval` (Settings validator) |
| `pipeline_outbox_grace_s` | 10 | longer than a normal post-commit enqueue |
| `pipeline_run_max_attempts` | 3 | bound on reconciler requeues (AC8) |
| `pipeline_max_run_s` | 14400 | `task_time_limit`; soft limit is this minus 60 |
| `celery_visibility_timeout_s` | 15000 | above `pipeline_max_run_s` (comment states the invariant) |
| `pipeline_reconcile_interval_s` | 15 | API lifespan loop period |
| `pipeline_sse_poll_s` | 0.5 | SSE poll period |
| `worker_concurrency`, `worker_max_memory_kb` | 2, 1500000 | compose passes `--concurrency` and `--max-memory-per-child` |

Defaults and reasons go to `docs/decisions.md`. The SQLite single-writer limit (worker concurrency x short transactions, busy timeout 30 s, `write_with_retry`) is documented in `docs/limitations.md`.

## 6. Celery wiring (`app/worker.py`)

Existing settings stay (`acks_late`, `reject_on_worker_lost`, `prefetch_multiplier=1`, `broker_connection_retry_on_startup`). Changes: `visibility_timeout`, `task_time_limit`, `task_soft_time_limit` come from settings (the hardcoded 14400 goes). Added: `broker_connection_timeout` and `task_publish_retry_policy` bounded to about 3 s so a request made while Redis is down still returns 202 quickly (AC2); exact kombu/redis keys re-verified in Task 2 against the 5.7 docs (UNVERIFIED until then: the socket timeout key for the Redis transport).

`@celery_app.task(name="app.run_pipeline") def run_pipeline(run_id: str)` calls `pipeline.run_pipeline_task(run_id)` via a function-level import (`pipeline.py` imports `celery_app` from `worker.py` to call `send_task`, so the reverse import must be lazy; one comment says so). The existing `worker_process_init` hook already disposes the inherited engine.

- my call: enqueue is `celery_app.send_task("app.run_pipeline", args=[run_id], task_id=f"{run_id}:{outbox_id}")` - why: the ticket's instruction; the API process never imports task bodies, and the task id is stable per outbox row.
- my call: no Celery beat; the reconciler runs as a loop in the API lifespan (`asyncio.create_task`, body `await asyncio.to_thread(reconcile)` every `pipeline_reconcile_interval_s`, first pass at startup) - why: beat inside `worker -B` runs as a task in the very pool it supervises, so two long runs would starve the recovery of a third; the API owns launch and the outbox; `reconcile` is idempotent through conditional updates, so a second API replica is harmless. Tests call `reconcile()` directly.

## 7. Stage registry and runner (`app/ingestion/pipeline.py`)

```
PIPELINE_ORDER = ("upload","partition","chunk","classify","summarize","prepare_documents","embed","index","validate")
STAGES: dict[str, Callable[[StageContext], StageResult]] = {}   # T08..T11 add entries; fake_stages added when RAG_TEST_STAGES
StageContext(run_id, document_version_id, attempt, snapshot: dict, checkpoint: dict | None,
             artifact_dir: Path, emit(event_type, payload), check_cancelled(), save_checkpoint(data))
StageResult(counts: dict, artifact_refs: list[dict], checkpoint: dict | None = None)
```

- `plan() -> list[str]`: `[s for s in PIPELINE_ORDER if s == "upload" or s in STAGES]`. Pure, unit-tested.
- Registration under the test flag: `pipeline.py` does `if get_settings().rag_test_stages: STAGES.update(fake_stages.FAKE_STAGES)` at import, so API and worker see the same plan. The Settings validator already refuses the flag outside `APP_ENV=test` (D18), so production compose cannot enable it (also asserted by a unit test).
- The snapshot given to a stage is `RunSnapshot.canonical` loaded once per run attempt by `run_stages`; stages never touch config, prompts or settings (AC3).
- my call: `StageContext.save_checkpoint` exists besides the returned checkpoint - why: AC8 resumes "from the checkpoint" after a kill mid-stage, which only works if the stage can persist progress before it returns. The returned `StageResult.checkpoint` is the final one.
- my call: `RunCancelled` (an exception raised by `ctx.check_cancelled()`) rather than a boolean - why: one line in a stage unwinds nested loops; a boolean forces every stage to plumb the early return. `TransientStageError` stays the only retryable signal; every other exception is non-transient.

`run_pipeline_task(run_id)`:
1. `claim_run`: conditional `UPDATE pipeline_runs SET status='running', started_at=coalesce(started_at, now), heartbeat_at=now WHERE id=? AND status IN ('pending','retrying')`; zero rows means another delivery owns it, or it is terminal, or it is cancelled: return without work. The same transaction sets document and version status to `processing`.
2. Start a daemon heartbeat thread (`write_with_retry` update of `heartbeat_at` every `pipeline_heartbeat_interval_s` until an Event is set); `try/finally` stops it.
3. `run_stages(run_id)`.

my call (differs from the ticket): the claim accepts only `pending` and `retrying`; a `running` run with a stale heartbeat is flipped to `retrying` by the reconciler (the single owner of "stale") and enqueued again, so it is claimed through the same one rule - why: two code paths deciding staleness (claim and reconciler) can disagree; this keeps AC8, AC9 and the double-delivery guarantee with one condition. Cost: after `kill -9` the redelivered message finds the run still `running`, exits, and recovery waits for the stale threshold. That wait is already what AC8 describes.

`run_stages(run_id)`: load run, snapshot, plan and latest row per stage; for each stage in plan: skip when its latest row is `completed` (checkpointed resume); `ctx.check_cancelled`-equivalent check at the boundary; `run_stage`. Outcomes (each one transaction, via `transition`):
- all stages completed: run `completed`, event `run.completed`.
- `RunCancelled` anywhere: in-flight row `cancelled`, run `cancelled`, `run.cancelled`.
- stage failed (non-transient, or retries exhausted): row `failed`, run `failed` with the stage's error, `run.failed`.
There is no catch-all: an unexpected exception in the runner itself leaves the run `running`, its heartbeat stops, and the reconciler requeues it within the bound (no band-aid `except`). A `SoftTimeLimitExceeded` raised inside a stage is an ordinary non-transient stage failure.

`run_stage(...)`, per stage:
- row selection rule (one rule): if the latest row of the stage is `pending`, use it; otherwise insert attempt+1 with `checkpoint` copied from the previous latest row. This covers transient retries, user retries and requeues after worker loss (an orphaned `running` row was already marked `failed` with code `worker_lost` by the reconciler).
- loop up to `pipeline_stage_max_attempts` (in memory, so a user retry gets a fresh budget): mark row `running` + `stage.updated`; call the stage function with no transaction open; on success mark `completed` with counts, artifact refs, checkpoint, `finished_at`, `duration_ms` (monotonic clock) + `stage.updated`. On `TransientStageError` with attempts left: row `retrying` with error, `time.sleep(backoff_delay(n, base, cap))`, then `check_cancelled`, then a new attempt row. On exhaustion: row `failed`, code `retries_exhausted`.
- `backoff_delay(n, base, cap)`: `d = min(cap, base * 2**(n-1))`, returns `d/2 + uniform(0, d/2)` (equal jitter: never near zero, bounded by cap). Unit-tested for bounds and growth.
- Error JSON: `{code, message, correlation_id}`. Code is `stage_failed` for an unexpected exception (message is the exception class name and the stage, never `str(exc)`), `retries_exhausted`, `worker_lost`. The correlation id is a fresh uuid; the full traceback is logged with that id, so the UI shows an id an operator can grep. Log lines carry `run_id=... document_id=...` as key=value text, the existing `log_startup_summary` style.

Events: `append_event(session, run_id, type, payload) -> int` inside the caller's write transaction: `sequence = coalesce(max(sequence), 0) + 1` for the run. Because every state change and its event commit together under `BEGIN IMMEDIATE` (one writer at a time), sequences are unique and gap-free, and a reader can never see event N+1 before N. Types: the ticket's six plus `run.retrying {attempt, reason: "user"|"worker_lost"}` (my call, why: a client that watched a run end must be able to see it leave the terminal state; deriving it from a later `stage.updated` leaves a blind window between the retry click and the claim). `chunk.progress` is emitted by stages through `ctx.emit` (one write each; stages emit per batch, not per item; documented in `docs/architecture.md`).

`transition(session, run_id, from_statuses, to, **fields) -> bool` is the one function that changes a run's status: conditional UPDATE, document and version status, the terminal or retrying event, returns `rowcount == 1`. Claim, finalize, cancel, retry and the reconciler all call it (no duplicated status logic).

Cancel and retry state changes are functions in `pipeline.py` (`cancel_run`, `retry_run`) so the routes stay thin:
- `cancel_run`: in one write transaction. Terminal run -> 409 `run_terminal`. `pending` or `retrying` -> `transition` straight to `cancelled` (nothing to unwind; a later delivery fails its claim). `running` -> `cancel_requested = 1` (the runner finishes the job at its next check). Returns the run; the route answers 202.
- `retry_run`: `transition(failed|cancelled -> retrying)` with `attempt+1`, `cancel_requested=0`, `error=NULL`, `finished_at=NULL`, a new outbox row and `run.retrying`; zero rows -> 409 `run_not_retryable`. Snapshot and run id untouched (AC6).
- Cancel racing completion: both are conditional on the current status inside `BEGIN IMMEDIATE`, so the first commit wins and the other gets 409 (cancel) or a no-op finalize. A cancel accepted while the last stage is in flight is honoured only if the stage or the next boundary checks; if the run completes first, the run is `completed`. 202 means "requested", the run status is the truth (stated in the UI copy).

## 8. launch, outbox, reconciler

`create_run(session, *, document_version_id, config_version_id, prompt_version_ids=None, idempotency_key, diagnostic=None) -> tuple[PipelineRun, bool]` runs inside the caller's write transaction and never commits:
1. `snapshot = create_snapshot(session, kind="ingestion", ...)` (T06; identical inputs return the existing row, so a repeat creates no snapshot).
2. If a run with this key exists: same `snapshot_id` -> return `(run, False)` (HTTP 200); different -> `ApiError` 409 `idempotency_key_conflict`. my call - why: a key that silently returns a run built from other inputs would hide a client bug.
3. If a non-terminal run exists for the same `document_version_id` and `snapshot_id` -> 409 `run_in_progress` with `details:{run_id}`. Different config means different snapshot, so concurrent runs of other configs are allowed (T17).
4. Insert run (`pending`, `attempt=1`), the planned stage rows, `run.created {run_id, stages}`, an outbox row; document and version status stay `uploaded` until the claim. Returns `(run, True)`.

Because the key lookup precedes the in-progress check, a repeated key returns 200 even while the run is running (AC1, AC1b). Two concurrent requests with the same key serialize on `BEGIN IMMEDIATE`; the second sees the first's row, so no IntegrityError path exists.

`launch_run(...)` (no session parameter; my call, differs from the ticket signature - why: commit-then-enqueue is the one ordering that must not be left to callers; T17 and T18 call `launch_run`, and the upload route, which needs the run inside its own transaction, calls `create_run` and `dispatch`) is `write_with_retry(create_run)` followed by `dispatch(outbox_id)` when created.

`dispatch(outbox_id) -> bool`: read the row; `send_task` outside any transaction; on success one short transaction `UPDATE outbox SET status='sent', sent_at=now, attempts=attempts+1 WHERE id=? AND status='pending'` and `UPDATE pipeline_runs SET celery_task_id`. On `kombu.exceptions.OperationalError` (broker unreachable): log a warning with run id, bump `attempts` in a short transaction, leave the row `pending`, return False. This is the documented failure mode, not a band-aid: the 202 stays valid and the reconciler owns the retry (AC2).

`reconcile() -> dict`, one pass, safe to call concurrently:
1. Outbox rows `pending` older than `pipeline_outbox_grace_s`: `dispatch` each.
2. Runs `running` with `heartbeat_at < now - pipeline_stale_run_s` (conditional update, so a live heartbeat that lands first wins):
   - `cancel_requested` -> `transition` to `cancelled`, in-flight rows `cancelled`, `run.cancelled` (a cancelled run is never resurrected after a worker loss);
   - `attempt >= pipeline_run_max_attempts` -> `failed`, error `worker_lost`, in-flight rows `failed`, `run.failed`;
   - otherwise orphaned `running` stage rows -> `failed` with `worker_lost`, run -> `retrying` with `attempt+1`, `run.retrying {reason: "worker_lost"}`, new outbox row, then `dispatch`.
Returns counts (`enqueued`, `requeued`, `failed`) for logging and tests.

## 9. API (`app/api/runs.py`, prefix `/api/v1`, sync handlers except SSE)

| route | success | errors |
|---|---|---|
| `POST /documents/{doc_id}/ingest` header `Idempotency-Key` (1-128 chars), body `{document_version_id?, config_version_id, prompt_version_ids?}` | 202 `{run_id, status, snapshot_id}`; repeat of the key 200 same body, no new rows | 422 missing/over-long key or invalid selectors (T06 validation), 404 unknown document, version, config; 409 `run_in_progress` (details run_id), 409 `idempotency_key_conflict` |
| `GET /pipeline-runs/{id}` | `RunOut`: run fields, `snapshot_id`, `snapshot_hash`, `document_id`, `filename`, `version_number` | 404 |
| `GET /pipeline-runs/{id}/stages` | every attempt row, ordered by plan position then attempt | 404 |
| `GET /pipeline-runs/{id}/events` (SSE) | stream | 404, 422 non-integer `Last-Event-ID` |
| `POST /pipeline-runs/{id}/retry` | 202 `RunOut` | 404, 409 `run_not_retryable` |
| `POST /pipeline-runs/{id}/cancel` | 202 `RunOut` | 404, 409 `run_terminal` |
| `GET /documents/{doc_id}/runs?limit&offset` | page `{items: RunOut[], total, limit, offset}` newest first, all versions | 404 |

- `document_version_id` defaults to the document's newest version (not `active_version_id`, which T11 sets). A supplied version must belong to the path document (scope validation, 404 otherwise); `RunOut` is always assembled from rows joined through that chain.
- Document list and detail gain `latest_run: {id, status} | null` (a correlated subquery `column_property`, the pattern `KnowledgeBase.document_count` uses), so the Documents table needs no N+1 calls.
- Auto-ingest: `add_document` (used by the upload and sample routes) calls `create_run(session, document_version_id=<v1>, config_version_id=<latest revision of the "default" profile>, idempotency_key=f"upload:{version_id}")` inside the same transaction that inserts the document, then `dispatch` after commit. Upload and run creation are one atomic fact (a failed snapshot rolls the upload back and removes the file, as today). The routes become `status_code=202` and return `DocumentCreated + run_id`; 409, 413, 415, 422 are unchanged. A small `latest_default_version(session)` in `pipeline_config.py` reuses `_latest`. T04's tests move from 201 to 202.
- SSE handler: `async def`, `response_class=EventSourceResponse`, `last_event_id: Annotated[int | None, Header()] = None` (FastAPI maps the name to the `Last-Event-ID` header). Loop: `status = to_thread(read_status)` first, then `rows = to_thread(read_events, after)`; yield each row as `ServerSentEvent(data=<json>, event=event_type, id=str(sequence))`; if no rows and `status` was terminal, return; else `await asyncio.sleep(pipeline_sse_poll_s)`. Reading the status before the events makes the end condition race-free: a terminal status seen first means every event was already committed. After a retry the status is `retrying`, so a reconnecting client stays attached. my call: poll SQLite instead of Redis pub/sub - why: the table is already the truth, replay and follow are then one code path, and a lost message cannot create a gap.
- 409 and 422 bodies use the T01 envelope (`ApiError`). Domain functions raise `ApiError` directly (the T06 pattern).

## 10. Idempotency and double delivery (summary of guarantees)

- Same key, same inputs: same `run_id`, no new rows (AC1). Same key, other inputs: 409. New key, same in-flight inputs: 409 with the existing `run_id` (AC1b).
- Two deliveries of the task: one claim wins, the other returns (AC9). A redelivery after `visibility_timeout` of a still-running task is the same case. `task_reject_on_worker_lost` requeues a killed task; its claim fails (run still `running`), so there is no redelivery loop; the stale threshold plus the attempt bound end it (AC8).
- A stage that completed is never re-run (resume rule). A stage that did not complete re-runs from its last checkpoint or from scratch and writes artifacts atomically under a run-scoped path.
- Stable identifiers: run id, stage row ids and `(run_id, sequence)` are minted once and never change across retries, requeues or reloads.

## 11. Test stages (`app/ingestion/fake_stages.py`, only when `RAG_TEST_STAGES=1`)

Three functions named like real stages so no enum or UI special case exists: `partition`, `chunk`, `embed`. Each reads an optional control file `<storage_root>/test-stages/<stage>.json` (my call - why: the E2E stack and the real-process integration tests must steer a worker they do not share memory with; the snapshot cannot carry test intent without polluting product config). Controls: `{"transient_failures": n}` (raise `TransientStageError` while `ctx.attempt <= n`), `{"fail": true}` (raise `ValueError`), `{"items": n, "sleep_s": s}` (loop with `ctx.check_cancelled()`, `ctx.emit("chunk.progress", ...)` and `ctx.save_checkpoint({"done": i})`, resuming from `ctx.checkpoint`). Every stage writes a small JSON artifact atomically under `ctx.artifact_dir` and returns real counts. `partition` also returns the snapshot values it read (`snapshot hash`, search_text prompt version id, one chunking field) in its artifact, which is how AC3 observes "only the snapshot". Integration tests that run in-process may instead monkeypatch `STAGES` with their own functions; the fake module serves the real-process and E2E paths.

## 12. UI

Reuse shell components (`PageHeader`, `StageTimeline`, `StatusBadge`, `MetricCard`, `ConfirmDialog`, `EmptyState`, `ErrorState`, `Skeleton`, `StatusAnnouncer`, `JsonViewer`, `SplitPane`, `PromptVersionSelect`, `apiFetch`, `useSelectedKb`). Real data only. Nav: flip `enabled` for "Pipeline Explorer" (`/pipeline`, ticket T07) and nothing else in `nav.ts`.

- my call: `/pipeline` is the Run setup wizard for now and `/runs/[id]` the live run view - why: the nav item is already assigned to T07; T12 builds the Explorer on top and keeps the wizard as a sub-route.
- `frontend/src/lib/runs.ts`: types, `launchRun`, `getRun`, `getRunStages`, `retryRun`, `cancelRun`, `listDocumentRuns`, and `useRunStream(runId)`.
- Live run view (match `docs/mockups/pipeline-original.svg`): header block = the `<text>` "Document ingestion" (20px bold) with the `annual-report.pdf · 24 pages` subtitle line at y=74 (filename, version, pages) and the status pill `<rect x=643 y=43 w=98 h=24>` "Processing" (a `StatusBadge`); the four metric rects at y=91 (134x57, labels Elements/Chunks/Images/Tables) become `MetricCard`s labelled with the real `counts` totals of the latest attempts (e.g. `chunks`) and show "-" for a count no stage reported, never an invented value; the "Pipeline execution" row (`<text>` at y=174 12px bold) then the nine-tile row (88x48 rects at y=188, glyph at y=205, label at y=223, fills `#163c33`/`#347b64` completed, `#173a53`/`#38bdf8` running, `#202b3a`/`#344153` pending) is the existing `StageTimeline`, not redrawn. Below it a detail panel for the selected stage (attempt history, counts, duration, artifact refs, error with correlation id and a Retry button) replaces the mockup's "Partition output" panel (T12). Run-level buttons: Cancel (opens `ConfirmDialog` first) while running or pending, Retry when failed or cancelled.
- Data flow: REST is the render truth (`getRun`, `getRunStages` through react-query, polling every 2 s only while the run is non-terminal and the stream is not open). `useRunStream` opens `EventSource('/api/v1/pipeline-runs/{id}/events')`, keeps the latest `chunk.progress` per stage in state (replayed from sequence 1 on every mount, deduplicated by sequence), and invalidates the two queries on every `stage.updated` and terminal event. A reload therefore shows identical state (AC12). Announcements through `StatusAnnouncer` ("Stage chunk completed", "Run failed").
- my call: connect through the existing Next `/api/v1` rewrite and verify first-event latency in the stack (Task 6, first step); if the proxy buffers, set `compress: false` in `next.config.ts`; if it still buffers, the 2 s polling already in the view is the fallback and the finding goes to `docs/limitations.md` - why: the research note recommends not relying on rewrites; a direct API origin would need a second baked-in public URL and CORS for one feature.
- Wizard (`/pipeline`, query `?document=&version=` preselects): sections Document and version (documents of the selected KB, versions), Configuration (profile, version select from T06 lists), Prompts (`PromptVersionSelect` per purpose, default = the config's selectors), then a Resolved snapshot preview (`POST /snapshots/preview`, shown with `JsonViewer`, debounced, with its hash and `index_variant_key`) and a primary "Start run" button. Disabled while the preview or the launch is pending. An idempotency key (`crypto.randomUUID()`) is generated per form state and reused for resubmits of the same inputs, so a double click that reaches the server returns the same run (200); success navigates to `/runs/{run_id}`. A 409 `run_in_progress` shows a link to the existing run. Responsive per AGENTS section 4 (1280+ split panes, 768-1279 tabs, <768 stacked).
- Documents: the placeholder "Not started" column becomes "Ingestion" (`latest_run.status` badge linking to `/runs/{id}`; "Not started" only when `latest_run` is null) next to the existing "Upload" badge, so the two statuses are separate (AC11). Document detail gains a "Reprocess" button: `createVersion` then navigate to `/pipeline?document=...&version=<new>`; the upload dialog and sample button announce "Run started" and offer the run link. `DocCreated` gains `run_id`.

## 13. Testing

Backend unit (`tests/unit`, no DB): `plan()` filtering, `backoff_delay` bounds and growth, retry classification (TransientStageError retries, anything else does not, exhaustion boundary), event-sequence allocation against an in-memory SQLite, claim outcomes (pending, retrying, running, terminal, cancelled), Settings validators (stale > 3 x heartbeat; test stages refused outside `APP_ENV=test`).

Backend integration (`tests/integration`, file SQLite, real Redis on a dedicated DB index flushed per test, migrations through alembic):
- In-process runner with monkeypatched `STAGES`: AC3 (edit the config profile and a prompt after launch; the stage sees only snapshot values), AC4, AC5 (including `backoff_delay` actually waited, patched small), AC6 (same run id, snapshot id and hash; completed stages not re-run; failed stage attempt 2), AC7 (cancel while running, while pending, 409 on completed, `run.cancelled`, no later stage starts).
- Real processes: a real `celery -A app.worker worker` subprocess and a real `uvicorn` API subprocess (reusing the spawn helpers extracted from `test_concurrent_writers.py`, not two copies of a script). Covers AC1 and AC1b over HTTP, AC2 (API configured with an unreachable broker returns 202 with a pending outbox row, then the broker is repointed and `reconcile()` enqueues it once and the real worker completes the run), AC8 (kill -9 the worker mid-stage, restart, `reconcile()` after the stale threshold: resumes from checkpoint or ends `failed` with `worker_lost` after the bound; and cancel-then-kill is not resurrected), AC9 (the same run task sent twice to a 2-process worker: one execution of each stage), AC10 (`httpx` streaming with `Last-Event-ID`), AC14 (10 concurrent API reads and writes while the worker writes; no `database is locked`, sequences unique), the visibility-timeout redelivery reproduction (short `celery_visibility_timeout_s`, long fake stage).
- API tests: status codes and schemas of every route, 409/422 paths, header enforcement, OpenAPI presence, ownership checks, and T04's upload tests at 202. Migration test for 0005 (tables, constraints, `INSERT OR REPLACE` into `pipeline_events` aborts, `UPDATE` aborts).
- Every test gets a one-line docstring and every file a module docstring.

Frontend: `lib/runs.ts` reducer logic (dedupe by sequence, latest progress per stage, latest attempt per stage) in Vitest; Playwright `e2e/stack/run-setup.spec.ts` and `run-view.spec.ts` on the compose stack with `APP_ENV=test RAG_TEST_STAGES=1` (own compose project name in a worktree, never `-p openrag`; `API_PORT=8100 WEB_PORT=3200`): wizard happy path, duplicate-click protection, timeline updating from SSE, reload replay, failure with correlation id and Retry, Cancel with confirmation, at 1440 and 390 widths with no horizontal overflow.

## 14. Docs

`docs/decisions.md`: settings defaults with reasons; single-owner stale rule and the claim difference from the ticket; reconciler in the API lifespan, not beat; `launch_run` without a session; SSE polling and the rewrite finding; "Research first" results (visibility redelivery, `reject_on_worker_lost`, cancel not resurrected) as measured. `docs/limitations.md`: only `upload` runs until T08; documents `ready` means run completed; SQLite single writer; run directories not cleaned; deleting a document with a running run is not coordinated (the claim or next write finds the rows gone and the task exits); per-emit write cost; SSE through the Next proxy status. `docs/architecture.md`: the stage registry contract (`StageContext`, `StageResult`, rules for emit, checkpoint, artifacts, errors) and the event types.

## 15. Out of scope and deferred

T08 to T11 stage logic; T12 Pipeline Explorer and snapshot viewer; T09 chunk preview; T11 vector reconciliation and `artifacts` cleanup; T17 matrix and T18 baseline routes (they will call `launch_run`); T19 crash-recovery audit, backup, API replica coordination. Not built: pagination of events (replay returns all stored events; run event counts are small until T10), event retention, run history filters beyond limit/offset.

## 16. Risks

| Risk | Handling |
|---|---|
| Heartbeat thread starved or SQLite busy past the stale threshold marks a live run stale | stale threshold is at least 3 heartbeats, busy timeout is 30 s, requeue is bounded, and a late duplicate loses the claim |
| Redis down at reconcile time | `dispatch` leaves the row pending; the next pass retries |
| Next rewrite buffers SSE | measured in Task 6 with the fallbacks above |
| Document deleted during a run | cascades remove rows; the runner's conditional updates match zero rows and the task exits; recorded as a limitation |
| `INSERT OR REPLACE` on events | trigger plus test |
