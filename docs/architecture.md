# Architecture

## Data model

SQLite is the only relational store (WAL, one file on the shared `app_data` volume, read by the API and the Celery worker). Redis is queue infrastructure; ChromaDB holds vectors. This section lists every table the spec (§6, §17) and the tickets plan, with its owner ticket. Only `knowledge_bases` exists today (T03); every other table is created by its owner's own Alembic migration (plan D4) and is documented here so later tickets add one model and one migration, not a redesign.

- **D10:** there is no `elements` table. Partition elements are a versioned JSON artifact served paginated; chunks keep `source_elements` JSON.
- **D19:** there is no `knowledge_bases.config` column (spec §6 lists one). KB-level defaults are the `default` config profile (T06).

### Conventions (enforced by `Base.metadata.naming_convention` and review)

- `id TEXT` primary key, uuid4 string, unless a ticket defines a deterministic id (chunks use run-scoped `uuid5`).
- `created_at` / `updated_at`: the `UTCDateTime` type (`models.py`, a `DateTime(timezone=True)` that returns aware UTC), set in Python (`datetime.now(UTC)`), serialized ISO-8601 with `Z`.
- Enums are `String` plus a named CHECK (`native_enum=False, create_constraint=True, name=...`). JSON columns use `JSON`.
- Every foreign key has an explicit `ondelete` (rule below) and an index. Unique constraints, indexes and idempotency keys are named (`uq_`, `ix_`, `fk_`, `ck_`, `pk_`).
- Case-insensitive names carry a `name_key` column (`name.strip().casefold()` computed in Python, because SQLite `lower()` is ASCII-only) with the unique constraint on it.
- **`ondelete` rule.** A knowledge base delete must never be blocked by a row that the same delete removes. SQLite checks RESTRICT at the moment of each row change, not at the end of the statement, so a RESTRICT between two rows of the knowledge base's cascade tree fails or passes depending on the order the cascade visits them. Therefore: an FK to a row inside the tree (reachable from `knowledge_bases.id`) is CASCADE when the child is owned by the parent, or SET NULL when the column is a nullable back-reference or provenance link; never RESTRICT, never the implicit NO ACTION. RESTRICT is only for an FK to a row outside the tree (prompts, config, run snapshots, datasets), where it protects shared history. The one RESTRICT that deliberately blocks a delete is `experiment_variants.index_variant_id` (T17 owns the 409 and the explicit path).
- `ondelete` actions that a ticket does not pin (marked CASCADE, RESTRICT or SET NULL below) are the proposed defaults; the owner ticket may refine them when it writes the migration, and updates this page.
- Migrations: one linear chain `NNNN_<table_or_change>.py`; each ticket appends its own. They run only in the compose `migrate` service, never at API or worker start.
- **No DB transaction across an external call** (OpenAI, Chroma, Redis, file or network I/O). Read, close the transaction, call out, then open a new short write transaction (`write_with_retry`, a fresh transaction per attempt).
- Deleting a knowledge base is one `DELETE` on `knowledge_bases`; every owned table below is reached by `ondelete=CASCADE` from `knowledge_bases.id`, directly or through its parent. Files and vectors are not rows: T04 removes stored files before commit and T11 removes Chroma collections.

### Entity relationships

