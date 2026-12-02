# T17 design: Experiment Studio, ingestion matrix and batch evaluation execution

Card (verbatim, source of truth): "Implement experiments comparing multiple prompt versions, chunking strategies, models, pipeline configurations, and knowledge base index versions. Allow users to define experiment variants through the UI and execute them against the same document corpus and evaluation dataset version. Support batch execution, progress reporting, cancellation, retries, execution history, and per-question results. Persist complete experiment manifests, resolved configurations, prompt versions, dataset versions, index versions, model identifiers, and evaluation methodology. Prevent mutable settings from affecting historical experiment records."

Card Accept (binding): (1) Ingestion matrix dry run and launch plan runs with index_variant_key reuse, run cap and unknown-cost handling, via the API and the Experiments UI. (2) An experiment over a dataset version and its variants runs in the worker with fake AI: V x R x C pending rows, live SSE progress, cancel, retry of failed rows only, budget stop. (3) Manifest and snapshots freeze at create: prompt or config edits afterwards change neither the manifest hash nor the worker input.

Ticket: `docs/tickets/T17-experiment-studio.md` (AC1..AC20). The "Cross-ticket contracts" table of `docs/implementation-plan.md` wins over the ticket; D15, D16, D20, D22 apply. Format model: `2026-12-01-t16-evaluation-datasets-design.md`.

## 1. What is built

Backend: migration `0014_experiments` (five tables, immutability triggers), `app/experiments/` (functions only): `plan.py` (matrix expansion, validation, manifest, create), `matrix.py` (ingestion matrix dry run and launch), `run.py` (start, cancel, retry, status derivation, the Celery task loop, one-row execution), routes `app/api/experiments.py` and `app/api/ingestion_matrix.py`, one Celery task `app.run_experiment` in `app/worker.py`, a generic `append_event` in `app/events.py`. Small fixes in owner modules (section 2.2). Frontend: `/experiments` (two tabs: Experiments, Ingestion variants), `/experiments/new` (four-phase builder), `/experiments/[id]` (tabs Progress, Results, Manifest), nav flip, Playwright specs, `docs/experiments.md`.

Not built (ticket Out of scope): metric formulas, evidence matching, judge execution, human review, leaderboard, comparison UI, exports, raw-text baseline (T18); the worker-kill test and live smoke (T19). The judge snapshot is frozen and its planned call count is shown, but no judge call runs here.

### My calls on scope and shape

- my call: one extra read route, `GET /experiments/{id}/results` (paged, filters `variant_id`, `status`, `case_id`) - why: the card requires per-question results and execution history in the UI; the ticket's detail route returns only 100 failed rows, and spec section 20 already lists this route (D20 removed only `/runs`). `GET /experiments/{id}/export` stays out (T18).
- my call: no `GET /experiments/{id}/runs`; `evaluation_runs` counts are inside `GET /experiments/{id}` (D20, ticket).
- my call: `experiment_events` names its timestamp column `created_at`, not `timestamp` - why: the shared `tail_events` helper (`app/api/sse.py:8`) reads `row.sequence`, `row.event_type`, `row.payload`, `row.created_at`; a second name would force a fork.
- my call: variant field `query_rewrite_prompt_version_id` (a string) replaces the ticket's `retrieval_prompt_version_ids` - why: a retrieval snapshot pins exactly one prompt purpose (`KIND_PROMPTS["retrieval"] == ("query_rewrite",)`, `app/snapshots.py:44-49`), and T15 uses the same key in `request_options` (`app/chat.py:176-179`). Nullable: null means the config's own selector.
- my call: `evaluation_results` gets one extra column `history_sent` (JSON list of `{role, content}`), and `question_sent` stays the exact question text - why: retrieval and generation take the history as a separate argument (`retrieve(history=)`, `generate_answer(history=)`); gluing it into the question would send something different from what is recorded. AC11 ("`question_sent` includes bounded history") is met by the pair; the test asserts both columns and that the child's history is the parent's question and answer. Flagged in the report as a wording difference.
- my call: no experiment outbox table - why: the ticket lists none, and the task is idempotent (it claims by status). `POST /run` on a `queued` experiment re-sends the task (a second delivery fails the claim and returns), so a lost message is recovered by clicking Run again. Limitation recorded; no reconciler pass.
- my call: result rows are inserted at Run with `INSERT ... ON CONFLICT DO NOTHING` (`sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_nothing(index_elements=[...])`), and finishing a row is a guarded `UPDATE ... WHERE id=? AND status='running' AND attempt=?` - why: AC9 needs the pending rows to exist before work, so the ticket's finish-time upsert has nothing to upsert; the guard gives the same "a succeeded row is never rewritten" rule with less SQL. The `on_conflict_do_nothing` call is verified against the pinned SQLAlchemy in Task 1.
- my call: generated variant labels are `v1..vN` in expansion order; the factor values live in `factors` JSON - why: ids make unreadable labels, the UI renders `factors` as chips. Explicit mode takes the user's labels.
- my call: `one_factor` yields the base first, then one variant per listed value; a value equal to the base's, or repeated, is `duplicate_variant` - why: the ticket says "base plus values", and silently dropping a duplicate would change the plan the user typed. `cartesian` takes factors in sorted field-name order and values in listed order, so the expansion is deterministic.
- my call: allowed factor fields are exactly the variant fields (`index_variant_id`, `retrieval_config_version_id`, `query_rewrite_prompt_version_id`, `answer_prompt_version_id`, `generation_config_version_id`); anything else is 422 `validation_error` - why: "models" and "pipeline configurations" vary through the retrieval and generation config versions (Configuration screen); no free-form overrides keeps the manifest small and the diff readable.
- my call: the Run request is the only "retry" entry (`retry_failed: true`); there is no per-row retry route - why: ticket, and AC13 asks for failed rows as a set.
- my call: cancel on a `draft` is 409 `not_started` - why: the ticket only names terminal; a draft has nothing to stop.
- my call: the UI builder lists the selected knowledge base's ready variants only; the API accepts variants of other knowledge bases when `source_manifest_hash` is equal - why: the KB selector is global (top left) and a cross-KB picker is a second selection model; the manifest check already protects correctness.
- my call: Evaluation config group gains `case_concurrency` (default 2, ge 1) and `max_llm_calls` (default 500, ge 1); the existing `budget` (spend cap) is the default for `cost_ceiling_usd` - why: ticket ("add the key to T06's schema, not a second store"). The existing `Evaluation.concurrency` is the judge's parallelism and stays.
- my call: costs are in the pricing currency the snapshots carry; the field names keep `_usd` as in the ticket and the manifest records `currency` - why: the contract names are fixed; default pricing currency is USD (`pipeline_config.py:331`).
- my call: the cost estimate is an upper-bound planning figure with a stated basis (section 6.3), shown as "estimate", never as a result.

