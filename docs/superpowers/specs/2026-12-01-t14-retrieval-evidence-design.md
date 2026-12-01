# T14 design: configurable retrieval and original evidence resolution

Card (verbatim, source of truth): "Implement retrieval based on searchable representations. Support metadata filtering, configurable retrieval parameters, knowledge base isolation, index version selection, and retrieval strategies required by the specification. Resolve retrieved records back to original chunks. Deduplicate evidence, preserve source provenance, and assemble multimodal context within configured limits. Persist retrieval execution details, candidate scores, selected evidence, and effective retrieval configuration."

Card Accept (owner): (1) Evidence-mode `POST /retrieval/search` returns ranked candidates and S1..Sn sources with original chunk text and assets; the run is persisted and served by `GET /retrieval-runs/{id}`. (2) Search is scoped to KB and variant (other-KB variant 404, poisoned record never selected), embeds with the variant model; threshold, dedupe and token/image budgets keep rank order. (3) Each run stores its effective config snapshot (top_k override, rewrite prompt version); rewrite failure falls back visibly; evidence wrapper is escaped; tests use fake AI only.

Ticket: `docs/tickets/T14-retrieval-evidence-resolution.md` (AC1..AC14). The "Cross-ticket contracts" table of `docs/implementation-plan.md` (`retrieve()`, `build_evidence_content()`, `retrieval_runs`: `message_id` nullable, ids `S1..Sn`, escaped `<evidence id>` wrapper) and D14, D18, D22 win over ticket text. Every open point is marked "my call: ... - why: ...". No live OpenAI call is made by any dev or test step: tests run with `APP_ENV=test RAG_FAKE_AI=1` or monkeypatched fake embedders (as `tests/integration/test_raw_search_api.py` does). Only the one opt-in `live` test (AC14) can spend money, and it is never run by the implementer without the owner's key.

## 1. What is built

One function `retrieve()` and its pure helpers, two routes, one table. Backend: `app/retrieval/context.py` (new; selection, dedupe, budgets, wrapper, content blocks), `app/retrieval/search.py` (extended: `rewrite_query`, `retrieve`), `app/api/retrieval.py` (evidence branch of `POST /retrieval/search`, new `GET /retrieval-runs/{id}`), `RetrievalRun` model plus migration `0011_retrieval_runs`. Frontend (my call, included, small): a "Resolve evidence" checkbox in the Vector Explorer search form and a "Sources" tab (section 9).

Not built (ticket Out of scope or spec section 13): hybrid search, reranking, MMR, conversations and answer generation (T15), Recall@K/MRR (T17/T18), config schema (T06), prompt storage (T05), failed-run rows from the playground (section 8).

### My calls on scope (strategies "required by the specification")

Spec section 4 step 3 to 4 and section 16 require exactly: query embedded with the variant model, server-resolved collection with mandatory KB and variant filters, `top_k` default 8 configurable, optional rewrite, score threshold, dedupe, rank-preserving budgets. That is the whole strategy set; it is implemented.

- my call: no hybrid (keyword + vector) search and no reranking - why: spec section 13 lists both as post-MVP, the ticket Out of scope repeats it, and AGENTS.md invariant 16 forbids unneeded backend complexity.
- my call: no MMR / diversity re-selection - why: not named in spec sections 4, 16 or 20, and it would reorder candidates, which spec section 4 step 4 ("preserve ranking") forbids. Dedupe by `content_hash` is the only diversity rule.
- my call: no "refill" (asking Chroma for more when threshold or dedupe remove hits) - why: ticket constraint; keeps traces simple and a run's candidate list equals exactly what Chroma returned.
- my call: no per-request `where`; filters are the existing typed `VectorFilters` of T13, reused unchanged - why: spec "metadata filtering" is already delivered safely by `typed_where`; a second filter surface would be a second place to leak.

## 2. Research findings (main at c0edd50; versions from `backend/uv.lock`)

`backend/.venv` is not usable on this machine (a Rosetta x86_64 `uv` cannot install `onnxruntime`, AGENTS.md section 2), so sources were read from the exact wheels in `~/.cache/uv/archive-v0/`.

| Package | Pinned | Read at |
|---|---|---|
| chromadb | 1.5.9 | uv.lock |
| langchain-chroma | 1.2.0 | `langchain_chroma/vectorstores.py` |
| langchain-openai | 1.8.5 | uv.lock |
| tiktoken | 0.14.0 | uv.lock |

