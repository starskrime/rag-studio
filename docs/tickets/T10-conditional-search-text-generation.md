# T10 — Conditional multimodal search-text generation

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T09, T05 (T06, T07, T08 transitively)

## Objective
Register the `summarize` stage. Text-only chunks never reach an LLM: their original text becomes the search text and the stage records them as skipped (a success). Every chunk with an image, table, formula or mixed content gets exactly one structured multimodal ChatOpenAI call using the selected prompt version, and the full request, response, usage, duration, model and cost are persisted. Failures are visible and retryable per chunk, and never replaced by incomplete text.

## Context
Spec §3 Conditional summarization (the table of five content cases; inspect elements and assets; no LLM classification; empty chunks; one multimodal request per chunk with section context, original text, table HTML and image or equation crops; Pydantic output with `search_text`, formula transcriptions, warnings; record model, prompt version, inputs, output, usage, duration, status; bounded concurrency, timeouts, retries; cache key; no silent substitution; retry failed), §5 (summarization stage must show skipped count, AI count, failures, per-chunk reason, original versus generated text, usage; skipped is success), §17 (prompts only from persisted versions, restricted renderer, document content separate from trusted instructions, rendered messages recorded), §9 (no DB transaction during AI calls). T09 sets `chunks.summarization_required` and `modalities`. T05 supplies the `search_text` prompt versions and renderer, T06 the config, pricing and `estimate_cost`, T07 the runner.

## Scope
- `ingestion/summarize.py`: stage function, per-chunk worker function, cache lookup, call builder, retry classifier.
- `search_representations` table and migration (AI input, output, usage, cost, cache fields).
- Chunk-level progress events and stage counts, including usage and cost totals.
- Retry of only failed chunks when the stage or run is retried.
- A minimal read API for stage detail used by the run view: `GET /pipeline-runs/{id}/search-representations` (paginated, filters by status), so counts and per-chunk reasons are inspectable.
- Fake chat model test double and the full modality-combination test matrix. Opt-in live test.
- `backend/app/ai.py` with one plain function `chat_model(model, **params)` that every chat call in the project uses (T14, T15, T18 too), and the `RAG_FAKE_AI` switch (plan D18): when `RAG_FAKE_AI=1` the function returns a deterministic LangChain fake chat model whose model ID starts with `fake-`; the app refuses to start with it unless `APP_ENV=test`. T11 adds `embedding_model(...)` to the same module with the same switch. No class, registry or provider abstraction.
- The raw-text diagnostic branch (plan D17): when the snapshot has `diagnostic: "raw_text_only"`, no chunk is sent to the model; multimodal chunks get `representation_type=original_text`, `status=skipped`, `skip_reason=diagnostic_raw_text` and their original text (plus table text) as `search_text`; chunks with no text get `skip_reason=diagnostic_no_text` and no search text.

## Out of scope
Chunking and modality classification (T09). Prompt storage, versions and editing (T05). Model and pricing configuration, snapshots (T06). Documents, embeddings, Chroma, writing `vector_id` (T11). Chunk Inspector tabs for AI Input and AI Output (T12). Query rewrite and answer generation LLM calls (T14, T15).

## Dependencies
T09 (chunks, assets, classification), T05 (prompt version resolution and the restricted renderer), T06 (snapshot prompt text and hash, model params, pricing, capability flags), T07 (stage contract, events, retry), T08 (asset files via `artifacts`). Libraries: `langchain-openai` 1.8.5 (`ChatOpenAI`), `langchain-core` messages, `openai` exceptions, `pydantic`. Live work needs `OPENAI_API_KEY` (D11).

