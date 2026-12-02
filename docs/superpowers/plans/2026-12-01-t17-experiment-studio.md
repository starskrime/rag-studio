# T17 Experiment Studio Implementation Plan

> **For agentic workers:** use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax. Work in a git worktree; do not commit unless the owner asks.

**Goal:** an ingestion-variant matrix (dry run, reuse by `index_variant_key`, caps, unknown-cost handling) and evaluation experiments (explicit, one-factor and Cartesian variants over one dataset version) that freeze a manifest and snapshots at create, run in one Celery task with fake AI, and show live progress, cancel, retry of failed rows, budget stop, execution history and per-question results in the UI.

**Spec:** `docs/superpowers/specs/2026-12-01-t17-experiment-studio-design.md` (section numbers below refer to it). Ticket: `docs/tickets/T17-experiment-studio.md`. The contracts table of `docs/implementation-plan.md` wins over ticket text; the spec's "my calls" and section 2.2 (four contract fixes in owner modules) are part of this plan.

**Binding rules for every implementer (AGENTS.md sections 3, 5, 6 and 8 apply):**
- Functions first; classes only for Pydantic schemas and ORM models. No factories, builders, managers, generic repositories, registries, abstract bases with one implementation, or wrappers that only add a layer. A helper used once stays inline; grep `def ` before writing a helper and reuse (`canonical_hash`, `write_with_retry`, `ApiError`, `Page`, `tail_events`, `create_snapshot`, `message_cost`, `parse_citations`, `bound_history`). No patching: fix root causes, no band-aid try/except, flags or sleeps. Delete what is unused. CPU or blocking work off the event loop with `asyncio.to_thread`; SQLite writes via `write_with_retry` (BEGIN IMMEDIATE); no transaction across a model, Chroma or network call; no lists in Chroma metadata; secrets never logged or snapshotted.
- Architectural invariants of AGENTS.md section 5 hold (immutable snapshots and versions, historical runs inspectable, errors never counted as correct, all displayed numbers from actual execution).
- Tests: every test has a one-line docstring saying what it protects; unit tests have no network; integration tests use real Redis and Chroma, file-backed SQLite, mocked AI. Markers `live`, `slow`, `integration` are excluded by default.
- Never (AGENTS.md section 8): commit secrets, a `.env` or PDFs; write fabricated numbers; run `graphify claude install`; promote spike code; put keys in logs or snapshots; pass `-p openrag` or set `COMPOSE_PROJECT_NAME=openrag`.

**NO LIVE OPENAI CALLS, ANYWHERE:** not in dev, unit, integration or e2e runs. The user pays for every call. Use `APP_ENV=test RAG_FAKE_AI=1` (fake chat model ids start with `fake-`, fake embeddings). There is no `live` test in this ticket; the live experiment run is documented Blocked (D11). **Accepted lesson 1:** if a later change ever adds a one-shot paid live test, it must create its output folder and write its results before asserting, so a run is never lost or repeated. **Accepted lesson 2:** every UI task below names the exact SVG elements to match (fills, borders, marks), not only token names; spec section 9 has the table, each task repeats the rows it needs.

**Commands**

```bash
# host uv on Apple silicon: the /usr/local/bin/uv is x86_64 and fails on onnxruntime
cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/unit -q -k "experiment or matrix"
cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check .
# worktree stack (own compose project by directory name; never -p openrag; never the owner's stack or volumes)
API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_FAKE_AI=1 docker compose up -d --build --wait
docker compose exec -T worker uv run pytest tests/integration -m integration -k "experiment or matrix or migrations" -q
cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run
cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=desktop --project=tablet --project=mobile   # UI projects (route mocks); WEB_PORT stays off 3100
cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=stack-experiments --workers=1                # then -tablet, -mobile
```

Checklist: [ ] 1 Migration, models, settings, events helper, [ ] 2 Owner-module contract fixes, [ ] 3 Ingestion matrix API, [ ] 4 Experiment plan, create and read routes, [ ] 5 Run, cancel, retry and SSE routes, [ ] 6 Worker task loop, [ ] 7 Frontend foundation, list and ingestion-matrix panel, [ ] 8 Frontend builder, progress and results, [ ] 9 Docs and e2e.

New dependencies: **none** (backend or frontend). Do not run `npm install` of anything new.

---

### Task 1: Migration, models, settings, generic event appender

Vertical slice: the five tables and every name later tasks import. Closes: part of AC9 (rows exist), DoD "unique key proven by a test".

