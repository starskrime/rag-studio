# T17 — Experiment Studio and batch evaluation execution

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T15 (retrieval, generation, citations), T16 (dataset versions)

## Objective
Let a user (1) launch a bounded matrix of ingestion variants (search-text prompt version × chunk configuration) from the UI with run count and budget shown first, reusing identical variants, and (2) build and run an evaluation experiment that sends the same dataset version through selected ready index variants and prompt versions in batch, with live progress, cancel, retry of failed cases only, and immutable manifests. This ticket persists raw per-case outputs; metrics are computed later (T18).

## Context
- Spec §18 steps 1–3, 5, 6 (controlled comparison): launch combinations as independent ingestion runs, show planned run count and budget, retain ready variants, compare within a KB or across KBs sharing the same source manifest, fresh context per case, one-factor and bounded Cartesian matrices, cost ceiling, retry without duplicating successes, errors never counted as correct.
- Spec §17 tables `experiments`, `experiment_variants`, `evaluation_runs`, `evaluation_results`; immutable snapshots; unique constraints and idempotency keys. Spec §20: routes, SSE `GET /experiments/{id}/events`, 202 for async work, "use the existing stage runner and queue rather than introducing a workflow engine". Mandatory tests: identical question sets used across variants; old index remains queryable; prompt edit after enqueue does not change worker input.
- Plan: T07 owns runner, outbox, events, cancellation; T11 owns `index_variants`; T14/T15 own retrieval and generation; T06 owns snapshots and pricing.

## Scope
- Ingestion matrix: preview and launch endpoint, reuse by `index_variant_key` (T06), Experiments UI panel.
- Experiment builder: create (draft) with matrix expansion and validation, preview plan, run, cancel, retry failed, list/detail, runs listing.
- Worker task executing evaluation runs through the T07 queue/runner pattern; persisted event stream and SSE.
- Migration for `experiments`, `experiment_variants`, `evaluation_runs`, `evaluation_results`, `experiment_events`.
- Frontend: `/experiments` (list), `/experiments/new` (builder), `/experiments/[id]` (live progress), ingestion-matrix panel; docs `docs/experiments.md`.

## Out of scope
- Metric formulas, evidence matching, judge, human review, leaderboard, comparison UI, exports, raw-text diagnostic baseline (T18).
- Building prompts, configs, snapshots (T05, T06), ingestion stages and index publishing (T07–T11), retrieval and generation logic (T14, T15), the dataset (T16).
- Reliability hardening beyond this ticket's own crash/idempotency behaviour, worker-kill test and live smoke (T19).

## Dependencies
T15 (retrieval and answer generation functions, citation resolution), T16 (`dataset_versions`, `evaluation_cases`), and transitively T05/T06 (versions, snapshots, pricing), T07 (queue, runner, SSE helper), T11 (index variants, source manifest). Live execution needs `OPENAI_API_KEY`; without it all tests use the mocked-AI path and the live run goes to Blocked: waits on owner to add the key to `.env` (D11).

## Technical implementation guidance

### Libraries & native APIs
- Celery 5.7: `@app.task(bind=True, acks_late=True, ...)`, `task_reject_on_worker_lost`, `worker_prefetch_multiplier=1` as T07 already configures; `visibility_timeout` above the longest experiment run (research §6). Do not use Celery canvas/chords: a single task per experiment loops over pending result rows.
- SQLAlchemy sqlite upsert: `sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_update(index_elements=[...], set_=..., where=...)` for result rows.
- FastAPI native SSE: `from fastapi.sse import EventSourceResponse, ServerSentEvent`, `Last-Event-ID` via `Header()` (research §8; requires FastAPI ≥0.135). Frontend: native `EventSource` (GET stream) with TanStack Query `setQueryData`/`invalidateQueries`.
- Reuse, never reimplement: T06 snapshot builder and canonical hashing, T07 run submission/outbox/enqueue, T11 index-variant lookup by `index_variant_key`, T14 retrieval function, T15 generation and citation resolver, T09 chunk-preview (for planned LLM call counts).

### Constraints
- No workflow engine, no generic job framework. The experiment is one Celery task plus plain functions; each (variant, repetition) is an `evaluation_runs` row used for grouping and counts.
- The worker reads only the persisted manifest and snapshots, never current settings or prompts (mandatory test: edit after enqueue does not change input).
- Every case starts with an empty conversation: no conversation or message rows are written; history exists in memory only for chained follow-ups. Evaluation traffic must not appear in the chat UI.
- Index variants are read-only here; never trigger re-ingestion for answer-only changes.
- Nothing is counted as correct or silently skipped: failed, cancelled and pending rows remain visible with denominators.