- `Chroma.similarity_search_by_vector_with_relevance_scores(embedding, k=4, filter=None, where_document=None, **kwargs)` (`vectorstores.py:786`) returns `_results_to_docs_and_scores(results)` (`:39`): `(Document(page_content, metadata, id=<chroma id>), distances[0][i])`, the raw Chroma distance, no `relevance_score_fn`, "Lower score represents more similarity". `similarity_search_with_score(query, k, filter, ...)` (`:817`) returns the same distance but embeds synchronously, so T14 uses the by-vector call after `aembed_query` (as T13). `Document.id` is the Chroma record id, which equals the chunk id (`build_document`, `ingestion/index.py:59`).
- Filter: `where=filter` is passed straight to `collection.query`; `{"$and":[{"knowledge_base_id": kb},{"index_variant_id": v}, ...]}` is what `typed_where` already builds and T13's integration tests exercise. T14 reuses it; no new where code.
- `k` above the candidate count: `tests/integration/test_raw_search_api.py::test_top_k_above_record_count` characterizes Chroma 1.5.9 as returning what exists (also for a filter matching nothing and an empty collection). T14 passes `k=top_k` directly and relies on that test; a regression there fails T13's test first.
- Distances: cosine `1 - cos`, ip `1 - dot`, l2 squared Euclidean (`metric_semantics`, `search.py:71`). T14 reads the live space from `collection_info(variant)` exactly as T13 does and stores `{"name": space, "semantics": metric_semantics(space)}`.
- Chat call: `chat_model(model, **params)` (`app/ai.py:50`) returns `ChatOpenAI(model, api_key, **params)`; `await llm.ainvoke([SystemMessage, HumanMessage])` returns an `AIMessage` with `.usage_metadata` (`{input_tokens, output_tokens, total_tokens, ...}`), the same attribute `ingestion/summarize.py:282` reads from the raw message. For plain-text output no `with_structured_output` is needed. Parameter names follow `summarize.py:548-557`: `timeout=`, `max_retries=`, `max_completion_tokens=`, and `temperature=` only when not null.
- FACT THAT DIFFERS FROM THE TICKET: `FakeChatModel._generate` (`app/ai.py:31`) always reads `kwargs["tools"][0]` (it only supports structured output), so a plain `ainvoke` raises `KeyError` under `RAG_FAKE_AI`. Task 1 adds a no-tools branch returning a deterministic text reply with `FAKE_USAGE`; the existing `[fake-fail]` marker still raises `openai.BadRequestError` first, which is how tests drive the rewrite-failure fallback.
- Image block: `{"type":"image_url","image_url":{"url":"data:<mime>;base64,<b64>","detail":"low|high|auto"}}` is already what `summarize.py:238` sends to `langchain-openai` 1.8.5 and what T10's live test exercised. my call: move it into one `image_block(mime, data, detail)` in `app/ai.py`, used by `summarize.py` and `context.py` - why: AGENTS.md "no duplication".
- Token estimate: `app/prompts.py:27` `ENCODING_NAME = "o200k_base"` with `encoding_for(name)` (lru_cached `tiktoken.get_encoding`). Reused; no second tokenizer. It needs the encoding file (tiktoken downloads it once; offline it raises `OSError`/`ValueError`, which `estimate_tokens` maps to `None`). my call: retrieval does not guard it - why: the same file is already required by the Prompt Studio and the index stage (`encoding_for(ENCODING)`); a missing file is a deployment error that must fail loudly, not silently disable the budget.
- Image token cost: UNVERIFIED (ticket). It is not estimated: `max_images` is a count only, stated in `docs/limitations.md`.
- Config names (`app/pipeline_config.py:238-281`, confirmed, they differ from the ticket in one place): `retrieval.top_k` (8, ge=1), `score_threshold` (float or null, ge=0), `rewrite_enabled` (False), `rewrite_prompt_version_id`, `rewrite_model`, `rewrite_temperature` (null = model default), `rewrite_max_output_tokens` (256), `history_turns` (4), `history_max_tokens` (1000), `context_token_budget` (8000), `image_budget` (4, ge=0), `image_detail` ("auto"). The ticket's `max_images` is the config field `image_budget`. my call: the request field is `max_images` (the ticket's AC6 wording) and maps to the override `{"retrieval": {"image_budget": n}}` - why: the AC names it; config keeps T06's name (contracts table: "a missing field is added to T06's schema, never a second store").
- DIFFERS FROM THE TICKET: the config field description says `score_threshold` is "Minimum score"; the ticket and Chroma semantics make it a maximum distance. Task 1 fixes the description text only (no schema or hash change).
- Snapshot: `create_snapshot(session, kind="retrieval", config_version_id, prompt_version_ids={"query_rewrite": id}?, index_variant_id, overrides={"retrieval": {...}})` (`snapshots.py:261`, `build_snapshot:119`). Verified: `kind="retrieval"` requires `index_variant_id` (else 422); groups frozen are `embedding, vector_index, retrieval, pricing` (`KIND_GROUPS`); models frozen are `embedding` and `rewrite` (`MODEL_ROLES`: id plus `rewrite_temperature`, `rewrite_max_output_tokens`); the query_rewrite prompt is resolved from the config selector, or from `prompt_version_ids` which overlay the selector; overrides are validated through `check_config` (invalid gives 422 `validation_error`, so `score_threshold=-1` is rejected there as well as by the request schema); unknown config version 404; unknown or wrong-purpose prompt version 422 `invalid_prompt_version`; identical canonical inputs return the existing row (hash includes `overrides`, git revision, dependency versions and migration head, so a changed `top_k` creates a new row and an identical repeat reuses it, AC10). `create_snapshot` writes: it runs in a short `write_with_retry` transaction BEFORE any network call.
- The run reads its effective retrieval config ONLY from `snapshot.canonical["config"]["effective"]["retrieval"]` (contracts: "workers read only the snapshot"), the rewrite model and params from `canonical["models"]["rewrite"]`, the prompt from `canonical["prompts"]["query_rewrite"]` (`template`, `variable_schema`, `version_id`, `hash`), and the query embedder timeout and retries from the VARIANT's ingestion snapshot (`embed_query`, unchanged, AC8). `render(version_dict, variables)` accepts the dict form `{purpose, template, variable_schema}` (`prompts.py:278`), so the rewrite renders from the snapshot without another DB read.
- Default config version: `latest_default_version(session)` (`pipeline_config.py:688`), the newest version of the `default` profile; used when the request has no `config_version_id` (same rule as auto-ingest).
- Chunk data (`models.py:444`): `original_text`, `table_html`, `section_path`, `pages`, `page_start/end`, `asset_refs` = `[{artifact_id, kind, sha256, element_id, role: own|attached}]`, `content_hash`, `run_id`, `document_version_id`. `Artifact` (`models.py:386`): `relative_path`, `mime`, `kind` (`image|table_image|formula_crop`), `page_number`, `bbox_pts`. Files are opened through `safe_path(relative_path)` (`storage.py:31`) and `artifact_file(row)` (`api/artifacts.py:16`) which already encodes "missing file = 410".
- Variant manifest: `IndexVariantDocument(variant_id, document_version_id, run_id, removed_at)` (`models.py:588`) is the variant's chunk scope: a chunk belongs to the variant iff `(chunk.document_version_id, chunk.run_id)` is a non-removed manifest row of that variant. `Document.knowledge_base_id` gives the KB.
- Errors: `ApiError(code, message, status, details)`; `httpx.TransportError` is already mapped globally to 503 `vector_store_unavailable` (`errors.py:126`); `DatabaseBusy` to 503. `embed_query` already maps `OpenAIError` to 502 `embedding_failed`, a missing key to 503 `openai_not_configured` and a dimension mismatch to 409 `dimension_mismatch`. T14 adds no handler.
- Rate limit: `check_search_rate()` (`search.py:105`) is called by evidence mode too (each search is a paid embedding and maybe a paid rewrite).