Files:
- Modify `backend/app/models.py`: `Experiment`, `ExperimentVariant`, `EvaluationRun`, `EvaluationResult`, `ExperimentEvent` (spec section 3; follow the neighbouring `DatasetVersion` / `MessageEvent` conventions; `ExperimentEvent` has `sequence`, `event_type`, `payload`, `created_at` so `tail_events` works).
- Create `backend/migrations/versions/0014_experiments.py` (`revision = "0014_experiments"`, `down_revision = "0013_evaluation_datasets"`, `op.f` names, no batch mode). After the tables: the trigger set of spec section 3 (`experiment_variants` three triggers; `experiments` frozen-column BEFORE UPDATE and BEFORE DELETE; `experiment_events` no update, no delete), error text containing the word `immutable`. Downgrade drops triggers first.
- Create `backend/app/events.py`: `append_event(session, model, owner_column, owner_id, event_type, payload) -> int` (the body of `app/ingestion/pipeline.py:103-123`, generalised). Delete `pipeline.append_event` and `chat.append_event` and update their 12 call sites (`grep -rn "append_event(" backend/app`); behaviour and existing tests stay unchanged.
- Modify `backend/app/config.py` and `.env.example`: `ingestion_matrix_max_runs=8`, `experiment_max_variants=12`, `experiment_max_result_rows=5000`, `experiment_max_concurrency=4`, `experiment_case_timeout_s=120`.
- Modify `backend/app/pipeline_config.py` `Evaluation`: `case_concurrency` (default 2, ge 1, unit "cases") and `max_llm_calls` (default 500, ge 1, unit "calls"), using `_f(...)` like the neighbours; update `backend/tests/unit/test_config*.py` expectations that enumerate the group.

Tests (write first):
- `backend/tests/unit/test_config.py`: the five defaults. `backend/tests/unit/test_pipeline_config.py` (or the file that covers the schema): the two new `Evaluation` fields exist with defaults and bounds.
- `backend/tests/integration/test_experiment_migration.py` (file-backed DB via the `alembic` fixture): head is `0014_experiments`; tables and unique constraints exist (`inspect(engine)`: `uq_evaluation_results_variant_rep_case`, the variant uniques, `UNIQUE(idempotency_key)`); upgrade, downgrade, re-upgrade; `test_migrations.py` drift check stays green; probes: UPDATE of `experiments.manifest`, `manifest_hash`, `dataset_version_id` aborts with `immutable`, UPDATE of `status` succeeds; UPDATE, DELETE and INSERT OR REPLACE on `experiment_variants` and `experiment_events` abort; `test_duplicate_result_insert_violates_unique_key` inserts the same `(experiment_variant_id, repetition, case_id)` twice and expects `IntegrityError`; `on_conflict_do_nothing(index_elements=[...])` on that key inserts once (verify against the pinned SQLAlchemy sqlite dialect first and note the version in the test docstring).
- `backend/tests/unit/test_events.py` or an existing pipeline/chat event test: sequence numbers are gap-free per owner for two models (run events and experiment events).

Steps:
- [ ] Write the tests; run `cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/unit -q -k "config or events"` and see them fail.
- [ ] Implement models, migration, settings, `events.py`, call-site updates.
- [ ] `uv run pytest tests/unit -q`, then in the worktree worker `pytest tests/integration -m integration -k "experiment_migration or migrations or pipeline or chat" -q` (the event appender change touches both).
- [ ] `uv run ruff check . && uv run ruff format --check .`

Done when: migration upgrades, downgrades and re-upgrades on a file DB with no drift; the probes abort or pass as listed; the duplicate insert test is green; run and chat event tests unchanged and green; ruff clean.

---

### Task 2: Contract fixes in the owner modules

Vertical slice: the four small changes of spec section 2.2 (T14, T09, T11), each with its own test, so Tasks 3 and 6 can consume them. Closes: prerequisite of AC1, AC8, AC10, AC17.

Files:
- Modify `backend/app/retrieval/search.py`: `retrieve(..., snapshot_id: str | None = None)`; in `load()` read the `RunSnapshot` when given (409 `snapshot_mismatch` unless kind is `retrieval` and `canonical["index_variant_id"] == variant.id`), else `create_snapshot` as today; delete the `check_search_rate()` call at the top of `retrieve`.
- Modify `backend/app/chat.py` (call `check_search_rate()` immediately before `retrieve(...)`, line about 370) and `backend/app/api/retrieval.py` (immediately before `retrieve(...)`, line about 103). The raw search route already calls it (`:133`).
- Modify `backend/app/api/chunk_preview.py`: `PreviewOut.planned: {summarization_calls, embedding_inputs, text_tokens}` computed in the existing loop over drafts (live chunks only; the tiktoken encoding is the one the preview already uses, falling back to the same default encoding the file imports). Update the response model; `frontend/src/lib/chunk-preview.ts` type gets the optional field only if the file mirrors the model (grep).
- Modify `backend/app/vector_store.py:81` `variant_references`: add `experiments` (count of distinct `experiment_id` in `experiment_variants` for the variant). Update `VariantDetail.references` consumers only if a test enumerates keys.