### Data contracts
Tables (UUID text ids, UTC timestamps):
- `experiments`: `id`, `name`, `dataset_version_id` FK, `manifest` JSON and `manifest_hash` (sha256 via T06's canonical-JSON helper; written once at create, immutable afterwards; an experiment manifest is not a `run_snapshots` kind, plan contracts), `source_manifest_hash` (T11's, equal across all variants), `status` (`draft|queued|running|completed|completed_with_failures|cancelled|budget_stopped|failed`), `repetitions` int, `case_concurrency` int, `include_followups` bool, `cost_ceiling_usd` NULL, `max_llm_calls` int, `cancel_requested` bool, `idempotency_key` NULL UNIQUE, `created_at`, `started_at`, `finished_at`, `error`.
- `experiment_variants`: `id`, `experiment_id` FK, `label`, `position`, `index_variant_id` FK, `retrieval_snapshot_id`, `generation_snapshot_id`, `judge_snapshot_id` (same value for every variant of an experiment), each from T06 `create_snapshot` with kind `retrieval` (`index_variant_id` set), `generation` and `judge`, `factors` JSON; UNIQUE(`experiment_id`,`label`), UNIQUE(`experiment_id`,`index_variant_id`,`retrieval_snapshot_id`,`generation_snapshot_id`).
- `evaluation_runs`: `id`, `experiment_id`, `experiment_variant_id`, `repetition` int, `status`, `started_at`, `finished_at`; UNIQUE(`experiment_variant_id`,`repetition`).
- `evaluation_results`: `id`, `evaluation_run_id` FK, `experiment_id`, `experiment_variant_id`, `repetition`, `case_id` (stable id from T16), `status` (`pending|running|succeeded|failed|cancelled`), `attempt` int, `attempts` JSON (`[{attempt,status,error_code,at}]`), `question_sent`, `rewritten_query` NULL, `answer` NULL, `candidates` JSON (ranked: `rank, chunk_id, document_version_id, score, distance, metric`), `selected_sources` JSON (source ids to original chunk/page refs actually sent), `citations` JSON (as resolved by T15, valid and invalid), `trace_ref` JSON (retrieval_run id if any, rendered prompt hashes, model ids returned), `usage` JSON, `retrieval_ms`, `generation_ms`, `total_ms`, `cost_usd` NULL (NULL when pricing unavailable), `error_code`, `error_message`, `started_at`, `finished_at`; UNIQUE(`experiment_variant_id`,`repetition`,`case_id`) is the idempotency key.
- `experiment_events`: `experiment_id`, `sequence` (monotonic per experiment), `event_type`, `payload` JSON, `timestamp`; PK(`experiment_id`,`sequence`).