```mermaid
erDiagram
    knowledge_bases ||--o{ documents : "CASCADE (T04)"
    documents ||--o{ document_versions : "CASCADE (T04)"
    documents }o--o| document_versions : "active_version_id SET NULL"
    prompts ||--o{ prompt_versions : "RESTRICT (T05)"
    prompts ||--o| prompt_defaults : "version RESTRICT (T05)"
    config_profiles ||--o{ config_versions : "(T06)"
    document_versions ||--o{ pipeline_runs : "(T07)"
    run_snapshots ||--o{ pipeline_runs : "(T07)"
    pipeline_runs ||--o{ stage_executions : "(T07)"
    pipeline_runs ||--o{ pipeline_events : "(T07)"
    pipeline_runs ||--o{ outbox : "(T07)"
    pipeline_runs ||--o{ artifacts : "(T08)"
    pipeline_runs ||--o{ chunks : "(T09)"
    chunks ||--o| search_representations : "(T10)"
    knowledge_bases ||--o{ index_variants : "CASCADE (T11)"
    index_variants ||--o{ index_variant_documents : "(T11)"
    pipeline_runs ||--o{ index_records : "(T11)"
    knowledge_bases ||--o| kb_chat_selection : "CASCADE (T11)"
    knowledge_bases ||--o{ conversations : "CASCADE (T15)"
    index_variants ||--o{ conversations : "pinned CASCADE (T15)"
    conversations ||--o{ messages : "CASCADE (T15)"
    messages ||--o{ message_events : "CASCADE (T15)"
    messages ||--o{ citations : "CASCADE (T15)"
    messages ||--o| retrieval_runs : "(T14)"
    knowledge_bases ||--o{ retrieval_runs : "(T14)"
    evaluation_datasets ||--o{ dataset_versions : "(T16)"
    dataset_versions ||--o{ evaluation_cases : "(T16)"
    dataset_versions ||--o{ experiments : "(T17)"
    experiments ||--o{ experiment_variants : "(T17)"
    experiment_variants ||--o{ evaluation_runs : "(T17)"
    evaluation_runs ||--o{ evaluation_results : "(T17)"
    evaluation_results ||--o| evaluation_result_metrics : "(T18)"
    evaluation_results ||--o{ evaluation_judgments : "(T18)"
    evaluation_judgments ||--o{ evaluation_reviews : "(T18)"
```

### T03: knowledge bases (exists)

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `knowledge_bases` | `id` TEXT, `name` TEXT NOT NULL (trimmed, 1-80), `name_key` TEXT NOT NULL, `description` TEXT NULL (max 500), `created_at`, `updated_at` | PK `pk_knowledge_bases`; `uq_knowledge_bases_name_key`; no other index (the list is small) |

Length limits live in the Pydantic schemas, not in CHECK constraints.

### T04: documents

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `documents` | `id`, `knowledge_base_id`, `filename` (sanitized display name), `format` (CHECK `pdf\|docx\|html\|txt`), `checksum` (sha256 hex), `size_bytes`, `page_count` NULL (CHECK: set exactly when `format = 'pdf'`), `source_uri` NULL, `file_path` (relative to the storage root, `documents/<id>/original.<ext>`), `status` (CHECK `uploaded\|processing\|ready\|failed`), `active_version_id` NULL, `created_at`, `updated_at` | PK; `knowledge_base_id` FK CASCADE, indexed; `active_version_id` FK `document_versions` SET NULL; `uq_documents_kb_checksum (knowledge_base_id, checksum)` |
| `document_versions` | `id`, `document_id`, `version_number`, `status` (same CHECK as documents), `created_at`; `index_version` is added by T11 | PK; `document_id` FK CASCADE, indexed; `UNIQUE (document_id, version_number)` |

`snapshot_id` and `index_version` columns arrive with T07 and T11 migrations. The original file is not an `artifacts` row (D14).

### T05: prompts

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `prompts` | `id`, `purpose` (CHECK `search_text\|query_rewrite\|answer\|eval_judge`), `name`, `name_key`, `description` NULL, `seed_key` NULL, `archived_at` NULL, `created_at` | PK; `UNIQUE (purpose, name_key)`; `UNIQUE (seed_key)` |
| `prompt_versions` | `id`, `prompt_id`, `revision`, `parent_id` NULL, `template` JSON `{system,user}`, `variable_schema` JSON, `content_hash`, `note` NULL, `created_at` | PK; `prompt_id` and `parent_id` FK RESTRICT; `UNIQUE (prompt_id, revision)`; index on `prompt_id`; triggers forbid UPDATE, DELETE and an INSERT that collides on `id` or `(prompt_id, revision)` (which blocks `INSERT OR REPLACE`) |
| `prompt_defaults` | `purpose` (same CHECK), `prompt_version_id`, `updated_at` | PK `purpose`; `prompt_version_id` FK RESTRICT |

Not owned by a knowledge base: prompts are global.

