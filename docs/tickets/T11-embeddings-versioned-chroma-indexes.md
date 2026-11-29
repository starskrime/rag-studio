# T11 — LangChain Documents, Embeddings and Versioned Chroma Indexes

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T10 (transitively T01–T09)

## Objective
Turn persisted chunks and their search representations into one LangChain `Document` per chunk, embed them explicitly, and index them into a dedicated ChromaDB collection per immutable index variant, validated before it becomes eligible for chat. This delivers stages 6–9 of the pipeline (`prepare_documents`, `embed`, `index`, `validate`) and the lifecycle that keeps historical indexes isolated and reproducible (invariants 8, 9, 12).

## Context
- §3 "LangChain documents and embeddings": `page_content` rule, metadata list, batched `OpenAIEmbeddings`, deterministic IDs, cosine, collection per variant, validation before ready, no partial or duplicate exposure, orphan reconciliation, retryable deletion.
- §17 `index_variants` / `index_variant_documents`, no destructive overwrite, explicit purge; §21 Chroma HTTP server, SQLite authoritative, staging then publish, scalar metadata, explicit embed stage then `Chroma.add_documents` (D22); §16 embedding/Chroma config groups; §9 idempotent upserts, no DB transaction during AI calls; §20 `GET /knowledge-bases/{id}/index-variants`, `GET /index-variants/{id}`.
- Stage code lives in `backend/app/ingestion/index.py` and is registered with the T07 stage runner (D5).

