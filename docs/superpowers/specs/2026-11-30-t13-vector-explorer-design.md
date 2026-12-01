# T13 design: Vector Explorer and similarity search

Card (verbatim, source of truth): "Implement vector database exploration through the UI. Support collection and index inspection, record browsing, metadata filtering, vector identifiers, embedding dimensions, payload inspection, similarity search, similarity scores, and original chunk references. Implement the vector visualization requirements defined in the specification. Clearly distinguish visualization projections from actual high-dimensional similarity calculations."

Card Accept (owner): (1) Vector Explorer lists a KB variant's records with typed filters, raw vector, metadata, lineage and chunk link, and a variant of another KB gives 404; (2) Raw search embeds the query with the variant's own model and ranks Chroma distances labelled with the metric, never as similarity; (3) A PCA scatter shows the literal illustrative label, syncs selection with the table, no horizontal overflow at 1440, 1024 and 390 px.

Ticket: `docs/tickets/T13-vector-explorer.md` (AC1..AC12, quoted as AC#; its data contracts are followed unchanged except where section 6 says "my call"). The "Cross-ticket contracts" table of `docs/implementation-plan.md:86-120` and D22 (`:33`) win over ticket text. Every open point is "my call: ... - why: ...". No live OpenAI call is made anywhere: all tests use `APP_ENV=test RAG_FAKE_AI=1` (D18) and their own Chroma DB. The card's "similarity scores" is delivered as Chroma distances labelled with their metric (spec section 21, ticket Constraints); the word "similarity" appears only in the page title "Similarity search", never next to a number.

## 1. What is built

Read-only observability plus one stateless, unpersisted search. Backend: four routes (`GET /knowledge-bases/{id}/vectors`, `.../vectors/projection`, `.../vectors/{record_id}`, `POST /retrieval/search` with `mode:"raw"`), no new table, no migration. Frontend: Vector Explorer at `/vectors` (nav item flipped on), one new `chart` shadcn component and the `recharts` dependency. Not built (ticket Out of scope): collection lifecycle, query rewrite, evidence resolution, `retrieval_runs`, UMAP, hybrid search, reranking.

## 2. Research findings (main at 92b0ab5; versions from `backend/uv.lock`)

### 2.1 Pinned versions

| Package | Pinned | Where |
|---|---|---|
| chromadb | 1.5.9 | `backend/pyproject.toml:13`, uv.lock |
| langchain-chroma | 1.2.0 | `pyproject.toml:14`; source read in the uv cache `langchain_chroma/vectorstores.py` |
| langchain-core | 1.8.5 | uv.lock |
| numpy | 2.5.5 | uv.lock; a dependency of `chromadb` (default group) and already imported by `app/api/chunks.py:165`, so no new dependency and no sklearn |
| recharts | NOT installed | `grep recharts frontend/package-lock.json` is empty; no `components/ui/chart.tsx` either. Task 4 adds it (section 2.5) |
| next / react | 16.4.6 / 19.3.0 | `frontend/package.json` |

`backend/.venv` does not exist in this checkout, so the sources were read from `~/.cache/uv/archive-v0/*/` (the exact wheels for the pins above). Anything marked UNVERIFIED below is settled by a characterization integration test in the plan, not assumed.

### 2.2 `langchain_chroma.Chroma` 1.2.0

- `get(ids=None, where=None, limit=None, offset=None, where_document=None, include=None) -> dict` (`vectorstores.py:1137`): forwards to `collection.get(...)`, passes `include` only when not None, so the default is chroma's `["metadatas","documents"]` and vectors need `include=["embeddings","documents","metadatas"]`. Returns ids always. `where` plus `limit`/`offset` is a plain pass-through to `Collection.get(ids, where, limit, offset, where_document, include)` (`chromadb/api/models/Collection.py:129`), so it is supported in 1.5.9.
- `similarity_search_by_vector_with_relevance_scores(embedding, k=4, filter=None, where_document=None, **kwargs) -> list[tuple[Document, float]]` (`:786`): the name is misleading. In 1.2.0 it is overridden and returns `_results_to_docs_and_scores(results)` (`:39`), i.e. chroma's raw `distances[0]` with NO `relevance_score_fn` applied (the base-class transform `1 - distance` in `langchain_core` is bypassed; the transforms `_cosine_relevance_score_fn` etc. are used only by the unrelated `similarity_search_with_relevance_scores`). Its docstring says "Lower score represents more similarity". Decision: use `similarity_search_by_vector_with_relevance_scores` exactly as the ticket and D22 name it; the integration test asserts `score == collection.query(...)["distances"][0][i]` so a future version bump that adds a transform fails loudly. Document ids come back as `Document.id`; `Document.metadata` is the stored metadata. Raw `chromadb` is NOT needed for search.
- `similarity_search_with_score(query, k, filter, where_document)` embeds with `self._embedding_function.embed_query` (sync) and returns distances too (`:817`). The explorer uses the by-vector variant instead because the query is embedded first with `aembed_query` (async, per ticket) and the embedding latency is timed separately.
- There is no count method on `Chroma`. Count and configuration come from raw `chromadb`: `chroma_client().get_collection(name)` then `.count()` (`Collection.py:43`) and `.configuration` (`CollectionCommon.py:154`, a `CollectionConfiguration` dict; `["hnsw"]["space"]` is the metric). The repo already does this in `api/index_variants.py:_detail` (`:105-132`, with `NotFoundError` handled) and in `ingestion/index.py:711-724`. my call: move that count-and-configuration read into one `collection_info(variant)` in `app/vector_store.py` and call it from both `_detail` and the new routes (reuse, no copy). `get_collection` does not create a missing collection; `chroma_store()` does (`vector_store.py:44`), so the purged guard below is mandatory (same guard as `api/chunks.py:chroma_block:183`).
- Exact calls used: `chroma_store(variant, embedder)` (`vector_store.py:44`; signature takes the embedder, the ticket text `chroma_store(variant)` predates T11). Listing and record reads pass `StoredVectors({})` (`ingestion/index.py:368`), the no-provider embedder `chroma_block` uses; search passes the variant's own `embedding_model(...)`.

### 2.3 Chroma 1.5.9 behaviour

- `Collection.query(..., n_results=10, where, where_document, include=["metadatas","documents","distances"])` (`Collection.py:194`): default `include` has distances, documents and metadatas but no embeddings; langchain does not override it for the by-vector call, so search results carry no vectors. The inspector fetches the one vector with `get(ids=[id], include=["embeddings",...])`.
- Distances are defined in `chromadb/utils/distance_functions.py` ("match what the spec of hnswlib is"): `cosine = 1 - dot(x,y)/(|x||y| + eps)`, `ip = 1 - dot(x,y)`, `l2 = |x-y|^2` (SQUARED euclidean, not its root). The hnsw index uses the same definitions. Metric strings (my call, one function `metric_semantics(space)`, unit-tested): cosine "distance = 1 - cosine similarity; lower is closer"; ip "distance = 1 - inner product; lower is closer (not bounded to [0,1] unless vectors are normalized)"; l2 "distance = squared Euclidean distance; lower is closer". The UI label is `Distance (<space>, lower is closer)`, built from `metric.name`. The first sentence of `semantics` contains "similarity" only as part of defining the cosine formula; the no-similarity grep (section 8) allows that string and nothing in `frontend/`.
- Spaces seen by `hnsw_params.py:11`: only `l2|cosine|ip`; T06's `vector_index.distance_metric` is the same `Literal` (`pipeline_config.py:230`).
- `k` above the record count: the chromadb Python layer validates `n_results` only for positivity (`validate_n_results`, `CollectionCommon.py:331`); the hnsw search itself is done by the Rust server. Whether it clamps or errors is UNVERIFIED (no running Chroma available to the research agent). Decision (my call): the route sends `k = min(top_k, count)` where `count` is already fetched for the response header, and returns `[]` when `count == 0` without calling Chroma; the characterization test also queries `k > count` and records what Chroma does in `docs/limitations.md` either way. A filtered query smaller than `k` returns fewer rows (also covered by the test).
- `where`: `{"$and":[{"knowledge_base_id": kb},{"index_variant_id": v}, ...]}` is the documented operator form (langchain docstring `get`: `{"$and": [{"color": "red"}, {"price": 4.20}]}`); bool metadata (`has_table: True`) is a supported scalar type and `index.py:79-82` stores bool flags. `$and` with a single clause list below 2 elements is rejected by Chroma, but ours always has at least the two mandatory clauses. `$lte`/`$gte` on ints for the page filter is supported. Integration test pins `$and` + bool + range against the real server (UNVERIFIED until run).
- Order of `get(limit, offset)`: not documented as stable; Chroma returns records in its internal segment order (insertion/sequence), which is deterministic for an unchanged collection but is not a contract. my call: no client re-sort across pages (a per-page sort would not fix cross-page order); the integration test pages through a 25-record variant twice and asserts identical sequences and a duplicate-free union. If it fails, the fix is `ids`-based paging from the SQLite `index_records` order instead, recorded in decisions.md. A large `offset` costs a scan (perf UNVERIFIED, stated in limitations).
- `total`: `null` when any typed filter is set (Chroma has no filtered count); otherwise `collection.count()`. `has_more` comes from fetching `limit+1` (ticket).

### 2.4 Repo facts the contracts depend on

- Chroma metadata per record (`ingestion/index.py:59-87` plus `:656-660`): `chunk_id, document_id, knowledge_base_id, document_version (an INTEGER version number, not an id), section?, pages?, page_start?, page_end?, modalities, has_image, has_table, has_formula, text_only, representation_type, original_artifact_ref, content_hash, index_variant_id, index_version`. `page_start/page_end/section/pages` are omitted when null, so a record without pages never matches a page filter (edge case "metadata keys missing"). Record id == `chunk_id` (`build_document` id).
- The ticket's `document_version_id` filter has no matching metadata key (the key holds the version number). my call: resolve the id in SQLite (`DocumentVersion` id to its `document_id` and `version_number`, 404-safe: a version of another KB yields an empty clause set that matches nothing, not an error) and add `{"document_id": d}` and `{"document_version": n}` to the `$and`. Why: no re-indexing and no schema change; the where stays all-scalar.
- Modality mapping: `text_only` to `{text_only: True}`, `image` to `{has_image: True}`, `table` to `{has_table: True}`, `formula` to `{has_formula: True}`; one value per request (ticket enum). A chunk can have several flags, so `modality=table` returns table chunks that may also have images (AC2 only asserts `has_table`).
- Default variant (ticket): the KB's chat selection (`KbChatSelection`, `models.py`), else newest `ready` (`revision desc`), else newest `building`; none gives an empty page with `variant: null` (EmptyState). `building` is browsable and flagged `chat_eligible:false` by the UI from `status`; `purged` is 410 (`variant_purged`), `failed` has a collection that may be incomplete: browsable like `building` (my call, why: the data is real and useful for diagnosing; the banner says "failed").
- Isolation: variant of another KB or unknown id: 404 `variant_not_found` (same code as `api/chunks.py:225`). KB unknown: 404 `knowledge_base_not_found` via `get_kb_or_404` (`api/knowledge_bases.py:65`). The `where` always carries both ids, so even a record with another `knowledge_base_id` poisoned into the collection never appears.
- Lineage (record inspector): `index_variant_id` = the variant; `run_id` = `Chunk.run_id` (carry-forward means it can differ from `IndexVariant.created_by_run_id`); `ingestion_snapshot_id` = `PipelineRun.snapshot_id` of that run (my call: the snapshot of the chunk's own run, which is what produced this chunk; `IndexVariant.ingestion_snapshot_id` is not added, it is not in the contract); `document_id`, `document_version_id` from `Chunk`/`DocumentVersion`; `representation_type` and `search_text_prompt_version_id` from `SearchRepresentationRow` (`models.py:466`; prompt id is null for text-only chunks, shown as "no AI call (text-only)", invariant 7); `embedding_model` from the variant; `chunk_strategy` = `Chunk.strategy`, `chunk_params` = `Chunk.params` (`models.py:439,452`).
- Vector for the inspector: from Chroma (`include=["embeddings"]`), so the inspector shows what Chroma holds; `vector_norm = float(np.linalg.norm(v))`. Zero-norm or non-finite vector: the numbers are returned as is, the norm is 0 or null (JSON cannot carry NaN), and the inspector shows a "Zero-norm vector" or "Non-finite values" warning chip (edge case). `index_records` also stores the vector (float32 BLOB); a mismatch would be a validation-stage bug (T11) and is not re-checked here.
- Error plumbing: `ApiError` (`errors.py:26`); `httpx.TransportError` already maps to 503 `vector_store_unavailable` globally (`errors.py:122-128`), so the new routes add no handler. Missing key: `openai_api_key` empty and not `rag_fake_ai` gives 503 `openai_not_configured` (same test as `ingestion/index.py:255-262`, reused by extracting nothing: one `if` in `embed_query`). Provider failure (`openai.OpenAIError`) is wrapped once in `embed_query` as 502 `embedding_failed`; its message never contains the key or the query text.
- Embedding settings: the query embedder is built with `embedding_model(variant.embedding_model, variant.embedding_dimensions, batch_size=1, timeout_s=..., max_retries=...)` (`ai.py:75`) where timeout and retries come from the variant's own ingestion snapshot, `RunSnapshot.canonical["config"]["effective"]["embedding"]` (`ingestion/index.py:219`), never from current global settings (AC5: a global change must not alter the query embedding). Fake mode returns `FakeEmbeddings(size=dimensions or 1536)`, so the model id check in tests is `variant.embedding_model == "fake-embedding"`.
- Tokens: `embedding.tokens_estimated` = tiktoken count of the query through the same `encoding_for(ENCODING)` the index stage uses (`ingestion/index.py:40,89`; `estimated: true`).
- Rate limit: none exists in the repo. my call: a module-level `collections.deque` of timestamps in `retrieval/search.py`, `SEARCH_RATE_PER_MINUTE` (default 30) in `Settings`; over the limit gives 429 `rate_limited` with `details.retry_after_s`. Why: ticket says "simple in-memory bound from deployment config"; per-process only, stated in limitations (multi-process api would multiply it). 429 is not in the ticket's error list; it is the minimum honest code for this bound.
- Ceilings in `Settings` (`config.py`): `VECTOR_LIST_MAX_LIMIT=200`, `SEARCH_TOP_K_MAX=50`, `PROJECTION_MAX_POINTS=2000`, `SEARCH_RATE_PER_MINUTE=30`; all documented in `.env.example` (comment style at `.env.example:26-33`). Request `limit`/`top_k` above the ceiling is 422 (`validation_error`), not clamped, so the client sees why. Default `top_k=8` is `PipelineConfig.retrieval.top_k` default (`pipeline_config.py:239`); the route takes it as the schema default 8 and does not read a profile (T14 owns profile resolution).

### 2.5 Frontend facts

- Reusable: `PageHeader`, `MetricCard` (the SVG's 134x57 card), `StatusBadge`, `SplitPane` (>=1280 resizable, 768-1279 tabs, <768 stacked; `components/split-pane.tsx`), `JsonViewer`, `EmptyState`, `ErrorState {error:{message,correlationId}, onRetry}`, `StatusAnnouncer`, `Pager`, `ui/{tabs,badge,skeleton,tooltip,input,button,sheet}`, `EvidenceView` (`components/evidence-view.tsx:16`, wraps the dynamic `PdfEvidenceViewer`; `app/chunks/[id]/chunk-inspector.tsx:127` shows how boxes are built from `getChunk`), `useSelectedKb` (`?kb=`), `useMediaQuery`, `lib/api.ts` (`apiFetch`, `toQuery`, `json`), `lib/explorer.ts` (`withParams` for URL state, `getChunk`, `previewValues`).
- `Pager` needs `total: number`; filtered lists have none. my call: give `Pager` an optional `hasMore` and make `total` nullable (render "51-100" with no "of"); no second pager.
- KB selector sits top left (restructure spec section 2c); the page reads `?kb=` through `useSelectedKb`, builds nav links with `hrefWithKb`, and has no Documents nav item to touch. `lib/nav.ts:35` Vector Explorer entry: flip `enabled: true` (nothing else changes).
- Recharts: not installed. my call: `npm install --save-exact recharts@<newest release at least two weeks old>` found with `npm view recharts time` (3.11.3 published 2026-11-29 and 3.11.0 on 2026-11-17 are too new for a two-week-old pin; take the newest older 3.x, 3.10.x line) and `npx shadcn@latest add chart` (style `radix-nova`, `components.json`), which writes `src/components/ui/chart.tsx` (`ChartContainer`, `ChartTooltip`, `ChartConfig`). Why: ticket names shadcn chart. API to use, verified by the implementer against the installed `node_modules/recharts/types` before use (the research agent could not install it): `ScatterChart`, `Scatter` (`data`, `onClick`, `shape` or `Cell`), `XAxis`/`YAxis` `type="number"` `dataKey`, `ZAxis`, `Tooltip`; `accessibilityLayer` is a `ScatterChart` prop (default true in 3.x). Several thousand points: Recharts renders each as an SVG node; the ceiling is 2000 (`PROJECTION_MAX_POINTS`), performance of 2000 points UNVERIFIED until measured in Task 5 (a number in `docs/spike.md` style goes to limitations).
- Vitest is `environment: node`, `src/**/*.test.ts` only (pure logic); Playwright `workers: 1`, UI projects `desktop/tablet/mobile` need no backend, stack projects need compose (`frontend/playwright.config.ts`).

## 3. Backend design

Plain functions, no class except Pydantic schemas (AGENTS.md section 3).

| Module | Contents |
|---|---|
| `app/retrieval/search.py` (new; T14 extends) | `typed_where(session, kb_id, variant_id, filters) -> dict`; `metric_semantics(space) -> str`; `resolve_variant(session, kb_id, variant_id\|None) -> IndexVariant` (default pick, 404, 410); `embed_query(variant, query) -> (vector, tokens)` (key check, snapshot embed settings, dimension 409, 502 wrap); `raw_search(variant, query_vector, top_k, where) -> list[(Document, distance)]`; `check_search_rate()` |
| `app/retrieval/projection.py` (new) | `project_2d(vectors: np.ndarray) -> (coords, explained_ratio)` |
| `app/api/vectors.py` (new) | routes `GET /knowledge-bases/{kb_id}/vectors`, `.../vectors/projection` (registered first), `.../vectors/{record_id}`; schemas; the `variant` block |
| `app/api/retrieval.py` (new) | `POST /retrieval/search`, request schema `extra="forbid"` |
| `app/vector_store.py` (edit) | `collection_info(variant) -> (count, configuration)` extracted from `index_variants._detail` |
| `app/api/index_variants.py` (edit) | `_detail` calls `collection_info` |
| `app/api/chunks.py` (reuse) | `chroma_block` stays the single-record Chroma read for the chunk inspector; the explorer reuses its purged-status guard through `resolve_variant` (410 there is an exception, not a block) and does NOT call `chroma_block` (it returns no vector and swallows errors, wrong for an inspector). Not duplicated: `chroma_block` is a 1-id `get` for a different purpose |
| `app/config.py`, `.env.example` | four ceilings |
| `app/main.py` | register `vectors_router`, `retrieval_router` |

Request and response shapes are the ticket's "Data contracts" verbatim, with these additions (all my call):
- list `variant` block adds `knowledge_base_id`-free fields only as the ticket states; `configuration` is the dict from `collection_info`; `record_count` is the Chroma count (what is actually indexed; SQLite's `record_count` from `_items` is not used so the header shows the real collection, and a mismatch is visible).
- list items: `{id, chunk_id, document, metadata, dimensions, chunk_url}` where `dimensions = variant.embedding_dimensions` (the vector is excluded; the real length is shown in the inspector).
- record route: 404 `record_not_found` when `get(ids=[id], where=mandatory)` is empty (covers other-KB poison and wrong variant).
- search results add nothing to the ticket shape; `rank` is 1-based after sorting ascending by `distance` (Chroma already orders; the route does not re-sort, a test asserts ascending).
- projection: points come from `Chroma.get(where=mandatory, limit=limit, include=["embeddings","metadatas"])` (no offset; the first `limit` records), `truncated = count > limit`, `label` is the literal string, `modality` per point is the first of `text_only|table|image|formula` that is set in metadata (priority table, formula, image, text_only; my call), PCA: center columns, `np.linalg.svd(X_centered, full_matrices=False)`, coordinates `U[:, :2] * S[:2]`, sign convention each component flipped so its largest-magnitude loading is positive (ties by lowest index), `explained_variance_ratio = S[:2]**2 / sum(S**2)` and `[0.0, 0.0]` when total variance is 0 (all-identical vectors; response adds `note: "All vectors are identical; the projection has no variance."`), fewer than 3 records gives 422 `insufficient_points`. Deterministic: no randomness, no randomized SVD. Recomputed per request, no cache. Memory: 2000 x 3072 float32 is 24 MB, fine.
- A projection of a `building` variant is allowed (same as the list).

Constraints met: collection name only from SQLite; `extra="forbid"` on the search body and typed `Query` params (a `where` or `collection_name` query param on GET is ignored by FastAPI by default, so the GET routes use a Pydantic `Annotated` model with `extra="forbid"` via `Query()` model parameters; a request carrying them gets 422 in both routes, AC6); no raw vectors or queries in logs (log `query_len`, `top_k`, `variant_id`, `n_results`, durations).

Manual searches are not persisted. Duplicate rapid searches: the UI disables submit while pending and the server rate limit backstops.

## 4. UI design (follows the user's restructure: no Documents nav item, KB selector top left)

### 4.1 Structure (my call)

One route `/vectors`, URL state `?kb=&variant=&q=&modality=&document=&record=&view=table|scatter` (ticket). A table-plus-inspector split with a Table | Scatter view switch (shadcn `Tabs`), not three tabs, because the ticket fixes `view=table|scatter` and AC9/AC10 need the table, the ranked results and the scatter to share one selection and one inspector. Search is a mode of the Table view (a query box in the toolbar), not a third phase: with no `q` run the table lists records; after "Search" it shows ranked results with distance bars and a "Clear search" button returns to the list. `q` in the URL pre-fills the box and never auto-runs (why: a reload would spend money).

Layout top to bottom:
1. `PageHeader`: trail "Vector Explorer", title "Vector Explorer", subtitle = collection name (mono). Actions: variant `Select`/Popover (revision, status, model, count; same item look as `kb-selector.tsx`).
2. Summary row of five `MetricCard`s: Records (Chroma count), Dimensions, Metric (`cosine`, with `semantics` in the hint), Embedding model, Status (`StatusBadge`, plus "not chat-eligible" for `building`). A "Configuration" disclosure under it holds `JsonViewer` of `variant.configuration` (collection configuration).
3. Toolbar: modality select (All, text only, image, table, formula), document select (from the KB's documents, reuse `listDocuments` in `lib/documents.ts`), page number input, representation select, query input plus "Search" button, "Clear" link. Wraps on narrow screens; every control has a visible label (not placeholder-only).
4. View switch `Tabs` (Table | Scatter) and the `SplitPane` (`leftSize` 60): left = table or scatter, right = inspector. `showRight` is true when `record` is set so the 768-1279 tabs open on the inspector. Below 768 the panes stack; the table sits in `overflow-x-auto` and the page does not scroll horizontally.

### 4.2 Exact SVG elements to match (`docs/mockups/pipeline-original.svg`, 760x435, no `id` attributes, so by coordinates and fills; in code use the matching tokens of `globals.css:9-27`)

| UI part | SVG element | Values | Token |
|---|---|---|---|
| Page canvas | `<rect x=0 y=0 width=760 height=435 rx=9>` | fill `#101722` | `canvas` |
| Table and inspector panels | `<rect x=175 y=252 width=274 height=164 rx=6>` ("Partition output") and `<rect x=460 y=252 width=281 height=164 rx=6>` ("Element inspector") | fill `#182231`, stroke `#344153` 1px, radius 6 | `bg-panel border border-line rounded-md` |
| Panel title | `<text font-size=12 font-weight=bold fill=#e2e8f0>` at x188,y273 / x474,y273 | 12px bold | `text-fg` family; section title class used by `explorer.tsx` |
| Table rows | four `<rect x=187 width=250 height=25 rx=3 fill=#222f40>` at y285, 315, 345, 375 (30px pitch, 5px gap) | fill `#222f40`, radius 3, 25px | `bg-raised rounded-sm`; row height 25px + 5 gap in the compact table, 44px touch height under 768 |
| Row cell text | `<text font-size=9 fill=#7dd3fc>` type label at x195; `<text font-size=9 fill=#cbd5e1>` value at x279, baseline y+16 | label cyan-300, value slate-300 | `text-code-key` for the modality/type cell, `text-fg-2` for snippet |
| Summary cards | `<rect x=175|319|463|607 y=91 width=134 height=57 rx=6 fill=#1d2939 stroke=#344153>`; label `<text font-size=10 fill=#9aaec2>` at y110; value `<text font-size=21 font-weight=bold fill=#f1f5f9>` at y135 | card | `MetricCard` (`bg-card border-line`) |
| Status badge | `<rect x=643 y=43 width=98 height=24 rx=5 fill=#173e36>` + `<text font-size=10 fill=#6ee7b7>` | success pill | `StatusBadge` ready |
| Info/running badge (building) | `<rect x=463 y=188 width=88 height=48 rx=5 fill=#173a53 stroke=#38bdf8>` text `#7dd3fc` | running | `bg-running-bg border-brand text-code-key` |
| Modality badges | no dedicated element; derived from the badge above: 10px text, `rx=5`, 1px border `#344153`, fill `#202b3a` (the pending tile fill), text `#7dd3fc` | my call, plus an icon or text word so colour is never the only cue | `Badge` outline variant |
| Inspector JSON well | `<rect x=473 y=286 width=255 height=116 rx=4 fill=#101722>`; mono 10px; keys and string values `#86efac`, braces `#cbd5e1` | `JsonViewer` (`bg-canvas rounded-sm font-mono text-meta`, `text-code-string`) |
| Raw vector values well | same `<rect x=473 y=286 ... fill=#101722>`, mono 10px `#cbd5e1` | scrollable `max-h-48 overflow-auto` |
| Distance bar | not in the SVG (my call). Nearest mockup parts: track = row fill `#222f40`, fill = running accent `#38bdf8` | track `bg-raised`, fill `bg-brand`, 6px high, `rx` 3 (the row radius), width = `distance / maxDistance` of the shown result set; the numeric value is always printed beside it in mono, 9-12px `#cbd5e1` |
| Scatter plot area | inspector well style: plot background `<rect fill=#101722 rx=4>` inside a panel `#182231`/`#344153` | points `#7dd3fc` (`code-key`), selected point `#38bdf8` with a 2px `#f1f5f9` ring and larger radius, search hits `#fbbf24` (`warning`) diamond shape | shape plus colour, so it is not colour-only |
| Active tab / selected row | active nav tile `<rect x=8 y=168 width=140 height=29 rx=5 fill=#28465b>` | selected table row and active tab | `bg-nav-active text-on-nav-active` |

Typography (spec section 19): 13-14px body, 12px metadata (`text-meta`), monospace for ids, vectors, JSON. Spacing 4/8/12/16/24/32. WCAG AA is checked for each pairing against `lib/contrast.test.ts` (existing test); the `fbbf24` on `#101722` and `#7dd3fc` on `#222f40` pairs are added to it.

### 4.3 Table, ranked results, inspector

- Table columns: rank (results only), id (mono, truncated with `title`), distance bar + number + metric word (results only), modality badges, document (filename), page (`page_start` or "-"), snippet (first 120 chars, `line-clamp-2`). List mode drops rank and distance. Header label for the distance column is exactly the metric label `Distance (cosine, lower is closer)` (section 8); the bar's `Tooltip` says "Bar length is relative: 0 to the largest distance in this result set, not a normalized value." The row is a `button` that sets `record=`; arrow keys move between rows (roving `tabIndex`), Enter selects; `aria-selected`.
- Pager: `Pager` with `hasMore` (list), no pager for search (top_k bound).
- Inspector (right pane, tabs inside it to avoid a long panel): Overview (id, dimension count, vector norm, collection name, `Open chunk` link to `/chunks/{chunk_id}?variant=`), Vector (scrollable raw values, index-prefixed rows, with the norm), Payload (document text collapsed past 600 chars with "Show all", metadata via `JsonViewer`), Lineage (the `lineage` object, snapshot link to its config view if one exists, else id text), Source (page preview: `getChunk(chunk_id,{variantId})` then `EvidenceView`, loaded only when this tab opens). When opened from a search result it also shows "Query distance: 0.1234 (cosine)" with the metric semantics.
- Highlights: search result ids feed the scatter.

### 4.4 Scatter view

Above the plot, as visible text (not inside the SVG), the literal label: "Illustrative 2D projection (PCA). Distances in this plot do not equal retrieval distances." taken verbatim from the server `label` (a constant in `retrieval/projection.py`, tested). Below it: `n_points`, "showing first N of M records" when `truncated`, explained variance "PC1 xx.x%, PC2 yy.y% of the variance" (variance of the projected data, not a distance), a limit select (500, 1000, 2000 capped by the ceiling). Axes titled "PC1" and "PC2" with no unit. Clicking a point sets `record`; the matching table row scrolls into view and is selected, and a selected table row highlights the point (one `record` param is the single source of truth). Search hits are highlighted; the legend names the three encodings (point, selected, search hit). Chart wrapper: `ChartContainer` with `accessibilityLayer`, `role="img"` and `aria-label` "Scatter plot of N records projected to two dimensions"; a "Show as table" `<details>` holds a real `<table>` (id, x, y, modality, document) as the text alternative, reachable by keyboard; points are also reachable through that table's rows, which share the selection. Tooltip text repeats the label's meaning: "Coordinates are illustrative".

### 4.5 States

| State | Treatment |
|---|---|
| Loading | `Skeleton` blocks sized like the summary row and 8 table rows (`aria-busy`); `StatusAnnouncer` "Loading records" |
| No KB selected | `EmptyState` "Select a knowledge base" (the selector is top left) |
| No variant | `EmptyState` "No index variant yet", action link to `/pipeline?kb=` ("Run the pipeline") |
| Empty variant or no filter match | `EmptyState` "No records match" with action "Clear filters" (or "Run the pipeline" for an empty collection) |
| Error | `ErrorState` with message, correlation id (from `ApiError`), Retry (`refetch`); Chroma down shows `vector_store_unavailable` text and the retry succeeds after start |
| Purged | banner "This index variant was purged; its records are gone. History remains in Index variants." (410), no table |
| Building / failed | banner "Variant is building (browsable, not available to chat)" / "Variant failed; records may be incomplete" |
| Search disabled | the Search button is `disabled` with `aria-describedby` text "Search needs an OpenAI API key. Add OPENAI_API_KEY in .env and restart." when `/settings/status` (`lib/settings.ts`) reports the key not configured and the provider is not fake; a 503 `openai_not_configured` from the API shows the same text (state from the API, not a guess). Records and Scatter keep working |
| Search error | inline `ErrorState` under the toolbar: 502 `embedding_failed` "Retry", 409 `dimension_mismatch` (no retry, explains model and dimension), 429 `rate_limited` ("try again in N s") |
| Search pending | button disabled, `aria-busy`, announcer "Searching" |
| Projection | 422 `insufficient_points`: `EmptyState` "A projection needs at least 3 records"; zero variance: note shown above the plot |

### 4.6 Responsive and accessibility

- 1280+: `SplitPane` resizable, table left 60%. 768-1279: `SplitPane` tabs "Records" and "Inspector" (opens on Inspector once a record is selected); toolbar wraps. <768: stacked, controls at `max-md:h-10` (touch), tables inside `overflow-x-auto`, no `min-w` on the page container. No horizontal page overflow at 1440, 1024, 390 is asserted by the existing `noHorizontalOverflow` helper (`e2e/stack/runs.ts`).
- Keyboard: toolbar controls in order, table rows arrow-navigable, tabs per Radix, scatter reachable through the text-alternative table, visible focus ring (`--ring` brand), `prefers-reduced-motion`: no chart animation (`isAnimationActive={false}` when the media query matches; the default is off for 2000 points anyway). Status changes are announced with `StatusAnnouncer`. Contrast pairs checked as in 4.2. All rendered text is escaped (React default; `JsonViewer` renders strings as text; no `dangerouslySetInnerHTML`).

## 5. Test strategy (ticket "Testing requirements", mapped in the plan)

Unit (no network, temp files only): where builder (always the two ids, each typed filter, `document_version_id` resolution, page range, empty-version no-match), `metric_semantics` per space, PCA (determinism, sign convention, centred output, 3-point minimum, zero variance), request schema rejects `collection_name`/`where`/`mode:"evidence"`, no-"similarity" grep over `frontend/src/app/vectors` and `frontend/src/lib/vectors.ts`, vitest for the label builder and bar scale. Integration (real Chroma, fake embeddings, file-backed SQLite, own collection names): list pagination and filters, two variants with different dimensions isolated, poisoned record never appears, raw search ranks the exact-match text first and distances equal `collection.query` distances, dimension mismatch 409, `k > count` characterization, order-stability characterization, restart persistence (new client reads the same ids), purged 410, other-KB 404. API: status codes and shapes, `/projection` vs `/{record_id}` routing. E2E: `frontend/e2e/stack-vectors/vector-search.spec.ts` on a new project pair. Failure recovery: the e2e stops and starts the `chroma` compose service (the spec helper `e2e/stack/compose.ts` is reused; no `docker compose down -v`, no volume removal). `live` (opt-in, skipped without a key): AC12 only; without a key it is reported Blocked (D11), never simulated.

## 6. Settled points ("my call")

1. Table | Scatter view switch over three tabs (ticket URL contract) - section 4.1.
2. `q` pre-fills but never auto-runs - why: spend.
3. `document_version_id` filter resolves to `document_id` + `document_version` number - why: Chroma stores the number, not the id.
4. `failed` variants are browsable with a banner; `purged` 410; `building` browsable.
5. `record_count` in the variant block is the Chroma count, not SQLite's.
6. Metric `semantics` strings per space (ip and l2 included); UI label from `metric.name`.
7. `k = min(top_k, count)` and empty `[]` on an empty collection; the clamp question is characterized in the integration test.
8. In-memory rate limit with `SEARCH_RATE_PER_MINUTE` and error `429 rate_limited` (not in the ticket list; needed to state the bound).
9. `collection_info(variant)` extracted to `vector_store.py` and shared with `index_variants._detail`; `Pager` gets nullable `total` and `hasMore`.
10. recharts 3.x exact pin chosen at install by `npm view recharts time` (>= 2 weeks old) plus `shadcn add chart`.
11. Distance bar colours and modality badge fill are derived (the SVG has no bar or badge for them).
12. Embedding timeout and retries come from the variant's snapshot, not current settings.
13. PCA sign convention: largest-magnitude loading positive per component; projection takes the first `limit` records (no random sample), with `truncated`.
14. Lineage `ingestion_snapshot_id` is the snapshot of the chunk's own run.
15. Rate limit, default `SEARCH_TOP_K_MAX=50`, `VECTOR_LIST_MAX_LIMIT=200`, `PROJECTION_MAX_POINTS=2000` over-limit requests are 422, not clamped.

## 7. Risks

- `k > count`, `$and` + bool + range, and `get` ordering are unverified until the Task 1/2 integration tests run against Chroma 1.5.9; each has a stated fallback.
- The `Chroma` list-metadata leak (docs/limitations.md, S6) can add a key to records after a collection delete elsewhere; the metadata view shows it as stored and does not hide it.
- Scatter with 2000 points: performance unmeasured (a measurement is part of Task 5).
- No auth: KB filtering is a correctness filter, not a security boundary (stated in limitations).

## 8. The "no similarity" rule

Distances are labelled `Distance (<metric>, lower is closer)` built by one function `distanceLabel(metric)` in `frontend/src/lib/vectors.ts`. A vitest/grep test (`vectors-copy.test.ts`) reads every file under `frontend/src/app/vectors` and `frontend/src/lib/vectors.ts` and fails on `/normalized|similarity score|score %|relevance/i` or on the word "similarity" other than in the page heading "Similarity search" and the cosine definition string supplied by the server. The backend unit test asserts `metric_semantics` and the response never contain "score" or "normalized". The PCA label is a server constant and the UI renders the server's `label` verbatim.