Triggers on `prompt_versions` abort every `UPDATE` and `DELETE`; `prompts` (archive) and `prompt_defaults` (pointer) stay updatable. Later tickets hold `prompt_version_id` FK RESTRICT columns (listed in their own tables) and call three functions of `app/prompts.py`; they never read templates directly or keep prompt text of their own:

| function | use |
|---|---|
| `get_default_version_id(session, purpose) -> str` | Only T06 profiles read the current default, to prefill selectors when profiles are seeded, created or reset. Runtime code never calls it; it reads its config snapshot |
| `resolve_prompt_version(session, version_id, *, purpose) -> PromptVersionData` | loads the stored version a snapshot holds (archived or since edited prompts included); `purpose_mismatch` if the id belongs to another purpose |
| `render(version, variables) -> {"system", "user"}` | fills the stored template using the version's stored `variable_schema`, appends the code-owned security boundary to `system`; pass every variable the template uses (`""` for an absent optional); extra variables are ignored |

T10 (`search_text`), T14 (`query_rewrite`), T15 (`answer`) and T18 (`eval_judge`) record `prompt_version_id` and `content_hash` of what they rendered.

### T06: configuration and snapshots

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `config_profiles` | `id`, `name`, `parent_profile_id` NULL, `created_at` | PK; `parent_profile_id` FK RESTRICT (shared history, outside the tree), indexed; `UNIQUE (name)` |
| `config_versions` | `id`, `profile_id`, `revision`, `parent_version_id` NULL, `effective` JSON, `hash`, `schema_version`, `note`, `created_at` | PK; `profile_id` and `parent_version_id` FK RESTRICT, indexed; `UNIQUE (profile_id, revision)`; append-only triggers |
| `run_snapshots` | `id`, `kind` (CHECK `ingestion\|retrieval\|generation\|judge`), `canonical` JSON, `hash`, `created_at` | PK; `UNIQUE (kind, hash)`; append-only triggers |

Global, not owned by a knowledge base. Secrets are never stored in a snapshot.

Triggers on `config_versions` and `run_snapshots` abort `UPDATE` and `DELETE`. Consumer contract (all in `app/pipeline_config.py` and `app/snapshots.py`): T07, T14, T15, T17 and T18 call `create_snapshot(session, kind=..., config_version_id=..., ...)` and read only the stored snapshot afterwards; T07 and the wizard call `check_config` to validate before launching; T11 and T17 key variants with `index_variant_key`; config paths are the `PipelineConfig` dotted leaf paths from `GET /config-schema`.

### T07: runs, events, outbox

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `pipeline_runs` | `id`, `document_version_id`, `snapshot_id`, `status` (pending, running, completed, failed, retrying, cancelled), `idempotency_key`, `attempt`, `cancel_requested`, `celery_task_id`, `created_at`, `started_at`, `finished_at`, `heartbeat_at`, `error` JSON | PK; `document_version_id` FK CASCADE, indexed; `snapshot_id` FK RESTRICT; `UNIQUE (idempotency_key)` |
| `stage_executions` | `id`, `run_id`, `stage`, `attempt`, `status` (pending, running, completed, skipped, failed, retrying, cancelled), `counts` JSON, `artifact_refs` JSON, `checkpoint` JSON, `started_at`, `finished_at`, `duration_ms`, `error` JSON | PK; `run_id` FK CASCADE, indexed; `UNIQUE (run_id, stage, attempt)` |
| `pipeline_events` | `id`, `run_id`, `sequence`, `event_type`, `payload` JSON, `created_at` | PK; `run_id` FK CASCADE; `UNIQUE (run_id, sequence)` (the sequence is allocated inside the writing transaction) |
| `outbox` | `id`, `run_id`, `status` (`pending\|sent`), `attempts`, `created_at`, `sent_at` | PK; `run_id` FK CASCADE, indexed |

**Stage registry contract (T08 to T11).** A stage is a function `(StageContext) -> StageResult` added to `STAGES` in `app/ingestion/pipeline.py` under its name from `PIPELINE_ORDER`; `plan()` runs `upload` plus every registered stage, so a stage needs no change to the runner.