## 3. Data model

Migration `backend/migrations/versions/0011_retrieval_runs.py` (`down_revision = "0010_partition_samples"`, same style as 0010, constraint names via `op.f(...)`), model `RetrievalRun` in `app/models.py`:

| Column | Type | Notes |
|---|---|---|
| `id` | String PK | `_new_id` default |
| `message_id` | String null, unique | my call: plain column, no FK - why: `messages` is created by T15; T15's migration may add the FK. SQLite UNIQUE allows many NULLs |
| `knowledge_base_id` | FK knowledge_bases CASCADE, indexed | |
| `index_variant_id` | FK index_variants CASCADE | |
| `query` | String | the user's text |
| `rewritten_query` | String null | null unless rewrite succeeded |
| `rewrite_status` | String | CHECK in `disabled, no_history, rewritten, failed_fallback` |
| `rewrite_prompt_version_id` | String null | from the snapshot, set when rewrite was attempted |
| `rewrite_usage` | JSON null | my call: the rewrite call record `{model, rendered_messages:{system,user}, usage:{input_tokens,output_tokens,total_tokens}, error:{code,message}|null}` - why: AC9 wants prompt version, rendered messages reference and actual usage; one column keeps the ticket's column list |
| `embedding_model` | String | variant's model |
| `embedding_tokens_estimated` | Integer | `estimated` is implied by the name |
| `metric` | JSON | `{name, semantics}` |
| `top_k` | Integer | effective |
| `score_threshold` | Float null | effective (max distance) |
| `candidates` | JSON | `[{rank, chunk_id, distance, selected, dropped_reason}]` in Chroma order |
| `selected_sources` | JSON | the `sources` list incl. `sent_text` and `content_hash` |
| `budgets`, `metrics`, `config` | JSON | `config` = effective retrieval group from the snapshot plus `overrides` |
| `retrieval_snapshot_id` | FK run_snapshots RESTRICT | |
| `status` | String | CHECK `completed, failed`; T14 writes only `completed` (section 8) |
| `error` | JSON null | reserved for `failed` |
| `created_at` | UTCDateTime | |

