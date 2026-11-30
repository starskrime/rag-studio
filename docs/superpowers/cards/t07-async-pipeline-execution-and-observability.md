# Scratchpad: T07 Async pipeline execution and observability

## Card line

- ~~**T07 Async pipeline execution and observability**~~ (asked 2026-11-29) — user: "Implement background pipeline execution using the selected architecture. Support stage orchestration, progress reporting, SSE updates, execution history, timestamps, cancellation, bounded retries, checkpointing, failure recovery, and artifact persistence. Implement idempotent execution and stable execution identifiers. Every pipeline run must reference its immutable configuration snapshot.". Size: project. Phase: qa. Scratchpad: `docs/superpowers/scratchpads/t07-async-pipeline-execution-and-observability.md`. Spec: `docs/superpowers/specs/2026-11-29-t07-async-pipeline-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t07-async-pipeline.md`. Branch: `feat/t07-async-pipeline-execution-and-observability`. Ticket: `docs/tickets/T07-async-pipeline-observability.md`. Depends on: T04, T06.
  Accept: an idempotent ingest creates one run tied to its immutable snapshot and runs in the worker with stage rows, gap-free events, bounded retries, checkpoints, cancel and recovery (AC1-AC10, AC14); the SSE stream replays from Last-Event-ID with no gaps or duplicates; the wizard and live run view show real stage progress with retry and cancel, and upload auto-starts a run (202 with run_id)

## Card

user: "Implement background pipeline execution using the selected architecture. Support stage orchestration, progress reporting, SSE updates, execution history, timestamps, cancellation, bounded retries, checkpointing, failure recovery, and artifact persistence. Implement idempotent execution and stable execution identifiers. Every pipeline run must reference its immutable configuration snapshot."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T07-async-pipeline-observability.md (AC1..AC14). Depends on T04, T06 (both shipped).
Spec: docs/superpowers/specs/2026-11-29-t07-async-pipeline-design.md
Plan: docs/superpowers/plans/2026-11-29-t07-async-pipeline.md

## Steps

none

## Done

- [x] Size: project
- [x] Spec + plan + drift check — 6bfecd9
- [x] Isolate worktree
- [x] Task 1 migration 0005, models, settings, Celery config — 26a3b88
- [x] Task 2 launch, outbox, events, claim — 1ba7c15
- [x] Task 3 stage runner, checkpoints, retry, cancel, Celery task, test stages — f39b0aa
- [x] Task 4 reconciler, lifespan loop, real worker/API recovery tests — 4486250
- [x] Task 5 API routes, SSE, auto-ingest on upload — aa611ee
- [x] Task 6 live run view + Documents status/reprocess — e907b5b
- [x] Task 7 run setup wizard — a0a13f7
- [x] Task 8 Playwright run-setup/run-view + docs — c674151
- [x] Final whole-branch review (opus): 2 Important, 2 Minor
- [x] Review fix round — 7415206 (rebased 19ef014)
- [ ] QA tests on rebased tip (stack: worker integration + run e2e)
- [ ] Ship

## Decisions

- my call: Size project — why: new tables + migration, Celery worker, outbox/reconciler, SSE, wizard and run view UI.
- my call: Accept line condensed from ticket AC1-AC14 (see card).

## Open findings

none (I1, I2, M3, M4 fixed in 7415206; lead checked the attempt-ownership guard diff; I1 has a real-process SIGSTOP test)

## Tests

Stack on 19ef014 (APP_ENV=test RAG_TEST_STAGES=true): worker integration 239 passed; stack-runs 12, stack-runs-mobile 12 (sequential; parallel run interferes via worker restart), stack-documents 9 + 1 skip.
QA on 19ef014: unit 174 passed; ruff, lint, typecheck clean.
T8 on c674151 (worktree stack 8100/3200): stack-runs 12, stack-runs-mobile 12, stack-documents 9+1 skip, mobile 9+1 skip, prompts 11, config 9, settings 5; worker integration 235 passed; unit 173; ruff/lint/typecheck clean. Worker restart recovery 1.3 min (60 s stale + 15 s scan).
T1 26a3b88: unit 158 passed; migrations+pipeline immutability 26 passed