## 2. Verified facts and contracts (read from the code on 2026-12-01)

### 2.1 Reused as is (file:line)

| Contract | Where | Use here |
|---|---|---|
| Migration head | `backend/migrations/versions/0013_evaluation_datasets.py:9-10` (`revision = "0013_evaluation_datasets"`) | T17 is `0014_experiments`, `down_revision = "0013_evaluation_datasets"`; trigger loop shape from `0013` and `0004_config.py:77-100` |
| `create_snapshot(session, **inputs)`, `build_snapshot(...)` | `app/snapshots.py:261`, `:119` | Kinds `retrieval` (needs `index_variant_id`), `generation`, `judge`; deduped by `UNIQUE(kind, hash)`; `build_snapshot` returns `(canonical, hash)` and, for kind `ingestion`, `canonical["index_variant_key"]` (`:244-250`), which is how the matrix computes keys without creating anything |
| Canonical hashing | `app/canonical.py:5` `canonical_json`, `:10` `canonical_hash` | `manifest_hash = canonical_hash(manifest)`; the matrix idempotency key and `source_manifest_hash` use the same |
| `index_variant_key(...)` | `app/pipeline_config.py:473` | Only through `build_snapshot`; never recomputed |
| Pricing | `app/pipeline_config.py:331` (`Pricing`), `:499` `estimate_cost` (None when the model has no price, never 0) | Plan estimate; per-row cost via `message_cost` (`app/retrieval/generate.py:51`) |
| Evaluation config group | `app/pipeline_config.py:307-323` (`judge_model`, `prompt_version_id`, `rubric`, `judge_include_images`, `concurrency`, `budget`) | Judge snapshot is built from it; two keys added (section 1) |
| `launch_run(**inputs) -> (run, created)` | `app/ingestion/pipeline.py:300`; `create_run` `:176` (idempotency key, `run_in_progress` 409, outbox row) | One call per (combination, document version) |
| Task shape | `app/worker.py:62` `app.run_pipeline`; `run_pipeline_task` `app/ingestion/pipeline.py:639`; Celery conf `app/worker.py:11-34` (`acks_late`, `reject_on_worker_lost`, prefetch 1, `task_time_limit=pipeline_max_run_s`, visibility timeout above it) | New task `app.run_experiment` next to it; no canvas |
| SSE replay | `app/api/sse.py:8` `tail_events(read_status, read_events, terminal, after, poll_s)`, already used by `app/api/runs.py:198` and `app/api/conversations.py:286` | Experiments call it unchanged: the "parameterise, do not fork" requirement is already met by T07/T15 (decision recorded in Task 9) |
| Event appenders | `app/ingestion/pipeline.py:103` `append_event` (runs), `app/chat.py:46` `append_event` (messages) | Two near-identical copies exist; a third would be duplication, so Task 1 replaces both with one generic `app/events.py:append_event` (section 5.3) |
| `index_variants` | `app/models.py:539` (`index_variant_key`, `source_manifest`, `source_manifest_hash` = `canonical_hash(sorted(checksums))` at `app/ingestion/index.py:547`, `ingestion_snapshot_id`, `status`, `collection_name`, `embedding_model`) and `IndexVariantDocument` `:588` (`variant_id, document_version_id, run_id, removed_at`) | Ready check, coverage check, manifest equality |
| `retrieve(...)` | `app/retrieval/search.py:344` | See 2.2: signature differs from what the ticket assumes |
| `generate_answer(*, generation_snapshot, question, history, evidence, on_delta)` | `app/retrieval/generate.py:89` | Matches the ticket (evidence in, `Generated{text, usage, model, ttft_ms, generation_ms}` out, no message rows) |
| Citations | `parse_citations(text, source_ids)` `app/retrieval/generate.py:31` -> `(valid {id: spans}, warnings [{source_id, code, marker_spans}])` | `citations` JSON = `{valid, invalid}` over the selected source ids. The page/box resolution inside `chat.run_generation` (`app/chat.py:416-470`) is chat-only and is not reused: T18 matches evidence by source ids and chunk ids, so raw ids are what must be stored |
| Abstention | `ABSTAIN_TEXT` `app/chat.py:35`; no sources -> no generation call (`:402-411`) | Same rule: a row with no selected source stores `answer = ABSTAIN_TEXT`, 0 generation calls (import the constant) |
| Fake AI | `app/ai.py:37` `FakeChatModel` (model ids `fake-`; a `FAIL_MARKER` in the prompt raises a provider error), `:125` `chat_model`, `:133` `FakeEmbeddings`, `:139` `embedding_model`; `RAG_FAKE_AI` refused outside `APP_ENV=test` (D18) | Every test here runs on it; injected failures use the existing marker in a case question |
| Chroma access | `app/vector_store.py:67` `live_store(variant)` (404 `collection_not_found` when the collection is gone), `:45` `chroma_store` | Reached only through `retrieve`; the row maps `collection_not_found`, `variant_purged`, `variant_not_ready` to `index_unavailable` |
| Dataset tables | `app/models.py:845` `DatasetVersion` (`source_manifest` entries carry `document_sha256`), `:876` `EvaluationCase` (`case_id`, `position`, `question`, `parent_case_id`, `evidence_anchors[].document_sha256`) | Case list = `evaluation_cases` of the version ordered by `position`; immutable by trigger (T16) |
| Errors, writes | `ApiError` `app/errors.py:26`; `write_with_retry` `app/db.py:80`; `session_scope`, `get_session` | Everything |
| Settings | `app/config.py:25-60` (T16 added `dataset_max_cases`) | Six new keys (section 7) |
| Pagination | `Page[T]` with `limit/offset` (`app/api/prompts.py:154`) | Lists |

### 2.2 Contracts that differ from what the ticket assumes (smallest fix in the owner)