Indexes: `ix_retrieval_runs_message_id`, `ix_retrieval_runs_knowledge_base_id`, `ix_retrieval_runs_created_at`. `variant_references` is not extended (a purge removes vectors only; the trace stays valid because it stores what was sent by value). Base64 images are never stored.

## 4. `retrieve()` contract

`app/retrieval/search.py`:

```python
async def retrieve(
    kb_id: str, variant_id: str, query: str, *,
    filters: VectorFilters = VectorFilters(), history: list[HistoryMessage] = (),
    config_version_id: str | None = None, rewrite_prompt_version_id: str | None = None,
    overrides: dict | None = None, message_id: str | None = None,
) -> EvidenceResponse
```

One async function, called by the route and later by T15 (which passes `message_id` and its pinned `config_version_id`). It returns the response schema below; its `sources` are `EvidenceItem` objects, so T15 calls `build_evidence_content(resp.sources, detail)` directly. Flow, with the transaction rule of AGENTS.md (no DB transaction across a model, Chroma or file call):

1. `await asyncio.to_thread(load)` in ONE `write_with_retry` transaction (BEGIN IMMEDIATE): `resolve_variant` (404 foreign/unknown, 410 purged); `variant.status != "ready"` gives 409 `variant_not_ready` (my call: also for `failed`; why: T13 allows exploring `building`, evidence for chat needs a validated variant, ticket AC13); `typed_where`; the variant's ingestion snapshot canonical; `create_snapshot(kind="retrieval", ...)` (this write is why the transaction is a write). Returns plain values; the session closes.
2. `check_search_rate()` (only a resolvable, ready variant uses quota).
3. Rewrite (section 5) when `cfg["rewrite_enabled"]` and bounded history is non-empty.
4. `embed_query(variant, ingestion_canonical, text_used)` (unchanged T13 function: variant model and dimensions, key check, 502, 409).
5. `store, (_, configuration) = await asyncio.to_thread(live_store, variant)`; `found = await asyncio.to_thread(store.similarity_search_by_vector_with_relevance_scores, vector, cfg["top_k"], filter=where)`. `live_store` moves from `api/vectors.py` to `app/vector_store.py` (my call; it is a store helper and `retrieval/` must not import from `api/`; `vectors.py` and `api/retrieval.py` import it from there). Chroma errors propagate (503), no row is written.
6. Candidates: `[{rank, chunk_id=doc.id, distance}]`. Threshold: if `score_threshold` is not null, a candidate with `distance > score_threshold` gets `dropped_reason="above_distance_threshold"`. Equal to the threshold is kept (threshold is an inclusive maximum, my call, why: "maximum distance" reads as `<=`).
7. Resolve (`await asyncio.to_thread(resolve_chunks, ...)`, a read-only session that is closed before file checks): one query for the Chunks of the non-dropped ids joined to `DocumentVersion` and `Document`, one for the variant manifest, one for the Artifacts of all `asset_refs`. Outcomes per candidate: no chunk row gives `chunk_unavailable`; chunk whose `Document.knowledge_base_id != kb_id` or whose `(document_version_id, run_id)` is not in the variant manifest gives `scope_mismatch` and `log.error("retrieval scope mismatch chunk_id=%s variant=%s", ...)` (ids only, ticket). Then, outside the session, each asset file is checked with `safe_path(path).is_file()`; a missing file or missing Artifact row marks the asset `available: false` (never raises, AC12).
8. `select_evidence(...)` (pure, section 6) returns candidates with final `selected` / `dropped_reason`, the `EvidenceItem` list `S1..Sn`, budgets and counts.
9. Persist in a short `write_with_retry` transaction (one `RetrievalRun` insert), then return. `metrics.latency_ms` has `rewrite, embed, search, resolve, assemble, total` measured with `time.perf_counter`; `assemble` is `select_evidence` plus `wrap_evidence` for `sent_text`.