- `StageContext` (frozen): `run_id`, `document_version_id`, `attempt`, `snapshot` (the stored snapshot dict, the only configuration a stage may read), `checkpoint` (from the previous attempt, or `None`), `artifact_dir` (`<storage_root>/runs/<run_id>/<stage>`), `emit(event_type, payload)`, `check_cancelled()` (raises `InterruptedError` once cancel was requested; call it between work items), `save_checkpoint(dict)`, `write(fn)` (runs `fn(session)` in one write transaction; a no-op once a newer attempt owns the run, so a stale attempt cannot write artifact rows).
- `StageResult` (frozen): `counts`, `artifact_refs` (each `kind`, `path` relative to `storage_root`, `sha256`, `bytes`), optional `checkpoint`.
- Write each artifact to a temporary file in `artifact_dir`, then `os.replace` it onto the final name, so a crash never leaves a half file under a final name.
- Errors: raise `TransientStageError` for a failure worth retrying (bounded, with backoff) or `StageError` for a final failure; the text of both is stored and shown (write cause and fix, no document text). Any other exception fails the stage with a generic message. Stored errors are `{code, message, correlation_id}` (`stage_transient`, `stage_failed`, `retries_exhausted`, `worker_lost`), never a stack trace.
- Events (`pipeline_events`, per-run gap-free `sequence`): `run.created`, `run.<status>`, `run.retrying`, `stage.updated`, plus stage-defined ones such as `chunk.progress` through `emit`.

### T08: artifacts

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `artifacts` | `id` (run-scoped uuid5), `run_id`, `document_version_id`, `kind` (`raw_partition_json\|elements_enriched\|image\|table_image\|formula_crop`), `relative_path`, `mime`, `sha256`, `bytes`, `width_px`, `height_px`, `page_number`, `element_id`, `bbox_pts` JSON, `provenance` JSON, `created_at` | PK; `run_id` FK CASCADE; `document_version_id` FK CASCADE; index `(run_id, kind)`, index `(document_version_id)` |

**T08 additions.**

- Seam: `StageContext.write(fn)` is the only stage write path (one SQLite writer), and `StageError` carries a stage-written message; `partition` is registered in `STAGES` and runs hi_res in a child process.
- Final artifact path: `artifacts/{kb_id}/{document_id}/{document_version_id}/{run_id}/partition/` (`elements_raw.json`, `elements.json`, `el_{order}_{sha8}.{jpg|png}` crops), removed with the document.
- Routes: `GET /api/v1/artifacts/{id}` (bytes, `nosniff`, SHA-256 ETag), `GET /api/v1/pipeline-runs/{run_id}/elements` (filters, `limit` at most 200) and `GET /api/v1/pipeline-runs/{run_id}/elements/{element_id}`.
- Stage `counts` keys: `elements`, `by_category`, `pages`, `images`, `tables`, `formula_candidates`, `uncertain`; the run view cards read the same file.

### T09: chunks

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `chunks` | `id` (run-scoped uuid5, equals the Chroma record id), `run_id`, `document_version_id`, `ordinal`, `strategy`, `section_title`, `section_path` JSON, `original_text`, `pages` JSON, `page_start`, `page_end`, `source_elements` JSON, `asset_refs` JSON, `table_html`, `bboxes` JSON, `association` JSON, `content_hash`, `params` JSON, `modalities` JSON NULL, `summarization_required` BOOL NULL, `classification` JSON NULL, `status`, `skip_reason`, `created_at` | PK; `run_id` FK CASCADE; `document_version_id` FK CASCADE; `UNIQUE (run_id, ordinal)`; indexes on `(run_id)` and `(document_version_id)` |

**T09 additions.**