1. **`retrieve()` builds its own snapshot at call time** (`app/retrieval/search.py:358-380`: `create_snapshot(kind="retrieval", config_version_id=config_version_id or latest_default_version(...).id, ...)`). The ticket says the worker uses the variant's frozen retrieval snapshot. Rebuilding is not a freeze: the canonical dict contains `git_revision`, `dependencies` and `db_migration_head`, so a deploy between create and run yields a different hash and a different `retrieval_snapshot_id` on the stored `retrieval_runs` row; and with no `config_version_id` it reads the current default profile. Fix (T14 module, its tests stay green): `retrieve(..., snapshot_id: str | None = None)`; when given, `load()` reads that `RunSnapshot` instead of calling `create_snapshot`, and refuses (409 `snapshot_mismatch`) if its kind is not `retrieval` or its `index_variant_id` is not the variant. Chat and the evidence route keep passing config and prompt ids.
2. **`retrieve()` starts with `check_search_rate()`** (`search.py:360`; `search_rate_per_minute = 30`, per process, `app/config.py:41`). A batch of hundreds of rows would fail with 429 `rate_limited` after the first 30. The limiter protects interactive paid calls. Fix (T14): remove the call from `retrieve` and call it in its two callers (`app/chat.py` just before `retrieve`, `app/api/retrieval.py:103` just before `retrieve`); the raw search route already calls it itself (`app/api/retrieval.py:133`). The experiment bounds its own spend with `max_llm_calls`, `cost_ceiling_usd` and `case_concurrency`.
3. **T09 chunk preview has no planned call count.** `PreviewOut` (`app/api/chunk_preview.py:67`) pages the chunks and carries `chunk_count`, `skipped`, `modality_counts`; the number of chunks that need a multimodal call exists only inside the loop as `summarization_required` (`:158-162`). Fix (T09): add `planned: {summarization_calls, embedding_inputs, text_tokens}` to `PreviewOut`, computed in the existing loop (`summarization_calls` = live chunks with `required`, `embedding_inputs` = live chunk count, `text_tokens` = tiktoken count of their original text with the encoding the preview already loads). The matrix calls `chunk_preview(PreviewIn(document_version_id, config_version_id, limit=1))` in-process (it is a plain function) and maps its 409 `partition_required` (D16) to `planned_* = null`.
4. **`variant_references` has no experiments** (`app/vector_store.py:81-100`; the contract table says T15 and T17 extend it). Fix (T11 module): add `experiments`, the count of distinct experiments with an `experiment_variants` row on the variant. Informational, like `conversations`.
5. **`retrieve()` persists a `retrieval_runs` row per call** (`message_id` nullable, `search.py:469-495`), so evaluation traffic writes `retrieval_runs` (which T18 trace links need) but never `conversations` or `messages`. That is what AC10 forbids; no change.
6. **`evaluation_results.trace_ref` rendered-prompt hashes**: `generate_answer` returns no rendered prompt. The hash recorded is the prompt version's `hash` from the frozen snapshots (`canonical["prompts"][purpose]["hash"]`), not of the rendered text. Named in `docs/experiments.md`.

No other contract is missing: `Generated.usage`, `EvidenceResponse.candidates/sources/rewrite/metrics/retrieval_snapshot_id` and `message_cost` are as the ticket needs.

## 3. Data model

Migration `0014_experiments.py` (`down_revision = "0013_evaluation_datasets"`, `op.f` names, no batch mode, triggers created last and dropped first). Models in `app/models.py` next to the dataset models. UUID4 string ids, UTC timestamps (`UTCDateTime`), JSON columns, as everywhere.

- `experiments`: ticket columns exactly (`id, name, dataset_version_id FK RESTRICT, manifest JSON, manifest_hash, source_manifest_hash, status, repetitions, case_concurrency, include_followups, cost_ceiling_usd (String, decimal text) NULL, max_llm_calls, cancel_requested, idempotency_key UNIQUE NULL, created_at, started_at, finished_at, error JSON NULL`). CHECK on `status` (eight values), `repetitions BETWEEN 1 AND 5`, `case_concurrency >= 1`, `max_llm_calls >= 1`. Index on `(status, created_at)` and `dataset_version_id`.
- `experiment_variants`: ticket columns; FKs to `index_variants` and `run_snapshots` are RESTRICT; the three snapshot ids are FKs; `UNIQUE(experiment_id, label)`, `UNIQUE(experiment_id, index_variant_id, retrieval_snapshot_id, generation_snapshot_id)`; `factors` JSON.
- `evaluation_runs`: `id, experiment_id FK, experiment_variant_id FK, repetition, status, started_at, finished_at`, `UNIQUE(experiment_variant_id, repetition)`. Status is derived (`pending|running|completed|completed_with_failures|cancelled`) and written when the loop ends a group; counts always come from the rows.
- `evaluation_results`: ticket columns plus `history_sent` JSON (section 1). `cost_usd` is decimal text. `status` CHECK (`pending|running|succeeded|failed|cancelled`). `UNIQUE(experiment_variant_id, repetition, case_id)` (`uq_evaluation_results_variant_rep_case`). Index `(experiment_id, status)`.
- `experiment_events`: `experiment_id FK CASCADE-less RESTRICT, sequence, event_type, payload JSON, created_at`, PK `(experiment_id, sequence)`.

### Triggers (the "mutable settings never reach history" rule)

- `experiment_variants`: no UPDATE, no DELETE, no INSERT OR REPLACE (the three triggers of `0013`); a variant is a frozen row.
- `experiments`: a BEFORE UPDATE trigger aborts when any frozen column changes: `WHEN OLD.manifest IS NOT NEW.manifest OR OLD.manifest_hash IS NOT NEW.manifest_hash OR OLD.dataset_version_id IS NOT NEW.dataset_version_id OR OLD.source_manifest_hash IS NOT NEW.source_manifest_hash OR OLD.repetitions IS NOT NEW.repetitions OR OLD.case_concurrency IS NOT NEW.case_concurrency OR OLD.include_followups IS NOT NEW.include_followups OR OLD.cost_ceiling_usd IS NOT NEW.cost_ceiling_usd OR OLD.max_llm_calls IS NOT NEW.max_llm_calls OR OLD.name IS NOT NEW.name`; a BEFORE DELETE trigger aborts (experiments are history). Mutable: `status, cancel_requested, started_at, finished_at, error`.
- `experiment_events`: no UPDATE, no DELETE.
- `evaluation_runs` and `evaluation_results` stay mutable (status and outputs), guarded by the application rules of section 6.