Routes (`/api/v1`):
- `POST /knowledge-bases/{id}/ingestion-matrix` body `{document_version_ids, search_text_prompt_version_ids:[..], config_version_ids:[..], cost_ceiling_usd?, max_llm_calls?, dry_run}`. `dry_run=true` → 200 `{planned_runs, reused, in_progress, combinations:[{prompt_version_id, config_version_id, index_variant_key, action:"new"|"reuse_ready"|"reuse_in_progress", index_variant_id|null, planned_multimodal_calls, planned_embedding_inputs}], estimated_cost_usd|null, cost_unavailable_reason|null, within_limits}`. Planned counts come from T09's chunk preview; they are null with reason `partition_required` when no matching partition exists yet (plan D16), and the budget then counts as unknown. `dry_run=false` → 202 `{runs:[{run_id,index_variant_id,action}]}`; 422 `matrix_too_large` above `INGESTION_MATRIX_MAX_RUNS`; 422 `budget_exceeded`; 422 `cost_unknown` unless `acknowledge_unknown_cost=true`. A combination is `reuse_ready` when the KB has a `ready` variant with that `index_variant_key` whose documents include every selected document version, and `reuse_in_progress` when a non-terminal run with that key exists. Only `new` combinations create runs: one T07 `launch_run` per (combination, document version), with idempotency key `matrix:<kb>:<key>:<document_version_id>`; T11 assembles multi-document variants by carry-forward (plan D15). A double-click returns the same runs.
- `POST /experiments?dry_run=true|false` body `{name, dataset_version_id, repetitions (1-5), case_concurrency, include_followups, cost_ceiling_usd?, max_llm_calls, judge:{prompt_version_id, config_version_id}, matrix}` where `matrix` is either `{mode:"explicit", variants:[{label,index_variant_id,retrieval_config_version_id,retrieval_prompt_version_ids,answer_prompt_version_id,generation_config_version_id}]}` or `{mode:"one_factor"|"cartesian", base:{...variant}, factors:{<field>:[values]}}`. `Idempotency-Key` header supported. Preview → 200 `{variants:[...], planned_results, planned_llm_calls, judge_calls_planned, estimated_cost_usd|null, errors:[]}`. Create → 201 draft experiment (manifest and all snapshots frozen). 422 codes: `source_manifest_mismatch`, `dataset_document_not_in_manifest`, `variant_not_ready`, `prompt_purpose_mismatch`, `too_many_variants`, `too_many_results`, `duplicate_variant`, `pricing_unavailable` (ceiling set without pricing), `empty_matrix`. `one_factor` varies exactly one factor from base; `cartesian` is capped by `EXPERIMENT_MAX_VARIANTS`.
- `GET /experiments?page&status&dataset_version_id`, `GET /experiments/{id}` → manifest, variants with per-status result counts, per evaluation run counts, up to 100 failed results (`case_id,error_code,error_message,attempt`), planned total, cost so far (NULL if any row lacks cost), budget. (No separate `/runs` route, plan D20.)
- `POST /experiments/{id}/run` body `{retry_failed?:bool}` → 202. From `draft`: creates all `pending` result rows (variants × repetitions × cases) then enqueues. Already `queued|running`: 200 no-op. Terminal state without `retry_failed`: 409 `already_finished`. With `retry_failed=true` from `completed_with_failures|failed|cancelled|budget_stopped`: re-enqueue rows not `succeeded`.
- `POST /experiments/{id}/cancel` → 202 (sets `cancel_requested`); 409 when terminal.
- `GET /experiments/{id}/events` SSE with `id:` = sequence; events `experiment_status`, `progress` (`{planned,succeeded,failed,running,pending,cancelled,cost_usd|null,llm_calls}`), `case_completed` (`{variant_id,repetition,case_id,status,total_ms}`), `budget_stopped`, `completed`, `error`. Replays from `Last-Event-ID`; unknown id replays from 1; heartbeat comments keep proxies open.

