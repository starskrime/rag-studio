# T13 — Vector Explorer and Similarity Search

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T12, T11, T02 (transitively T03–T10)

## Objective
Let a user inspect what is really indexed in ChromaDB: browse records of any index variant with filters, read the raw vector, text and metadata, jump to the original chunk, run a manual similarity search, and view an explicitly illustrative 2D projection. Distances are always shown as distances with their metric, never as normalized similarity (invariants 9, 12, 14).

## Context
- §5 Vector Explorer; §19 layout ("filter/search toolbar, paginated ranked table, score bars, vector dimension/value inspector and source preview; optional PCA 2D scatter with selectable points and explicit projection label"); §21 (collection name, configuration, record count, dimensions, raw vector, document text, metadata, original chunk link, query distance and metric, lineage; PCA is illustrative); §7 `GET /knowledge-bases/{id}/vectors`, `POST /retrieval/search`; §4 step 3 (collection resolved server-side, mandatory KB and variant filters).
- T14 later extends `POST /retrieval/search` with rewrite and evidence resolution; this ticket delivers the `raw` mode and the shared query-embedding and Chroma query code in `backend/app/retrieval/search.py`.

## Scope
- `GET /knowledge-bases/{id}/vectors` (variant, pagination, filters) via `Chroma.get` (D22).
- `GET /knowledge-bases/{id}/vectors/{record_id}` record inspector data including the raw vector.
- `POST /retrieval/search` with `mode: "raw"` (query embedded with the variant's own model, `similarity_search_by_vector_with_relevance_scores` through T11's `chroma_store(variant)`, D22).
- `GET /knowledge-bases/{id}/vectors/projection` server-side PCA to 2D.
- Vector Explorer page: variant selector, collection summary, filter/search toolbar, ranked table with distance bars, inspector, scatter, source navigation.
- Playwright vector-search spec.

## Out of scope
- Collection creation, indexing, variant lifecycle, chat selection (T11); query rewrite, evidence resolution, retrieval_runs persistence, token budgets (T14); chunk detail tabs and PDF viewer component (T12, reused here); UMAP and other projections (spec §13); hybrid search and reranking.

## Dependencies
T12 (`/chunks/{id}` route and Chunk Inspector for source navigation, `PdfEvidenceViewer` for the source preview), T11 (variants, collections, `index_records`, `embedding_model()` in `app/ai.py`), T02 (shell, components), T03 (pagination conventions; error envelope from T01).

## Technical implementation guidance
### Libraries & native APIs
- `langchain_chroma.Chroma` via T11's `chroma_store(variant)` (D22): `get(where=..., limit=..., offset=..., include=["embeddings","documents","metadatas"])`, `similarity_search_with_score(query, k, filter=...)`, `similarity_search_by_vector_with_relevance_scores(vector, k, filter=...)`. Scores are Chroma distances, never normalized similarity; label them with the metric. Request `include` explicitly (get excludes embeddings by default). Raw `chromadb` only for the collection `configuration` read and, if `Chroma` exposes no count, the record count (named in Research first).
- `embedding_model(variant.embedding_model, dimensions=variant.embedding_dimensions).aembed_query` (T11 helper over `OpenAIEmbeddings`, honours `RAG_FAKE_AI`); `tiktoken` for an estimated token count.
- `numpy.linalg.svd` for PCA (numpy already ships with chromadb); no scikit-learn.
- Frontend: TanStack Query, shadcn table, Recharts `ScatterChart` (shadcn `chart`, `accessibilityLayer`), Lucide icons.

### Constraints
- Collection name always comes from SQLite via the variant; the client never sends a collection name or a raw `where`. Unknown request fields rejected (`extra="forbid"`).
- Mandatory where: `{"$and":[{"knowledge_base_id":kb},{"index_variant_id":variant}, ...typed filters]}` on get and query. Typed filters: `document_id`, `document_version_id`, `modality` (`text_only`,`image`,`table`,`formula`, mapped to the T11 boolean flags `text_only`,`has_image`,`has_table`,`has_formula`), `page` (matches `page_start <= p <= page_end`), `representation_type`.
- The query embedding must use the variant's own model and dimensions (a global config change must not alter it). Dimension mismatch between query vector and collection is a clear 409.
- Labels: "Distance (cosine, lower is closer)" built from the variant's metric; never "similarity", "score %" or a normalized value. Distance bars scale from 0 to the largest distance in the shown result set and say so in a tooltip; raw numbers always visible.
- PCA label, literal: "Illustrative 2D projection (PCA). Distances in this plot do not equal retrieval distances." Fixed method and sign convention for determinism; recomputed per request, never cached as truth.
- Manual searches are not persisted (retrieval_runs belongs to T14).
- Backend functions only; no vector-store abstraction. 404 (not 403) for a variant belonging to another KB.

