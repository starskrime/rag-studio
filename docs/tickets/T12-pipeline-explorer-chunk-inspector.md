# T12 — Pipeline Explorer, Chunk Inspector and Overview

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T11, T02 (transitively T03–T10)

## Objective
Build the observability UI that makes every ingestion stage and every chunk inspectable from real data: the Pipeline Explorer (per `docs/mockups/pipeline-original.svg`), the Chunk Inspector with eight tabs, and the ingestion half of the Overview screen. A reviewer must be able to see which chunks were skipped or AI-processed, the exact AI request and response, the LangChain document, the embedding and the Chroma payload for any chunk (invariants 6, 11, 14).

## Context
- §5 screens (Overview, Pipeline Explorer, Chunk Inspector), statuses, summarization panel, event persistence with reconnect; §19 SVG as primary visual reference, layouts, URL-addressable selections, responsive rules, Playwright list ("run selection", "stage drilldown"); §3 stages and provenance; §21 vector payload visibility; §6 `GET /chunks/{id}`, `GET /artifacts/{id}`.
- Reuses T02 components (PageHeader, MetricCard, StatusBadge, StageTimeline, SplitPane, JsonViewer, EmptyState, ErrorState) and T07's basic live run view, which this ticket replaces on the Pipeline Explorer route.

## Scope
- Pipeline Explorer page: breadcrumb `Knowledge Bases / {KB} / Pipeline`, title, `{filename} · {pages} pages`, status badge, snapshot link, retry and cancel controls, four metric cards (Elements, Chunks, Images, Tables) from real counts, horizontal clickable timeline of the nine stages, left output list with modality filters, right inspector, expandable PDF pane with bounding boxes, run history.
- Live updates over SSE with a visible reconnect indicator and snapshot fallback.
- Summarization panel (skipped / AI processed / failed counts, per-chunk reason, original vs generated, actual usage).
- Chunk Inspector route with tabs Original, Search Text, AI Input, AI Output, LangChain Document, Embedding, ChromaDB Payload, Provenance.
- Backend: `GET /chunks/{id}`, a run chunk-list endpoint, an ingestion overview endpoint, and any missing read route (see Research first).
- Overview ingestion section: actual counts, recent runs, failures, processing metrics.
- Shared `PdfEvidenceViewer` component (page + normalized bbox overlays) reused by later screens.
- Non-PDF sources (D23): the viewer is PDF only; for DOCX, HTML and TXT the pane opens the original document view (text/sanitized HTML from T04) scrolled to the element or text offset, with no box overlay.
- Playwright stage-drilldown spec at 1440, 1024, 390 px.

## Out of scope
- Pipeline engine, retry/cancel semantics, event persistence and SSE endpoint (T07); partition artifacts and element list API (T08); chunking and chunk preview (T09); summarization logic and failed-chunk retry mechanism (T10); index and variant APIs (T11); vector search and exploration (T13); experiment summaries on Overview (T18); run setup wizard and config editing (T06/T07).

## Dependencies
T11 (embedding/Chroma data), T02 (shell and components), T07 (runs, stages, events, retry, cancel), T08 (elements, artifacts, coordinates), T09 (chunks), T10 (AI input/output, usage), T06 (`GET /snapshots/{id}`), T04 (`GET /documents/{id}/file`).

## Technical implementation guidance
### Libraries & native APIs
- Frontend: Next.js App Router client components, TanStack Query (`setQueryData` from SSE handlers, `invalidateQueries` on reconnect), native `EventSource` for GET `/pipeline-runs/{id}/events` (sends `Last-Event-ID` on reconnect), `react-pdf` 11 loaded with `next/dynamic({ssr:false})`, worker set in the same module via `new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url)`, `react-resizable-panels` v4 through shadcn `resizable`, Lucide icons. No `customTextRenderer`.
- Backend: FastAPI, SQLAlchemy, `Chroma.get(ids=[...], include=["documents","metadatas","embeddings"])` via T11's `chroma_store(variant)` (D22) for the live payload.