`ondelete` never cascades from `index_variants`, `run_snapshots`, `dataset_versions` into experiments: an experiment keeps its inputs alive. A knowledge-base delete is blocked while its variants are referenced by experiment variants (the existing delete path already handles referenced variants through purge acknowledgement; the integration test in Task 1 states what happens: the delete returns the existing 409 and nothing is removed). my call: no new delete rule beyond the FK RESTRICT.

## 4. Manifest (written once, hashed once)

`manifest` is a JSON object; `manifest_hash = canonical_hash(manifest)`. It holds everything the worker needs and everything a reader needs to reproduce or judge the run, and nothing mutable by reference only:

```
schema_version: 1
name, created_by: "local"
dataset: { dataset_id, version_id, revision, content_hash, case_count, source_manifest: [...],
           cases: [ {case_id, position, parent_case_id} ],            # the ordered list the run uses
           omitted_followups: [case_id...] }                          # non-empty only when include_followups=false
source: { source_manifest_hash, documents: [ {document_sha256, filename} ] }
variants: [ { position, label, factors,
              index_variant: { id, kb_id, index_variant_key, collection_name, embedding_model, embedding_dimensions,
                               source_manifest_hash, ingestion_snapshot_id, ingestion_snapshot_hash },
              retrieval:  { snapshot_id, hash, config_version_id, config_hash, query_rewrite_prompt: {version_id, hash, revision}, rewrite_model },
              generation: { snapshot_id, hash, config_version_id, config_hash, answer_prompt: {version_id, hash, revision}, model, params } } ]
judge: { snapshot_id, hash, config_version_id, prompt: {version_id, hash}, model, rubric, executed: false }
models: { <role>: model id }  # distinct ids across embedding, rewrite, generation, judge, summarization of the variants' indexes
pricing: { currency, models: { <id>: price } }          # union of the snapshots' pricing, as frozen
methodology: { fresh_context_per_case: true, followups: {included, history: "parent question and answer of the same variant and repetition, bounded to generation.history_messages"},
               repetitions, case_concurrency, case_timeout_s, max_llm_calls, cost_ceiling, on_error: "a failed row is stored, never counted as correct, never skipped",
               retry: "failed and cancelled rows only; a succeeded row is never rewritten",
               metrics: "none computed in T17 (T18)", cost: "message_cost over snapshot pricing, null when any component is unpriced" }
app: { git_revision, schema_head: "0014_experiments", dependencies: {...} }   # from the snapshots' own `code` and `dependencies`
```

Rules: built from the already-frozen snapshot canonical dicts and immutable rows (`run_snapshots`, `index_variants`, `dataset_versions`, `evaluation_cases`), never from "current" settings. No secrets: snapshots exclude them (`build_snapshot` refuses a canonical that contains the key, `app/snapshots.py:254-256`); `test_manifest_has_no_secret` plants a fake key and asserts it is absent. The case list in the manifest (ids, positions, parents) is what the worker iterates, so even a corrupted dataset read could not change the plan; the question text is read from `evaluation_cases` of the frozen version (trigger-immutable).

## 5. Create, validate, freeze

### 5.1 Matrix expansion (pure function, unit tested)

`expand(matrix) -> list[dict]` in `app/experiments/plan.py`: `explicit` returns the given variants in order; `one_factor` requires exactly one key in `factors` and returns base then one variant per value (a value equal to base or repeated: `duplicate_variant`); `cartesian` takes the product over factors sorted by field name with values in listed order, base fields filling the rest. Cap: more than `EXPERIMENT_MAX_VARIANTS` (12) is 422 `too_many_variants`; zero is `empty_matrix`; two variants with the same five fields is `duplicate_variant`. `position` is the index; `label` is the explicit label or `v{position+1}`; `factors` is `{field: value}` for the generated modes and `{}` for explicit.

### 5.2 Validation (one function, order fixed, first failure wins, all 422 in the error envelope with `details`)

1. Body shape (`validation_error`): repetitions 1-5, `case_concurrency` 1-`EXPERIMENT_MAX_CONCURRENCY`, `max_llm_calls >= 1`, `cost_ceiling_usd >= 0`.
2. Dataset version exists (404). Cases loaded; with `include_followups=false` the cases having a `parent_case_id` are dropped and listed in `omitted_followups` (a child whose parent was dropped is itself dropped: parents of dropped cases are only root cases, so one level suffices; deeper chains drop transitively in one pass).
3. Expansion (`empty_matrix`, `too_many_variants`, `duplicate_variant`).
4. `planned_results = V x R x C > EXPERIMENT_MAX_RESULT_ROWS` is `too_many_results`.
5. Per variant: index variant exists and is `ready`, else `variant_not_ready` (purged and failed included; the detail names the variant and its status).
6. All variants' `source_manifest_hash` equal, else `source_manifest_mismatch` (details list each hash).
7. Every `evidence_anchors[].document_sha256` of the kept cases is in that manifest's checksums, else `dataset_document_not_in_manifest` (details: case ids, missing hashes).
8. Prompt purposes: `resolve_prompt_version(session, id, purpose=...)` for the query-rewrite, answer and judge ids; a `PromptError` or a wrong purpose is `prompt_purpose_mismatch`, `PromptNotFound` is 404 (AC6).
9. Snapshots: `create_snapshot` kind `retrieval` (with `index_variant_id`), `generation`, one `judge`, inside the one create transaction; deduped by hash so variants that differ only in the index share generation snapshots.
10. Budget: with a `cost_ceiling_usd` set and an estimate that is null because a model has no price, `pricing_unavailable`.