Logging: ids, counts and latencies only (`log.info("evidence search kb=%s variant=%s candidates=%d selected=%d", ...)`); never the query text, image data or keys.

## 5. Query rewrite

`rewrite_query(snapshot, history, question) -> dict` in `search.py` (one function; plus `bound_history` in `context.py` because it is pure and unit-tested).

- Runs only when `retrieval.rewrite_enabled` and `bound_history(...)` is non-empty. Otherwise `rewrite_status` is `disabled` (config off) or `no_history` (on, but no history); no LLM call in either case (AC9).
- `bound_history(history, turns, max_tokens)`: keep the last `2 * turns` messages (a turn is a user plus an assistant message; `turns=0` gives none), then drop the oldest messages until `sum(len(encoding.encode(content)))` is at most `max_tokens`. The token count is an estimate (o200k_base). Rendered as `"{role}: {content}"` lines joined by `\n` into `{{history}}`; `{{question}}` is the query. Request-level caps (Pydantic): at most 20 history messages, `role` in `user|assistant`, each content 1 to 4000 chars (my call; the config bounds do the real trimming).
- Messages come only from `render(canonical["prompts"]["query_rewrite"], {"history": ..., "question": ...})` (renderer appends the code-owned boundary; instruction-like history stays data). `SystemMessage(rendered["system"])`, `HumanMessage(rendered["user"])`.
- Call: `chat_model(model["id"], timeout=Settings.rewrite_timeout_s, max_retries=1, max_completion_tokens=params["rewrite_max_output_tokens"], **temperature_if_not_null).ainvoke(messages)`. my call: `max_retries=1` through the SDK's own single retry layer, `rewrite_timeout_s=30` in `Settings` (+ `REWRITE_TIMEOUT_S` in `.env.example`) - why: the retrieval config group has no timeout field (T06 groups are fixed), ticket asks for "bounded timeouts and retries (one layer)", and the deployment ceiling belongs to Settings.
- Validation: `" ".join(text.split())` (a multi-line reply is collapsed to one line); empty gives error `invalid_rewrite` "empty"; longer than `Settings.rewrite_query_max_chars` (default 500) gives `invalid_rewrite` "too long" (not truncated: a cut query could change meaning). Both fall back.
- Failure: `except openai.OpenAIError as exc` then `failure_values(exc)` (`summarize.py:198`, `{code, message}` with the message redacted and cut to 300 chars). The run continues with the original query: `rewrite_status="failed_fallback"`, `rewritten_query=null`, the error in `rewrite_usage.error`, and the response `rewrite.status` and `rewrite.error` show it (visible, never silent).
- Success: `rewritten_query` is the cleaned text; the embedding uses it; usage is `AIMessage.usage_metadata`.

## 6. Selection (`app/retrieval/context.py`, pure, no I/O)

```python
class EvidenceItem(BaseModel):  # one source, also the API source descriptor
    source_id: str; chunk_id: str; rank: int; distance: float
    document: dict          # {id, filename, version_id}
    section_path: list[str]; pages: list[int]
    text: str; table_html: str | None; content_hash: str
    text_tokens_estimated: int
    assets: list[AssetRef]  # {asset_id, kind, page, bbox_pts, url, path (excluded from JSON), mime (excluded), available}
    images_dropped: list[dict]       # {asset_id, reason}
    shared_asset_refs: list[dict]    # {asset_id, source_id}
    sent_text: str

def select_evidence(candidates, chunks, *, token_budget, max_images) -> Selection
```