## Technical implementation guidance
### Libraries & native APIs
- `ChatOpenAI(model=..., temperature=<only if capability allows>, timeout=<config>, max_retries=0)` plus our own bounded retry (the SDK default of 2 retries would multiply with ours). Output limit through the parameter verified in Research.
- `llm.with_structured_output(SearchRepresentation, method="json_schema", include_raw=True, strict=True)` (set `method` explicitly; the `BaseChatOpenAI` default differs). Result: `{"raw": AIMessage, "parsed": ..., "parsing_error": ...}`; usage from `raw.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`); provider model from `raw.response_metadata`.
- Messages: `SystemMessage(render(...)["system"])` (T05's `render` already appends the code-enforced `search_text` boundary; add nothing else) and `HumanMessage(content=[{"type":"text","text":render(...)["user"]}, {"type":"image_url","image_url":{"url":"data:image/png;base64,...","detail":cfg}}, ...])`.
- `asyncio` with `asyncio.Semaphore(concurrency)` and `ainvoke`; the stage function is sync and calls `asyncio.run` once, an explicit boundary (the Celery worker has no running loop).
- Files: `backend/app/ingestion/summarize.py`; the `SearchRepresentation` and `FormulaTranscription` Pydantic schemas live there.
### Constraints
- The stage never calls an LLM for a chunk whose `summarization_required` is false, under any prompt version, model or config. This is checked before any call is built.
- Document content never goes into the system or instruction message. It is placed in its own clearly delimited human content block (untrusted data). The security suffix is code, not editable prompt text.
- The prompt text comes from the snapshot (`prompts.search_text`: template, hash, version ID) rendered through T05's `render` with exactly the variables T05 declares for `search_text`: `section_path`, `original_text`, `table_html`, `asset_labels` (pass `""` for absent optional values; T05 puts the untrusted ones only in the user template, which is the delimited human text block). A missing or unknown variable fails the stage before any call, with a config error. No hardcoded fallback prompt exists anywhere.
- No DB transaction is open during an LLM call. Each result is persisted in its own short transaction right after the call.
- Never fall back to original text or a partial result when a multimodal call fails: the chunk is `failed`, and downstream stages must not treat it as searchable.
### Data contracts
`search_representations(id, chunk_id FK UNIQUE, run_id FK, representation_type original_text|ai_search_text, status completed|skipped|failed, skip_reason, search_text, formula_transcriptions JSON, warnings JSON, model, provider_model, prompt_version_id, prompt_hash, schema_version, ai_input JSON, ai_output JSON, usage JSON, duration_ms, cost NUMERIC NULL, currency NULL, cache_key, cache_hit, cache_source_id NULL, attempt, error JSON, vector_id NULL, created_at, updated_at)`; index on `(run_id, status)` and `(cache_key)`.
- `skip_reason` values: `text_only`, `empty` (mirrors the T09 skip), `diagnostic_raw_text`, `diagnostic_no_text` (D17 only). T11 builds every `Document.page_content` from `search_representations.search_text` (text-only rows included), so the section-title prefix rule lives only here. Text-only rows: `representation_type=original_text`, `status=skipped`, `search_text` = original text, optionally prefixed by `section_title + "\n"` when the snapshot's `summarization.prefix_section_title` is true; no `ai_*` fields, no cost.
- `ai_input` JSON: the rendered text of each message exactly as sent, the section context, and for images only `{artifact_id, sha256, mime, width_px, height_px, detail}`; never base64. `ai_output` JSON: the parsed object plus the raw refusal or parsing error if any. `usage`: `{input_tokens, output_tokens, total_tokens, details}` as returned; `cost` computed with T06 `estimate_cost`, `NULL` when pricing is missing.
- Output schema: `search_text: str`, `formula_transcriptions: list[{element_id|artifact_id, latex, confidence_note}]`, `warnings: list[str]` (every field required for strict mode; empty lists, not omitted). Transcriptions are stored separately and never replace the original evidence.
- Cache key = sha256 of canonical JSON of `{chunk content_hash, rendered messages text, model, applied params, prompt_version_id and hash, schema_version, sorted asset sha256s}`. A hit copies the stored output into a new row with `cache_hit=true`, `cache_source_id`, `usage=NULL`, `cost=NULL`, and makes no call. Only `completed` rows are cache sources.
- Stage counts: `total`, `skipped_text_only`, `skipped_empty`, `ai_completed`, `cache_hits`, `failed`, `input_tokens`, `output_tokens`, `cost` (null when unavailable), `duration_ms`. Events: `chunk.progress` `{stage:"summarize", done, total, failed, skipped}` after each chunk. `GET /pipeline-runs/{id}/search-representations?status=&limit=&offset=` returns rows with chunk ID, status, skip reason, a short excerpt of original and generated text, usage, duration, cost, error (limit max 200).
### Persistence
Rows are upserted by `chunk_id`. A retry of the stage (or the run) selects only chunks whose row is missing or `failed`, plus never re-calls completed, skipped or cache-hit rows. Completed rows survive a failed stage. `attempt` counts the tries for the chunk; the last error stays in `error`.
### Configuration options
From the T06 `summarization` group: model, `prompt_version_id`, temperature (only where capability allows), `max_output_tokens`, `concurrency` (bounded by the deployment ceiling), `timeout_s`, `max_retries`, `image_detail`, `include_table_image`, `prefix_section_title`, `max_images_per_chunk`. Pricing from the snapshot.
### Edge cases
- Modality matrix (§3): image only, formula only, table only, text plus any of them, and any combination all produce one call. A `CompositeElement` containing a formula element is multimodal (T09 flag), a plain composite is not.
- Table chunk: send `table_html` as text and, if `include_table_image` and an asset exists, the table crop. Formula: the crop plus the extracted text, marked uncertain when T08 flagged it.
- More assets than `max_images_per_chunk`: fail the chunk with `error.code="too_many_assets"` and a message naming the config key. Do not drop assets silently.
- Missing asset file: chunk fails with `asset_unavailable`.
- Model refusal or `parsing_error`: failed, not retried (non-transient). Empty `search_text` after parsing: failed with `empty_output`.
- Transient errors (`openai.RateLimitError`, `APITimeoutError`, `APIConnectionError`, 5xx): retry with exponential backoff and jitter up to `max_retries`; a per-call timeout counts as transient. Auth and bad-request errors fail at once and the stage reports the cause.
- Cancellation: check `ctx.check_cancelled()` before launching each chunk; in-flight calls finish and are persisted.
- Unreadable or ambiguous content: the model returns `warnings`; they are stored and shown, and `search_text` is not blocked by them.
### Research first
- Verify, with one real call (opt-in, needs key), strict `json_schema` structured output with image blocks, `include_raw=True`, and `usage_metadata` together on the selected vision model (the T01 spike result is the starting point). Record the result in `docs/decisions.md`.
- Confirm the exact `ChatOpenAI` parameter for the output limit (`max_completion_tokens` versus `max_tokens`) and whether it is accepted by the chosen model; confirm that temperature is rejected for models flagged unsupported by the T06 catalog.
- Confirm how `provider_model` appears in `response_metadata` for `ChatOpenAI` in the pinned version.
- Confirm the placeholders T05 declares for `search_text` and the renderer's function name and return shape.
- Check strict-mode schema limits for the Pydantic model (all fields required, nesting depth) with the pinned `langchain-openai`.
- Decide, from measured behaviour, whether image `detail` defaults should be `auto` or higher; record only measured costs.
### Security & reliability
Treat document content, table HTML and image content as untrusted: delimiter block, no tool binding, no instruction from the content is acted upon. Base64 is built in memory per call and never logged or stored. Logs carry run, chunk ID and status, not content. Redact the API key from errors and from `ai_input`. Bounded concurrency and bounded retries cap spend. Persisting `ai_input` stores document text locally; note in docs that this is subject to local retention and that content is sent to OpenAI.

## Acceptance criteria
- AC1. Given a text-only chunk and a fake chat model, when the stage runs, then the model receives zero calls, the row has `status=skipped`, `skip_reason=text_only`, `representation_type=original_text`, `search_text` equal to the original text (unchanged), and the stage counts it under `skipped_text_only` without marking the stage failed.
- AC2. Given the same text-only chunk and two different `search_text` prompt versions, then both runs make zero calls.
- AC3. Given each non-text modality or combination (image, formula, table, text+image, text+table, text+formula, image+table, table+formula, all four, plus a `CompositeElement` with a formula element), then exactly one model call is made per chunk and the row is `completed` with `representation_type=ai_search_text`.
- AC4. Given a multimodal chunk, then the request has the trusted rendered prompt in the system message, the document content in a separate delimited human block, one `image_url` data-URL block per asset, and the stored `ai_input` contains artifact IDs and hashes but no base64.
- AC5. Given a completed call, then the row stores model, `provider_model` (when returned), prompt version ID and hash, schema version, parsed output, formula transcriptions separate from the original text, warnings, usage tokens, duration, and `cost` only when pricing is configured (otherwise null and shown as unavailable).
- AC6. Given a transient error on the first attempt and success on the second, then the chunk completes with `attempt=2`. Given persistent timeouts, then after `max_retries` the chunk is `failed`, `search_text` is null, and no fallback text is stored.
- AC7. Given a refusal, auth error or bad request, then exactly one attempt is made and the error code is persisted.
- AC8. Given 20 multimodal chunks and `concurrency=3`, then the fake model never observes more than 3 in-flight calls.
- AC9. Given an identical rerun (same chunk content, input, model, params, prompt version, schema version, asset hashes), then no model call is made, rows have `cache_hit=true` with `cache_source_id`, and any single change in one of those inputs causes a miss.
- AC10. Given a stage where 2 of 10 multimodal chunks failed, then the stage is `failed` with counts, 8 rows stay `completed`, and when the run is retried only those 2 chunks are called.
- AC11. Given a chunk with more assets than `max_images_per_chunk`, then it fails with `too_many_assets` and no call is made.
- AC12. Given a prompt version that uses an undeclared placeholder, then the stage fails before any call with a config error naming the placeholder.
- AC13. Given the run view (UI), then the summarize stage shows skipped text-only count, AI-processed count, failures, cache hits, token totals and cost (or "cost unavailable"), from the API, and the per-chunk list shows reason, status and error for failed chunks. Progress counts update from `chunk.progress` events, and reload shows the same numbers.
- AC15. Given a snapshot with `diagnostic: "raw_text_only"` (created directly with `create_snapshot` in the test), then the fake model receives zero calls for every chunk, multimodal chunks carry `skip_reason=diagnostic_raw_text`, text-less chunks `diagnostic_no_text`, and the same chunks under a normal snapshot each get exactly one call (the AC3 matrix stays green).
- AC16. Given `RAG_FAKE_AI=1` with `APP_ENV=development`, then the API and worker exit at startup with a message naming both variables; with `APP_ENV=test`, `chat_model()` returns the fake and stored `model` values start with `fake-`.
- AC14. (Live, opt-in) Given the real paper's Figure 1 chunk, a table chunk and the main attention-equation chunk with a real key, then each call returns a valid structured result with non-empty `search_text` and real usage figures. Without a key this criterion is reported Blocked: waits on the owner to add the key to `.env`.

## Testing requirements
- Unit (fake chat model, no network): modality matrix (AC3, parametrised over every combination; guards §3 and §11); text-only never calls under multiple prompt variants (AC1, AC2; mandatory §20 test); cache key sensitivity to each input and stability otherwise; retry classification and backoff cap; concurrency bound observation; message construction (separate untrusted block, image blocks, no base64 in stored input); `search_text` prefix option; no-substitution on failure; cost null versus computed; schema strict-mode validity of `SearchRepresentation`.
- Integration (file-backed SQLite, T07 runner, canned chunks and asset files, fake model): stage persists rows and events; failure then retry calls only failed chunks; cancellation between chunks; no open DB transaction during a call (the fake asserts it can write concurrently); mid-stage worker kill then resume.
- API: `search-representations` pagination, filter, 422 on `limit` above max.
- Frontend E2E (`frontend/e2e/summarize-stage.spec.ts`): run view shows the summarize counts and the failed-chunk list from a run executed with `RAG_FAKE_AI=1` in the E2E stack.
- Live (`-m live`): AC14 only, recording real usage in the test output, never asserting invented numbers.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- The `summarize` stage is registered in `STAGES`; `RAG_FAKE_AI` is documented in `.env.example` as test-only, is absent from production compose, and its startup guard is tested (AC16).
- The research results (structured output with images, output-limit parameter, temperature support) are recorded in `docs/decisions.md`.
- Known limits (image-token cost estimation unavailable, hosted-model nondeterminism, persisted `ai_input` retention) are in `docs/limitations.md`.
- The live part is either run with a key and evidenced, or explicitly left Blocked on the owner per D11.

## Verification steps
```bash
cd backend && uv run ruff check . && uv run ruff format --check .
uv run pytest tests/unit -k "summarize or modality or cache" -q && uv run pytest tests/integration -k "summarize" -q
APP_ENV=test RAG_FAKE_AI=1 docker compose up -d --wait   # E2E stack with the fake model, only for this check
curl -s -X POST localhost:8000/api/v1/documents/<docId>/ingest -H 'content-type: application/json' -H 'Idempotency-Key: s-1' -d '{"config_version_id":"<cfgVer>","prompt_version_ids":{"search_text":"<pvA>"}}'
curl -s localhost:8000/api/v1/pipeline-runs/<runId>/stages | jq '.[] | select(.stage=="summarize") | .status,.counts'
curl -s "localhost:8000/api/v1/pipeline-runs/<runId>/search-representations?status=failed&limit=10" | jq '.items[] | {chunk_id,error}'
sqlite3 <db> "select status,skip_reason,representation_type,count(*) from search_representations where run_id='<runId>' group by 1,2,3;"
sqlite3 <db> "select count(*) from search_representations where status='skipped' and ai_input is not null;"   # 0
curl -s -X POST localhost:8000/api/v1/pipeline-runs/<runId>/retry -i    # only failed chunks are re-called
OPENAI_API_KEY=... uv run pytest -m live tests/integration/test_summarize_live.py -q   # opt-in; Blocked without a key
cd ../frontend && npx tsc --noEmit && npm run lint && npx playwright test e2e/summarize-stage.spec.ts
```
UI path: open the run for the sample paper, select the Summarize stage on the timeline, confirm skipped text-only and AI-processed counts, open a failed chunk (if any) to see its error and reason, retry the run, and confirm that only failed chunks change. Edit the prompt in Prompt Studio, start a new run with the new version, and confirm cache misses for changed inputs.
