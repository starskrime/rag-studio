# Experiments

An experiment runs the same evaluation dataset version through several variants (index variant, retrieval config, query-rewrite prompt, answer prompt, generation config), `repetitions` times each, in the Celery worker. It stores one raw result row per variant, repetition and question. No metric is computed here (T18). Everything an experiment uses is frozen when it is created, so editing a prompt, a config or a dataset afterwards changes neither its manifest hash nor what the worker reads.

## Matrix modes

`matrix` is one of three shapes. `expand` in `app/experiments/plan.py` turns it into the variant list, and the same fields identify a variant in all of them. More than `EXPERIMENT_MAX_VARIANTS` (12) variants is 422 `too_many_variants`; none is `empty_matrix`; two variants with the same five fields are `duplicate_variant`.

| Mode | Input | Result |
|---|---|---|
| `explicit` | `variants: [...]` (optional `label`) | the variants as given |
| `one_factor` | `base` and `factors` with exactly one field | the base, then one variant per listed value (`v1..vN`) |
| `cartesian` | `base` and `factors` with several fields | the product, factors in sorted field-name order, values as listed |

The factor fields are exactly the variant fields: `index_variant_id`, `retrieval_config_version_id`, `query_rewrite_prompt_version_id`, `answer_prompt_version_id`, `generation_config_version_id`. A model or pipeline setting varies through a config version; there are no free-form overrides.

```json
{
  "mode": "cartesian",
  "base": {"index_variant_id": "iv1", "retrieval_config_version_id": "cv1", "query_rewrite_prompt_version_id": null,
           "answer_prompt_version_id": "av1", "generation_config_version_id": "cv1"},
  "factors": {"answer_prompt_version_id": ["av1", "av2", "av3"], "generation_config_version_id": ["cv1", "cv2", "cv3"]}
}
```

This gives 3 x 3 = 9 variants. With 2 repetitions and 20 questions that is 9 x 2 x 20 = 360 planned results (`EXPERIMENT_MAX_RESULT_ROWS`, 5000, caps it: 422 `too_many_results`).

## Status machine

```
draft --run--> queued --task claims--> running --> completed | completed_with_failures
                  |                       |-----> cancelled      (cancel_requested honoured)
                  |                       |-----> budget_stopped (max_llm_calls or cost ceiling)
                  |                       `-----> failed          (task-level error: manifest unreadable, dataset rows missing)