Only these types plus request/response schemas are classes (AGENTS.md). Rules, evaluated in rank order, never reordering; a dropped candidate stays in `candidates` with its reason:

1. Already dropped (`above_distance_threshold`, `chunk_unavailable`, `scope_mismatch`): skipped.
2. Dedupe: a candidate whose `content_hash` was already selected is dropped `duplicate_content` (the better-ranked one wins). my call: no separate `chunk_id` dedupe - why: Chroma ids are unique inside a collection, so it can never fire. The hash set is "within the variant" because the whole run is one variant.
3. Text budget: `tokens = len(encoding.encode(original_text + table_html))` with `encoding_for(ENCODING_NAME)`; if `used + tokens > token_budget` the chunk is dropped `token_budget` and LATER chunks may still fit (ticket); `used` only counts selected chunks, so `used <= limit` always. A chunk larger than the whole budget is simply dropped.
4. Assets: an asset already present in a better-ranked selected source is not repeated; this source lists it in `shared_asset_refs` (and not in `assets`). Each remaining available asset takes an image slot while `images_used < max_images`; the rest go to `images_dropped` with reason `image_budget`; an unavailable asset goes to `images_dropped` with reason `asset_unavailable`. Text is always kept (AC6). Image budget never drops a whole chunk.
5. Survivors get `source_id="S{n}"`, n from 1 in rank order. Zero sources is a valid result.

Counts (`metrics.counts`): `candidates`, `after_threshold`, `after_dedupe` (selected-or-token-dropped chunks that passed dedupe: candidates that were not dropped for threshold, chunk or scope reasons or `duplicate_content`), `selected`. Budgets: `{"tokens": {"used", "limit", "estimated": true}, "images": {"used", "limit"}}`.

Wrapper (code-enforced, ticket): `wrap_evidence(item) -> str`:

```
<evidence id="S1" document="paper.pdf" pages="3,4" section="Intro > Scope">
{escaped text}
{escaped table_html, when present}
[1 image omitted: image budget]   <- only when images_dropped is not empty
</evidence>
```