Preview (`dry_run=true`) runs steps 1-10 except the writes (it uses `build_snapshot`, which reads only) and returns 200 `{variants, planned_results, planned_llm_calls, judge_calls_planned, estimated_cost_usd | null, cost_unavailable_reason | null, errors: []}`. Errors are 422 as in create (the ticket's `errors: []` is always empty on 200; one failure shape only, my call - why: two error shapes double the UI code).

### 5.3 Create and idempotency

`POST /experiments` (201): one `write_with_retry` transaction: re-run validation reading under the write lock, `create_snapshot` x(2V+1 deduped), build the manifest, insert `experiments` (`status='draft'`), `experiment_variants`, `experiment_events` event 1 `experiment_status`. `Idempotency-Key` header: a second call with the same key returns 200 with the same experiment if `manifest_hash` equals the new body's would-be hash, else 409 `idempotency_key_conflict` (the shape `create_run` uses, `pipeline.py:196-205`); the check happens before inserts and the UNIQUE on `idempotency_key` backs it against a race. No key: no dedupe.

Generic appender: `app/events.py`

```python
def append_event(session, model, owner_column, owner_id, event_type, payload) -> int: ...
```
replaces `pipeline.append_event` and `chat.append_event` (12 call sites updated mechanically, their tests unchanged); sequence = `max(sequence) + 1` under the caller's `BEGIN IMMEDIATE` as before. Smallest change that removes the third copy; recorded in `docs/decisions.md` (Task 9).

## 6. Run, cancel, retry, budget

### 6.1 State machine

```
draft --run--> queued --task claims--> running --> completed | completed_with_failures
                  |                       |-----> cancelled      (cancel_requested honoured)
                  |                       |-----> budget_stopped (max_llm_calls or cost ceiling)
                  |                       `-----> failed          (task-level error: manifest unreadable, dataset rows missing)
terminal (not completed) --run{retry_failed}--> queued
```
- `POST /run` (202) from `draft`: one transaction inserts all `V x R x C` `pending` rows (and the `evaluation_runs` rows) with `on_conflict_do_nothing`, sets `queued`, appends events; then `send_task("app.run_experiment", args=[id])` outside the transaction. From `queued`: 200 and the task is re-sent. From `running`: 200 no-op. Terminal without `retry_failed`: 409 `already_finished`. `retry_failed` while `running`: 409 `still_running`; from `completed`: 409 `already_finished`; from `completed_with_failures|failed|cancelled|budget_stopped`: rows `failed|cancelled` become `pending` (attempt kept, `error_*` cleared only when the row is next claimed so the history stays readable), `cancel_requested=false`, status `queued`, `finished_at=NULL`, enqueue. `pending` rows (left by a budget stop) are picked up as well.
- `POST /cancel` (202): `UPDATE ... SET cancel_requested=1` on `queued|running`; 409 `already_finished` on terminal, 409 `not_started` on draft.
- Status at the end of the loop is derived by one pure function `derive_status(counts, cancelled, budget_hit)`: cancel wins, then budget, then any `failed` -> `completed_with_failures`, then `pending|running` left (cannot happen without cancel or budget) -> `failed`, else `completed`. Unit tested.

### 6.2 The task (`app.run_experiment`, one task per experiment)

1. Claim: `UPDATE experiments SET status='running', started_at=coalesce(started_at, now) WHERE id=? AND status IN ('queued','running')`; no row -> return (terminal or unknown; this is what makes a redelivery after cancel or finish harmless). If `cancel_requested` -> finish as cancelled immediately.
2. Reclaim: rows `running` with `started_at < now - EXPERIMENT_CASE_TIMEOUT_S` -> `pending`, `attempts` gets `{attempt, status: "failed", error_code: "worker_lost"}` (Celery redelivery after a kill).
3. Read only persisted data: the manifest, `run_snapshots.canonical` by id, `index_variants` rows, `evaluation_cases` rows of the frozen version. It never calls `latest_default_version`, `resolve_*` or any "current" lookup (grep-guard test).
4. Units of work: for each `(variant, repetition)`, the cases are grouped into chains (a root case plus its descendants by `parent_case_id`, in `position` order). A chain runs its rows sequentially; chains run concurrently, bounded by `asyncio.Semaphore(case_concurrency)`, dispatched in `(variant position, repetition, position)` order by one `asyncio.run(...)` loop that starts each unit as a task guarded by the semaphore (no queue library, no canvas). Before each unit starts the loop checks, with one short read, `cancel_requested` and the budget (below); if either holds it stops dispatching and drains the in-flight units.
5. One row (`execute_row`): claim `pending -> running` (`UPDATE ... WHERE status='pending'`, `attempt = attempt + 1`, `started_at`); build `history` (6.4); `retrieve(kb_id, variant_id, question, history=..., snapshot_id=retrieval_snapshot_id)` (no DB transaction open); if there are sources, `generate_answer(generation_snapshot=..., question, history, evidence=run.sources)` else store `ABSTAIN_TEXT`; `parse_citations`; usage and cost via `message_cost(pricing, usage, embedding_model, rewrite_model, answer_model)` (as chat does, `app/chat.py:494-497`); finish with the guarded UPDATE in one `write_with_retry`, append `case_completed` and `progress` events in the same transaction. The whole row runs under `asyncio.timeout(EXPERIMENT_CASE_TIMEOUT_S)` -> `error_code = case_timeout`. Any `ApiError` becomes the row's `error_code` and message (`collection_not_found`, `variant_purged`, `variant_not_ready` -> `index_unavailable`); a non-API exception is `row_failed` with the exception class name only (no text: it can echo a request). A row failure never stops the loop.
6. Finish: count rows by `GROUP BY status`, `derive_status`, one transaction sets the status, `finished_at`, turns remaining `pending` rows into `cancelled` only when the end was a cancel, and appends `experiment_status` plus the terminal event (`completed`, `budget_stopped` or `error`). `evaluation_runs` rows get their derived status in the same transaction.

Redelivery of a task whose experiment is already `running` and whose rows are mid-flight is safe: rows are claimed individually, so two loops never run the same row, and the second loop's reclaim only touches rows older than the case timeout.

### 6.3 Budget

- `max_llm_calls`: each finished row records `llm_calls = (1 if generation ran) + (1 if a rewrite call ran)` in `usage`. Before starting a unit the loop reads `SUM(calls)` of rows `succeeded|failed`; `>= max_llm_calls` stops dispatch (`budget_hit`). In-flight units finish, so the overshoot is at most `case_concurrency x longest chain x 2` calls; stated in `docs/experiments.md`.
- `cost_ceiling_usd`: same check against the Decimal sum of the finished rows' `cost_usd`. Creating with a ceiling requires an estimate (`pricing_unavailable` otherwise), so the loop never has to enforce a ceiling on unpriced rows. A finished row with NULL cost while a ceiling is set (a model priced at create but a component unpriced) stops the run as `budget_stopped` with reason `cost_unknown` rather than spending blind.
- Plan estimate (`estimated_cost_usd`), documented basis: per planned result, input tokens = `retrieval.context_token_budget` (upper bound for the evidence text; images are not priced), output tokens = `generation.max_output_tokens`, at the generation model's price, plus the rewrite call for follow-up rows when `rewrite_enabled`. `null` with `cost_unavailable_reason = pricing_unavailable` when a used model has no price. The judge is not included (not executed).
- `planned_llm_calls = planned_results + planned rewrite calls` (follow-up cases when `rewrite_enabled`); `judge_calls_planned = planned_results` shown separately and never counted against `max_llm_calls`.

### 6.4 Follow-up history

`include_followups=true`: a case with `parent_case_id` is a follow-up. History for a row = the ancestors' `(question, answer)` pairs of the same variant and repetition, oldest first, as `[{role: "user"}, {role: "assistant"}]` messages, then bounded to the last `generation.history_messages` messages by `bound_history` (`app/retrieval/context.py:51`, which keeps whole turns and drops the oldest to a token budget). Retrieval receives the same history (`HistoryMessage`) so the query rewrite works as in chat. If any ancestor row is not `succeeded` the child is stored `failed` with `error_code = parent_failed` and nothing is called. Chains are executed sequentially, so the parent's answer is already stored when the child runs; on retry the parent runs first and the child is re-evaluated in the same chain. No conversation or message row is ever written (AC10): the test counts both tables before and after.

### 6.5 Events and SSE

`experiment_events` types: `experiment_status` (payload `{status}`), `progress` (`{planned, succeeded, failed, running, pending, cancelled, cost_usd | null, llm_calls}`, counts from `GROUP BY`), `case_completed` (`{variant_id, repetition, case_id, status, total_ms}`), `budget_stopped` (`{reason, llm_calls, cost_usd | null}`), `completed` (`{status}`), `error` (`{code}`). Payloads carry ids and counts only. `GET /experiments/{id}/events` is the same four-line route as `app/api/runs.py:191-208`: an `existing_experiment` dependency (404 before headers), `Last-Event-ID` header (`Header(ge=0)`), `tail_events(read_status, read_events, TERMINAL, last_event_id or 0, settings.pipeline_sse_poll_s)`, terminal set = the six end statuses (so a `draft` or `queued` experiment keeps the stream open). The heartbeat comment the ticket mentions: `tail_events` as written sleeps `poll_s` between reads and emits nothing while idle; FastAPI's `EventSourceResponse` sends its own keep-alive pings (verified against the pinned FastAPI in Task 5 step 1; if absent, the smallest fix is in `tail_events` and benefits all three streams). Unknown `Last-Event-ID` (beyond the last sequence) replays nothing and follows; the ticket's "unknown id replays from 1" is for a non-numeric id, which the `Header(ge=0)` parse turns into 422 - my call: the numeric rule is the repo's, kept; the first connect with no header replays from 1.

## 7. Configuration

Env (added to `app/config.py` and `.env.example`, the neighbouring comment style): `INGESTION_MATRIX_MAX_RUNS=8`, `EXPERIMENT_MAX_VARIANTS=12`, `EXPERIMENT_MAX_RESULT_ROWS=5000`, `EXPERIMENT_MAX_CONCURRENCY=4`, `EXPERIMENT_CASE_TIMEOUT_S=120`. UI-editable defaults: `Evaluation.case_concurrency`, `Evaluation.max_llm_calls`, existing `Evaluation.budget` (T06 schema, `app/pipeline_config.py:307`; `field_meta` and the config tests pick the new fields up from the schema). The builder prefills from the default profile's evaluation group.

## 8. Ingestion matrix

`POST /knowledge-bases/{kb_id}/ingestion-matrix`, body `{document_version_ids, search_text_prompt_version_ids, config_version_ids, cost_ceiling_usd?, max_llm_calls?, dry_run, acknowledge_unknown_cost?}`.

- Validation: KB exists; every document version belongs to the KB (404 otherwise); prompt versions have purpose `search_text` (`prompt_purpose_mismatch`); config versions exist; lists non-empty and deduped; `prompts x configs > INGESTION_MATRIX_MAX_RUNS` is 422 `matrix_too_large` before any work (AC4; the cap applies to combinations).
- Per combination (prompt x config, order: prompts then configs as listed): `index_variant_key` from `build_snapshot(kind="ingestion", config_version_id, prompt_version_ids={"search_text": p}, document_version_id=first dv)["index_variant_key"]` (the key excludes the source, `pipeline_config.py:473-496`, so the first document stands in). Per document version: covered when a `ready` variant of this KB with that key has an `IndexVariantDocument(removed_at IS NULL)` row for it; in progress when a non-terminal `pipeline_runs` row of this document version has an ingestion snapshot whose `canonical["index_variant_key"]` equals the key (the join is on the KB's few active runs, filtered in Python). Action: `reuse_ready` when every selected document version is covered by one ready variant; else `reuse_in_progress` when nothing is left to launch but some run is active; else `new`. `index_variant_id` is the covering variant or null.
- `planned_runs` = number of `(combination, document version)` launches (one per new pair, D15); `reused` = `reuse_ready` combinations; `in_progress` = `reuse_in_progress` combinations.
- Planned counts per combination from `chunk_preview` (section 2.2 item 3): `planned_multimodal_calls`, `planned_embedding_inputs` summed over the selected document versions; null with `reason = partition_required` when any document version has no matching partition (D16), and the budget then counts as unknown.
- Estimate: `estimated_cost_usd` = sum over new combinations of summarization calls x (average chunk text tokens in, `summarization.max_output_tokens` out) at the summarization model's price plus embedding tokens at the embedding model's price; basis string in the response (`cost_basis`), images excluded. `null` + `cost_unavailable_reason` (`pricing_unavailable` or `partition_required`) when anything needed is missing. `within_limits` = `planned_runs <= INGESTION_MATRIX_MAX_RUNS` and, when given, estimate within `cost_ceiling_usd` and planned multimodal calls within `max_llm_calls`; unknown values are reported, not treated as within.
- Launch (`dry_run=false`): recompute the plan; 422 `matrix_too_large`; 422 `budget_exceeded` when a known estimate or call count exceeds a given limit; 422 `cost_unknown` when `planned_runs > 0` and the estimate is null unless `acknowledge_unknown_cost=true` (AC3); then one `launch_run(document_version_id, config_version_id, prompt_version_ids={"search_text": p}, idempotency_key=f"matrix:{kb}:{key}:{dv}")` per new pair, returning 202 `{runs: [{run_id, index_variant_id: null, action}]}` including `reuse_*` entries with their existing variant or run id and `run_id: null`. A double click: same keys -> `create_run` returns the existing run (`created=False`), and the second plan already shows `reuse_in_progress`, so zero new runs (AC2). `run_in_progress` (409) from a concurrent identical run is caught per pair and reported as `reuse_in_progress`, never swallowed silently.
- Limitation: a failed matrix run keeps its idempotency key; it is retried through T07's retry, not relaunched (`docs/limitations.md`).

## 9. UI (follows `docs/mockups/pipeline-original.svg` and spec section 19)

Shell: the global layout already puts the KB selector top left (`src/app/layout.tsx`); `nav.ts` flips `Experiments` to `enabled: true` and nothing else in the shell changes. Pages are tabs and phases, never long lists. Existing components reused: `PageHeader`, `MetricCard`, `StatusBadge` (extended with the experiment statuses mapped onto the existing visual states: `queued` = pending, `completed_with_failures` = retrying/warning, `budget_stopped` = warning, `draft` = pending), `Stepper`, `Pager`, `ConfirmDialog`, `EmptyState`, `ErrorState`, `StatusAnnouncer`, `JsonViewer`, `Skeleton`, `Tabs`, `SplitPane`.

SVG elements to match (viewBox 760 x 435; the app maps them to tokens, they are not copied as pixels):

| Part | SVG element | Fill / stroke / marks |
|---|---|---|
| Canvas | `rect` 760x435 `#101722` | page background |
| Page title | `text` 20 bold `#f1f5f9`, subtitle 11 `#a3b3c7`, breadcrumb 10 `#8193a8` | `PageHeader` |
| Status pill | `rect` 98x24 rx5 `#173e36` + `text` 10 `#6ee7b7` "● Processing" | running experiment; other statuses reuse the same pill geometry |
| Metric cards | `rect` 134x57 rx6 `#1d2939`, stroke `#344153`; label 10 `#9aaec2`; value 21 bold `#f1f5f9`; 10 px gaps | Planned, Succeeded, Failed, Pending, Cost, LLM calls (`MetricCard`) |
| Section title | `text` 12 bold `#e2e8f0` | "Variants", "Results" |
| Tiles (stage-like) | `rect` 88x48 rx5; done `#163c33` stroke `#347b64` mark "✓" `#6ee7b7`; running `#173a53` stroke `#38bdf8` mark "◉" `#7dd3fc`; waiting `#202b3a` stroke `#344153` mark "○" `#64748b`; label 10 `#dbe5ef` | builder `Stepper` phases and one tile per variant on the progress page (done when all its rows are succeeded, running while any row runs, waiting otherwise; failed rows mark the tile with the failed style) |
| Panels | `rect` rx6 `#182231` stroke `#344153`, title 12 bold `#e2e8f0` | plan panel, results panel, manifest panel |
| Table rows | `rect` 250x25 rx3 `#222f40`; key `text` 9 `#7dd3fc`; value `text` 9 `#cbd5e1` | results table rows, variant factor chips |
| Detail box | `rect` rx4 `#101722`; mono 10; keys `#86efac`; punctuation `#cbd5e1` | result detail and manifest JSON (`JsonViewer`) |

Screens:
- `/experiments`: header "Experiments" and a primary "New experiment" button; tabs **Experiments** (execution history: table of name, dataset version, status badge, variants x repetitions x cases, counts `succeeded / planned`, started, duration; filters status and dataset version; pager; empty state with "New experiment") and **Ingestion variants** (the matrix panel for the selected KB: document version multi-select, search-text prompt versions multi-select, chunk configs multi-select; "Preview plan" calls the dry run; the plan panel shows planned runs, reused, in progress and a table of combinations with a badge `new` / `reuse_ready` / `reuse_in_progress`, `index_variant_key` prefix, planned multimodal calls and embedding inputs, estimated cost or the word "unavailable" with the reason, and the cap; "Launch" is disabled while a request is in flight, shows a `cost_unknown` confirmation (checkbox that sends `acknowledge_unknown_cost`) and, on success, links to the runs in the Pipeline Explorer).
- `/experiments/new`: `Stepper` with four phases: 1 Dataset (dataset and version; case count and omitted follow-ups shown), 2 Variants (mode switch explicit / one factor / cartesian; the base variant form with selectors for the KB's ready index variant, retrieval config version, query-rewrite prompt version, answer prompt version, generation config version; factors editor; the expanded variant list as tile chips), 3 Settings (repetitions, case concurrency, include follow-ups, `max_llm_calls`, cost ceiling, judge prompt and config), 4 Plan (the plan panel from `POST /experiments?dry_run=true`: variants, repetitions, planned results, planned LLM calls, judge calls planned, cost or "unavailable"; errors with their 422 code; "Create" enabled only after a successful preview and disabled in flight; Create sends an `Idempotency-Key` generated per page load, then routes to `/experiments/{id}` where Run is offered).
- `/experiments/[id]`: header with the status pill and actions (Run for `draft`; Cancel with `ConfirmDialog` while `queued|running`; Retry failed only when failed rows exist or the status allows it). Tabs: **Progress** (metric cards Planned, Succeeded, Failed, Running, Pending, Cancelled, LLM calls, Cost "unavailable" when null; a bar labelled "412 of 480 succeeded" with real counts and no percentage; one tile per variant with its counts from the API; the reconnecting badge when the stream is down; failed rows list capped at 100 with a link to the Results tab filtered to failed), **Results** (per-question table: variant, repetition, case id, status, attempts, latency, cost, error code; filters variant and status; pager; selecting a row opens the detail pane (right split on wide, drawer on narrow) showing question, `history_sent`, rewritten query, answer, ranked candidates, selected sources, citations valid and invalid, usage, attempts history, error), **Manifest** (hash, dataset version, source manifest hash, variants with their prompt versions, config versions, model ids, snapshot ids and the methodology, rendered with `JsonViewer`). Execution history of one experiment is the attempts list plus the events-driven counts; across experiments it is the list page.
- Streaming: `useExperimentStream(id, active, setLive)` copies the structure of `useRunStream` (`src/lib/runs.ts:121-162`): native `EventSource`, jittered reopen when `readyState === CLOSED`, `setQueryData` for `progress` events and `invalidateQueries` for `experiment_status`, `case_completed`, `completed`. The page polls only while the stream is down. The API rows stay the truth.
- Responsive: >= 1280 the Results tab is a split pane (table | detail); 768-1279 tabs and a drawer; < 768 stacked, tables scroll inside their own container, no horizontal page overflow (AC20, asserted at 1440, 1024 and 390).

## 10. Acceptance map (ticket ACs and card Accept)

| AC | Met by | Tested by |
|---|---|---|
| 1 matrix dry run 4 combos, no runs | `matrix.plan` + route dry run (section 8) | integration `test_ingestion_matrix_api::test_dry_run_plans_four_and_creates_none`; unit `test_matrix_plan` (reuse decision) |
| 2 reuse_ready, 3 runs, second launch 0 | plan statuses + `matrix:<kb>:<key>:<dv>` keys | integration `test_launch_reuses_ready_and_is_idempotent`; UI e2e launch step |
| 3 cost unknown | `cost_unavailable_reason`, 422 `cost_unknown`, ack flag; UI says "unavailable" | integration `test_cost_unknown_needs_ack`; e2e asserts the word "unavailable" and no "0" |
| 4 `matrix_too_large` | cap check before work | integration `test_matrix_too_large_enqueues_nothing` (asserts `pipeline_runs` count unchanged and no task sent) |
| 5 one-factor, cartesian 3x3 = 9, cap | `expand` | unit `test_expand_*` (order, equality of non-varying fields, 9, `too_many_variants`) |
| 6 mismatch, not ready, purpose | validation steps 5, 6, 8 | integration `test_experiment_create_validation` (each 422 code) |
| 7 idempotency | section 5.3 | integration `test_create_idempotent` (one row, second response 200 same id, different body 409) |
| 8 freeze | manifest and trigger rules (section 3, 4) | integration `test_prompt_edit_after_create` (mandatory): clone prompt, new config revision, new dataset version; manifest hash and variant snapshot ids unchanged; the worker's `trace_ref` prompt hashes equal the manifest's; trigger test attempts to UPDATE `manifest` and aborts |
| 9 V x R x C pending rows, denominator | `POST /run` (6.1), detail route | integration `test_run_creates_all_pending_rows`: 202, row count = V x R x C before the task runs (task patched to no-op), detail shows `planned` |
| 10 identical ordered case lists, no chat rows | worker iterates the manifest case list; `retrieve` without message | integration `test_full_run_two_variants_two_reps` (counts, the case-id sequence per variant and repetition equal, `conversations` and `messages` counts unchanged) |
| 11 follow-up history, parent_failed | 6.4 | unit `test_build_history`; integration `test_followup_history_and_parent_failed` |
| 12 three injected failures | row error mapping | integration `test_failures_do_not_count_as_succeeded` (fake marker in 3 questions of a copied dataset version) |
| 13 retry failed only | 6.1 retry, guarded UPDATE | integration `test_retry_failed_only` (fake call counter: only 3 rows call, successes keep `attempt=1` and `finished_at`, row count unchanged); `test_duplicate_result_insert_violates_unique_key` (DoD) |
| 14 cancel | cancel flag between units, drain, cancel finish | integration `test_cancel_mid_run_then_retry` (gate fake to hold rows, cancel, assert no new row starts, pending -> cancelled, status cancelled, retry completes only the rest) |
| 15 budget_stopped | 6.3 | integration `test_budget_stop_leaves_pending` |
| 16 SSE replay | `tail_events` + sequences | integration `test_experiment_sse_replay` (read events 1..12, reconnect with `Last-Event-ID: 12`, receive 13..N once and `completed`) |
| 17 one Chroma collection removed | `collection_not_found` -> `index_unavailable`, rows independent | integration `test_missing_collection_fails_only_that_variant` plus the shared old-variant-still-queryable test |
| 18 builder plan panel | Plan phase (section 9) | e2e `experiments.spec.ts` builder test (Create disabled until plan; double click sends one request) |
| 19 progress page | real counts, reconnect badge, confirm cancel, Retry only with failures | e2e progress test with the stream aborted via `page.route` |
| 20 no horizontal overflow at 390 and 1024 | responsive rules | e2e at the three projects using `noHorizontalOverflow` (`e2e/stack/runs.ts`) |
| Card Accept 1 | AC1-4 | as above, API and Experiments UI |
| Card Accept 2 | AC9-17 | as above, worker with fake AI through real Redis in `test_experiment_queue.py` |
| Card Accept 3 | AC8 | as above |
| Mandatory (ticket): dataset new version after create | manifest holds the version id and its case list | `test_new_dataset_version_does_not_change_experiment` |
| Mandatory (ticket): old index still queryable | variants are read-only; nothing here re-ingests | `test_old_variant_queryable_after_new_ingestion` (shared with T11) |
| Failure recovery | claim and reclaim rules (6.2) | `test_task_redelivery_reclaims_stale_row` (in-process: raise inside the loop after 2 rows, call the task again; no duplicate rows, stale `running` row reclaimed) |
| Card words not in the ACs | execution history and per-question results visible | list page, attempts, Results tab, `GET .../results` |

## 11. Out of scope

T18: any metric, evidence matching to anchors, judge call, human review, leaderboard, side-by-side comparison, charts, CSV/JSON/Markdown export, raw-text baseline route. T19: real worker-kill test, backup and restore, full a11y pass, live smoke. No live OpenAI call anywhere in this ticket's tests or e2e (fake AI and fake embeddings only); a live experiment run with a real key is documented as Blocked (D11) and never run by the plan's tasks. Not built either: a scheduler, experiment cloning, editing a draft (a new experiment is created instead), deleting experiments, per-row retry, cross-KB picker UI, pause/resume, an outbox for experiments.

## 12. Risks and limitations to record

Hosted-model nondeterminism (repetitions show variability, T18 reports it); single worker write path (SQLite, short transactions, rows written one by one); budget overshoot bound; a lost enqueue is recovered by pressing Run again; estimates exclude image tokens and judge cost; cost so far is the sum over succeeded rows only; failed matrix runs keep their idempotency key; the per-process search limiter no longer guards the experiment path by design.
