# Scratchpad: T07 Async pipeline execution and observability

## Card
user: "Implement background pipeline execution using the selected architecture. Support stage orchestration, progress reporting, SSE updates, execution history, timestamps, cancellation, bounded retries, checkpointing, failure recovery, and artifact persistence. Implement idempotent execution and stable execution identifiers. Every pipeline run must reference its immutable configuration snapshot."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T07-async-pipeline-observability.md (AC1..AC14). Depends on T04, T06 (both shipped).
Spec: docs/superpowers/specs/2026-11-29-t07-async-pipeline-design.md
Plan: docs/superpowers/plans/2026-11-29-t07-async-pipeline.md

## Branch
feat/t07-async-pipeline-execution-and-observability

## Worktree
.claude/worktrees/t07-async-pipeline-execution-and-observability

## Head
none

## Step
6 Build, task 5 of 8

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
- [ ] Task 5 API routes, SSE, auto-ingest on upload
- [ ] Task 6 live run view + Documents status/reprocess
- [ ] Task 7 run setup wizard
- [ ] Task 8 Playwright run-setup/run-view + docs
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip (stack: worker integration + run e2e)
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): 118-line ticket across Celery worker, migration, outbox/reconciler, SSE API and UI; reading-heavy.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = concurrency (outbox, claims, double delivery, SSE replay), migration, change well over 300 lines.
- Lead: drift check, diff checks, QA tests on the worktree stack, ship.

## In flight
none

## Next action
Dispatch implementer for plan Task 5.

## Decisions
- my call: Size project — why: new tables + migration, Celery worker, outbox/reconciler, SSE, wizard and run view UI.
- my call: Accept line condensed from ticket AC1-AC14 (see card).

## Open findings
- fake_stages.py <-> pipeline.py import cycle (pipeline imports fake_stages at bottom when RAG_TEST_STAGES on) — review.
- reconcile lifespan loop has a try/except per pass (agent: supervision) — review whether it is a band-aid.
- Task 4 left unverified: visibility-timeout redelivery with short timeout; engine disposal in worker_process_init.

## Tests
T1 26a3b88: unit 158 passed; migrations+pipeline immutability 26 passed

## External state
none

## Notes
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

## Release
none

## Ledger
none