Execution per result row: build history (only chained follow-ups: parent question and this variant/repetition's parent answer; if the parent failed, the child is failed with `error_code=parent_failed`), call T14 retrieval (Chroma through LangChain `Chroma`, D22; no direct client use here) with the variant's retrieval snapshot and index variant (mandatory KB and variant filters), call T15 generation with the generation snapshot, collect candidates, sources, citations, usage, latencies, cost from T06 pricing, then upsert the row in one short transaction. External calls never run inside a transaction. Rows execute with an `asyncio.Semaphore(case_concurrency)`; follow-up chains run sequentially.

### Persistence
Own Alembic migration (D4). Retry updates the same row (`attempt += 1`, previous outcome appended to `attempts`); a `succeeded` row is never selected, never rewritten (`where status != 'succeeded'` in the upsert). Experiment status derives from row counts at finish: all succeeded → `completed`; any failed → `completed_with_failures`; cancel flag honoured between rows → remaining pending rows set `cancelled`, status `cancelled`; ceiling hit → stop dispatch, status `budget_stopped`. Counts always come from `GROUP BY status`, never from a stored percentage.

### Configuration options
UI-editable defaults live in T06's evaluation group (concurrency, budget); if a key is missing, add it to that group in T06's schema from this ticket rather than creating a second settings store. Hard ceilings (env): `INGESTION_MATRIX_MAX_RUNS=8`, `EXPERIMENT_MAX_VARIANTS=12`, `EXPERIMENT_MAX_RESULT_ROWS=5000`, `EXPERIMENT_MAX_CONCURRENCY=4`, `EXPERIMENT_CASE_TIMEOUT_S=120`. Default `case_concurrency=2`, `repetitions=1`, `include_followups=true`.

### Edge cases
Variants from two KBs with different `source_manifest_hash`; dataset anchors citing a document not in the manifest; index variant purged or Chroma collection missing at run time (row fails with `index_unavailable`, others continue); pricing missing (cost NULL, ceiling by `max_llm_calls` only); worker killed mid-row (row left `running` is reclaimed on redelivery when `started_at` is older than `EXPERIMENT_CASE_TIMEOUT_S`); cancel while a row is in flight (finishes or times out, then stops); two clicks on Run; retry while still running (409 `still_running`); one-variant experiment (allowed); `include_followups=false` lists the omitted cases in the manifest, not silently.

### Research first
- Read T07's runner and event helper: reuse the append-and-replay SSE code by parameterising the owner id and table (`pipeline_events` is keyed to runs); do not fork a second SSE implementation. Decide the smallest change and record it in `docs/decisions.md`.
- Use T14 `retrieve(...)` (its `retrieval_runs.message_id` is nullable) and T15 `generate_answer(...)` (evidence in, answer out, no message rows); both are contracts of those tickets. If either is missing, that is a T14/T15 defect to fix there with its tests, not a refactor in this ticket.
- Verify `on_conflict_do_update(..., where=...)` on the pinned SQLAlchemy sqlite dialect, and that Celery redelivery after `task_reject_on_worker_lost` with `terminate` does not resurrect a cancelled experiment (research §6 UNVERIFIED): the task must check `cancel_requested` and terminal status first.
- T11 `index_variants` has `index_variant_key`, `source_manifest_hash` and `ingestion_snapshot_id` (plan contracts); re-read the merged migration before writing the reuse query.
- Verify SSE through the Next.js proxy path chosen by T02/T07 delivers the first event before the stream ends.

### Security & reliability
Idempotency keys on create; all IDs validated against scope (a variant from another KB with a different manifest is rejected, never silently used); no secrets in manifests (T06 excludes them); event payloads carry ids and counts only, never answers or prompts; bounded concurrency; per-row timeout; rows retried only on transient errors via the T10/T14 retry helper, not blind loops.

## Acceptance criteria
1. Given 2 search-text prompt versions and 2 chunk configs, when the matrix dry run is called, then `planned_runs=4`, each combination shows `index_variant_key`, action and planned multimodal call count, and no run is created.
2. Given one of those four hashes already has a ready index variant, when the matrix is launched, then 3 runs are created, the existing variant is shown as `reuse_ready`, and launching again immediately creates 0 runs (`reuse_in_progress`).
3. Given pricing is not configured, then `estimated_cost_usd` is null with a reason, launch returns 422 `cost_unknown` until `acknowledge_unknown_cost=true`, and the UI shows "unavailable", not 0.
4. Given a matrix above `INGESTION_MATRIX_MAX_RUNS`, then 422 `matrix_too_large` and nothing is enqueued.
5. Given a one-factor definition varying answer prompt over 2 versions plus a base, then the expanded variants differ only in that factor; a Cartesian of 3×3 yields 9 variants in deterministic order; above the cap, 422 `too_many_variants`.
6. Given variants whose index variants have different source manifest hashes, then `POST /experiments` returns 422 `source_manifest_mismatch`; given a not-ready variant, 422 `variant_not_ready`; given a judge prompt of purpose `answer`, 422 `prompt_purpose_mismatch`.
7. Given a valid body, when created twice with the same `Idempotency-Key`, then exactly one experiment exists and the second response returns it.
8. Given an experiment is created, when a prompt version is cloned or a config profile gets a new revision, then the experiment manifest hash and variant snapshots are unchanged and the worker's rendered input hashes equal those recorded.
9. Given a draft experiment with V variants, R repetitions and C cases, when Run is called, then 202 returns, `planned = V×R×C` pending rows exist before any work starts, and `GET /experiments/{id}` shows that denominator.
10. Given the run executes with mocked AI, then every variant answers the identical ordered case list, and no `conversations` or `messages` rows were written.
11. Given case B is a follow-up of case A, then B's `question_sent` includes bounded history from A in the same variant and repetition; if A failed, B is `failed` with `parent_failed`.
12. Given 3 injected failures, when the run ends, then status is `completed_with_failures`, each failed row shows `error_code` and message, and none is counted as succeeded.
13. Given the failures above, when `POST /run {retry_failed:true}` is called, then only the failed rows execute again (attempt 2), successful rows keep `attempt=1` with unchanged `finished_at`, and total row count is unchanged (unique key).
14. Given a running experiment, when Cancel is called, then no new row starts, in-flight rows finish or time out, pending rows become `cancelled`, status is `cancelled`, and retry later completes only the remaining rows.
15. Given `max_llm_calls` reached mid-run, then dispatch stops and status is `budget_stopped` with the remaining rows `pending`.
16. Given a client disconnects after event 12, when it reconnects with `Last-Event-ID: 12`, then it receives events 13..N exactly once and a final `completed`.
17. Given a Chroma collection removed for one variant, then only that variant's rows fail with `index_unavailable`, others succeed, and the old published variants of other experiments still query.
18. Given the builder UI, when the user selects dataset, variants and settings, then the plan panel shows variant count, repetitions, planned results, planned LLM calls and cost or "unavailable" before Run is enabled; Run is disabled while a request is in flight.
19. Given the progress page, then counts per status come from the API, the bar is labelled with real counts (no invented percentage), a reconnecting state appears when the stream drops, Cancel asks for confirmation, and Retry failed appears only when failures exist.
20. Given 390px and 1024px viewports, the builder and progress pages have no horizontal page overflow.

## Testing requirements
- Unit: matrix expansion (one-factor, Cartesian, caps, deterministic order) to guard determinism; plan reuse decision by `index_variant_key` and document coverage; status derivation from counts; history building for chained follow-ups.
- Integration (file-backed SQLite/Chroma/Redis, mocked AI): full run of 2 variants × 2 repetitions × fixture dataset (counts, identical case lists, no conversation rows); retry-failed keeps successes untouched and counts call invocations through the fake; cancel mid-run; budget stop; prompt edit after create (mandatory test); old index variant still queryable after a new ingestion (mandatory test, shared with T11); dataset new version after create does not change the experiment (mandatory test).
- API: each route's status codes and 422 codes; idempotency key; SSE replay with `Last-Event-ID`.
- Failure recovery: simulate worker termination between rows (kill the task function mid-loop in-process, redeliver) and assert no duplicate rows and the stale `running` row is reclaimed. The real worker-kill test is T19.
- Frontend E2E (`frontend/e2e/experiments.spec.ts`, stubbed AI): matrix preview then launch, builder to run to live progress, cancel, retry; at 1440 and 390.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- A run with the mocked provider completes end to end through the real Redis queue and worker.
- The unique key is proven by a test that attempts a duplicate insert.
- `docs/experiments.md` documents the matrix modes, status machine, budget semantics and what is persisted raw; limitations recorded (hosted-model nondeterminism, single worker write path).
- Live run with a real key, if available, recorded as evidence; otherwise noted Blocked (D11).

## Verification steps
```bash
cd backend && uv run pytest tests/unit tests/integration -k "experiment or matrix" -q
API=http://localhost:8000/api/v1
curl -s -X POST $API/knowledge-bases/$KB/ingestion-matrix -H 'content-type: application/json' -d '{"document_version_ids":["'$DV'"],"search_text_prompt_version_ids":["'$PA'","'$PB'"],"config_version_ids":["'$CT'","'$CR'"],"dry_run":true}' | jq '.planned_runs,.reused,.estimated_cost_usd'
curl -s -X POST "$API/experiments?dry_run=true" -H 'content-type: application/json' -d @backend/tests/fixtures/experiment_body.json | jq '.planned_results,.planned_llm_calls'
curl -s -X POST $API/experiments -H 'Idempotency-Key: demo-1' -H 'content-type: application/json' -d @backend/tests/fixtures/experiment_body.json | jq -r '.id'   # twice: same id
curl -s -X POST $API/experiments/$EXP/run -d '{}' -H 'content-type: application/json' -w '%{http_code}\n'      # 202
curl -N $API/experiments/$EXP/events                                                                          # progress events
curl -N -H 'Last-Event-ID: 5' $API/experiments/$EXP/events | head
curl -s -X POST $API/experiments/$EXP/cancel -w '%{http_code}\n'
curl -s -X POST $API/experiments/$EXP/run -H 'content-type: application/json' -d '{"retry_failed":true}' -w '%{http_code}\n'
sqlite3 <db> "select experiment_variant_id,repetition,case_id,count(*) from evaluation_results group by 1,2,3 having count(*)>1"   # empty
```
UI: Experiments → Ingestion variants → pick 2 prompts and 2 chunk configs → plan shows 4 runs, reuse badges, budget → Launch. Experiments → New → choose dataset version and ready variants → plan panel → Create → Run → watch counts; Cancel (confirm) → Retry failed. Reload mid-run: the page restores state. Resize to 390px: no horizontal page scroll.