### Constraints
- Every number comes from the API; unavailable data shows "unavailable", not 0. Never fake progress percentages; show real counts (`completed/total`) from stage counts.
- Skipped text-only summarization is success: render a neutral "skipped (text-only)" badge, not an error. Never call AI from this ticket (read-only, no preview calls).
- All document-derived text, table HTML and AI output is rendered sanitized (text nodes; table HTML through the same sanitize schema, no `dangerouslySetInnerHTML` without sanitization).
- Selections live in the URL and survive reload and resize: `/pipeline?run=<id>&stage=<stage>&item=<id>&modality=<m>&pdf=1` and `/chunks/<chunk_id>?tab=<tab>&run=<id>&variant=<id>`.
- Layout: >=1280 resizable split panes, 768–1279 inspector as drawer/tabs, <768 stacked with horizontally scrollable timeline. Statuses: pending, running, completed, skipped, failed, retrying, cancelled; show cancel only if T07 implemented it. Icon plus text, never colour alone.
- Bounding boxes: convert once into page-fraction rectangles (`x/layout_width`, `y/layout_height` from `coordinates.system`) and draw in an absolutely positioned overlay sibling of the canvas; fractions survive zoom. Use fractions delivered by T08/T09 if they exist.

### Data contracts
- `GET /chunks/{id}?variant_id=` (default: the newest ready variant whose `index_variant_documents.run_id` is the chunk's run; embedding data comes from T11 `index_records(run_id, chunk_id)`; none, then `embedding`/`chroma` sections `{"available": false, "reason": ...}`) returns:
  `{chunk_id, document_id, document_version_id, knowledge_base_id, run_id, section_path, pages, modalities, original:{text, table_html, content_hash, assets:[{asset_id, kind, page, bbox_frac, url:"/api/v1/artifacts/{id}"}]}, search:{representation_type, search_text, skipped, skipped_reason, status}, ai:{status, model, prompt_version_id, rendered_messages, input_asset_ids, output, usage, duration_ms, cache_hit, error, warnings}|null, langchain_document:{id,page_content,metadata}, embedding:{model, dimensions, input_hash, token_estimate, estimated:true, vector_preview:[first 16 values], norm, vector_available}, chroma:{collection_name, id, document, metadata}|{available:false,reason}, provenance:{source_elements:[{element_id,category,page,bbox_frac,order,parent_id}], association_method, pipeline_version, snapshot_id, run_id, code_revision}}`. Full vector: `?include_vector=true` (separate fetch on button press, never logged). 404 unknown ID, 422 malformed UUID. Chroma failure degrades only the `chroma` section (still 200).
- `GET /pipeline-runs/{id}/chunks?modality=&limit=&offset=` returns `{items:[{chunk_id, section, pages, modalities, summarization_status, skipped_reason, preview}], total}` for the chunk, classify, prepare_documents, embed and index stages. The partition stage list uses T08's `GET /pipeline-runs/{id}/elements`; the summarize stage list uses T10's `GET /pipeline-runs/{id}/search-representations?status=` (do not add a second summarization filter here).
- `GET /overview/ingestion?knowledge_base_id=` returns `{counts:{knowledge_bases, documents, chunks, index_variants}, runs_by_status, recent_runs:[...], recent_failures:[{run_id, stage, error, at}], stage_metrics:[{stage, runs, p50_ms, p95_ms}|null]}` computed from `stage_executions`; no data returns nulls.
- Event types consumed come from T07 (stage updates, chunk progress, completion, error); this ticket does not redefine them.

### Persistence
No new tables expected (read-model queries over existing tables, indexes added by migration only if a query plan needs them). UI-only state (panel sizes, last tab) may use localStorage inside try/catch; selection state stays in the URL.

### Configuration options
Page size for lists (default from API, max enforced server-side), SSE reconnect backoff in the client (bounded, with jitter), `NEXT_PUBLIC` API base only if T02/T07 decided on direct-to-API SSE.

### Edge cases
Run with a failed stage (error text, retry, partial counts); run still `pending` (empty-state with next action); chunk without assets; table-only chunk (render sanitized table); formula crop flagged uncertain (show uncertainty badge); chunk deleted while open (404 state); variant purged (embedding/vector unavailable with reason); PDF missing (ErrorState); rotated or cropped page (overlay offset risk); very long text (collapse with expand); two runs of the same document (history switch keeps `stage`); SSE gap larger than replay (fallback snapshot refetch).

### Research first
- Which read routes T07–T10 already expose (stage list, run list per document, element list, chunk list); reuse them and add only the missing ones.
- SSE path through Next (rewrites may buffer; gzip under `next start`): follow the decision made in T02/T07 and assert first event arrives before stream end.
- react-pdf 11 under Turbopack and the standalone image (worker URL, exact `pdfjs-dist` coupling, Node 22.13+).
- Coordinate golden test on the sample paper (hi_res PixelSpace to page fractions), plus a rotated page (UNVERIFIED in research).
- `eventsource` behaviour with `Last-Event-ID` when the server replays; behaviour of `EventSource` after tab hidden.
- E2E data without a key: start the stack with `APP_ENV=test RAG_FAKE_AI=1` (plan D18, owned by T10/T11) and ingest the small fixture PDF; partition and chunk run for real.

### Security & reliability
Sanitize everything displayed (document text, AI output, table HTML, metadata strings); treat AI output as untrusted. Redact secrets in `rendered_messages` (server side). Never return image bytes inline (use `/artifacts/{id}`). Enforce `limit` ceilings on list endpoints. Validate that `variant_id` belongs to the chunk's KB (404 otherwise).

## Acceptance criteria
1. Given a completed run on the sample paper, when `/pipeline?run=<id>` loads, then the four metric cards equal the counts returned by the API for elements, chunks, images and tables, and the status badge matches the run status; with no run the page shows an EmptyState with an upload link.
2. Given a running ingestion, when stage events arrive, then the timeline updates without reload, each stage shows its real status and duration, and no percentage is displayed that is not computed from counts.
3. Given the network drops, when the SSE connection fails, then a "Reconnecting" indicator appears with `aria-live` announcement; after recovery missed events are replayed (or a snapshot refetched) and the final state matches `GET /pipeline-runs/{id}/stages`.
4. Given the user clicks the `chunk` stage, when the list loads, then the left list shows that stage's real outputs, the modality filter (all, text, image, table, formula) narrows it, and `stage`/`modality` appear in the URL; reloading restores them.
5. Given the `summarize` stage, then the panel shows skipped, AI processed and failed counts equal to the stage counts, text-only chunks listed as "skipped (text-only)" in a success style, failed chunks with their error and a Retry action calling the T07/T10 retry endpoint, and a side-by-side original vs generated text for a processed chunk with real usage numbers.
6. Given a failed run, when the user presses Retry, then the T07 retry endpoint is called once (button disabled during the request) and the timeline moves to `retrying`/`running`; Cancel appears only while running and only if T07 supports it, behind a confirmation.
7. Given the PDF pane is expanded and an element is selected, then the PDF opens on the element's page and draws a box at the element's coordinates (matches the golden overlay test on the sample paper at two zoom levels).
8. Given a text-only chunk, when `/chunks/{id}` is opened, then Search Text shows the original text with "Original text used (no AI call)", AI Input and AI Output show the skipped reason, and the Embedding tab shows model, dimensions, `estimated` token count and a 16-value preview.
9. Given a table or formula chunk, then AI Input shows the exact rendered messages and image references, AI Output shows the structured output with usage and duration, and Original vs Search Text are shown side by side; the Provenance tab lists source element IDs, pages, boxes, association method, snapshot ID and run ID.
10. Given the Chroma server is stopped, when a chunk is opened, then the response is 200, all SQLite-derived tabs render, and the ChromaDB Payload tab shows an actionable "unavailable" state with retry.
11. Given an unknown or malformed chunk ID, then `GET /chunks/{id}` returns 404 or 422 and the UI shows the T02 ErrorState with the correlation ID.
12. Given the Overview, then counts, recent runs, failures and per-stage p50/p95 are computed from persisted data, show "unavailable" with no runs, and contain no experiment widgets (T18 adds them).
13. Given 1440, 1024 and 390 px viewports, then split panes, drawer/tabs and stacked layouts apply, `document.documentElement.scrollWidth <= clientWidth`, and every control is reachable by keyboard with visible focus.
14. Given a chunk with markup in its text (`<img src=x onerror=...>`), then it is displayed as text and no script runs.

## Testing requirements
- Unit (backend): chunk response assembly for text-only vs multimodal vs failed (guards the skipped-is-success rule); overview metrics percentile math with and without data (guards no-fake-zero).
- Integration/API: `GET /chunks/{id}` shape with real SQLite plus Chroma, 404/422, Chroma-down degradation, cross-KB `variant_id` 404; run chunk-list filters and pagination.
- Frontend unit (Vitest, only where logic warrants): bbox fraction conversion and SSE reducer/reconnect state machine.
- Frontend E2E (Playwright `frontend/e2e/pipeline-stage-drilldown.spec.ts`): seed with the fake provider, open run, click each stage, apply modality filter, open a chunk, switch all eight tabs, reload and assert URL state, simulate offline then online and assert reconnect indicator and final state, run at 1440/1024/390 with the overflow assertion.
- Failure recovery: a failed run shows its error and Retry reaches `completed` after the backend fault is removed.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Screenshots of the explorer and each inspector tab at three viewports stored for T20.
- Visual comparison against `docs/mockups/pipeline-original.svg` noted in review (layout, tokens, timeline, split inspector).
- `PdfEvidenceViewer` documented in a short code comment for reuse; no hardcoded sample data in components.

## Verification steps
```bash
cd backend && uv run pytest tests/unit tests/integration -k "chunk_inspector or overview or chunk_list" -q
cd frontend && npx tsc --noEmit && npm run lint && npx vitest run
cd frontend && npx playwright test e2e/pipeline-stage-drilldown.spec.ts
API=http://localhost:8000/api/v1
curl -s "$API/pipeline-runs/$RUN/stages" | jq '.items[] | {stage,status,counts,duration_ms}'
curl -s "$API/pipeline-runs/$RUN/chunks?modality=table&limit=5" | jq '{total, first: .items[0]}'
curl -s "$API/pipeline-runs/$RUN/search-representations?status=skipped&limit=5" | jq '.total'
curl -s "$API/chunks/$CHUNK" | jq '{modalities, search, ai: (.ai|.status), embedding: .embedding.dimensions, chroma: .chroma.collection_name}'
curl -s -o /dev/null -w '%{http_code}\n' "$API/chunks/not-a-uuid"   # 422
curl -s "$API/overview/ingestion?knowledge_base_id=$KB" | jq '{counts, runs_by_status, stage_metrics}'
docker compose stop chroma && curl -s "$API/chunks/$CHUNK" | jq '.chroma'   # {"available":false,...}; then: docker compose start chroma
```
UI: open `/pipeline`, pick the paper's run: cards show real counts; click Summarize and see skipped/processed/failed; select a table chunk, open Chunk Inspector and visit all eight tabs; expand the PDF pane and confirm the box sits on the table; toggle DevTools offline and confirm the Reconnecting indicator, then online and confirm recovery; resize to 390 px and confirm stacked layout without page-level horizontal scroll.