## External state

none

## Notes

- T7 (a0a13f7): app/pipeline/{page,run-wizard}.tsx; lib/runs.ts launchRun, previewSnapshot, keyFor (key changes only when an input changes); live check caught+fixed missing JSON Content-Type in launchRun. 409 path and Reprocess route not exercised live. Wizard exposes only search_text prompt. listDocumentRuns not added (unused).
- T6 (e907b5b): lib/runs.ts (latestPerStage, applyEvents, useRunStream) + test; app/runs/[id]/*; Documents Ingestion badge + Reprocess. SSE through Next rewrite NOT buffered (first event 0.02 s, chunk.progress every 0.5 s, compress:false) -> record in decisions.md in Task 8. Reprocess routes to /pipeline (404 until Task 7). launchRun/listDocumentRuns to add in Task 7. Keyboard nav unchecked.
- T5 (aa611ee): app/api/runs.py: POST /documents/{id}/ingest 202/200 repeat/404/409 run_in_progress|idempotency_key_conflict/422; GET /pipeline-runs/{id}, /stages, /events (SSE, 404 via existing_run dependency); POST /retry 202/409 run_not_retryable; POST /cancel 202/409 run_terminal; GET /documents/{id}/runs. Upload+sample 202 {document,version,run_id}. Document.latest_run_id/status correlated scalars. Integration 233 passed, 2 failed (chroma/celery_ping env). Frontend lint/typecheck not run; DocCreated type lacks run_id (Task 6).
- Board paused from web board 2026-11-29: pausing after T07 -> finish T07 through ship, then stop.
- T4 (4486250): reconcile() + lifespan loop; conftest spawn/start_api/start_worker/real_redis(DB 9)/point_broker/migration_head; test_pipeline_recovery.py 8 passed (real celery prefork + uvicorn + redis, kill -9). Full -m integration 217 passed, 3 failed (chroma down, celery_ping no worker, dead-broker flaky before point_broker fix). HTTP version of AC2 (POST ingest with dead REDIS_URL -> 202) to add in Task 5. Redis for tests: compose override scratchpad/redis-port.yaml, REDIS_URL=redis://localhost:16390/0.
- T3 (f39b0aa): StageContext/StageResult are frozen Pydantic; ctx.check_cancelled raises builtin InterruptedError; TransientStageError only new exception; app.run_pipeline task in worker.py; fake_stages.py via RAG_TEST_STAGES; fixtures env/sent/other_config moved to tests/integration/conftest.py.
- T2 (1ba7c15): app/ingestion/pipeline.py plan, append_event, transition(reason=), create_run, dispatch, launch_run, claim_run; pipeline_config.latest_default_version. Dead broker (refused) -> launch_run 0.54 s, outbox pending; black-holed host untested. AC14 test is threads in one process; real-process version in Task 4.
- T1: pipeline_events has no_update/no_replace triggers, no DELETE trigger (FK cascade). ~3 s publish bound with Redis down untested -> Task 2 must check (kombu honours socket_connect_timeout). Host venv: `uv sync --frozen --python-preference managed --python 3.12` for arm64.
- Spec my-calls: launch_run = create_run in txn + dispatch after commit (upload route uses both for atomic upload+run); claim accepts only pending/retrying, reconciler alone moves stale running->retrying; reconciler loop in API lifespan (not beat); run.retrying event; 409 idempotency_key_conflict; documents.latest_run; file-controlled test stages fake_stages.py; SSE polls SQLite; /pipeline = wizard, /runs/[id] = live view. Unverified: kombu redis publish-timeout keys; Next rewrite SSE buffering (Task 6 step 1 measures). FastAPI SSE verified by reading 0.165.0 wheel.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops with "half-done ... run scripts/release.sh X". T06 finished by hand: committed CHANGELOG fix, `git tag -a vX.Y.Z`, `board.py archive`, Shipped line, push main + tag. Do the same here unless the user adds release.sh.
- Release notes: no "Version: ..." line inside ## Release bullets — ship copies every line into CHANGELOG.
- Lesson candidates printed by `board.py lessons` (none accepted): INSERT OR REPLACE must be blocked by immutability triggers; worktree compose uses its own project name; concurrency tests must exercise the real processes (API + worker); UI briefs give the exact SVG element to match; spike numbers written to JSON by the measuring script.
- Worktree QA: API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; playwright with same env; `docker compose exec -T worker uv run pytest tests/integration -m integration`; `docker compose down -v` and rm the worktree .env after.

## Evidence

- Tests: `cd backend && uv run pytest -q; docker compose exec worker uv run pytest tests/integration -m integration; npx playwright test --project=stack-runs; --project=stack-runs-mobile; --project=stack-documents` -> 174 passed (unit); 239 passed (worker integration); stack-runs 12 passed; stack-runs-mobile 12 passed; stack-documents 9 passed 1 skipped (on 19ef014)
- Diff: 51 files changed, 4224 insertions(+), 87 deletions(-)
- Commits: 19ef014 fix(pipeline): attempt ownership, heartbeat supervision, DocId on run routes, import order, fork-safe dispose; a10435d test(pipeline): Playwright on the stack; docs; 029f5ff feat(runs-ui): run setup wizard; 102c390 feat(runs-ui): live run view, documents ingestion status; 5bd7cd3 feat(pipeline): run routes, SSE replay, auto-ingest on upload; 27c0574 feat(pipeline): reconciler, lifespan loop, process-level recovery tests; 42d345f feat(pipeline): stage runner, retries, checkpoints, cancel, celery task; 4a80007 feat(pipeline): launch_run, outbox dispatch, events, claim; +1 more
- Open findings: none (I1, I2, M3, M4 fixed in 7415206; lead checked the attempt-ownership guard diff; I1 has a real-process SIGSTOP test)
- Note: branch not rebased on main
- [x] an idempotent ingest creates one run tied to its immutable snapshot and runs in the worker with stage rows, gap-free events, bounded retries, checkpoints, cancel and recovery (AC1-AC10, AC14) — tests/integration test_pipeline_launch, test_pipeline_runner, test_pipeline_recovery (real celery prefork + uvicorn + redis; kill -9 and SIGSTOP takeover), test_runs_api (10 concurrent real-API requests); worker integration 239 passed on 19ef014; attempt-ownership fix 7415206
- [x] the SSE stream replays from Last-Event-ID with no gaps or duplicates — tests/integration/test_pipeline_sse.py (reconnect after event 5 gets 6..end, fresh client from 1); run-view.spec.ts reload replay; SSE through the Next rewrite measured unbuffered
- [x] the wizard and live run view show real stage progress with retry and cancel, and upload auto-starts a run (202 with run_id) — e2e/stack/run-setup.spec.ts + run-view.spec.ts 12/12 desktop and 12/12 mobile on 19ef014 (wizard preview, duplicate-click, 409 link, Reprocess, timeline from SSE, retry, cancel confirm, worker restart); test_documents_api upload 202 {document, version, run_id}

## Retro

- Slowed us: The final review found a live-but-stalled worker could run alongside its replacement (no attempt-ownership check); one fix round with a real-process SIGSTOP test.
- Fix waves: 1
- Open findings at ship: none (I1, I2, M3, M4 fixed in 7415206; lead checked the attempt-ownership guard diff; I1 has a real-process SIGSTOP test)
Lesson candidate: A concurrency test must exercise the real processes it claims to cover (the API server and the worker path), not two copies of a test script.

## Release

- Background ingestion runs in the Celery worker: one run per request (Idempotency-Key), tied to its immutable configuration snapshot, with stage history, timestamps, gap-free events, bounded retries with backoff, checkpoints, cancel and retry that reuse the same run and snapshot.
- Durable launch: the run and its outbox row commit together, and a recovery loop re-queues pending launches and runs whose worker died or stalled; a stalled worker can no longer write over the attempt that replaced it.
- Live progress over SSE (GET /pipeline-runs/{id}/events) that replays from Last-Event-ID without gaps or duplicates.
- Run setup wizard at /pipeline with a snapshot preview, live run view at /runs/{id} with Retry and Cancel, and run status plus Reprocess on the Documents screen.
- Uploading a document or the sample paper now starts a run automatically and returns 202 with run_id.