### Data contracts
- `GET /knowledge-bases/{id}/vectors?variant_id=&limit=50&offset=0&modality=&document_id=&document_version_id=&page=&representation_type=` (default `variant_id`: chat-selected variant, else latest `ready`; `limit` max 200) returns `{variant:{id,status,collection_name,embedding_model,dimensions,distance_metric,record_count,configuration}, items:[{id,chunk_id,document,metadata,dimensions,chunk_url:"/chunks/{chunk_id}"}], total (null when filtered), has_more, limit, offset}`; `has_more` is computed by fetching `limit+1`. Vectors are excluded from the list.
- `GET /knowledge-bases/{id}/vectors/{record_id}?variant_id=` returns the item plus `vector:[floats]`, `vector_norm`, and `lineage:{index_variant_id, ingestion_snapshot_id, run_id, document_id, document_version_id, representation_type, embedding_model, search_text_prompt_version_id, chunk_strategy, chunk_params}`. Unknown record 404.
- `POST /retrieval/search` body `{knowledge_base_id, index_variant_id, query (1..4000 chars), top_k (default 8, 1..ceiling), mode:"raw", filters:{...same typed filters}}`. Response `{query, mode:"raw", index_variant:{id,collection_name,embedding_model,dimensions}, metric:{name:"cosine", semantics:"distance = 1 - cosine similarity; lower is closer"}, top_k, results:[{rank,record_id,chunk_id,distance,document,metadata,chunk_url}], embedding:{tokens_estimated, estimated:true}, latency_ms:{embed,search,total}}`. `mode` other than `raw` returns 422 until T14.
- `GET /knowledge-bases/{id}/vectors/projection?variant_id=&limit=500` (max 2000; register before the `{record_id}` route) returns `{method:"pca", components:2, label, n_points, truncated, explained_variance_ratio:[a,b], points:[{id,chunk_id,x,y,modality,document_id}]}`; fewer than 3 points gives 422 `insufficient_points`.
- Error codes: 404 variant/KB mismatch, 410 purged variant, 409 `dimension_mismatch`, 503 `openai_not_configured` (key absent; the UI disables search with the reason), 502 `embedding_failed`, 503 `vector_store_unavailable`.

### Persistence
No new tables. Reads `index_variants`, `index_records`, Chroma. The explorer's selected variant, filters and record live in the URL: `/vectors?kb=&variant=&q=&modality=&document=&record=&view=table|scatter`.

### Configuration options
Hard ceilings in deployment config (`VECTOR_LIST_MAX_LIMIT`, `SEARCH_TOP_K_MAX`, `PROJECTION_MAX_POINTS`, documented in `.env.example`); default `top_k=8` from the T06 retrieval group; embedding timeout and retries from the T06 embedding group.

### Edge cases
Empty variant or empty filter result (EmptyState with next action); `top_k` above record count (Chroma may reject or clamp, return what exists); purged or `building` variant (show status banner; `building` is browsable but flagged not chat-eligible); metadata keys missing on old records; very long text (collapse); non-finite or zero-norm vector; projection with all-identical vectors (zero variance, return explained ratio 0 and a note); filtered list with large offsets (perf UNVERIFIED); duplicate rapid searches (disable submit while pending).

### Research first
- Pinned `Chroma.get(where, limit, offset, include)` and `similarity_search_by_vector_with_relevance_scores` signatures; confirm the returned score is the raw distance (not a transformed relevance); which raw-`chromadb` calls remain (configuration read, count) and why.
- Order stability of `collection.get(limit, offset)` between calls (UNVERIFIED); if not stable, sort by id client-visible.
- Performance of large `offset`; whether `where` combined with `limit/offset` on `get` is supported in 1.5.9.
- Whether the search clamps `k` above the record count; exact `distance` definition for `cosine` (research says `1 - cos`, UNVERIFIED) and for `ip` and `l2`; adapt the `metric.semantics` string per space.
- Default `include` of `query`; whether `$and` with array/bool filters accepts the flag fields.
- Recharts scatter with a few thousand points; text-alternative table for the chart.

### Security & reliability
No raw vectors or queries in logs (log only lengths and IDs). Escape all rendered text. Validate query length and `top_k`. Rate limit manual search per process to protect OpenAI spend (simple in-memory bound from deployment config). Unauthenticated local-only deployment is documented; do not claim isolation beyond KB filtering.