Attribute values and body are escaped with `html.escape(value, quote=True)` (my call: full HTML escape, not only `</evidence`; why: one stdlib call, closes the wrapper AND blocks `<evidence id="S9">` injection, and the ticket's own AC11 input contains both). `sent_text` is exactly this string and is persisted. `build_evidence_content(items, detail) -> list[dict]` returns, per source in order, one text block with `wrap_evidence` plus, after it, one `image_block` per available non-dropped asset read from `safe_path(path)`, labelled by a small text block `Image for S1 (page 3, figure)` so the model can tie images to sources. Its docstring documents block format and the source-id rule for T15; it does sync file reads, so async callers use `asyncio.to_thread`. A source whose file vanished between selection and assembly raises `FileNotFoundError` upward (T15 maps it); retrieve itself never builds image blocks.

## 7. API

`app/api/retrieval.py`. `SearchBody` (`extra="forbid"`) becomes:

```
knowledge_base_id, index_variant_id, query (1..4000), mode: "raw"|"evidence" = "raw",
top_k: int|None (ge=1), filters: VectorFilters,
# evidence only (422 in raw mode):
history: list[HistoryMessage] (max 20), config_version_id, query_rewrite_prompt_version_id,
score_threshold: float|None (ge=0), context_token_budget: int|None (ge=1), max_images: int|None (ge=0)
```

my call: `score_threshold`, `context_token_budget` and `max_images` are top-level optional request fields (the ticket's data contract lists only `top_k`, but AC3, AC5, AC6 and the verification `curl` send them); a `model_validator` rejects them, `history` and the two version ids when `mode == "raw"`. They become `overrides={"retrieval": {...}}` (only the ones sent), so they are validated by `check_config` and recorded in the snapshot (AC2, AC10). `top_k` above `Settings.search_top_k_max` is 422 `validation_error` (existing check, applies to both modes); raw mode keeps its default of 8 (`body.top_k or 8`).

Return annotation `SearchResponse | EvidenceResponse`. `EvidenceResponse` is exactly the ticket shape: `retrieval_run_id, query, rewritten_query, rewrite:{status, prompt_version_id, usage, error}, metric, top_k, score_threshold, candidates[], sources[] (EvidenceItem), budgets, metrics:{latency_ms:{rewrite,embed,search,resolve,assemble,total}, counts}, retrieval_snapshot_id`. Two deliberate additions, both from the card's "sources with original chunk text": each source carries `text`, `table_html`, `content_hash`, `sent_text`; and assets carry `page`, `bbox_pts`, `url` (`/api/v1/artifacts/{id}`), `available`.

- my call: assets expose `bbox_pts` and `page` (columns of `Artifact`), not the ticket's `bbox_frac` - why: `bbox_frac` needs the page size from the run's `elements_enriched` file, one file read per run per request (the ticket forbids reads inside a transaction and the existing `chunk_detail` does them inside one); T15 citations get fractions from `GET /chunks/{id}` which already computes them. Stated in limitations.

`GET /retrieval-runs/{id}`: short read session; 404 `retrieval_run_not_found`; returns the full row (all columns above, `candidates`, `selected_sources`, `budgets`, `metrics`, `config`) plus per selected source `evidence_available: bool` from one `select(Chunk.id).where(Chunk.id.in_(...))` (a deleted chunk reads `false`; the persisted `sent_text` and asset ids survive, no image bytes). Assets are fetched via `GET /artifacts/{id}` (404 or 410 as T08 defines).

Error map (all via `ApiError` / existing handlers):

| Case | Status, code |
|---|---|
| unknown KB | 404 `knowledge_base_not_found` |
| unknown variant or variant of another KB | 404 `variant_not_found` |
| variant `building` or `failed` | 409 `variant_not_ready` |
| variant `purged` | 410 `variant_purged` |
| unknown config version | 404 `not_found` (snapshot) |
| unknown or wrong-purpose rewrite prompt version | 422 `invalid_prompt_version` |
| `top_k` above ceiling, negative threshold, evidence fields in raw mode, bad override | 422 `validation_error` |
| query dimensions differ from variant | 409 `dimension_mismatch` |
| no key | 503 `openai_not_configured` |
| provider embedding failure | 502 `embedding_failed` |
| rate limit | 429 `rate_limited` |
| Chroma outage | 503 `vector_store_unavailable` (global handler) |
| `GET /retrieval-runs/{unknown}` | 404 `retrieval_run_not_found` |

## 8. Decisions and limitations

- my call: the playground writes only `completed` runs; a failure raises its HTTP error and writes no row - why: AC "Chroma outage returns 503 and writes no partial completed run" holds trivially, a `failed` row with no response would need its own try/except plus a way to return its id, and the card's accept items do not need it. The `status`/`error` columns and CHECK exist so T15 can record a failed message's trace. Written to limitations.
- my call: run persistence is one insert after the whole pipeline - why: nothing in between needs the row, so no update path exists (smaller than insert-then-update, immutable like snapshots).
- Rewrite failure is not an error (visible fallback), so a rewrite problem never hides evidence.
- Cross-KB: layers are the where filter, `resolve_variant` (404), and the SQLite scope check per chunk (`scope_mismatch`); the poisoned-record test inserts a record with KB B's `knowledge_base_id`, B's chunk id, into A's collection and asserts it is not selected (filter) and, with the filter bypassed in a unit test of `resolve_chunks`, is dropped `scope_mismatch`.

`docs/decisions.md` gets a "T14: retrieval and evidence" section: threshold is an inclusive maximum Chroma distance in the collection's metric, applied before resolution, no refill; dedupe order (threshold, resolve, scope, content_hash, text budget, image slots) and why `chunk_id` dedupe is dropped; budgets never reorder and a chunk that does not fit is skipped while later ones may fit; token budget is an o200k_base estimate of original text plus table HTML; full HTML escape of the wrapper; `max_images` request name versus `image_budget` config; `bbox_pts` instead of `bbox_frac`; no hybrid, rerank, MMR; failed rows deferred; `live_store` moved. `docs/limitations.md` gets "T14: retrieval": image token cost is not estimated (a count budget only, UNVERIFIED rules), token budget is an estimate, only `completed` runs are written, `bbox_frac` not in sources, rate limit per process (T13's), rewrite is bounded by config but judged only by length and emptiness (no semantic check), `evidence_available` reflects the chunk row only (a missing asset file shows when the source is fetched via the artifact route, 410), live AC14 Blocked without a key.

## 9. Frontend (my call: included, optional per ticket)

Why included: the ticket's UI verification step and the card's "retrieval results" need a human-visible path; without it evidence mode is reachable only by curl. Cost is one checkbox, one tab, one small component and two functions, no new route, no Playwright spec (ticket).

- `frontend/src/lib/vectors.ts`: `searchEvidence(kb, variantId, query, filters)` posting `mode:"evidence"` (reuses the filter mapping of `searchVectors`, extracted into one `searchBody()` helper), plus `EvidenceResponse` / `EvidenceSource` types.
- `vector-explorer.tsx`: a "Resolve evidence" checkbox in the search form (component state only). When checked, the search mutation calls `searchEvidence`; the records table keeps its raw-search behaviour untouched. The view tabs gain a third tab "Sources" (`table | scatter | sources`, same `TabsTrigger` styling), shown only after an evidence result exists and selected when it arrives. A line under the form states `Run <first 8 chars of id> - <n> sources of <k> candidates` with a link "Run JSON" to `/api/v1/retrieval-runs/{id}` (`target="_blank"`, `rel="noreferrer"`).
- New `frontend/src/app/vectors/sources-panel.tsx`: one row per source: chip `S1`, filename, `p.3-4`, section path, distance with the existing `distanceLabel(metric)`, and a muted line for `images_dropped` / `shared_asset_refs` / dropped candidates count; empty state "No source passed the threshold and budgets" with the next action "Raise the budget in Configuration" linking to the config route used elsewhere (`hrefWithKb`). Loading uses the existing skeleton; error uses `ErrorState` with retry; the status announcer says "N sources resolved".
- SVG to match (exact element of `docs/mockups/pipeline-original.svg`, the only list-in-a-card pattern in the mockup, "Partition output"): card = `<rect x="175" y="252" width="274" height="164" rx="6" fill="#182231" stroke="#344153"/>` with title `font-size 12, bold, fill #e2e8f0`; each source row = `<rect x="187" y="285" width="250" height="25" rx="3" fill="#222f40"/>` (no border), left label (the `S1` chip, 9 px) `fill #7dd3fc`, body text 9 px `fill #cbd5e1`; the metric line uses muted `#9aaec2` (stat-card label colour). Run JSON link and error/warning marks reuse the tokens already mapped from that file (`#7dd3fc` brand text, `#6ee7b7` success, `#344153` borders). The UI task brief repeats these exact values. Responsive and a11y per AGENTS.md section 4 (the tab list wraps, rows stack below 768 px, links have visible focus).

## 10. Testing

Unit (no network, temp files): `typed_where` scoping stays covered by `test_vectors_where.py`; new `tests/unit/test_evidence_select.py` (threshold, content_hash dedupe keeps better rank, token budget skip with later fit and `used <= limit`, image budget keeps text and records `images_dropped`, shared asset once, unavailable asset, zero sources, rank order invariant on synthetic candidates), `tests/unit/test_evidence_wrapper.py` (AC11: injection input gives exactly one wrapper per source, attributes escaped, `build_evidence_content` block order and `image_url` shape with `detail`), `tests/unit/test_history_bound.py` (turns cap, token cap, zero turns), a `FakeChatModel` plain-reply test in `test_ai.py`. Integration (`tests/integration/test_retrieval_evidence.py`, real Chroma, file SQLite, monkeypatched fake embedder and `RAG_FAKE_AI` chat): AC1 to AC13 incl. poisoned record, two variants side by side, global embedding change, missing asset file and deleted chunk, snapshot reuse, retrieval-only change writes nothing to `index_records` or Chroma (row counts before and after), Chroma outage (stop via monkeypatching `chroma_client` to raise `httpx.ConnectError`) gives 503 and zero `retrieval_runs` rows. API tests in the same module through `TestClient`. Live (`tests/integration/test_retrieval_live.py`, marker `live`, opt-in): AC14.

No test calls OpenAI; the live file skips without `OPENAI_API_KEY`, `LIVE_KB_ID`, `LIVE_VARIANT_ID`, creates `examples/data/spike-results/` and writes `t14-live.json` BEFORE any assertion (accepted lesson: a one-shot paid run is never lost or repeated).

## 11. Open risks

- `FakeChatModel` plain branch changes a shared test double; covered by its own unit test, existing structured-output tests must stay green.
- Moving `live_store` touches T13 imports (two files); the T13 integration tests are the regression net.
- Snapshot hash includes the git revision, so snapshots are reused only within one build; AC10 compares two requests in one process.
- Chroma `k > count` behaviour is characterized by T13's test, not re-tested here.