terminal (not completed) --run{retry_failed}--> queued
```

At the end of the loop one pure function derives the status: cancel wins, then the budget, then any failed row (`completed_with_failures`), then rows left over (`failed`), else `completed`. `evaluation_runs` rows (one per variant and repetition) get their own derived status in the same transaction. Counts are always read from the result rows.

## Budget

- `max_llm_calls` is a frozen ceiling for the whole experiment. Each finished row records `llm_calls` (1 for generation, 1 more when a rewrite call ran). Before a unit of work starts, the loop sums them over `succeeded` and `failed` rows; at or above the ceiling it stops dispatching (`budget_stopped`). Because the ceiling never changes, a `budget_stopped` experiment cannot be resumed: it would stop at once. The UI offers no Resume for it.
- `cost_ceiling_usd` is checked the same way against the sum of finished rows' `cost_usd` (decimal text). A ceiling needs a plan estimate, so creating with one when a used model has no price is 422 `pricing_unavailable`. A finished row with a null cost while a ceiling is set stops the run as `budget_stopped` with reason `cost_unknown` instead of spending blind. `cost_unknown` is also the name of the matrix launch refusal (below).
- Overshoot: in-flight units finish, so the run can pass the ceiling by at most `case_concurrency x longest chain x 2` calls.
- Estimate basis (shown as "estimate", never as a result): per planned result, `retrieval.context_token_budget` tokens in and `generation.max_output_tokens` out at the generation model's price, plus a rewrite call per follow-up when rewriting is on. Image tokens and the judge are excluded. It is null when a used model has no price. Amounts use the pricing currency the snapshots carry, recorded as `currency` in the manifest (taken from the judge snapshot); the field names keep `_usd`.
- `planned_llm_calls` = planned results + planned rewrite calls. `judge_calls_planned` is shown beside it and never counted against `max_llm_calls`; no judge call runs in T17.

## What a result row stores

Raw output only: `question_sent` (the exact question) and `history_sent` (the bounded follow-up history as `{role, content}` messages), `retrieval_run_id` and the selected source ids, `answer`, `citations` as `{valid, invalid, refused}` over the selected source ids (`refused` is true when the model refused; results made before 2026-12-24 do not have it), `usage`, `cost_usd`, timings, `trace_ref` (the frozen prompt versions' hashes, not hashes of the rendered text), `attempt` and `attempts` (one entry per attempt with its error), `error_code` and `error_message`. A row with no selected source stores the abstention text and makes no generation call. Evaluation traffic writes `retrieval_runs` but never `conversations` or `messages`.

A follow-up question is answered with the ancestors' question and answer pairs of the same variant and repetition as history. If an ancestor row is not `succeeded`, the child is stored `failed` with `parent_failed` and nothing is called. Row errors are `index_unavailable` (collection missing, variant purged or not ready), `case_timeout`, `parent_failed`, `worker_lost` (a stale `running` row reclaimed after a worker kill), the API error code of a failed call, or `row_failed` (exception class name only, never its text).

## Manifest

Written once at create and hashed once (`manifest_hash`); built only from already-frozen rows, never from current settings. It holds: the dataset (id, version, revision, content hash, the ordered case list, omitted follow-ups), the source documents and their `source_manifest_hash`, every variant with its index variant (key, collection, embedding model, ingestion snapshot) and its retrieval and generation snapshot, config version and prompt version ids and hashes, the judge snapshot (`executed: false`), the model ids, the pricing, the methodology (fresh context per case, how follow-ups and retries work, budgets, error handling, which metrics: none) and the app revision with its dependencies. It stores the original request body, and a key is checked first: an `Idempotency-Key` is looked up before validation, so repeating a create with the same key and body returns 200 with the same experiment, and the same key with a different body is 409 `idempotency_key_conflict`. Triggers reject any update of a frozen column and any delete.

## Retry and cancel

- `POST /experiments/{id}/run` queues a `draft` (202), inserting all `variants x repetitions x cases` rows as `pending` first. On a `queued` experiment it returns 200 and sends the task again (a lost message is recovered by pressing Run again); on a `running` one it is a 200 no-op.
- `?retry_failed=true` works from `completed_with_failures`, `failed` and `cancelled` (a `budget_stopped` experiment answers 409 `already_finished`: its ceiling is frozen). `failed` and `cancelled` rows become `pending` with their attempt count kept; `succeeded` rows are never rewritten. The final row write is a guarded read-then-set in `BEGIN IMMEDIATE`, so a succeeded row is never overwritten, even by a late duplicate.
- `POST /experiments/{id}/cancel` sets `cancel_requested` on a `queued` or `running` experiment (202). The loop stops dispatching, in-flight rows finish, and `pending` rows become `cancelled`. The UI shows "Resume unfinished" for a cancelled experiment only.

## Ingestion matrix

`POST /knowledge-bases/{kb_id}/ingestion-matrix` takes `document_version_ids`, `search_text_prompt_version_ids`, `config_version_ids`, optional `cost_ceiling_usd` and `max_llm_calls`, `dry_run` and `acknowledge_unknown_cost`. Each prompt x config combination gets its `index_variant_key` from `build_snapshot`; per combination the action is `reuse_ready`, `reuse_in_progress` or `new`. `dry_run=true` plans and creates nothing. A launch starts one pipeline run per new (combination, document version) with the idempotency key `matrix:{kb}:{key}:{document_version}`, so a second launch starts none. Refusals (422): `matrix_too_large` (more combinations than `INGESTION_MATRIX_MAX_RUNS`, before any work), `budget_exceeded`, and `cost_unknown` (planned runs with an unknown estimate unless `acknowledge_unknown_cost` is true). Planned call counts come from the chunk preview's `planned` block; they are null with `partition_required` when a document version has no matching partition. A failed matrix run keeps its idempotency key: relaunching that pair returns the old run, reported as `reuse_in_progress`; retry it from the pipeline page.

## Reading the stream

`GET /experiments/{id}/events` is Server-Sent Events over the shared `tail_events` helper: it replays rows after `Last-Event-ID`, then polls and stops at a terminal status (`draft` and `queued` keep it open). Events: `experiment_status {status}`, `progress {planned, succeeded, failed, running, pending, cancelled, cost_usd, llm_calls}`, `case_completed {variant_id, repetition, case_id, status, total_ms}`, `budget_stopped {reason, llm_calls, cost_usd}`, `completed {status}`, `error {code}`. Payloads carry ids and counts. FastAPI 0.165.0's `EventSourceResponse` sends a keep-alive ping every 15 seconds while idle. The UI uses the stream and polls only while it is down; the API rows are the truth.

## Routes and 422 codes

| Route | Use |
|---|---|
| `POST /experiments` | `?dry_run=true` previews (200); otherwise creates a draft (201, or 200 for a repeated key) |
| `GET /experiments`, `GET /experiments/{id}` | history (filters `status`, `dataset_version_id`); detail with manifest, counts, variants, runs, failed rows (100), budget |
| `GET /experiments/{id}/results` | per-question rows, paged, filters `variant_id`, `status`, `case_id` |
| `POST /experiments/{id}/run`, `/cancel` | start or retry; cancel |
| `GET /experiments/{id}/events` | the stream |
| `POST /knowledge-bases/{kb_id}/ingestion-matrix` | plan or launch |

422 codes on create and preview: `validation_error`, `empty_matrix`, `too_many_variants`, `duplicate_variant`, `too_many_results`, `variant_not_ready`, `source_manifest_mismatch`, `dataset_document_not_in_manifest`, `prompt_purpose_mismatch`, `pricing_unavailable`. A missing dataset version or prompt version is 404. 409: `idempotency_key_conflict`, `already_finished`, `still_running`, `not_started`. The first failing check wins, in that order, and there is one error shape.

## Related changes in other modules

`retrieve(snapshot_id=...)` uses the variant's frozen retrieval snapshot and answers 409 `snapshot_mismatch` when it does not match the variant; the per-minute limit applies to HTTP routes only (the middleware in `app/limits.py`), so the experiment path is bounded by its own budget instead. The chunk preview returns `planned {summarization_calls, embedding_inputs, text_tokens}`; the tokenizer falls back to the embedding model's encoding. `variant_references` also counts `experiments`.

## Live run (T20)

One experiment was run with a real OpenAI key on 2026-12-22: 24 cases, two answer prompt versions, one repetition, 48 of 48 answers completed. The numbers are in [results.md](results.md). Every test still uses fake chat and embedding models (`APP_ENV=test RAG_FAKE_AI=1`).

## Metrics and judge (T18)

Metrics, the LLM judge, human review, comparison and exports are described in `docs/evaluation.md`; the routes are `GET /experiments/{id}/results?view=aggregate|cases`, `GET /experiments/{id}/results/cases/{case_id}`, `POST /experiments/{id}/judge`, `POST /judgments/{id}/reviews` and `GET /experiments/{id}/export`.