## Scope
- Run and variant model (plan D15): a run covers one document version. `prepare_documents` and `embed` work on that run's chunks and persist per run in `index_records`. `index` creates the run's new index variant: its members are this run plus the member runs carried forward from the KB's newest `ready` variant with the same `index_variant_key` (T06), minus other versions of the same document and deleted documents. Carried-forward records are copied from `index_records` (stored vectors), so they are never re-summarized or re-embedded, and the older variant is left untouched.
- `prepare_documents`: one `langchain_core.documents.Document` per eligible chunk of the run (`id=str(chunk_id)`), persisted in `index_records`.
- `embed`: `embedding_model()` (added to T10's `app/ai.py`, honouring `RAG_FAKE_AI`) wrapping `OpenAIEmbeddings` with explicit `model` and `dimensions` in `CacheBackedEmbeddings` (namespace = embedding model + dimensions), batched, bounded concurrency, vectors computed once and written to the cache, vectors and token estimates persisted in `index_records` (the inspectable record, consistent with the cache), reuse of identical prior embeddings by `embedding_input_hash`.
- `index`: create the variant row and collection, then open the collection through `chroma_store(variant)` and call `Chroma.add_documents(documents, ids=<str(chunk_id)>)` for all member runs (cosine by default; D22). Vectors come from the cache, so no OpenAI call is made, and a retry is an idempotent re-upsert.
- `validate`: counts, dimensions, IDs, parent references, collection configuration; then atomic publish.
- Tables and migration: `index_variants`, `index_variant_documents`, `index_records`, `kb_chat_selection`, `vector_cleanup_tasks`.
- APIs: `GET /knowledge-bases/{id}/index-variants`, `GET /index-variants/{id}`, `PUT /knowledge-bases/{id}/chat-variant`, `POST /index-variants/{id}/purge`.
- Orphan reconciliation, vector cleanup on document delete (fills the hook T04 left), chat-eligible variant selection per KB.
- Minimal UI: variant list and detail (status, embedding info, validation report, select-for-chat, purge dialog) on the Documents/KB area using T02 components.
- Docs: `docs/decisions.md` (publish model, reuse, auto-select), `docs/limitations.md` (token counts are estimates).

## Out of scope
- Chunk creation, section paths, classification (T09); search-text generation and its failures/retry (T10); stage runner, retry endpoint, SSE, outbox (T07); config schema and pricing config (T06); snapshot creation (T06/T07).
- Vector browsing, similarity search UI (T13); query embedding at retrieval time, filtering for chat, evidence resolution (T14); conversations that pin variants (T15); experiment variant matrices (T17).
- Hybrid/sparse search, reranking, multi-vector, native image embeddings (spec §13).

## Dependencies
T10 (search representations, chunk statuses), T09 (`chunks`), T07 (stage runner, `stage_executions`, events, snapshot-before-enqueue), T06 (embedding/Chroma/pricing config, `run_snapshots`), T04 (document delete hook), T03 (DB conventions), T01 (Chroma 1.5.9 server in Compose, `OPENAI_API_KEY`, `APP_ENV`), T10 (`app/ai.py` and the `RAG_FAKE_AI` switch this ticket extends to embeddings).

## Technical implementation guidance
### Libraries & native APIs
- `langchain_core.documents.Document`; `langchain_openai.OpenAIEmbeddings(model=..., dimensions=..., chunk_size=batch_size, max_retries=..., request_timeout=..., check_embedding_ctx_length=False)` and `aembed_documents` (default model is ada-002, so always pass `model`).
- `langchain_chroma.Chroma(client=chromadb.HttpClient(host=<chroma service>, port=<port>), collection_name=<variant collection>, embedding_function=embedding_model(...))` with cosine set via `collection_configuration={"hnsw": {"space": "cosine"}}` or `collection_metadata`, whichever the pinned version supports (Research first); no `persist_directory` because API and worker are separate processes (spec §21). `add_documents(documents, ids=[...])`; `get(ids|where, limit, offset, include=["embeddings","documents","metadatas"])`; `delete(ids=...)`; `delete_collection()`.
- `langchain.embeddings.CacheBackedEmbeddings.from_bytes_store(underlying, store, namespace=f"{model}:{dimensions}")` so `add_documents` reads vectors from the cache and never calls OpenAI again (no double embedding).
- Raw `chromadb` client only for what `Chroma` does not expose: listing collections (reconciliation, verification step), reading collection `configuration` (validate, detail API), `get_max_batch_size()` and, if `Chroma` has no count, `count()`. Each is named in Research first.
- `tiktoken.get_encoding("cl100k_base")` for token counts. Counts are estimates because `OpenAIEmbeddings` returns no usage; label `estimated: true` everywhere (API, UI, DB).
- numpy float32 `tobytes()` for the vector BLOB.

### Constraints
- Functions only (`prepare_documents`, `embed`, `index`, `validate`, `reconcile_collections`, `purge_variant`); no Chroma abstraction layer, no store class. A cached module-level `chroma_client()` and `chroma_store(variant)` (D22) are the only shared helpers.
- `page_content` = `search_representations.search_text` from T10 for every eligible chunk: for text-only chunks T10 already stored the original text (with the optional `summarization.prefix_section_title` prefix), for multimodal chunks the successful AI `search_text`, for a diagnostic snapshot (D17) the original text. This ticket applies no prefix or rewrite of its own. Never a summary replacing original text; no AI text for text-only chunks.
- Diagnostic snapshots (D17): the variant gets `diagnostic=true`; it is never auto-selected and `PUT .../chat-variant` rejects it with 409 `diagnostic_variant`. Carry-forward only joins variants with the same key, and the key includes `diagnostic`, so diagnostic and normal records never mix.
- A multimodal chunk without a successful search representation fails `prepare_documents` listing chunk IDs (no silent substitution). Chunks T09/T10 marked empty or skipped with a reason are excluded and counted with reason. Retry after T10 retries failed chunks.
- Metadata is scalar only, no `None` (omit absent keys): `chunk_id`, `document_id`, `knowledge_base_id`, `document_version` (version id), `index_variant_id`, `index_version` (variant revision label), `section` (str), `pages` ("3,4"), `page_start`, `page_end`, `modalities` ("text,table"), `has_image`, `has_table`, `has_formula`, `text_only` (bool flags used for filters), `representation_type` (`original_text`|`ai_search_text`), `original_artifact_ref` (relative storage path or `chunk:<id>`), `content_hash`. No base64, no provenance blobs.
- Chroma record ID = `str(chunk_id)` (already a deterministic UUID, T09); unique inside the variant collection.
- Never mutate a published collection. The only writes to one are `purge` and document-delete cleanup (explicit user actions).
- No SQLite transaction open during OpenAI or Chroma calls. Run async embedding inside the sync worker via one `asyncio.run` per stage; semaphore bounds concurrency.

### Data contracts
- `index_variants`: `id` UUID, `knowledge_base_id` FK, `index_variant_key` (from the ingestion snapshot), `diagnostic` bool, `ingestion_snapshot_id` FK `run_snapshots` (of the creating run), `created_by_run_id` FK, `base_variant_id` NULL FK (the variant it carried forward from), `source_manifest` JSON (sorted list of document_id, document_version_id, checksum, filename, run_id), `source_manifest_hash` (sha256 of the sorted document checksums only, so variants in different KBs over the same PDFs compare equal for T17), `collection_name` unique (`idx_<uuid hex>`), `status` (`building`, `ready`, `failed`, `purged`), `embedding_model`, `embedding_dimensions`, `distance_metric`, `embedding_params` JSON (batch_size, encoding_name, tiktoken version), `usage` JSON (`tokens_estimated`, `estimated: true`, `requests`, `reused_count`, `cost` null unless pricing configured), `validation_report` JSON, `created_at`, `published_at`, `purged_at`.
- Partial unique index `UNIQUE(knowledge_base_id, index_variant_key) WHERE status='building'`: at most one variant per KB and key is being built. A run whose `index` stage cannot insert because another is building raises `TransientStageError("variant_busy")` and the T07 runner retries it with backoff; `index` and `validate` copy stored vectors only (no AI calls), so the window is short. If the attempt bound is exhausted the run fails with `variant_busy` and Retry resumes at `index`.
- `index_variant_documents(variant_id, document_version_id, run_id, removed_at)` PK `(variant_id, document_version_id)`; `run_id` names the run whose chunks and records the variant uses. `kb_chat_selection(knowledge_base_id PK, index_variant_id FK, selected_by 'auto'|'user', updated_at)`.
- `index_records(run_id, chunk_id)` PK: `status` (`indexed`,`skipped`,`failed`), `reason`, `representation_type`, `document_json` (the `Document` as dict, without `index_variant_id`), `metadata_json` (same; `index_variant_id` and `index_version` are added when writing into a variant's collection), `embedding_input_hash` (sha256 of page_content + model + dimensions), `token_estimate`, `vector` BLOB float32 (nulled only when no non-purged variant references the run), `created_at`. Owned here; T12 and T13 read it (join through `index_variant_documents.run_id`) and never write it. Vectors stored here (and in the cache, seeded from them on retry or carry-forward) are why a retry or carry-forward never re-embeds.
- `vector_cleanup_tasks`: `id`, `collection_name`, `where_json`, `status` (`pending`,`done`,`failed`), `attempts`, `last_error`, `created_at`, `updated_at`.
- Stage counts (to `stage_executions.counts`): prepare `{eligible, skipped, failed}`; embed `{texts, batches, reused, tokens_estimated}`; index `{upserted}`; validate `{expected, found, dimension_ok, ids_ok, parents_ok}`. Per-batch progress events go through the T07 runner.
- `GET /knowledge-bases/{id}/index-variants?status=&limit=&offset=` returns `{items:[{id,status,embedding_model,embedding_dimensions,distance_metric,record_count,created_at,published_at,is_chat_selected}],total}`. `GET /index-variants/{id}` adds `collection_name`, `source_manifest`, `ingestion_snapshot_id`, `run_id`, `usage`, `validation_report`, live `chroma_count`, collection `configuration`, `references` (e.g. `{chat_selection: true}`). `PUT /knowledge-bases/{id}/chat-variant {"index_variant_id"}` returns 200. `POST /index-variants/{id}/purge {"acknowledge_reproducibility_loss": true, "confirm_collection_name": "..."}` returns 200 with status `purged`. Errors use the T01 envelope: 404 unknown or other-KB variant, 409 variant not `ready` or still referenced where a rule forbids it, 422 missing acknowledgement or name mismatch.

### Persistence
- One Alembic migration. Publish is one short SQLite transaction (`status=ready`, `published_at`; if the KB has no `kb_chat_selection`, or its selection is `selected_by='auto'` and points at this variant's `base_variant_id`, the selection moves to the new variant with `selected_by='auto'`; a `user` selection is never changed; diagnostic variants are never selected). This is how a second uploaded document becomes chat-eligible without a manual step. The collection exists from `building`; eligibility is read only from SQLite. Retry of a run reuses the same variant row (found by `created_by_run_id`) and collection (idempotent upserts).
- `variant_references(variant_id)` (function) reports what blocks silent removal; T11 knows chat selection and KB membership, T15 and T17 add their own references when they land. Purge always needs the acknowledgement, deletes the Chroma collection, nulls `index_records.vector` for member runs that no other non-purged variant still uses, keeps all rows (lineage), sets `purged`, and clears chat selection if it pointed there.
- Document delete (T04 hook): in the same transaction insert `vector_cleanup_tasks` per containing variant (`where={"document_id": ...}`) and set `index_variant_documents.removed_at`; a worker drains tasks with bounded backoff, idempotent.

### Configuration options
Consumed from the T06 schema (use its names and defaults, do not redefine): `embedding.model` (spec candidate `text-embedding-3-small`), `embedding.dimensions` (1536 default for that model), `embedding.batch_size`, `embedding.concurrency`, `embedding.timeout_s`, `embedding.max_retries`, `vector_index.distance_metric` (default `cosine`; `l2`, `ip` allowed), supported creation-time HNSW settings, pricing for embeddings (cost shown only when set).

### Edge cases
Zero eligible chunks (fail with an actionable message, never publish an empty variant); input above the embedding context limit (mark that chunk failed with reason, no silent truncation); returned vector length differs from `dimensions` (fail stage); embedding model unknown to tiktoken mapping (explicit encoding, still estimated); existing collection with a different space or dimension on retry (fail, never reuse); upsert batch above `get_max_batch_size()` (split); Chroma unreachable (retryable error); worker killed between embed and index (vectors already in `index_records`, retry makes zero embedding calls); same document set re-indexed with identical settings (reuse by `embedding_input_hash`); `OPENAI_API_KEY` missing (stage fails with `openai_not_configured`).

### Research first
- Verify `CacheBackedEmbeddings` and its byte store (shared by API and worker) in the pinned langchain version: namespacing by model + dimensions, that `add_documents` and search hit the cache with zero OpenAI calls, extra deps. If it needs heavy extra deps, fallback is a ~10-line `Embeddings` subclass returning the stored vectors by text hash, recorded in `docs/decisions.md`.
- Pinned `langchain-chroma`: how to set cosine (`collection_configuration` vs `collection_metadata`), whether `add_documents` batches under `get_max_batch_size()`, whether `Chroma.get` accepts `where/limit/offset/include`, how to count records, and which operations need the raw client (list collections, read `configuration`, batch size); name each one used.
- Does `OpenAIEmbeddings(check_embedding_ctx_length=False)` send raw strings and avoid LangChain's split-and-average? Max texts and tokens per embeddings request (UNVERIFIED, research §3).
- Encoding for v3 embedding models (`cl100k_base`, UNVERIFIED); tiktoken offline cache (`TIKTOKEN_CACHE_DIR`) in the worker image.
- Numeric value of `client.get_max_batch_size()` on the 1.5.9 server; read-back of collection `configuration` (raw client) to confirm cosine; whether `None` metadata is rejected (omit anyway); whether `collection.modify(name=)` exists (not relied on).
- Run scope is settled (plan D15: one document version per run, multi-document variants by carry-forward). Measure the carry-forward copy time for the sample paper's records and record it, so the `variant_busy` retry bound in T07's deployment config is set from a measured number.
- Chroma 1.5.9 `delete(where=...)` on an HTTP collection; behaviour of a collection deleted while a query is running.

### Security & reliability
Never log vectors, request bodies or keys; redact in structured logs. Chroma is not exposed on the host. Validate `confirm_collection_name` to avoid wrong-target purge. `OpenAIEmbeddings` retries multiply with ours, so set one layer. Reconciliation runs on worker start (Celery `worker_ready`) and after a failed run: delete Chroma collections with prefix `idx_` that have no SQLite row (log each); mark `building` variants whose run is terminal and unretried as `failed` and keep their collection for retry until purged; flag `ready` variants whose collection is missing (`chroma_count` null in the detail API, no deletion).

## Acceptance criteria
1. Given a text-only chunk and a multimodal chunk with a successful search text, when `prepare_documents` runs, then the first `Document.page_content` equals its original text byte for byte (prefixed only if configured), the second equals the AI `search_text`, and both carry every metadata key listed above with scalar values only.
2. Given a multimodal chunk whose summarization failed, when `prepare_documents` runs, then the stage is `failed`, lists that chunk ID, and no variant is published; after T10 retry succeeds and the stage is retried, it passes.
3. Given 100 eligible chunks and `batch_size=32`, when `embed` runs, then at most `max_concurrency` batches are in flight, `index_records.vector` holds 100 vectors of `embedding_dimensions` length, and `usage.tokens_estimated` is stored with `estimated: true`; the UI and API never show it as provider usage.
4. Given vectors exist for a run and the worker dies after `embed`, when the run is retried, then zero embedding requests are made and `index` re-upserts the same IDs via `add_documents` (collection count stays equal to eligible chunks).
5. Given a new variant, when `index` completes, then the Chroma collection `idx_<id>` exists with `configuration.hnsw.space == "cosine"`, IDs equal `str(chunk_id)`, and `documents`/`metadatas` match `index_records`.
6. Given a collection with a dropped record, a wrong-dimension vector, or a metadata `knowledge_base_id` that differs from the variant's KB, when `validate` runs, then it fails with a report naming the problem and the variant stays `building`/`failed`, never `ready`.
7. Given all checks pass, when `validate` publishes, then `status=ready` and `published_at` are set in one transaction, the KB's `kb_chat_selection` is set to it if none existed, and a variant still `building` is never returned as chat-eligible.
8. Given variant A is `ready`, when variant B (different chunking or embedding dimensions) is built and published, then A's collection count and records are unchanged and still queryable, and B uses a separate collection.
9. Given `PUT .../chat-variant` with a variant of another KB, a `building` variant, or a `purged` variant, then the response is 404/409/409 respectively and the selection is unchanged.
10. Given a collection `idx_x` with no SQLite row and a `building` variant for a cancelled run, when reconciliation runs, then the orphan is deleted and logged, the variant is marked `failed` (collection kept for retry), and a `ready` variant is untouched.
11. Given a referenced variant, when `POST /index-variants/{id}/purge` is sent without `acknowledge_reproducibility_loss: true`, then 422 and nothing changes; with acknowledgement and matching name, the collection is deleted, rows are kept, status is `purged`, and chat selection is cleared.
12. Given a document in two variants, when the document is deleted, then cleanup tasks remove its vectors from both collections; with Chroma down the tasks stay `pending` with `attempts` rising and complete after Chroma returns; other documents' vectors remain.
13. Given the Chroma container restarts, when the variant detail is fetched, then `chroma_count` equals `record_count` (persistence).
14. UI: the variant list shows status, model, dimensions, metric, record count and an "estimated tokens" label; select-for-chat and purge (with acknowledgement checkbox and typed name) work, loading/empty/error states are present, and it holds at 1440/1024/390 px without horizontal overflow.
15. Given no `OPENAI_API_KEY`, when the live embedding test is requested, then it is reported Blocked (D11); mocked-embedding tests still pass.
16. Given a KB with ready variant A (document 1, key K, auto-selected), when document 2 is uploaded and its run publishes, then variant B has both documents in `index_variant_documents`, document 1's records were copied with zero embedding and zero chat-model calls, A's collection count is unchanged, and the chat selection moved to B (`auto`); given a `user` selection on A, it stays on A.
17. Given two runs with the same KB and key reaching `index` together, then exactly one variant is `building` at a time, the other run records a `retrying` attempt with `variant_busy`, and the final variant contains both documents.
18. Given a run whose snapshot has `diagnostic: "raw_text_only"`, then its variant has `diagnostic=true`, is not auto-selected, and `PUT .../chat-variant` with it returns 409 `diagnostic_variant`.

## Testing requirements
- Unit: `prepare_documents` rule and metadata scalar-only validator (guards the §3 contract and Chroma type limits); token estimate labelled estimated (prevents false usage claims); batching and concurrency bound with a counting fake embedder (guards rate limits); `validate` detects missing ID, wrong dimension, dangling parent (guards no-bad-publish); deterministic IDs stable across runs (guards idempotency).
- Integration (file-backed SQLite, real Chroma 1.5.9 server, `DeterministicFakeEmbedding` or fake provider): full four-stage flow publishes; carry-forward of a second document with zero embed calls for the first (AC16); concurrent same-key runs (AC17); old variant stays queryable after a new one publishes; different dimensions in separate collections; metadata `where` filter on `knowledge_base_id`; dimension mismatch on retry rejected; restart persistence with a fresh client.
- API: variant list/detail shapes, 404 cross-KB, chat-variant 404/409 cases, purge 422/200 and name mismatch.
- Failure recovery: kill between embed and index then retry makes zero embed calls; orphan reconciliation; document-delete cleanup retry with Chroma stopped then started.
- Frontend E2E (Playwright, fake provider): upload fixture PDF, open variant list, select and purge a variant; asserts estimated label and acknowledgement gate.
- `live` (opt-in): real `text-embedding-3-small` on the Transformer paper chunks, 1536 dimensions, collection count equals eligible chunks.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Migration applies on a fresh and an existing DB; no collection is ever mutated outside purge and document-delete cleanup.
- Reconciliation runs on worker start and is covered by a test.
- No placeholder variant data in the UI; `docs/decisions.md` records publish model, reuse-by-hash, auto-select, and any T07 manifest conflict.

## Verification steps
```bash
cd backend && uv run pytest tests/unit -k "index or embed or prepare" -q
cd backend && uv run pytest tests/integration -k "index or variant or chroma" -q
cd backend && uv run pytest -m live -k embed -q   # needs OPENAI_API_KEY, else report Blocked
cd frontend && npx playwright test e2e/index-variants.spec.ts
API=http://localhost:8000/api/v1
curl -s "$API/knowledge-bases/$KB/index-variants?status=ready" | jq '.items[] | {id,status,embedding_model,embedding_dimensions,record_count,is_chat_selected}'
curl -s "$API/index-variants/$VAR" | jq '{status,collection_name,chroma_count,record_count,usage,validation_report}'
curl -s -X PUT "$API/knowledge-bases/$KB/chat-variant" -H 'content-type: application/json' -d "{\"index_variant_id\":\"$VAR\"}"   # 200
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$API/index-variants/$VAR/purge" -H 'content-type: application/json' -d '{"acknowledge_reproducibility_loss":false}'   # 422
# raw client: Chroma (langchain) does not expose collection listing
docker compose exec api uv run python -c "import chromadb;c=chromadb.HttpClient(host='chroma',port=8000);print([x.name for x in c.list_collections()])"
docker compose restart chroma && sleep 5 && curl -s "$API/index-variants/$VAR" | jq '.chroma_count == .record_count'   # true
```
UI: Documents > upload the sample paper > wait until completed > open index variants: one `ready` variant, 1536 dimensions, cosine, tokens labelled "estimated"; click Select for chat; open Purge, confirm the button stays disabled until the checkbox and collection name are entered.