Tests (write first):
- `backend/tests/integration/test_retrieval_evidence.py` (extend): `retrieve(snapshot_id=...)` with a frozen retrieval snapshot returns `retrieval_snapshot_id == snapshot_id` even after a new default config revision is saved and after `git_revision` is patched; a snapshot of another variant is 409 `snapshot_mismatch`; 40 sequential `retrieve` calls with fake AI do not raise `rate_limited` (limiter no longer inside `retrieve`); the evidence route and chat still return 429 `rate_limited` past `search_rate_per_minute` (existing tests stay green, add one for chat's path if none covers it).
- `backend/tests/integration/test_chunk_preview.py` (extend): `planned.summarization_calls` equals the number of preview chunks with `summarization_required` on the paper fixture partition; `embedding_inputs == chunk_count - skipped`.
- `backend/tests/integration/test_index_variants_api.py` (extend): `references.experiments == 0` then 1 after an `experiment_variants` row exists (insert directly).

Steps:
- [ ] Write the tests; run them in the worktree worker and see them fail.
- [ ] Implement the four changes.
- [ ] `docker compose exec -T worker uv run pytest tests/integration -m integration -k "retrieval or chunk_preview or index_variants or chat" -q`; `uv run pytest tests/unit -q`; ruff.

Done when: the new tests pass, every existing retrieval, chat, chunk-preview and index-variant test is unchanged and green, ruff clean. Record the three owner-module changes for `docs/decisions.md` (Task 9).

---

### Task 3: Ingestion matrix API (dry run and launch)

Vertical slice: planner, routes, caps, budget, reuse. Closes: AC1, AC2, AC3, AC4 (API half), Card Accept 1.

Files:
- Create `backend/app/experiments/__init__.py` (empty) and `backend/app/experiments/matrix.py`: Pydantic `MatrixIn`; `plan_matrix(session, kb_id, body) -> dict` (spec section 8: key via `build_snapshot(kind="ingestion", ...)["index_variant_key"]`, coverage via `IndexVariantDocument` and `IndexVariant.status == "ready"`, in-progress via non-terminal `PipelineRun` plus its snapshot canonical key, planned counts via `chunk_preview(PreviewIn(..., limit=1))` catching only `ApiError` with code `partition_required`, estimate via `estimate_cost`); `launch_matrix(...)` loops new pairs calling `launch_run` with `matrix:<kb>:<key>:<dv>` keys. No class beyond the schemas.
- Create `backend/app/api/ingestion_matrix.py`: `POST /knowledge-bases/{kb_id}/ingestion-matrix` (200 on dry run, 202 on launch); register in `backend/app/main.py:68-85` style.
- Modify `backend/tests/fixtures/` only if a shared fixture helper is needed; the fixture body `experiment_body.json` is created in Task 4.

Tests (write first):
- `backend/tests/unit/test_matrix_plan.py`: reuse decision as a pure function over rows (ready variant covers all selected document versions: `reuse_ready`; partially covered: `new` for the missing pair; non-terminal run only: `reuse_in_progress`); `matrix_too_large` arithmetic; the idempotency key string.
- `backend/tests/integration/test_ingestion_matrix_api.py` (kb_client, fake AI, `sent` fixture capturing enqueued tasks): `test_dry_run_plans_four_and_creates_none` (2 prompts x 2 configs, `planned_runs=4`, each combination has `index_variant_key`, `action`, `planned_multimodal_calls`; `pipeline_runs` count unchanged); `test_launch_reuses_ready_and_is_idempotent` (one combination already ready via the existing index-stage test helpers: 3 runs created, that combination `reuse_ready`; a second launch immediately creates 0 runs and reports `reuse_in_progress`); `test_cost_unknown_needs_ack` (no pricing configured: `estimated_cost_usd` null with a reason, launch 422 `cost_unknown`, 202 with `acknowledge_unknown_cost=true`); `test_budget_exceeded` (pricing set, tiny `cost_ceiling_usd`); `test_matrix_too_large_enqueues_nothing` (9 combinations with the cap 8: 422 and `sent` empty, runs unchanged); `partition_required` gives null planned counts with the reason and an unknown budget; wrong-KB document version is 404; wrong prompt purpose is 422 `prompt_purpose_mismatch`.

Steps:
- [ ] Write the tests and see them fail.
- [ ] Implement `matrix.py` and the route.
- [ ] `uv run pytest tests/unit -q -k matrix`; worker: `pytest tests/integration -m integration -k matrix -q`; ruff.
- [ ] Manual check against the worktree stack with the spec's curl (`jq '.planned_runs,.reused,.estimated_cost_usd'`).

Done when: AC1 to AC4 hold through the API with no OpenAI call and no run created by a dry run; ruff clean.

---

### Task 4: Experiment plan, create and read routes

Vertical slice: expansion, validation, manifest, snapshots, idempotent create, list, detail, results. Closes: AC5, AC6, AC7, AC8, plus the mandatory "dataset new version after create" test.

Files:
- Create `backend/app/experiments/plan.py`: Pydantic body models (`ExperimentIn`, `Variant`, `Matrix` as a discriminated union on `mode`); pure `expand(matrix) -> list[dict]` (spec section 5.1); `validate_and_plan(session, body) -> Plan` (spec section 5.2, steps in order, first failure wins; reads only; reuses `resolve_prompt_version`, `build_snapshot`, `estimate_cost`); `build_manifest(plan) -> dict` (spec section 4, from frozen canonical dicts); `create_experiment(...)` (one `write_with_retry`: validate again under the lock, `create_snapshot` per kind, insert rows, event 1 via `app.events.append_event`, idempotency per spec 5.3). `planned_llm_calls` and the estimate follow spec 6.3.
- Create `backend/app/api/experiments.py`: `POST /experiments?dry_run=` (200 preview, 201 create, `Idempotency-Key` header), `GET /experiments` (`limit/offset`, `status`, `dataset_version_id`), `GET /experiments/{id}` (manifest, variants with per-status result counts from `GROUP BY`, `evaluation_runs` counts, up to 100 failed results `case_id, error_code, error_message, attempt`, `planned`, `cost_so_far` null when any succeeded row lacks cost, budget block), `GET /experiments/{id}/results` (spec section 1: filters `variant_id`, `status`, `case_id`, paged, full row output). Register the router.
- Create `backend/tests/fixtures/experiment_body.json` (the body the ticket's verification curl uses; ids are placeholders filled by a test helper, so keep it as a template with `{{...}}` markers the fixture replaces).

Tests (write first):
- `backend/tests/unit/test_experiment_plan.py`: `expand` one-factor (base first, only the factor differs, a value equal to base is `duplicate_variant`), Cartesian 3x3 gives 9 in deterministic order (run twice and compare, sorted factor names), cap gives `too_many_variants`, empty gives `empty_matrix`, duplicates in explicit mode, labels `v1..`; `derive_status` is added in Task 5, not here.
- `backend/tests/integration/test_experiment_create_api.py` (fixtures: ready variants via the index test helpers or direct inserts of `IndexVariant` rows plus a dataset from T16's API, fake AI): `test_preview_has_denominators_and_no_rows` (200, `planned_results = V x R x C`, nothing inserted); `test_experiment_create_validation` (each 422 code: `source_manifest_mismatch`, `dataset_document_not_in_manifest`, `variant_not_ready`, `prompt_purpose_mismatch` for a judge prompt of purpose `answer`, `too_many_variants`, `too_many_results`, `duplicate_variant`, `pricing_unavailable` with a ceiling and no price, `empty_matrix`); `test_create_idempotent` (same key twice: one `experiments` row, second response 200 with the same id; different body 409 `idempotency_key_conflict`); `test_prompt_edit_after_create` (mandatory: clone the answer prompt, save a new config revision, `manifest_hash` and variant snapshot ids unchanged, the manifest's prompt hashes equal the stored snapshots'; an UPDATE of `manifest` is aborted by the trigger); `test_new_dataset_version_does_not_change_experiment` (mandatory: save version 2 of the dataset, the experiment still points at version 1 with its case list); `test_manifest_has_no_secret` (plant a fake `OPENAI_API_KEY`, assert absence in `manifest` and snapshots); `test_one_variant_experiment_allowed`; `test_include_followups_false_lists_omitted_cases_in_manifest`; list filters and detail shape; results route filters and paging.

Steps:
- [ ] Write the tests and see them fail.
- [ ] Implement `plan.py` then the routes.
- [ ] `uv run pytest tests/unit -q -k experiment`; worker integration `-k experiment_create`; ruff.

Done when: AC5 to AC8 pass; detail and results routes return the documented shapes; the two mandatory freeze tests are green; ruff clean.

---

### Task 5: Run, cancel, retry and SSE routes (no worker yet)

Vertical slice: the state machine around the queue, row creation, status derivation, event stream. Closes: AC9, AC16, the API half of AC13 and AC14.

Files:
- Create `backend/app/experiments/run.py` (start of the module; Task 6 adds the loop): `derive_status(counts, cancelled, budget_hit) -> str` (pure, spec 6.1); `start_experiment(experiment_id, retry_failed) -> tuple[Experiment, int]` (one `write_with_retry`: from `draft` insert all pending rows and `evaluation_runs` with `on_conflict_do_nothing`, set `queued`, events; `queued` re-send; `running` no-op; terminal without retry 409 `already_finished`; retry rules and 409 `still_running` per spec 6.1), `cancel_experiment(experiment_id)` (409 `already_finished` / `not_started`), then `celery_app.send_task("app.run_experiment", args=[id])` outside the transaction; `counts(session, experiment_id)` (`GROUP BY status`, reused by Task 4's detail and Task 6's progress; move the Task 4 query here if it was written inline, no second copy).
- Modify `backend/app/api/experiments.py`: `POST /experiments/{id}/run` (202 or 200), `POST /experiments/{id}/cancel` (202), `GET /experiments/{id}/events` as the four-line route of `app/api/runs.py:191-208` using `tail_events` unchanged (an `existing_experiment` dependency for a 404 before headers; terminal set = the six end statuses; `Header(ge=0)` for `Last-Event-ID`).
- Modify `backend/app/worker.py`: register `app.run_experiment` calling `run_experiment_task(experiment_id)` (stub imported from `run.py`; Task 6 fills it). Keep the Celery config unchanged.

Tests (write first):
- `backend/tests/unit/test_experiment_status.py`: `derive_status` truth table (all succeeded; some failed; cancel wins over failed; budget; leftover pending without cancel or budget is `failed`).
- `backend/tests/integration/test_experiment_run_api.py` (`sent` fixture, task stubbed to no-op): `test_run_creates_all_pending_rows` (202; row count = V x R x C before any work; detail shows `planned`; AC9); double click on Run enqueues once and rows once (second call 200); `already_finished` 409 on a terminal experiment; `still_running` 409; cancel 202 on queued, 409 on draft (`not_started`) and on terminal; retry from `completed_with_failures` flips only `failed|cancelled` rows to `pending`, status `queued`, enqueues.
- `backend/tests/integration/test_experiment_sse.py` (pattern of `test_pipeline_sse.py`): append 20 events with the generic appender, read 12, reconnect with `Last-Event-ID: 12`, receive 13 to 20 exactly once and the stream ends after the terminal status; first connect replays from 1; a `draft` experiment keeps the stream open (use a short read). Step 1 of the task verifies that the pinned FastAPI `EventSourceResponse` sends keep-alive pings (read its source or probe an idle stream for 20 s in the test); if it does not, make the smallest fix inside `tail_events` so all three streams benefit and extend `test_pipeline_sse.py` accordingly.

Steps:
- [ ] Write the tests and see them fail.
- [ ] Implement `run.py` start, cancel, counts; routes; worker registration.
- [ ] `uv run pytest tests/unit -q -k "experiment"`; worker integration `-k "experiment_run or experiment_sse"`; ruff.

Done when: AC9 and AC16 pass; cancel and retry state transitions are exact; no worker logic exists yet; ruff clean.

---

### Task 6: Worker task loop (execution, history, budget, cancel, retries)

Vertical slice: the real execution through the real queue. Closes: AC10, AC11, AC12, AC13, AC14, AC15, AC17, Card Accept 2, Card Accept 3 (worker input), failure recovery test.

Files:
- Modify `backend/app/experiments/run.py`: `run_experiment_task(experiment_id)` (sync Celery body calling `asyncio.run(run_loop(...))`); claim and reclaim (spec 6.2 steps 1-2); load persisted inputs only (manifest, `RunSnapshot.canonical`, `IndexVariant`, `EvaluationCase`); chains and the `asyncio.Semaphore(case_concurrency)` dispatcher with the cancel and budget checks before each unit (spec 6.2 step 4, 6.3); `execute_row(...)` (claim row, `history` per spec 6.4 with `bound_history` and `generation.history_messages`, `retrieve(..., snapshot_id=...)`, `generate_answer` or `ABSTAIN_TEXT`, `parse_citations`, `message_cost`, guarded UPDATE with attempts JSON, `case_completed` and `progress` events in the same transaction; error mapping to `error_code` incl. `index_unavailable`, `parent_failed`, `case_timeout`, `row_failed`); finish transaction (derive status, cancel pending rows only after a cancel, `evaluation_runs` statuses, terminal events). Inline helpers stay inline unless used twice.
- Modify `backend/app/worker.py`: the task body only.

Tests (write first; fake AI only; counting wrapper around `app.ai.chat_model`/`generate_answer` via monkeypatch for call counts, `FAIL_MARKER` questions for injected failures):
- `backend/tests/unit/test_experiment_history.py`: `build_history` (pure function if extracted because two call sites need it, otherwise test through `execute_row` helpers): chain of three, bound to `history_messages`, parent failed returns the sentinel; first row has no history.
- `backend/tests/integration/test_experiment_run.py`: `test_full_run_two_variants_two_reps` (2 variants x 2 reps x fixture dataset: counts, every variant and repetition saw the identical ordered case-id list, `conversations` and `messages` row counts unchanged, `retrieval_runs` written with null `message_id`, `trace_ref` prompt hashes equal the manifest's, experiment `completed`); `test_followup_history_and_parent_failed` (AC11); `test_failures_do_not_count_as_succeeded` (3 injected failures: `completed_with_failures`, `error_code` and message present, none counted succeeded; AC12); `test_retry_failed_only` (AC13: only 3 rows call the fakes, successes keep `attempt=1` and `finished_at`, failed rows have `attempt=2` and two entries in `attempts`, row count unchanged); `test_cancel_mid_run_then_retry` (a gate in the fake holds rows; cancel; no new row starts; in-flight finishes; pending rows `cancelled`; status `cancelled`; retry finishes only the remaining rows; AC14); `test_budget_stop_leaves_pending` (`max_llm_calls` small: `budget_stopped`, remaining rows `pending`, a `budget_stopped` event; AC15); `test_missing_collection_fails_only_that_variant` (delete one variant's Chroma collection: its rows `index_unavailable`, other variant succeeds; another experiment's published variant still answers a raw search; AC17); `test_old_variant_queryable_after_new_ingestion` (mandatory, shared with T11: launch a new ingestion for the same KB through `launch_run` with the stage fakes, the old variant is untouched and still returns evidence); `test_worker_input_ignores_current_settings` (mandatory: after create, edit the answer prompt, save a config revision and flip the default profile; the run's `retrieval_runs.retrieval_snapshot_id` equals the variant's stored retrieval snapshot id, the rendered answer prompt hash equals the manifest's, and a grep-guard asserts `experiments/run.py` contains no `latest_default_version` or `resolve_effective`); `test_task_redelivery_reclaims_stale_row` (failure recovery: raise inside the loop after two rows via a patched fake, call the task again with a `started_at` older than the case timeout on the stranded `running` row; no duplicate rows, the stale row is reclaimed with a `worker_lost` attempt; also assert a redelivery after cancel or completion returns without work).
- `backend/tests/integration/test_experiment_queue.py` (real Redis and a running Celery worker in the compose stack, `APP_ENV=test RAG_FAKE_AI=1`): create, run through the API, poll the detail route until `completed`; DoD "a run with the mocked provider completes end to end through the real Redis queue and worker".

Steps:
- [ ] Write the tests and see them fail.
- [ ] Implement the loop and `execute_row`; keep every external call outside transactions.
- [ ] `uv run pytest tests/unit -q`; worker `pytest tests/integration -m integration -k "experiment" -q`; ruff.
- [ ] Manual: spec verification curls against the worktree stack (`/run`, `curl -N .../events`, `Last-Event-ID: 5`, cancel, retry, the `group by ... having count(*)>1` query empty).

Done when: AC10 to AC15 and AC17 pass with no OpenAI call; the mandatory tests and the redelivery test are green; the queue test completes through real Redis; ruff clean. If any run needs more than the case timeout, fix the cause, do not raise the timeout.

---

### Task 7: Frontend foundation, list page and ingestion-matrix panel

Vertical slice: `/experiments` with both tabs against the real API. Closes: AC1, AC2, AC3 (UI half), AC4 (UI half), the "execution history" part of the card.

Files:
- Modify `frontend/src/lib/nav.ts`: `Experiments` `enabled: true` (nothing else); keep `nav.test.ts` green.
- Create `frontend/src/lib/experiments.ts`: types (`Experiment`, `ExperimentDetail`, `ResultRow`, `MatrixPlan`, `Combination`, `PlanPreview`), `experimentKeys`, fetchers on `apiFetch` (`listExperiments`, `getExperiment`, `matrixPlan`, `launchMatrix`, and the Task 8 ones as stubs only if they are used by this task's tests, otherwise add them in Task 8), `experimentStatus(status)` mapping the eight statuses to the existing `StatusBadge` states (`queued`/`draft` pending, `running`, `completed`, `completed_with_failures` retrying (warning), `cancelled`, `budget_stopped` retrying (warning), `failed`) with real labels, `formatCost(null) === "unavailable"`. Vitest `experiments.test.ts` for the mapping and `formatCost` only.
- Modify `frontend/src/components/status-badge.tsx` only if a label override is not enough (prefer the existing `label` prop; no new variant).
- Create `frontend/src/app/experiments/page.tsx` (client; `Tabs`: Experiments, Ingestion variants; tab in the URL `?tab=`), `experiments-table.tsx` (list, filters status and dataset version, `Pager`, skeleton, empty state with "New experiment" as the next action, error state with correlation id and retry), `matrix-panel.tsx` (selected KB from `useSelectedKb`; document versions, search-text prompt versions and chunk configs as multi-selects fed by the existing prompt and config APIs (grep `lib/prompts.ts`, `lib/config.ts` for the selectors the run-setup wizard uses and reuse them); "Preview plan" -> dry run; plan table and totals; Launch disabled in flight; `cost_unknown` confirmation checkbox; success routes to the Pipeline Explorer runs).
- SVG elements to match (exact): page title `text` 20 bold `#f1f5f9` over subtitle 11 `#a3b3c7` and breadcrumb 10 `#8193a8` (`PageHeader`); metric tiles `rect` 134x57 rx6 fill `#1d2939` stroke `#344153`, label 10 `#9aaec2`, value 21 bold `#f1f5f9` (`MetricCard`: Planned runs, Reused, In progress, Estimated cost with "unavailable"); panel `rect` rx6 fill `#182231` stroke `#344153` with a 12 bold `#e2e8f0` title around the combinations table; table rows `rect` rx3 fill `#222f40` with key text 9 `#7dd3fc` for the badge column (`new` cyan-outlined, `reuse_ready` the done tile style `#163c33`/`#347b64` with mark "✓" `#6ee7b7`, `reuse_in_progress` the running tile style `#173a53`/`#38bdf8` with mark "◉" `#7dd3fc`) and value text 9 `#cbd5e1`. Mark glyphs must never be the only signal: the badge carries its text.

Tests:
- Playwright UI project specs with route mocks (no stack), `frontend/e2e/ui/experiments-list.spec.ts`: list loading skeleton, empty state, error state with retry; matrix preview shows four combinations and badges, "unavailable" (never "0") when the estimate is null, Launch disabled while the request is pending, `cost_unknown` flow sends `acknowledge_unknown_cost`; `noHorizontalOverflow` at the project's viewport (desktop, tablet, mobile projects run it automatically).
- `cd frontend && npm run lint && npm run typecheck && npx vitest run`.

Steps:
- [ ] Write the Vitest and UI specs and see them fail.
- [ ] Implement lib, components, pages; flip the nav flag.
- [ ] Lint, typecheck, vitest, then `npx playwright test --project=desktop --project=tablet --project=mobile -g experiments`.
- [ ] Compare against `docs/mockups/pipeline-original.svg` in a browser at 1440 and 390 and record the check in the final notes.

Done when: the Experiments nav item opens the page; both tabs work against the real API; AC1 to AC4 are visible and testable in the UI; 390 and 1024 have no horizontal page overflow; lint and typecheck clean.

---

### Task 8: Frontend builder, progress page and results

Vertical slice: `/experiments/new` and `/experiments/[id]` with live stream. Closes: AC18, AC19, AC20, per-question results and execution history in the UI, the builder half of Card Accept 2.

Files:
- Extend `frontend/src/lib/experiments.ts`: `previewExperiment`, `createExperiment` (sends `Idempotency-Key` created once per page load with `crypto.randomUUID()`), `runExperiment`, `cancelExperiment`, `getResults`, `useExperimentStream(id, active, setLive)` (the structure of `useRunStream`, `src/lib/runs.ts:121-162`: native `EventSource`, jittered reopen when `readyState === EventSource.CLOSED`, `setQueryData` on `progress`, `invalidateQueries` on `experiment_status`, `case_completed` and `completed`, `setLive(false)` on error). Vitest for the pure reducer that applies a `progress` payload to the cached detail and for the jittered delay if it is a new function (reuse `nextDelay` from `runs.ts` instead; do not copy it).
- Create `frontend/src/app/experiments/new/page.tsx` plus `dataset-step.tsx`, `variants-step.tsx`, `settings-step.tsx`, `plan-step.tsx`: `Stepper` with four phases (Dataset, Variants, Settings, Plan); the Variants phase holds the mode switch (explicit, one factor, cartesian), the base variant form, the factors editor and the expanded list; defaults for concurrency, `max_llm_calls` and ceiling come from the default profile's evaluation group; Create is enabled only after a successful preview of the current inputs and disabled while any request is in flight (AC18); 422 codes are shown with their messages and the failing variant.
- Create `frontend/src/app/experiments/[experimentId]/page.tsx` plus `progress-tab.tsx`, `results-tab.tsx`, `result-detail.tsx`, `manifest-tab.tsx`: header with the status pill and actions Run, Cancel (`ConfirmDialog`), Retry failed (only when `failed` rows exist or the status allows `retry_failed`); progress counts always from the API; the bar label reads "412 of 480 succeeded" with real counts and no percentage; a "Reconnecting" badge while the stream is down; `StatusAnnouncer` announces status changes; `SplitPane` table | detail at >= 1280, tabs and a drawer below, stacked below 768.
- SVG elements to match (exact): status pill `rect` 98x24 rx5 fill `#173e36` with `text` 10 `#6ee7b7` "● Processing" geometry for the running state; the other states keep the same geometry with the `StatusBadge` colours; metric cards `rect` 134x57 rx6 fill `#1d2939` stroke `#344153` with 10 px gaps (Planned, Succeeded, Failed, Running, Pending, Cancelled, LLM calls, Cost); variant tiles `rect` 88x48 rx5 (done `#163c33`/`#347b64` mark "✓" `#6ee7b7`; running `#173a53`/`#38bdf8` mark "◉" `#7dd3fc`; waiting `#202b3a`/`#344153` mark "○" `#64748b`; label 10 `#dbe5ef`) used both as builder phases (`Stepper`) and as one tile per variant on the progress tab; panel `rect` rx6 `#182231` stroke `#344153` with title 12 bold `#e2e8f0` for the plan, results and manifest panels; results table rows `rect` rx3 `#222f40`, key text 9 `#7dd3fc`, value text 9 `#cbd5e1`; the result detail and manifest bodies sit in `rect` rx4 `#101722` with mono 10 text, keys `#86efac`, punctuation `#cbd5e1` (`JsonViewer`).

Tests:
- Vitest: the progress reducer and `experimentStatus` additions.
- Playwright UI specs with route mocks and a fake `EventSource` stream (`frontend/e2e/ui/experiments-builder.spec.ts`, `experiments-progress.spec.ts`): builder cannot Create before a successful plan; the plan shows variants, repetitions, planned results, planned LLM calls and cost or "unavailable"; a double click on Create sends one request; progress shows counts and the bar label from mocked API data, a reconnecting badge when the stream request is aborted, Cancel asks for confirmation, Retry failed only with failures; the Results tab filters by variant and status and opens the detail with history, citations and attempts; `noHorizontalOverflow` at 1440, 1024 and 390 (AC20).

Steps:
- [ ] Write the Vitest and UI specs and see them fail.
- [ ] Implement lib additions and the three pages.
- [ ] Lint, typecheck, vitest, UI projects.
- [ ] Compare against the SVG at 1440 and 390 and record the check.

Done when: AC18 to AC20 hold in the mocked UI specs; the pages use only real API data (no static mock in the app code); lint and typecheck clean.

---

### Task 9: Documentation, Playwright stack spec and final verification

Vertical slice: docs, real-stack e2e, the verification run. Closes: DoD docs, AC16 to AC20 on the real stack, Card Accept 1 to 3 end to end.

Files:
- Create `docs/experiments.md`: matrix modes (explicit, one-factor, Cartesian) with an example, the status machine diagram of spec 6.1, budget semantics (call and cost counting, overshoot bound, estimate basis, `cost_unknown`), what is persisted raw per row, the manifest contents, retry and cancel semantics, how to read the SSE stream, the HTTP routes and 422 codes, and a "Live run: Blocked (D11)" note.
- Modify `docs/decisions.md`: a "T17: experiments" section: the SSE decision (the shared `tail_events` is reused unchanged; appenders unified into `app/events.py`, why), the three owner-module changes (T14 `snapshot_id` and limiter move, T09 `planned` counts, T11 `variant_references`), `question_sent` plus `history_sent`, `query_rewrite_prompt_version_id`, the extra `GET /experiments/{id}/results`, no outbox (Run re-sends), the guarded UPDATE instead of the finish-time upsert, `created_at` on events.
- Modify `docs/limitations.md`: hosted-model nondeterminism; single worker write path; lost enqueue recovered by pressing Run again; budget overshoot bound; estimates exclude image tokens and the judge; cost so far sums succeeded rows only; failed matrix runs keep their idempotency key; trace hashes are prompt-version hashes, not rendered-text hashes; the experiment path is not rate limited by `search_rate_per_minute`; real worker-kill test and live run are T19 and Blocked.
- Modify `docs/implementation-plan.md` contracts table only if a contract name changed (`variant_references` row now lists `experiments`; the `retrieve()` row notes `snapshot_id`).
- Create `frontend/e2e/stack-experiments/experiments.spec.ts` and add projects `stack-experiments`, `stack-experiments-tablet`, `stack-experiments-mobile` to `frontend/playwright.config.ts` (same shape as the `stack-datasets*` projects, lines about 249-266). The ticket names `frontend/e2e/experiments.spec.ts`; the repo's convention puts stack specs in `stack-<name>/`, so the file lives there (my call, recorded in the decisions entry). The spec runs on `APP_ENV=test RAG_FAKE_AI=1`, creates its own uniquely named dataset, ready variants and experiments through the API (no OpenAI call), and covers: matrix preview then launch and the second launch creating none; builder to run to live progress; cancel with confirmation; retry failed; reload mid-run restores state; results tab drill-down; no horizontal page overflow at 1440, 1024 and 390.

Steps:
- [ ] Write the stack spec and see it fail against the stack.
- [ ] Write the docs.
- [ ] Full verification in the worktree stack (own compose project, `API_PORT=8100 WEB_PORT=3200`, never `-p openrag`, never the owner's volumes): ruff check and format, `uv run pytest tests/unit -q`, `docker compose exec -T worker uv run pytest tests/integration -m integration -q`, `npm run lint && npm run typecheck && npx vitest run`, UI projects, then the three `stack-experiments*` projects with `--workers=1`; run the ticket's verification curls and `sqlite3 ... having count(*)>1` (empty).
- [ ] Self-review against the spec's acceptance map (section 10): every row has a green test; record the commands and results in the final notes; anything not run is reported as not run.

Done when: all of the above pass; docs updated; AGENTS.md section 7 (definition of done) is satisfied; the live run is reported Blocked, not simulated.

---

## Self-review against the ticket and the card

- Card words: variants over prompt versions (query rewrite, answer, search-text through the matrix), chunking strategies (matrix configs), models and pipeline configurations (retrieval and generation config versions), knowledge base index versions (explicit `index_variant_id`): Tasks 3 and 4. Defined through the UI: Tasks 7 and 8. Same corpus and dataset version: the `source_manifest_mismatch` and dataset checks plus the frozen version, Task 4. Batch execution, progress, cancellation, retries: Tasks 5 and 6, UI Task 8. Execution history and per-question results: list page (Task 7), Results tab and attempts (Task 8), `GET .../results` (Task 4). Persisted manifest with resolved configs, prompt versions, dataset version, index versions, model ids and methodology: spec section 4, Task 4. Mutable settings cannot reach history: triggers (Task 1), frozen snapshots (Task 4), worker reads only persisted data (Task 6).
- Nothing added that was not asked: no export, metrics, judge call, comparison, scheduler, cloning, deleting, pause (spec section 11). Extras kept are the ones the card forces: the results route and the `history_sent` column.
- Ticket ACs: 1-4 Task 3 (+7), 5-8 Task 4, 9 Task 5, 10-15 and 17 Task 6, 16 Task 5, 18-20 Tasks 7-9.
