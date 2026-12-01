# T12 design: Pipeline Explorer, Chunk Inspector and Overview (ingestion)

Card (verbatim, source of truth): "Implement the complete pipeline exploration interface based on the supplied SVG and detailed UI specification. Support real-time stage status, execution metrics, historical runs, configuration snapshots, and stage output inspection. Include split-panel original document and element inspection, bounding boxes, image previews, table rendering, formulas, original chunks, searchable text, AI requests and responses, LangChain documents, and embedding inspection. Show which chunks were AI processed and which were skipped. Support applicable retry, cancellation, and artifact inspection workflows."

Card Accept (owner): (1) `/pipeline` shows real run counts, a clickable 9-stage timeline with live SSE and reconnect, stage outputs with modality filter, retry, cancel, history, URL state; (2) `/chunks/<id>` renders eight tabs from `GET /chunks/{id}`: original, search text, AI input and output or skipped reason, LangChain doc, embedding, Chroma payload, provenance; (3) the PDF pane draws element boxes on the right page, Overview shows real ingestion counts and p50/p95, and 1440/1024/390 layouts have no page overflow.

Ticket: `docs/tickets/T12-pipeline-explorer-chunk-inspector.md` (AC1..AC14, quoted as AC#). The "Cross-ticket contracts" table of `docs/implementation-plan.md:86-120` wins over ticket text. No question was asked; every open point is "my call: ... - why: ...". No live OpenAI call is made anywhere: every test uses `APP_ENV=test RAG_FAKE_AI=1` (D18, `docs/implementation-plan.md:29`).

## 1. What is built

Read-only observability. Backend: three new routes (`GET /chunks/{id}`, `GET /pipeline-runs/{id}/chunks`, `GET /overview/ingestion`) and one additive field (`bbox_frac`) on the existing element route. Frontend: Pipeline Explorer at `/pipeline?run=`, Chunk Inspector at `/chunks/[id]`, Overview at `/overview`, the shared `PdfEvidenceViewer`. No new table, no migration, no AI call, no engine change (retry/cancel/SSE stay T07's).

## 2. Research findings (main at d42a613)

### 2.1 Read routes that already exist (reuse, add nothing)

| Need | Existing route | Where |
|---|---|---|
| One run (status, snapshot id, `document_id`, `filename`, `version_number`, `cancel_requested`, `error`) | `GET /pipeline-runs/{id}` -> `RunOut` | `backend/app/api/runs.py:150`, model `:41-58` |
| Stages (counts, `artifact_refs`, `duration_ms`, `error`, one row per attempt) | `GET /pipeline-runs/{id}/stages` -> `list[StageOut]` | `runs.py:157-168` |
| Live events | `GET /pipeline-runs/{id}/events` (SSE, integer `id`, `Last-Event-ID` replay, ends on terminal status) | `runs.py:192-217` |
| Retry / cancel | `POST /pipeline-runs/{id}/retry`, `.../cancel` (202, return `RunOut`) | `runs.py:220-229` |
| Run history | `GET /documents/{doc_id}/runs?limit&offset` -> `RunPage` (newest first). There is no per-KB run list. | `runs.py:232-251` |
| Partition stage list and inspector | `GET /pipeline-runs/{id}/elements?category&modality&page&limit&offset` (items carry `bbox_pts`, `coordinates`, `modality{}`, `uncertain`, `uncertain_reasons`, `text_as_html`, `assets[{artifact_id,kind,url}]`; envelope has `pages[{page_number,width_pts,height_pts,rotation,layout_width,layout_height}]`) and `.../elements/{element_id}` (adds `raw`) | `backend/app/api/elements.py:66-114`; page dict `ingestion/partition.py:262-276`, `ingestion/render.py:8-22` |
| Summarize stage list | `GET /pipeline-runs/{id}/search-representations?status=completed\|skipped\|failed` -> items + `counts` (= `summary(run_id)`: skipped_text_only, ai_completed, cache_hits, failed, tokens, cost) | `backend/app/api/search_representations.py:47-90`, `ingestion/summarize.py:355` |
| Artifact bytes | `GET /artifacts/{id}` (png, jpeg, json; 404 unknown, 410 gone, CSP sandbox) | `backend/app/api/artifacts.py:27-48` |
| Original PDF / file | `GET /documents/{id}/file`; `GET /documents/{id}` has `knowledge_base_id`, `page_count`, `format` | `backend/app/api/documents.py:316-345`, `DocumentOut` `:97-114` |
| Snapshot | `GET /snapshots/{id}` -> `{id, kind, canonical, hash, created_at}` | `backend/app/api/config.py:328-340` |
| Index variants | `GET /knowledge-bases/{kb}/index-variants`, `GET /index-variants/{id}` | `backend/app/api/index_variants.py:135-163` |

### 2.2 Missing (the only new routes, as the ticket names them)

No route returns a chunk, a run's chunks (the T09 chunk table has no list route: `chunk_preview.py` only previews), `index_records`, the stored vector or the Chroma payload, or an aggregate over `stage_executions` (`grep -rn "@router" backend/app` lists none). Therefore: `GET /chunks/{id}`, `GET /pipeline-runs/{id}/chunks`, `GET /overview/ingestion`. No route for index records or artifacts is added: `GET /chunks/{id}` embeds them.

### 2.3 Data facts the contracts depend on

- Stages and order: `PIPELINE_ORDER` = upload, partition, chunk, classify, summarize, prepare_documents, embed, index, validate (`ingestion/pipeline.py:39-49`), `TERMINAL` (`:53`). The mockup draws six tiles (Upload, Partition, Chunk, Summarize, Embed, Index); the app shows the nine real stages (spec section 19: "add the new stages").
- Events: `run.created`, `stage.updated {stage, attempt, status, counts}`, `chunk.progress {stage, done, total, failed?}`, `partition.phase`, `run.retrying`, `run.completed|failed|cancelled` (`pipeline.py:168-172, 428-440`; `index.py:279`; `summarize.py:508`). The client hook lists seven types and misses `partition.phase` (`frontend/src/lib/runs.ts:41`).
- Chunk row: `section_path`, `original_text`, `pages`, `source_elements[{element_id, offsets...}]`, `asset_refs[{artifact_id, kind, sha256, element_id, role}]`, `table_html`, `bboxes[{element_id, page, bbox_pts}]`, `association[{element_id, method,...}]`, `content_hash`, `params`, `modalities`, `summarization_required`, `status`, `skip_reason` (`models.py:420-460`, `ingestion/chunk.py:51-54, 277-287`).
- Search representation row: `representation_type`, `status`, `skip_reason` (text_only, empty, diagnostic_*), `search_text`, `formula_transcriptions`, `warnings`, `model`, `prompt_version_id`, `ai_input` (= rendered prompt + `section_path` + `images[{artifact_id, sha256, mime, width_px, height_px, detail}]`, `summarize.py:161`), `ai_output`, `usage`, `duration_ms`, `cache_hit`, `error` (`models.py:463-512`).
- Index: `index_records(run_id, chunk_id)` has `document_json {id, page_content, metadata}`, `embedding_input_hash`, `token_estimate`, float32 `vector` BLOB (`models.py:578-601`); `build_document` (`ingestion/index.py:59-87`); `IndexVariantDocument(variant_id, document_version_id, run_id, removed_at)` (`models.py:564-575`); `IndexVariant` has `collection_name`, `embedding_model`, `embedding_dimensions`, `status`.
- Chroma access: `chroma_store(variant, embedding)` (`vector_store.py:44-57`) calls `Chroma(...)`, which creates the collection when missing; `StoredVectors({})` is the no-provider embedder (`index.py:368-379`); `chroma_client()` converts connect failure to `httpx.ConnectError` (`vector_store.py:30-41`).
- Boxes: `bbox_pts` is `[x0,y0,x1,y1]` in unrotated, CropBox-relative points, top-left origin (`ingestion/elements.py:27-39`, `render.py:1`); page size is `pages[].width_pts/height_pts` (unrotated) and `rotation`. T08/T09 deliver points, not fractions. So the fraction is `x/width_pts`, `y/height_pts`, not `x/layout_width` (the ticket text; both equal after T08's scaling, the points route is the single source).
- Test switches: `APP_ENV=test`, `RAG_FAKE_AI=1` (fake chat and embedding models, ids `fake-*`, 1536 dims), `RAG_TEST_STAGES` (fake `partition, chunk, classify, embed` with controllable delay or failure; it overrides the real stages) (`compose.yaml:1-6`, `ingestion/fake_stages.py`, `frontend/e2e/stack/compose.ts:12`). Real-stage stacks already exist: `stack-partition`, `stack-summarize`, `stack-index` (`frontend/playwright.config.ts`, `e2e/stack-index/index-variants.spec.ts:1-3`).

### 2.4 Existing frontend (reuse)

- `/pipeline` is today the run wizard (`src/app/pipeline/page.tsx`, `run-wizard.tsx`, pushes `/runs/<id>` at `:85`, `:167`); `/runs/[id]` is T07's live view (`run-view.tsx`, `stage-detail.tsx`, `summarize-panel.tsx`). Links to `/runs/<id>` also in `documents/page.tsx:188` and `documents/document-detail.tsx:74`; e2e specs go to `/runs/` (`stack-partition/partition-counts.spec.ts:19`, `stack-summarize/summarize-stage.spec.ts:23`, `stack/run-view.spec.ts`).
- Components: `PageHeader {trail,title,subtitle,actions}`, `MetricCard`, `StatusBadge` + `statuses` map (all seven statuses, icon + text), `StageTimeline` (88x48 tiles = the SVG tiles, `aria-current`), `SplitPane` (>=1280 resizable via `react-resizable-panels`, 768-1279 tabs, <768 stacked), `JsonViewer`, `EmptyState`, `ErrorState {error:{message,correlationId}, onRetry}`, `ConfirmDialog`, `StatusAnnouncer`, `Pager`, `ui/{tabs,sheet,skeleton,badge,...}`.
- Live: `useRunStream` uses native `EventSource` and flips `streaming` on open and error; it has no reconnect indicator and no refetch on reopen (`src/lib/runs.ts:93-123`). `latestPerStage`, `stageCount`, `isTerminal` are reusable.
- Sanitizer: `sanitizeHtml` (DOMPurify, only `#` and inline `data:image` URIs, no `link`/`style`) and `previewSrcDoc` (`src/lib/sanitize-html.ts`); DOCX/HTML/TXT preview via sandboxed iframe (`documents/document-preview.tsx`).
- PDF: `documents/pdf-viewer.tsx` already sets `pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url)` in the module that renders `<Document>` and is loaded with `next/dynamic({ssr:false})` (`document-preview.tsx:14`); the decision is in `docs/decisions.md:81`. It works in the standalone image (the Documents e2e passes).
- SSE through Next: `compress:false` in `next.config.ts:6` (decisions.md:49, 124); first event measured 0.02 s through the rewrite.
- E2E: `playwright.config.ts` has `workers: 1`, the `ui` projects (no backend), `stack*` projects on `WEB_PORT`, helpers `waitForRun`, `noHorizontalOverflow`, `setStage`, `compose` (`e2e/stack/runs.ts`, `compose.ts`). Vitest is `environment: node`, `src/**/*.test.ts` (pure logic only).

### 2.5 Library APIs, verified in `frontend/node_modules`

| Package | Installed | Verified |
|---|---|---|
| react-pdf | 11.1.0 | depends on `pdfjs-dist` exactly 6.5.438 (also installed 6.5.438). `Page` accepts `children` (rendered inside the page div, `dist/Page.d.ts:21`), `rotate`, `scale`, `renderTextLayer`, `onRenderSuccess`. `Document` takes `file`, `onLoadSuccess({numPages})`, `loading`, `error`. |
| react-resizable-panels | 4.27.0 | exports `Group`, `Panel`, `Separator` (not `PanelGroup`/`PanelResizeHandle`); `Group` has `orientation`, `defaultLayout`, `onLayoutChanged`. The shadcn wrapper `ui/resizable.tsx` already maps them (`ResizablePanelGroup/Panel/Handle`), so no new wrapper. Sizes are strings like `"50%"` (see `split-pane.tsx`). |

Worker under Turbopack and the standalone image: same pattern as the existing viewer; no change.

## 3. API contracts (new and changed)

All under `/api/v1`, errors in the T01 envelope. Pydantic response models, plain functions, `session_scope()` reads.

### 3.1 `GET /chunks/{chunk_id}?variant_id=&include_vector=` (module `app/api/chunks.py`)

Shape exactly as the ticket "Data contracts", with these resolved details:

- `chunk_id` validated as UUID (422 `validation_error` for malformed; `DocId`-style annotated type as in `documents.py`), 404 `chunk_not_found`.
- Joins: chunk -> run -> document version -> document for `knowledge_base_id`, `document_id`, `document_version_id`.
- `original`: `{text, table_html, content_hash, assets:[{asset_id, kind, page, bbox_frac, url}]}`; `page` and `bbox_frac` of an asset come from the element named by `asset_refs[].element_id` in the run's `elements_enriched` artifact (the same `read_json` as `elements.py:30`).
- `search`: from `search_representations` (`representation_type, search_text, skipped, skipped_reason, status`); `skipped` is true for `status=skipped`; text-only skip is a success (`status` stays "skipped", the UI renders the neutral badge).
- `ai`: `null` when the chunk has no representation row; otherwise `{status, model, prompt_version_id, rendered_messages, input_asset_ids, output, usage, duration_ms, cache_hit, error, warnings}` where `rendered_messages` is the stored `ai_input` minus `images`, `input_asset_ids` the `images[].artifact_id`, and for a skipped chunk `output` is null and the reason is in `search.skipped_reason` (the tabs show it). my call: `rendered_messages` is passed through the existing log redactor (`app/logging.py`) once, server side - why: ticket asks to redact secrets; prompts hold none today, one call keeps it true after later prompt changes.
- `langchain_document`: `index_records.document_json` when a record exists, else the same shape built with `build_document` from the chunk and representation (`ingestion/index.py:59`), so it is available before the index stage ran. my call: reuse `build_document`, never a second builder - why: no duplication; the stored JSON is what Chroma received.
- `embedding`: variant resolved as: `variant_id` if given (404 `variant_not_found` unless it belongs to the chunk's KB), else the newest `ready` variant whose `index_variant_documents.run_id == chunk.run_id` and `removed_at IS NULL`. Fields `{model, dimensions, input_hash, token_estimate, estimated:true, vector_preview:[16], norm, vector_available}` from the variant and `index_records(run_id, chunk_id)`; none, or record status not `indexed`: `{"available": false, "reason": ...}` (reasons: `no_ready_variant`, `variant_purged`, `chunk_not_indexed`). `include_vector=true` adds `vector:[...]` (float list from `numpy.frombuffer(float32)`), never logged. my call: `estimated` is always true - why: T11 R6 stores tiktoken estimates, provider usage is not exposed.
- `chroma`: `{collection_name, id, document, metadata}` via `chroma_store(variant, StoredVectors({})).get(ids=[chunk_id], include=["documents","metadatas"])`, only when the variant is `ready` or `building` (a purged variant returns `{"available": false, "reason": "variant_purged"}` instead of letting `Chroma` re-create the collection). `httpx.TransportError` (Chroma down) and an id missing from the collection degrade only this section: `{"available": false, "reason": "chroma_unreachable" | "record_missing"}`; the route stays 200 (AC10).
- `provenance`: `{source_elements:[{element_id, category, page, bbox_frac, order, parent_id}], association_method, pipeline_version, snapshot_id, run_id, code_revision}`. Elements from the artifact by `chunk.source_elements[].element_id`; `association_method` from `chunk.association[].method` (distinct, joined); `pipeline_version` = `chunk.params` (effective chunking params and library versions, already stored); `code_revision` from the snapshot canonical source/revision field if present (`snapshots.py:200-226`), else null shown as "unavailable". A gone artifact file propagates the existing 410 `artifact_unavailable` (my call - why: the file is the only source of boxes; a silent empty provenance would lie).
- `bbox_frac` is `[x0/width_pts, y0/height_pts, x1/width_pts, y1/height_pts]`, null for non-PDF or a rotated page (`rotation != 0`: my call, the unrotated points need the page matrix, T08 spike S4; the viewer shows "boxes unavailable for rotated pages" - why: a wrong overlay is worse than none, R2 of the ticket marks rotation UNVERIFIED).
- Assembly is one function `chunk_detail(session, chunk_id, variant_id, include_vector) -> ChunkDetail` plus the route; only the Chroma read runs outside the session (no transaction across a network call).

### 3.2 `GET /pipeline-runs/{run_id}/chunks?modality=&limit=&offset=` (same module)

`{items:[{chunk_id, ordinal, section, pages, modalities, summarization_status, skipped_reason, preview}], total, limit, offset}`; `limit` 1..200 (default 50), `modality` in text|image|table|formula. `summarization_status` is the representation `status` (null while summarize has not run), `preview` the first 200 chars of `original_text`, `section` the joined `section_path`. Order by `ordinal`. 404 `run_not_found` through `get_run`. Used for stages chunk, classify, prepare_documents, embed, index, validate. Partition uses the T08 route, summarize the T10 route. my call: the modality filter is `Chunk.modalities.like('%"table"%')` on the JSON text - why: values come from a closed `Literal`, SQLite has no array operator worth a join, it keeps count and page consistent in SQL.

### 3.3 `GET /overview/ingestion?knowledge_base_id=` (module `app/api/overview.py`)

`{counts:{knowledge_bases, documents, chunks, index_variants}, runs_by_status:{status:n}, recent_runs:[RunOut x10, newest first], recent_failures:[{run_id, stage, error, at}] (10), stage_metrics:[{stage, runs, p50_ms, p95_ms}|null per PIPELINE_ORDER stage]}`.
my call: `knowledge_base_id` optional (absent = all) - why: counts include `knowledge_bases`; the Overview selector passes it. `recent_runs` reuse `RUN_ROWS`/`run_out` from `runs.py:93-110` (import, do not copy). `stage_metrics` use completed `stage_executions.duration_ms`, nearest-rank percentile in one pure function `percentile(values, q)` (SQLite has no percentile); a stage with no completed rows is `null`, never 0 (AC12). Counts never invent: empty tables return 0 for counts (true zero) and null for metrics.

### 3.4 Changed: `GET /pipeline-runs/{id}/elements` (+ `/{element_id}`)

Adds `bbox_frac` per item through one helper `bbox_frac(box, page)` in `app/api/elements.py`, the same helper `chunks.py` imports. my call: add it to the T08 route instead of converting in the browser - why: one conversion, one place, one golden test; the ticket says use delivered fractions if they exist and prefers one conversion.

## 4. Frontend

### 4.1 Routes and files

| Route | Files |
|---|---|
| `/pipeline` | `src/app/pipeline/page.tsx` picks: `?run=` -> `Explorer`; `?document=` (the wizard's entry from Documents) -> existing `RunWizard`; neither -> `EmptyState` "No run selected" with "Go to Documents" link. New `explorer.tsx`, `stage-outputs.tsx`, `element-inspector.tsx`, `summarize-panel.tsx` (moved from `runs/[id]`, extended), `stage-detail.tsx` (moved). |
| `/runs/[id]` | becomes `redirect(`/pipeline?run=${id}`)`; `run-view.tsx` deleted; wizard, documents links and e2e specs repointed. my call: keep the old URL as a redirect - why: T07 links and bookmarks keep working, no second view. |
| `/chunks/[id]` | `src/app/chunks/[id]/page.tsx`, `chunk-inspector.tsx` (tabs), one small component per heavy tab only when it exceeds ~40 lines (`ai-tabs.tsx`, `embedding-tab.tsx`). |
| `/overview` | `src/app/overview/page.tsx`; `nav.ts` flips `Overview` `enabled:true`; `nav.test.ts` updated. |
| shared | `src/components/pdf-evidence-viewer.tsx` (moved/extended from `documents/pdf-viewer.tsx`), `src/lib/explorer.ts` (types, fetchers, URL param helper, backoff), `src/components/table-html.tsx` (sanitized table). |

### 4.2 Pipeline Explorer vs `docs/mockups/pipeline-original.svg` (viewBox 760x435; SVG px / 760 -> proportions)

| SVG element | Coordinates and tokens | UI element |
|---|---|---|
| Canvas | `rect 0,0,760x435 rx9 #101722` | page background `canvas` |
| Sidebar | `rect 0,0,157x435 #182231`; active item `rect x8 y168 140x29 rx5 #28465b`, dot `#67e8f9`, text `#e0f2fe` "Pipeline Explorer" | existing `AppShell` / `nav-list` (no change; item stays enabled) |
| Breadcrumb | `text x175 y28 size10 #8193a8` "Knowledge Bases / Financial Reports / Pipeline" | `PageHeader trail`: Knowledge Bases (`/knowledge-bases`) / `{KB name}` (`/documents?kb=`) / Pipeline |
| Title + subtitle | `x175 y56 size20 bold #f1f5f9` "Document ingestion"; `x175 y74 size11 #a3b3c7` "annual-report.pdf · 24 pages" | `title`, `subtitle` = `{filename} · {page_count} pages` (non-PDF: `{format} · version N`) |
| Status badge | `rect x643 y43 98x24 rx5 #173e36`, text `#6ee7b7` size10 "● Processing" centred x692 | `StatusBadge` in `actions`, right aligned; plus Snapshot button (opens a `Sheet` with `JsonViewer` of `GET /snapshots/{id}`), Retry, Cancel (`ConfirmDialog`), run switcher |
| Metric cards | four `rect y91 134x57 rx6 #1d2939 stroke #344153` at x=175, 319, 463, 607 (gap 10 -> `grid grid-cols-2 md:grid-cols-4 gap-3`); label `size10 #9aaec2` at +12,y110; value `size21 bold #f1f5f9` at y135 | four `MetricCard`: Elements (`partition.counts.elements`), Chunks (`chunk.counts.chunks`), Images, Tables (`partition.counts.images/tables`). Missing count = "unavailable", never 0 |
| Heading | `x175 y174 size12 bold #e2e8f0` "Pipeline execution" | `h2` |
| Timeline tiles | `rect y188 88x48 rx5` at x=175,271,367,463,559,655 (pitch 96, gap 8); completed `#163c33/#347b64` icon `✓ #6ee7b7`; running `#173a53/#38bdf8` icon `◉ #7dd3fc`; pending `#202b3a/#344153` icon `○ #64748b`; label `size10 #dbe5ef` y223 | existing `StageTimeline` (w-22 h-12 = 88x48, same colors via `statuses`), nine stages, `aria-current` on the selected one, horizontal scroll below 1280. Under each tile label a text line `completed/total` or `duration` (real) in `text-meta`, no percentages |
| Left panel | `rect x175 y252 274x164 rx6 #182231 stroke #344153`; title `size12 bold` "Partition output"; rows `x187 w250 h25 rx3 #222f40` at y285,315,345,375 (pitch 30): category `size9 #7dd3fc` at x195, text `size9 #cbd5e1` at x279 | `SplitPane` left (`leftSize=48`): panel title = `{Stage} output`; modality filter chips above; rows = category/section label (`text-brand`-like cyan) + truncated text; selected row ringed; `Pager` below |
| Right panel | `rect x460 y252 281x164 rx6`; title "Element inspector"; JSON box `x473 y286 255x116 rx4 #101722`, mono size10 keys/strings `#86efac`, braces `#cbd5e1` | `SplitPane` right: "Element inspector" (partition) / "Chunk inspector" (chunk stages) / summarize panel; `JsonViewer` for raw JSON on the `#101722` code surface |

Authored (not in the SVG, spec section 19 says to add): modality filter, snapshot sheet, history switcher (a `select` of `GET /documents/{id}/runs`, keeps `stage`), reconnect badge, PDF pane, retry/cancel.

PDF pane: my call: a full-width collapsible section under the split panes, toggled by a button and `pdf=1` - why: one layout mode at every width instead of a third resizable column; the viewer needs width for a legible page.

### 4.3 Stage outputs and inspector

- Left list by stage: `partition` -> elements route (`modality` param supported server side); `chunk`, `classify`, `prepare_documents`, `embed`, `index`, `validate` -> new chunk list; `summarize` -> search-representations (`status` filter completed/skipped/failed, chips "AI processed / Skipped (text-only) / Failed" with counts from `counts`); `upload` -> a definition list of the document row (filename, size, checksum, pages) from `GET /documents/{id}`, no list. Filter values `all, text, image, table, formula` map to `modality`; the summarize stage uses its status chips instead (the ticket forbids a second summarization filter).
- Element inspector (partition): category, page, ids, text as a text node, `bbox_frac`; table -> `TableHtml` (sanitized); image/formula -> `<img src="/api/v1/artifacts/{id}">` with `alt`; formula shows the crop, the text, and an "uncertain" badge listing `uncertain_reasons`; `JsonViewer` of `GET .../elements/{id}` (includes `raw`). Artifact inspection: each `stage.artifact_refs` entry is a link to open JSON through `GET /artifacts/{id}` when it has an id, else the path/size text as today.
- Chunk inspector panel (chunk stages): original text (collapsed after 1200 chars with an "Expand" button), modalities, pages, summarization badge (`Skipped (text-only)` neutral success style, `AI processed`, `Failed` error), link "Open Chunk Inspector" -> `/chunks/<id>?run=<run>`.
- Summarize panel (AC5): keeps T07's metric cards from `counts`; the list shows each item's badge and reason; selecting an item shows original vs generated side by side (`original_excerpt` and `search_excerpt` from the list, full text from `GET /chunks/{id}`), usage (tokens, duration, cost or "Cost unavailable", cache hit). Failed items show `error.message` and a Retry button calling `POST /pipeline-runs/{id}/retry` (T10 retry of failed chunks is that endpoint's resume; no new route). Never an AI call from the UI.
- Retry button: shown for `failed` or `cancelled` runs, `disabled` while the mutation is pending; Cancel: shown only while `pending|running|retrying`, inside `ConfirmDialog`; T07 implements cancel (`runs.py:226`), so it is exposed.

### 4.4 Live updates (AC2, AC3)

`useRunStream` (in `lib/runs.ts`) is extended, not duplicated: handles `partition.phase`; `setQueryData`-free (rows stay API truth) but invalidates `["run"]`, `["run-stages"]` and, for `chunk.progress`, the visible list is not refetched; on `onopen` it invalidates once (snapshot fallback after a gap); exposes `state: "live" | "reconnecting"`. Native `EventSource` already reconnects with `Last-Event-ID`; when the browser gives up (`readyState === CLOSED`, e.g. a 5xx on the stream) the hook reopens with `nextDelay(attempt)` = `min(30_000, 1000 * 2^attempt) * (0.5 + random/2)` and a snapshot refetch (a manual reopen cannot send the header). A visible `Reconnecting...` badge with `role="status" aria-live="polite"` shows while not live and the run is active. my call: no second state store - why: ticket asks for `setQueryData` but the existing hook refetches the two API rows, which also makes AC3's "final state matches `/stages`" true by construction.
Tile sub-line: `counts.done/total` only when the stage reports both (summarize, embed, index via `chunk.progress`); otherwise the stage's status text and `duration_ms` ("1.2 s"); no `%` anywhere.

### 4.5 `PdfEvidenceViewer` (shared, reused by T13/T15/T16/T18)

`components/pdf-evidence-viewer.tsx`: default export client component, loaded by callers with `next/dynamic({ssr:false})` exactly like `document-preview.tsx:14`. Props: `url`, `page?` + `onPageChange?` (controlled, else internal), `boxes?: {id, page, frac:[x0,y0,x1,y1], label?, selected?}[]`, `unavailableReason?` for rotated pages. Worker line and zoom/page controls move from `documents/pdf-viewer.tsx` (that file is deleted; `document-preview.tsx` imports the new component, no boxes). Overlay: a sibling `div` passed as `Page` `children` (absolutely positioned, `inset:0`, `pointer-events:none`), each box `style={{left: x0*100+'%', top: y0*100+'%', width: (x1-x0)*100+'%', height: (y1-y0)*100+'%'}}` with `data-testid="bbox"`, border `brand`, selected thicker + label; percentages make it zoom-proof. The first page of a selection is shown automatically (`page` prop). One comment documents reuse. No `customTextRenderer`; `renderTextLayer={false}`.
Non-PDF (D23): the pane renders `DocumentPreview` (sandboxed `srcDoc`, existing) with no overlay; an element selection shows its `char_offset` text. my call: no scroll-to-offset in the iframe - why: the sandboxed document is opaque; the offset is displayed instead (limitation recorded).

### 4.6 Chunk Inspector (`/chunks/<id>?tab=&run=&variant=`)

Header: `PageHeader` trail KB / Pipeline / Chunk, title "Chunk N", subtitle section and pages, status badges. Body `SplitPane` (left: original PDF via `PdfEvidenceViewer` with the chunk's `source_elements` boxes plus an element list; right: tabs). Tabs (ui/tabs, controlled by `tab`): `original`, `search-text`, `ai-input`, `ai-output`, `langchain`, `embedding`, `chroma`, `provenance`, each `role=tab`, keyboard arrow navigation from Radix.
- Original: text, sanitized table, assets as images, the formula crop with uncertainty badge. Search Text: `search_text` with "Original text used (no AI call)" when skipped; for multimodal side-by-side Original vs Search Text (stacked below 768).
- AI Input/Output: skipped -> reason panel ("Skipped (text-only): no AI call is made for text-only chunks"); processed -> `rendered_messages` as text blocks (escaped) + image thumbnails by `input_asset_ids`; Output: structured JSON in `JsonViewer`, usage, `duration_ms`, `cache_hit`, `warnings`, `error`.
- LangChain: `JsonViewer` of `langchain_document`. Embedding: model, dimensions, `estimated` token count labelled "(estimated)", first 16 values as mono text, norm; "Load full vector" button -> `?include_vector=true`, result shown in a scrollable mono block (never persisted in the query cache beyond the view: `gcTime: 0`). Chroma: `JsonViewer`; `{available:false}` -> actionable panel with the reason and a Retry (refetch). Provenance: table of source elements (id, category, page, box), association method, snapshot id (opens the snapshot sheet), run id, code revision or "unavailable".
- 404/422: `ErrorState` with the correlation id (`ApiError` carries it); a chunk deleted while open ends in the same state on refetch.

### 4.7 Overview (`/overview`)

`PageHeader` + `KbSelector`; four `MetricCard`s (Knowledge bases, Documents, Chunks, Index variants), runs-by-status badges, recent runs table (links to `/pipeline?run=`), failures list (stage, error text, link), stage p50/p95 table (`unavailable` for null). No experiment widgets. States: skeleton, empty ("No runs yet" + Upload link), error with correlation id.

## 5. States, URL, responsive, a11y

- States on every screen: loading `Skeleton aria-busy`, empty with next action, processing with real counts, success, error `ErrorState` (message, correlation id, retry). A `pending` run: `EmptyState` "Waiting for the worker" with the stages list showing pending; a run with a failed stage shows `ErrorLine` text and Retry; partial counts are shown as reported. A missing original PDF (404 `document_file_missing`) renders `ErrorState` inside the PDF pane only.
- URL state: `/pipeline?run=&stage=&item=&modality=&pdf=1` (+ `kb=` kept via `hrefWithKb`), `/chunks/<id>?tab=&run=&variant=`. One pure helper `withParams(search, patch)` in `lib/explorer.ts`; run switch uses `router.push`, everything else `router.replace`. Defaults are omitted from the URL; invalid values fall back to defaults. Reload and resize keep selection because nothing selection-related is held outside the URL.
- Responsive: >=1280 resizable split (`SplitPane`), 768-1279 tabs "Output / Inspector" (`showRight` when an `item` is set), <768 stacked, timeline `overflow-x-auto`, tables inside `overflow-x-auto` wrappers, long strings `break-words`/`min-w-0`. Overflow gate: `scrollWidth <= clientWidth` at 1440, 1024, 390.
- A11y: icon + text statuses (existing), visible focus (existing tokens), `aria-live` reconnect badge and `StatusAnnouncer` for stage changes, tab semantics, touch targets `max-md:h-10`, reduced motion untouched (no new animation), box overlay has `aria-hidden` (the element list is the accessible equivalent).

## 6. Sanitization

All document text, chunk text, AI output, metadata strings and error messages are rendered as React text nodes. The only HTML path is `TableHtml`: `sanitizeHtml(html)` then `dangerouslySetInnerHTML` (single use, one component, comment says why). Images use `/api/v1/artifacts/{id}` URLs only (never inline bytes). `rendered_messages` and `ai_output` are shown in `<pre>`/`JsonViewer` text nodes. AC14 is tested with `<img src=x onerror=...>` in a chunk (an HTML upload whose text contains the escaped markup) and asserts no dialog or global side effect.

## 7. Testing

- Backend unit (`backend/tests/unit/`, no network): `test_chunk_detail.py` (assembly for text-only skipped, multimodal AI processed, failed; `bbox_frac` incl. rotated -> null; redaction), `test_overview_metrics.py` (`percentile` with and without data, null not 0).
- Backend integration (`backend/tests/integration/`, real SQLite + Chroma, fake embedder fixture like `test_index_variants_api.py`): `test_chunks_api.py` (shape, 404, 422, cross-KB `variant_id` 404, purged variant reason, Chroma down degrades only `chroma` via a monkeypatched `chroma_client` raising `httpx.ConnectError`, `include_vector`), `test_run_chunk_list_api.py` (modality filter, pagination, limit ceiling 422, unknown run 404), `test_overview_api.py` (empty, populated, KB filter).
- Frontend Vitest: `explorer.test.ts` (`withParams`, `nextDelay` bounds with fixed random, stage sub-line formatting without percentages), updates to `runs.test.ts` and `nav.test.ts`.
- Playwright (`workers: 1`, existing config):
  - `e2e/stack-explorer/pipeline-stage-drilldown.spec.ts` (new projects `stack-explorer` desktop + `-tablet` + `-mobile` at 1440/1024/390, real stages, fake AI): `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). Seeds an HTML doc with prose and a table, plus `tiny.pdf`; asserts metric cards equal API counts, each stage click and URL state after reload, modality filter, summarize skipped/processed counts equal stage counts, chunk inspector eight tabs (text-only: "Original text used (no AI call)", table: rendered messages), PDF box golden test at two zoom levels (overlay rect / canvas rect equals the API `bbox_frac` within 1 px), `<img onerror>` text, overflow at the three viewports, and (last) Chroma stopped -> `chroma` tab unavailable with Retry, restarted in `finally`.
  - `e2e/stack/pipeline-live.spec.ts` (joins the `stack-runs` project regex; needs `APP_ENV=test RAG_TEST_STAGES=true`): a delayed run shows live timeline updates, `context.setOffline(true)` shows "Reconnecting", online recovers and the final stage state equals `GET /stages`; a failed stage shows its error and Retry (button disabled during the request, called once) reaching `completed` after `setStage("chunk", null)`; Cancel only while running, behind the dialog.
  - Existing `run-view.spec.ts`, `partition-counts.spec.ts`, `summarize-stage.spec.ts` are updated from `/runs/<id>` to `/pipeline?run=<id>` (they assert the same cards and panels, now in the explorer).
- Gates: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest`; `cd backend && uv run pytest -m integration` (or `docker compose exec worker uv run pytest tests/integration -m integration`); `cd frontend && npm run lint && npm run typecheck && npx vitest run`.
- Fixture: `backend/tests/fixtures/tiny.pdf` (one page, a title and two paragraphs, generated once with PyMuPDF `insert_text`, under 10 KB, not a paper crop). my call: a fixture, not the arXiv paper - why: AGENTS section 8 allows small fixtures only; the golden test needs known text, not the paper.
- Screenshots of the explorer and each inspector tab at the three viewports are saved by the spec under `frontend/test-results/screenshots/` (git-ignored) for T20.

## 8. Out of scope

Engine, retry/cancel semantics, SSE endpoint (T07); partition/chunk/summarize/index logic; vector search and exploration (T13); experiment widgets on Overview (T18); KaTeX/LaTeX rendering (T15; formulas show the crop, text and transcription); scroll-to-offset inside the sandboxed DOCX/HTML view; a per-KB run list route; persisted panel sizes (the ticket says "may"); rotated-page overlay (shown as unavailable); AI calls of any kind from this ticket.

## 9. My calls (index)

1. Fractions from `bbox_pts / (width_pts, height_pts)` computed once on the server; rotated pages return null.
2. `bbox_frac` added to the T08 element route, helper shared with `chunks.py`.
3. `/runs/[id]` redirects to `/pipeline?run=`; `/pipeline` without `run` or `document` is an empty state, with `document` the wizard.
4. PDF pane is a collapsible full-width section, not a third column.
5. SSE: keep the T07 hook and refetch API rows (no `setQueryData`), add reconnect state, bounded jitter backoff only when the browser closes the stream.
6. `GET /chunks/{id}`: `estimated` always true; Chroma read only for ready/building variants; Chroma failure degrades only that section; `langchain_document` falls back to `build_document`.
7. `knowledge_base_id` optional on `/overview/ingestion`.
8. Modality filter via JSON `LIKE`.
9. Formulas: crop + text + transcription, no KaTeX.
10. E2E split into a real-stage fake-AI project and a test-stage live project; fixture `tiny.pdf`.
11. Snapshot link opens a sheet with `GET /snapshots/{id}` (no snapshot route in the UI exists).
12. Playwright file lives in `e2e/stack-explorer/` (ticket named `e2e/pipeline-stage-drilldown.spec.ts`) - why: matches the repo's per-stack folders and projects.

## 10. Risks (unverified)

hi_res partition of `tiny.pdf` yields a text element with a box (verify first in Task 5); `rendered_messages` keys depend on `render()` output (read `prompts.py` render before Task 2); the `code_revision` source in the snapshot canonical may not exist (then "unavailable"); Playwright offline toggling on a native `EventSource` reconnect timing (fallback assertion: indicator appears, final state equals API); `Chroma.get` on a missing id returns empty lists (verify against chromadb 1.5.9 in the integration test).