## Acceptance criteria
1. Given a ready variant, when `GET .../vectors?variant_id=V&limit=10` is called, then 10 items return with `id == chunk_id`, text, metadata and `dimensions == variant.dimensions`, plus `variant.collection_name`, `record_count` and `configuration`; `total` equals `collection.count()`.
2. Given `modality=table`, when listed, then every returned record has `has_table == true` and records are only from the requested KB and variant; given `page=3`, every record satisfies `page_start <= 3 <= page_end`.
3. Given a variant of another KB, when listed or searched, then the response is 404 and no data leaks; given a purged variant, 410.
4. Given `GET .../vectors/{id}`, then `vector.length == dimensions`, `vector_norm` is returned, the lineage names the ingestion snapshot, run, prompt version and chunk strategy from persisted data, and `chunk_url` opens the chunk inspector.
5. Given `POST /retrieval/search` with `mode:"raw"`, when the query is embedded, then the embedding model and dimensions equal the variant's (verified by changing the global embedding config first), results are ordered by ascending `distance`, `metric.name` and `semantics` are present, and the same call with `variant_id` of another KB is 404.
6. Given a request with `collection_name` or a raw `where`, then 422; given `mode:"evidence"` before T14, then 422.
7. Given an embedding failure or missing key, then the API returns 502 or 503 with the T01 envelope and correlation ID, and the UI shows a retry state or a disabled search with the reason; no result is invented.
8. Given the projection endpoint with at least 3 records, then it returns 2D coordinates for at most `limit` points, `explained_variance_ratio`, the literal label, and identical output on a repeat call; with 2 records, 422.
9. UI: the table shows rank, id, distance bar plus numeric value with the metric, modality badges, document, page and a text snippet; the words "similarity" and "normalized" do not appear next to distances; selecting a row opens the inspector with dimension count, scrollable raw values, text, metadata JSON, original chunk link, lineage and source preview.
10. UI: the scatter shows the projection label above the plot, selectable points sync with the table selection, search results are highlighted, and a text-alternative table is available; at 1440/1024/390 px there is no page-level horizontal overflow and tables scroll internally.
11. Given an empty variant or filter with no matches, then an EmptyState with a next action appears; given the Chroma server is down, an ErrorState with retry and correlation ID appears.
12. Given a search with the live key (opt-in), then results for "scaled dot-product attention" include a chunk from the Transformer paper; without a key this check is Blocked (D11).

## Testing requirements
- Unit: where-clause builder always contains KB and variant ids and maps each typed filter (guards cross-KB isolation); PCA determinism, sign convention, centred data and the 3-point minimum; metric semantics string per space (guards the no-"similarity" rule); request schema rejects `collection_name`/`where`.
- Integration (real Chroma, fake embeddings): list pagination and filters on a file-backed variant; two variants with different dimensions stay isolated; poisoned record with another `knowledge_base_id` in the same collection never appears; raw search ranks the exact-match text first; dimension mismatch 409; restart persistence (new client reads same records).
- API: status codes 404/410/409/422/503 and response shapes; projection route does not collide with `{record_id}`.
- Frontend E2E (Playwright `frontend/e2e/vector-search.spec.ts`, fake provider): open explorer, filter by modality, run a search, assert distance labelling and ordering, open a record, follow the chunk link, check the projection label and 390 px overflow.
- Failure recovery: Chroma stopped mid-session shows ErrorState, then retry succeeds after start.
- `live` (opt-in): real embedding query against the indexed paper.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- A grep test or lint rule over `frontend/` Vector Explorer files confirms no "normalized similarity" label.
- `docs/decisions.md` records the distance semantics per metric and the PCA method; `docs/limitations.md` notes projection is illustrative and filtered `total` is unknown.
- Screenshots at three viewports saved for T20.

## Verification steps
```bash
cd backend && uv run pytest tests/unit -k "vectors or projection or where" -q
cd backend && uv run pytest tests/integration -k "vectors or raw_search" -q
cd frontend && npx tsc --noEmit && npm run lint && npx playwright test e2e/vector-search.spec.ts
API=http://localhost:8000/api/v1
curl -s "$API/knowledge-bases/$KB/vectors?variant_id=$VAR&limit=5&modality=table" | jq '{variant: .variant.collection_name, n: (.items|length), first: .items[0].metadata}'
curl -s "$API/knowledge-bases/$KB/vectors/$REC?variant_id=$VAR" | jq '{dims: (.vector|length), vector_norm, lineage}'
curl -s -X POST "$API/retrieval/search" -H 'content-type: application/json' -d "{\"knowledge_base_id\":\"$KB\",\"index_variant_id\":\"$VAR\",\"query\":\"scaled dot-product attention\",\"top_k\":5,\"mode\":\"raw\"}" | jq '{metric, results: [.results[] | {rank,distance,chunk_id}]}'
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$API/retrieval/search" -H 'content-type: application/json' -d "{\"knowledge_base_id\":\"$OTHER_KB\",\"index_variant_id\":\"$VAR\",\"query\":\"x\",\"mode\":\"raw\"}"   # 404
curl -s "$API/knowledge-bases/$KB/vectors/projection?variant_id=$VAR&limit=500" | jq '{method,label,n_points,explained_variance_ratio}'
```
UI: open Vector Explorer, choose the variant, confirm collection name, count, dimensions and metric in the header; filter Table; search "scaled dot-product attention" and confirm ranked rows with "Distance (cosine, lower is closer)"; click the top row, scroll the raw vector, click "Open chunk"; switch to Scatter, confirm the projection label, click a point and see the matching row selected.