- Module `app/ingestion/chunk.py`: `build_chunks` (pure, all five strategies in a dict of functions), `coverage`, `chunk_stage`, `classify_chunk`, `classify_stage`; routes `POST /api/v1/chunk-preview` (`app/api/chunk_preview.py`, no writes) and `overrides` on `POST /api/v1/documents/{id}/ingest`.
- Status flow of a chunk row: `chunked` (after the chunk stage), `classified` (after classify), `skipped` (empty element, `skip_reason` `empty`).
- Stage `counts` keys: chunk: `strategy`, `effective_params`, `library_versions`, `tokenizer` (count/token only), `chunks`, `skipped`, `visual_elements` {`total`, `associated`, `standalone`, `dropped`}, `table_chunks` (not `tables`: the run view sums that key over stages and would double the partition's count), `empty_elements`, `association_methods`; classify: `classified`, `skipped`, `summarization_required`, `text_only`, `by_modality`, `uncertain`.
- Immutability: trigger `chunks_original_immutable` aborts an UPDATE of the original columns, `chunks_no_replace` aborts an INSERT of an existing id; DELETE stays allowed for reruns and cascades.

### T10: search representations

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `search_representations` | `id`, `chunk_id`, `run_id`, `representation_type` (`original_text\|ai_search_text`), `status` (`completed\|skipped\|failed`), `skip_reason`, `search_text`, `formula_transcriptions` JSON, `warnings` JSON, `model`, `provider_model`, `prompt_version_id`, `prompt_hash`, `schema_version`, `ai_input` JSON, `ai_output` JSON, `usage` JSON, `duration_ms`, `cost` NUMERIC NULL, `currency` NULL, `cache_key`, `cache_hit`, `cache_source_id` NULL, `attempt`, `error` JSON, `vector_id` NULL, `created_at`, `updated_at` | PK; `chunk_id` FK CASCADE, `UNIQUE (chunk_id)`; `run_id` FK CASCADE; `prompt_version_id` FK RESTRICT; `cache_source_id` FK SET NULL; indexes `(run_id, status)` and `(cache_key)` |

### T11: embeddings and index variants

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `index_variants` | `id`, `knowledge_base_id`, `index_variant_key`, `diagnostic` BOOL, `ingestion_snapshot_id`, `created_by_run_id`, `base_variant_id` NULL, `source_manifest` JSON, `source_manifest_hash`, `collection_name`, `status` (`building\|ready\|failed\|purged`), `embedding_model`, `embedding_dimensions`, `distance_metric`, `embedding_params` JSON, `usage` JSON, `validation_report` JSON, `created_at`, `published_at`, `purged_at` | PK; `knowledge_base_id` FK CASCADE, indexed; `ingestion_snapshot_id` FK RESTRICT; `created_by_run_id` FK SET NULL (provenance, kept in `source_manifest`; the column is NULL-able); `base_variant_id` FK SET NULL; `UNIQUE (collection_name)`; partial unique `(knowledge_base_id, index_variant_key) WHERE status='building'` |
| `index_variant_documents` | `variant_id`, `document_version_id`, `run_id`, `removed_at` | PK `(variant_id, document_version_id)`; `variant_id` FK CASCADE; `document_version_id` FK CASCADE; `run_id` FK CASCADE |
| `index_records` | `run_id`, `chunk_id`, `status` (`indexed\|skipped\|failed`), `reason`, `representation_type`, `document_json`, `metadata_json`, `embedding_input_hash`, `token_estimate`, `vector` BLOB float32, `created_at` | PK `(run_id, chunk_id)`; `run_id` FK CASCADE; `chunk_id` FK CASCADE |
| `kb_chat_selection` | `knowledge_base_id`, `index_variant_id`, `selected_by` (`auto\|user`), `updated_at` | PK `knowledge_base_id` (FK CASCADE); `index_variant_id` FK CASCADE |
| `vector_cleanup_tasks` | `id`, `collection_name`, `where_json`, `status` (`pending\|done\|failed`), `attempts`, `last_error`, `created_at`, `updated_at` | PK; no FK (it must outlive the rows it cleans up) |

`variant_references` is a function, not a table: T11 knows chat selection and KB membership, T15 and T17 add their own references.

### T14: retrieval

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `retrieval_runs` | `id`, `message_id` NULL, `knowledge_base_id`, `index_variant_id`, `query`, `rewritten_query`, `rewrite_status`, `rewrite_prompt_version_id`, `rewrite_usage` JSON, `embedding_model`, `embedding_tokens_estimated`, `metric` JSON, `top_k`, `score_threshold`, `candidates` JSON, `selected_sources` JSON, `budgets` JSON, `metrics` JSON, `config` JSON, `retrieval_snapshot_id`, `status`, `error`, `created_at` | PK; `UNIQUE (message_id)`; `message_id` FK SET NULL; `knowledge_base_id` FK CASCADE; `index_variant_id` FK CASCADE; `rewrite_prompt_version_id` FK RESTRICT; `retrieval_snapshot_id` FK RESTRICT; indexes on `message_id`, `knowledge_base_id`, `created_at` |

Retrieval traces survive deletion of a source document (evidence reads as unavailable).

### T15: chat

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `conversations` | `id`, `knowledge_base_id`, `index_variant_id` (pinned, immutable), `title`, `created_at`, `updated_at` | PK; `knowledge_base_id` FK CASCADE; `index_variant_id` FK CASCADE (the pinned variant is deleted with its knowledge base); index `(knowledge_base_id, updated_at)` |
| `messages` | `id`, `conversation_id`, `role` (`user\|assistant`), `content`, `status` (`pending\|streaming\|completed\|failed\|interrupted`), `reply_to_message_id`, `idempotency_key`, `request_hash`, `model`, `usage` JSON, `latency_ms` JSON, `cost` JSON, `error`, `abstained`, `citation_warnings` JSON, `retrieval_run_id`, `generation_snapshot_id`, `created_at`, `completed_at` | PK; `conversation_id` FK CASCADE; `reply_to_message_id` and `retrieval_run_id` FK SET NULL; `generation_snapshot_id` FK RESTRICT; `UNIQUE (conversation_id, idempotency_key)` for user messages; index `(conversation_id, created_at)` |
| `message_events` | `message_id`, `sequence`, `event_type`, `payload` JSON, `created_at` | PK `(message_id, sequence)`; `message_id` FK CASCADE |
| `citations` | `id`, `message_id`, `source_id`, `chunk_id`, `document_id`, `document_version_id`, `filename`, `section_path`, `pages` JSON, `primary_page`, `element_refs` JSON, `bbox_frac` JSON, `marker_spans` JSON, `reference_status`, `support_status`, `created_at` | PK; `message_id` FK CASCADE; `UNIQUE (message_id, source_id)`; chunk and document ids are plain denormalized columns so a citation survives document deletion |

### T16: evaluation datasets

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `evaluation_datasets` | `id`, `name`, `description`, `created_at`, `archived_at` NULL | PK; `UNIQUE (name)` |
| `dataset_versions` | `id`, `dataset_id`, `revision`, `parent_version_id` NULL, `content_hash`, `source_manifest` JSON, `rubric` JSON, `note`, `created_at` | PK; `dataset_id` FK RESTRICT; `UNIQUE (dataset_id, revision)`; `UNIQUE (dataset_id, content_hash)`; immutable |
| `evaluation_cases` | `id`, `version_id`, `case_id` (stable across versions), `position`, `question`, `expected_answer`, `answer_criteria` JSON, `evidence_anchors` JSON (never chunk ids), `modality`, `category`, `difficulty`, `answerable`, `parent_case_id` NULL | PK; `version_id` FK RESTRICT; `UNIQUE (version_id, case_id)` |

### T17: experiments

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `experiments` | `id`, `name`, `dataset_version_id`, `manifest` JSON, `manifest_hash`, `source_manifest_hash`, `status` (`draft\|queued\|running\|completed\|completed_with_failures\|cancelled\|budget_stopped\|failed`), `repetitions`, `case_concurrency`, `include_followups`, `cost_ceiling_usd` NULL, `max_llm_calls`, `cancel_requested`, `idempotency_key` NULL, `created_at`, `started_at`, `finished_at`, `error` | PK; `dataset_version_id` FK RESTRICT; `UNIQUE (idempotency_key)` |
| `experiment_variants` | `id`, `experiment_id`, `label`, `position`, `index_variant_id`, `retrieval_snapshot_id`, `generation_snapshot_id`, `judge_snapshot_id`, `factors` JSON | PK; `experiment_id` FK CASCADE; `index_variant_id` FK RESTRICT (the one deliberate block, see the rule); `retrieval_snapshot_id`, `generation_snapshot_id` and `judge_snapshot_id` FK RESTRICT; `UNIQUE (experiment_id, label)`; `UNIQUE (experiment_id, index_variant_id, retrieval_snapshot_id, generation_snapshot_id)` |
| `evaluation_runs` | `id`, `experiment_id`, `experiment_variant_id`, `repetition`, `status`, `started_at`, `finished_at` | PK; FKs CASCADE; `UNIQUE (experiment_variant_id, repetition)` |
| `evaluation_results` | `id`, `evaluation_run_id`, `experiment_id`, `experiment_variant_id`, `repetition`, `case_id`, `status` (`pending\|running\|succeeded\|failed\|cancelled`), `attempt`, `attempts` JSON, `question_sent`, `rewritten_query`, `answer`, `candidates` JSON, `selected_sources` JSON, `citations` JSON, `trace_ref` JSON, `usage` JSON, `retrieval_ms`, `generation_ms`, `total_ms`, `cost_usd` NULL, `error_code`, `error_message`, `started_at`, `finished_at` | PK; FKs CASCADE; `UNIQUE (experiment_variant_id, repetition, case_id)` is the idempotency key |
| `experiment_events` | `experiment_id`, `sequence`, `event_type`, `payload` JSON, `timestamp` | PK `(experiment_id, sequence)`; `experiment_id` FK CASCADE |

An experiment references index variants with RESTRICT, so a knowledge base that backs an experiment cannot be deleted silently. T17 owns the contract: the KB delete handler must turn that `IntegrityError` into a 409 (it would be a 500 today, but no experiment table exists until T17), with the warning and the explicit path.

### T18: evaluation metrics

| table | columns | keys, FK `ondelete`, uniques, indexes |
|---|---|---|
| `evaluation_result_metrics` | `result_id`, `metrics_version`, `recall` JSON, `reciprocal_rank`, `citations_total`, `citations_valid`, `citations_on_anchor`, `anchor_hits` JSON, `computed_at` | PK `result_id` (FK CASCADE) |
| `evaluation_judgments` | `id`, `result_id`, `judge_snapshot_id`, `prompt_version_id`, `model` (requested and returned), `output` JSON, `usage` JSON, `cost_usd` NULL, `latency_ms`, `status`, `error`, `created_at` | PK; `result_id` FK CASCADE; `judge_snapshot_id` and `prompt_version_id` FK RESTRICT; `UNIQUE (result_id, judge_snapshot_id)` |
| `evaluation_reviews` | `id`, `judgment_id`, `correctness` NULL, `faithfulness` NULL, `note`, `created_at` | PK; `judgment_id` FK CASCADE; append-only |

### Cascade owner of each table from `knowledge_bases.id`

| table | path from `knowledge_bases.id` | cascade owner |
|---|---|---|
| `documents` | direct | T04 |
| `document_versions` | `documents` | T04 |
| `pipeline_runs`, `stage_executions`, `pipeline_events`, `outbox` | `document_versions` | T07 |
| `artifacts` | `pipeline_runs` and `document_versions` | T08 (also removes the files) |
| `chunks` | `pipeline_runs` | T09 |
| `search_representations` | `chunks` | T10 |
| `index_variants`, `kb_chat_selection` | direct | T11 (also removes Chroma collections) |
| `index_variant_documents`, `index_records` | `index_variants`, `pipeline_runs` | T11 |
| `conversations`, `messages`, `message_events`, `citations` | direct, then `conversations` | T15 |
| `retrieval_runs` | direct | T14 |
| `experiment_variants` and below | not cascaded; RESTRICT through `index_variants` | T17 |

Not owned by a knowledge base: `prompts`, `prompt_versions`, `prompt_defaults` (T05), `config_profiles`, `config_versions`, `run_snapshots` (T06), `evaluation_datasets`, `dataset_versions`, `evaluation_cases` (T16), `experiments` (T17), `vector_cleanup_tasks` (T11).
