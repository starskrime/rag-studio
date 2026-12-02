# Implementation plan — Multimodal RAG Studio

Source of truth: [`RAG_STUDIO_SPEC.md`](../RAG_STUDIO_SPEC.md) (V3). Tickets live on the OpenKanban board ([`backlog.md`](../backlog.md)). Each card links its full ticket in [`docs/tickets/`](tickets/), and every ticket also follows the shared rules in [`docs/tickets/README.md`](tickets/README.md).
Library research behind this plan: [`docs/research/backend-libraries.md`](research/backend-libraries.md) and [`docs/research/frontend-infra.md`](research/frontend-infra.md).

Planned 2026-11-29. No implementation has started.

## Planning decisions

| # | Decision | Why |
|---|---|---|
| D1 | The authoritative spec is `RAG_STUDIO_SPEC.md` (header "V3"). | The planning request names `RAG_STUDIO_SPEC_V2.md`, but no such file exists. The only spec in the repo is V3, and the request says the spec is authoritative. |
| D2 | The vector store is **ChromaDB** (self-hosted HTTP server, used through `langchain-chroma`, see D22), not Qdrant. | Spec §1, §2 and §21 mandate ChromaDB. The planning prompt's Qdrant mentions (tickets 01 and 11) predate V3. |
| D3 | 20 tickets, following the spec §22 decomposition with adjusted boundaries (below). | Spec §22 and the planning prompt propose the same 20. Merging further would make tickets too large for one review. |
| D4 | Each ticket adds its own tables through its own Alembic migration. T03 builds the DB layer, the conventions and the knowledge-base table, and documents the full data model. | Creating every table up front is speculative schema with no code using it. Per-ticket migrations keep each ticket reviewable and testable. |
| D5 | The pipeline runner (T07) is built before the real stages (T08–T11). Each stage ticket registers its stage function, and the product pipeline only contains implemented stages. | No placeholder stages ship. T07 is tested with test-only stage functions. |
| D6 | Unimplemented screens appear in the sidebar as disabled items labelled with the ticket that delivers them, never as fake pages. | Spec: "no placeholder core features". The navigation stays stable from T02 onward. |
| D7 | A `start.sh` at the repo root starts the whole stack. It checks `.env` and then runs `docker compose up --build`. | This is the owner's standing requirement (one command to start). It is compatible with the spec §14 quick start. |
| D8 | Backend style follows spec §0 and the planning prompt: functions first, classes only for schemas, ORM models and stateful clients. | The latest owner instruction ("Prefer functions over unnecessary classes") supersedes the owner's earlier "everything OOP" note. |
| D9 | Tests live in `backend/tests/unit/` and `backend/tests/integration/`, with opt-in `live` (OpenAI) and `slow` (hi_res models) pytest markers. Frontend uses Playwright for E2E and Vitest only where logic warrants it. | Spec §11. The owner requires a clear unit/integration split and only purposeful tests. |
| D10 | Partition elements are stored as a versioned JSON artifact and served paginated by the API. There is no `elements` table. | Spec §3 requires persisting the raw partition JSON. Chunks keep `source_elements` JSON, so a second copy in SQLite adds nothing. |
| D11 | Work that needs an OpenAI key (spike structured-output check, live tests, live smoke, measured results) runs as opt-in. If `OPENAI_API_KEY` is absent, that part of the card goes to **Blocked: waits on owner to add the key to `.env`**. Results are never simulated. | Spec: no fabricated results. |
| D12 | A clean-room tag or GitHub release in T20 needs a remote. If none is configured, that step is Blocked on the owner. | Agents cannot create the owner's GitHub repo. |
| D13 | Recommend turning on the OpenKanban `spec` approval gate. Its value is set via `/kanban setup` and is currently `[]`. | Spec §22: "do not start implementation until approved". Gate settings are the owner's to change. |
| D14 | One name and one owner per shared thing (see "Cross-ticket contracts"). The `artifacts` table (T08) holds only derived, run-scoped outputs; the original PDF stays `documents.file_path` served by `GET /documents/{id}/file` (T04). `run_snapshots` has exactly four kinds (ingestion, retrieval, generation, judge), `UNIQUE(kind, hash)`, and `create_snapshot` returns the existing row for an identical hash. An experiment manifest is a column on `experiments` (T17), not a fifth kind. | T04 needs no artifact row: the PDF has one path and one route. Deduping snapshots by hash is what T14, T15 and T17 already assumed. |
| D15 | One pipeline run ingests one document version (`pipeline_runs.document_version_id`). Each run's `index` stage creates one new index variant: this run plus the member runs carried forward from the KB's newest `ready` variant with the same `index_variant_key` (T06 hash of index-affecting settings, the search-text prompt and `diagnostic`). Carried records are copied from `index_records` (stored vectors), so nothing is re-summarized or re-embedded, and older variants stay immutable. At most one variant per (KB, key) is `building` (partial unique index); a concurrent run retries with `variant_busy`. An `auto` chat selection follows the newest variant; a `user` selection never moves. | Keeps the runner single-document (T07 unchanged), keeps published collections immutable (§21), and makes a second upload chat-eligible with no manual "build index" step. The alternative (a variant grouping several runs launched together) needs a group-completion trigger and breaks auto-ingest. |
| D16 | No "partition only" run mode. Auto-ingest (T07) runs `partition` first with the `default` profile and needs no OpenAI key, so a partition exists soon after upload even if a later stage fails. `POST /chunk-preview` (T09) uses the newest matching partition and returns 409 `partition_required` otherwise. | A partition-only mode is a second run shape for one convenience. Previewing a changed *partition* config before any run is a documented limitation. Amended by the pipeline setup redesign: preview also works from a worker sample partition (see decisions.md). |
| D17 | The raw-text diagnostic baseline flag lives in the ingestion snapshot: `create_snapshot(..., diagnostic="raw_text_only")` (T06), part of `index_variant_key`, settable only through T07 `launch_run` from T18's route (no request body or config field exposes it). T10 makes no model call and uses original text; T11 flags the variant `diagnostic=true`, never chat-selectable. Each is tested in its own ticket by creating the snapshot directly. | Minimal and labelled: one field, two small branches, no new pipeline. It cannot leak into normal runs because no public input sets it. |
| D18 | Test switches: `APP_ENV` (T01). `RAG_TEST_STAGES=1` (T07, test stage functions) and `RAG_FAKE_AI=1` (T10 `chat_model`, T11 `embedding_model`, both in `backend/app/ai.py`) are refused at startup unless `APP_ENV=test`. Fake model ids start with `fake-` so T18 reports carry the fake banner. | One name, one owner (the first AI ticket), used by every later E2E stack. Two plain functions are the only construction points, not a provider abstraction. |
| D19 | No `knowledge_bases.config` column (spec §6 lists it). KB-level defaults are the `default` config profile (T06); auto-ingest uses its latest revision and the wizard picks any version explicitly. | Spec §6 says "combine where simpler". A per-KB pointer would be a second source of effective config. |
| D20 | Routes beyond spec §7/§20 are kept only where a UI requirement needs them. Removed as speculative: `GET /upload-limits` (T04; Settings shows limits via T06), dataset file export (T16; the version GET is the importable JSON), `GET /experiments/{id}/runs` (T17; folded into `GET /experiments/{id}`), and T12's `summarization=` chunk filter (T10's `search-representations` route covers it). | Fewer routes to test and secure; every remaining extra is listed in the contracts table with the screen that uses it. |
| D21 | Deterministic IDs of run outputs include the run: artifact IDs (T08) and chunk IDs (T09) are `uuid5` over `run_id` plus content identity. | With version-only IDs, two runs of the same document version (T17's prompt × chunk matrix) would collide on primary keys. Retries of the same run still reproduce the same IDs. |
| D22 | ChromaDB is used through LangChain (`langchain_chroma.Chroma`), over the HTTP server container. Each index variant collection is opened as `Chroma(client=chromadb.HttpClient(...), collection_name=..., embedding_function=OpenAIEmbeddings(model, dimensions))` with cosine set the way the pinned version supports; no `persist_directory`. Indexing uses `add_documents(documents, ids=<deterministic ids>)`; search uses `similarity_search_with_score` / `similarity_search_by_vector_with_relevance_scores` with a KB and variant `filter=` (scores are distances, never normalized similarity); the Vector Explorer uses `Chroma.get(where, limit, offset, include)`; cleanup uses `delete_collection()` / `delete(ids=)`. The embed stage stays separate and computes vectors once; vectors for indexing come from `StoredVectors` over `index_records` (superseded: `CacheBackedEmbeddings` was dropped, see decisions.md, T11). The raw `chromadb` client is used only for what `Chroma` does not expose (listing collections, reading collection configuration; each named in T11 Research first). | Owner decision of 2026-11-29 to use Chroma via LangChain. Replaces the earlier direct-client recommendation (research §5). Stack (Compose, Celery + Redis, Chroma HTTP container) is unchanged. |
| D23 | Supported upload formats: PDF, DOCX, HTML, TXT (owner, 2026-11-29, via the T08 card title "T08 High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction"). Overrides spec V3 §13, where extra formats were post-MVP. PDF keeps the full pipeline (hi_res, bounding boxes, page images, formula crops, PyMuPDF). DOCX, HTML and TXT have no page coordinates: provenance is element order, `page_number` if present, and a text offset; citations for them open the original document view at the element/offset. The "load sample paper" flow and the Transformer-paper validation stay PDF. | The owner renamed the card; the minimal consistent reading is one partition stage that dispatches by format. |

## Ordered tickets and dependencies

| ID | Title | Depends on | Spec refs |
|---|---|---|---|
| T01 | Foundation and technical spike | — | §0, §1, §2, §8, §10, §12.1, §14, §20 (spike), §21 |
| T02 | Application shell and design system | T01 | §5, §19 |
| T03 | SQLite persistence and knowledge bases | T01, T02 | §6, §7, §17 (SQLite) |
| T04 | Document upload and source management | T03 | §3 Upload, §6, §7, §9, §10 |
| T05 | Prompt Studio and immutable prompt versions | T03 | §3 (seed prompt), §17 (prompts), §19, §20 |
| T06 | Configuration Studio and execution snapshots | T05 | §1, §16, §17 (config, snapshots), §19, §20 |
| T07 | Async pipeline execution and observability | T04, T06 | §3 contract, §5 statuses/events, §6, §7, §9, §17 (run setup) |
| T08 | High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction | T07 | §3 Partition, §9, §16 (partition group) |
| T09 | Configurable chunking, classification and context assembly | T08 | §3 Chunking and original chunks, §16, §20 (chunk preview) |
| T10 | Conditional multimodal search-text generation | T09, T05 | §3 Conditional summarization |
| T11 | LangChain documents, embeddings and versioned Chroma collections | T10 | §3 Documents/embeddings, §17 (index variants), §21 |
| T12 | Pipeline Explorer, Chunk Inspector and Overview | T11, T02 | §5, §19, the SVG mockup |
| T13 | Vector Explorer and similarity search | T12, T11, T02 | §5, §19, §21 |
| T14 | Configurable retrieval and original evidence resolution | T13 | §4 steps 2–6, §6, §16 (retrieval) |
| T15 | Chat Playground, multimodal generation and citations | T14, T12 | §4, §5, §6, §7, §19 |
| T16 | Evaluation dataset management | T04, T02 | §10, §17 (datasets), §18 step 4, §19, §20 |
| T17 | Experiment Studio and batch evaluation execution | T15, T16 | §17 (experiments), §18 steps 1–6, §20 |
| T18 | Evaluation metrics and experiment comparison | T17 | §10, §18 (metrics, step 7, UI) |
| T19 | Reliability, security and end-to-end verification | T18 | §9, §11, §19 (responsive), §20 (mandatory tests) |
| T20 | Portfolio documentation and reproducible release | T19 | §12.7, §14, §20 (final delivery) |

The dependencies form a DAG, and board order equals a valid topological order. Critical path: T01 → T02 → T03 → T05 → T06 → T07 → T08 → T09 → T10 → T11 → T12 → T13 → T14 → T15 → T17 → T18 → T19 → T20. T13 and T15 reuse T12's `PdfEvidenceViewer` and `/chunks/{id}` route, so T12 is a hard dependency of both. Every "Depends on" line names only earlier tickets; a later ticket may extend an earlier one's code (T08 and T11 extend T04's delete, T15 and T17 extend T11's `variant_references`), never the reverse.

### Scope boundaries (who owns what)

- **T01**: `APP_ENV`, error envelope, repo skeleton (backend/, frontend/ scaffold that builds, examples/, docs/), uv and pinned deps, Ruff, pytest split, `compose.yaml` (api, worker, redis, chroma, frontend) with healthchecks, Dockerfiles, `start.sh`, `.env.example`, `.gitignore`, CI, FastAPI `/api/v1/health` and `/ready`, Celery ping, sample paper download script with checksum, `docs/mockups/pipeline-original.svg`, AGENTS.md (CLAUDE.md points to it), and `docs/spike.md` covering real paper partitioning, all four chunkers, formula crops, a structured multimodal call, a Chroma round trip, SQLite WAL contention and the PyMuPDF license.
- **T02**: theme tokens, shadcn/ui, AppShell (sidebar, breadcrumb, KB/index selector slot), shared components (PageHeader, MetricCard, StatusBadge, StageTimeline, SplitPane, JsonViewer, ConfirmDialog, EmptyState, ErrorState, skeletons), API client with error envelope and correlation ID, responsive breakpoints, a11y basics, a Settings page backed by `/ready`, and Playwright setup.
- **T03**: engine and pragmas, Alembic baseline, busy-retry helper, KB CRUD API and screen, KB selector wired, data-model doc.
- **T04**: per-format (PDF, DOCX, HTML, TXT, D23) upload validation, storage paths, dedupe and reprocess, documents and document_versions, file serving, delete (DB and files; vector cleanup hook added by T11), Documents screen with real progress and PDF viewer for PDF and sanitized text/HTML preview for the other formats, the "load sample paper" path (stays PDF). Original files are not `artifacts` rows (D14).
- **T05**: prompt tables, idempotent seeding of 4 purposes (search_text, query_rewrite, answer, eval_judge), restricted renderer, preview and token estimate, immutable versions, restore, clone, archive, diff UI, `resolve_prompt_version`, per-purpose code-owned boundaries appended by `render`.
- **T06**: typed config schema (all §16 groups), config profiles and immutable versions, clone/compare/reset, prompt-version selectors, model capability rules, pricing config, `run_snapshots` (four kinds, deduped by hash) with secrets excluded, `index_variant_key`, the `diagnostic` snapshot field (D17), Configuration and Settings screens.
- **T07**: Celery worker, transactional snapshot, run and outbox before enqueue, reconciler, stage runner with stage_executions and pipeline_events, checkpoints, bounded retry, retry endpoint, cancellation, SSE with Last-Event-ID replay, ingest endpoint and auto-ingest on upload (upload becomes 202 with `run_id`), `launch_run`, `RAG_TEST_STAGES`, run setup wizard, basic live run view.
- **T08**: partition stage dispatching by format (`partition_pdf` hi_res for PDF; DOCX, HTML, TXT without bounding boxes, D23), raw JSON artifact, extracted images and tables, formula heuristics, PyMuPDF crops with coordinate conversion, element modality and uncertainty flags, `artifacts` table, `GET /artifacts/{id}` and element-list APIs, artifact cleanup on document delete.
- **T09**: chunk stage (title, count-based element/token, recursive, basic), visual association, section paths, chunks table, classify stage, chunk preview API and UI.
- **T10**: summarize stage, text-only skip, one structured multimodal call per multimodal chunk, cache, persistence of AI input/output/usage/cost, retry of failed chunks, `app/ai.py` `chat_model` and `RAG_FAKE_AI` (D18), diagnostic branch (D17).
- **T11**: prepare_documents, embed (vectors computed once and stored in `index_records`, reused by input hash), index (`langchain_chroma.Chroma.add_documents`) and validate stages, `index_records` per run with stored vectors, index_variants with carry-forward (D15), `embedding_model`, staging-then-publish, reconciliation, protected historical collections, purge, vector cleanup on delete, index-variant APIs, chat-eligible variant selection.
- **T12**: Pipeline Explorer (per SVG), Chunk Inspector (8 tabs), Overview (ingestion part).
- **T13**: vectors API (`Chroma.get`), record inspector, raw similarity search on a variant, PCA projection labelled illustrative.
- **T14**: retrieval function (rewrite, filtered search, original resolution, dedupe, budgets, source IDs), retrieval_runs, retrieval snapshot.
- **T15**: conversations and messages, `generate_answer` (also used by T17), streaming generation, citation resolution and validation, idempotency, interruption recovery, Chat Playground UI.
- **T16**: datasets, immutable versions, chunk-independent evidence anchors, CSV/JSON import (no file export, D20), editor UI, the verified Transformer dataset (≥20 cases).
- **T17**: ingestion-variant matrix launch (reuse by `index_variant_key`), evaluation experiment builder, budget preview, batch runs, progress, cancel and retry, per-case raw results, immutable manifests.
- **T18**: deterministic metrics, LLM judge with human review, formulas doc, leaderboard and comparison UI, exports, Overview experiment summary.
- **T19**: every §20 mandatory test present and green, security hardening and tests, crash recovery, backup and restore, full Playwright suite at 3 viewports, a11y check, live smoke.
- **T20**: README, diagrams, docs set, screenshots, demo recording, measured results, license, clean-install check, release.

## Cross-ticket contracts

Each shared name has exactly one owner. Consumers use the name as written here and never define a second version; a consumer that needs a change makes it in the owner's module, with the owner's tests kept green.

| Shared name | Owner | Consumers | Contract |
|---|---|---|---|
| Error envelope, `X-Correlation-ID` | T01 | T02 `apiFetch`, every API ticket | Non-2xx body `{"error":{code,message,correlation_id,details}}`; 422 `validation_error` has `details:[{path,message,code}]`; per-item errors (T16 cases and rows) go in the same `details` list. |
| `/api/v1/ready` `checks` map | T01 | T02 Settings, T03 | `{status, checks:{redis,chroma,storage,worker}}`, 503 when any fails; T03 adds `sqlite`; no other ticket adds checks (key status is T06 `/settings/status`). |
| `APP_ENV`, `RAG_TEST_STAGES`, `RAG_FAKE_AI` | T01, T07, T10 (+T11) | T10–T20 E2E and integration stacks | Test switches refused unless `APP_ENV=test`; fake model ids start with `fake-` (D18). |
| `write_with_retry`, `DatabaseBusy` → 503 `database_busy` | T03 | every writer | New transaction per attempt; never wraps external calls. |
| Upload response | T04, changed by T07 | Documents UI, T16 docs | T04: 201 `{document, version}`. From T07 on: 202 `{document, version, run_id}` for upload and sample routes; errors unchanged. |
| `documents.file_path`, `GET /documents/{id}/file` | T04 | T12 viewer, T15, T16, T18 | The original PDF; not an `artifacts` row (D14). |
| `prompt_versions`, `render`, `resolve_prompt_version`, `SECURITY_BOUNDARIES` | T05 | T06, T10, T14, T15, T18 | Placeholders `{{name}}`; variables: `search_text` {section_path, original_text, table_html, asset_labels}, `query_rewrite` {history, question}, `answer` {question, evidence_text, history}, `eval_judge` {question, answer_criteria, candidate_answer, evidence_text, rubric}. `render` appends the purpose's code-owned boundary; consumers add no instruction text. |
| `prompt_defaults` | T05 | T06 only | Prefills selectors when profiles are seeded, created or reset. Runtime code never reads it; it reads its snapshot. |
| Config groups and field names | T06 | T08–T18 | The `PipelineConfig` paths listed in T06 (e.g. `summarization.prefix_section_title`, `embedding.concurrency`, `vector_index.distance_metric`, `retrieval.image_budget`, `generation.history_messages`); a missing field is added to T06's schema, never to a second store. |
| `create_snapshot(kind, …)`, `run_snapshots` | T06 | T07 (ingestion), T14 (retrieval), T15 (generation), T17 (retrieval, generation, judge), T18 (judge) | Four kinds, `UNIQUE(kind, hash)`, identical inputs return the existing row; secrets excluded; workers read only the snapshot. |
| `index_variant_key` | T06 | T11, T17 | Hash of index-affecting effective config, search-text prompt version and hash, and `diagnostic`; excludes source, code and dependency versions. |
| `diagnostic: "raw_text_only"` | T06 (field), T07 (`launch_run` param) | T10, T11, T18 (route) | Only T18's baseline route sets it (D17). |
| `launch_run`, `pipeline_runs` (one document version per run), `STAGES`, `TransientStageError` | T07 | T08–T11 (stages), T17 (matrix), T18 (baseline) | One run = one document version (D15); stages read only the snapshot; 409 `run_in_progress` only for the same version and snapshot hash. |
| `pipeline_events` and SSE replay | T07 | T12, T17 (parameterised reuse), T18 | Integer sequence ids, `Last-Event-ID` replay, terminal event ends the stream. |
| `artifacts`, `GET /artifacts/{id}` | T08 | T09, T10, T12, T14, T15, T18 | Derived files only, run-scoped `uuid5` ids (D21), 404 unknown, 410 `artifact_unavailable` when the file is gone. |
| `chunks` (incl. `source_elements`, `asset_refs`, `bboxes`) | T09 | T10–T18 | Run-scoped `uuid5` id = Chroma record id; `summarization_required` set by `classify`. |
| `search_representations`, `GET /pipeline-runs/{id}/search-representations` | T10 | T11 (page_content), T12 | `search_text` is the `page_content` for every eligible chunk, text-only included. |
| `chat_model()`, `embedding_model()` in `app/ai.py` | T10, T11 | T13, T14, T15, T18 | The only construction points for OpenAI clients; honour `RAG_FAKE_AI`. `embedding_model()` returns the plain embedder; vectors for indexing come from `index_records` through `StoredVectors` (decisions.md, T11). |
| `chroma_store(variant)` (`langchain_chroma.Chroma` over `chromadb.HttpClient`, `embedding_function=embedding_model(...)`, no `persist_directory`) | T11 | T12, T13, T14, T17, T19 | The only way to open a variant collection (D22). Writes `add_documents(ids=)`; reads `similarity_search_with_score` (distance, not similarity) with mandatory KB and variant `filter=`, and `get(where, limit, offset, include)`. Raw `chromadb` only for collection listing and configuration reads. |
| `index_records(run_id, chunk_id)` | T11 | T12, T13 | Document JSON, metadata, `embedding_input_hash`, float32 `vector` BLOB; retries and carry-forward never re-embed. |
| `index_variants`, `index_variant_documents(variant_id, document_version_id, run_id)`, `kb_chat_selection`, `variant_references` | T11 | T12–T18 | Carry-forward per D15; `source_manifest_hash` over document checksums; T15 and T17 extend `variant_references` (`conversations`, `experiments`). |
| `PdfEvidenceViewer`, `GET /chunks/{id}` | T12 | T13, T15, T16 (page preview only), T18 | Page plus page-fraction boxes; URL-addressable selection. |
| `retrieve()`, `build_evidence_content()`, `retrieval_runs` | T14 | T15, T17, T18 | `message_id` nullable; `snapshot_id` pins the variant's retrieval snapshot (409 `snapshot_mismatch`); the rate limit is checked by the callers, not inside `retrieve()`; source ids `S1..Sn`; `<evidence id>` wrapper escaped. |
| `generate_answer()`, citation resolver | T15 | T17, T18 | Evidence in, answer, usage and citations out; no conversation rows needed. |
| `evaluation_cases.case_id`, anchors | T16 | T17, T18 | Stable across versions; anchors never contain chunk, element or Chroma ids. |
| `evaluation_results` unique `(variant, repetition, case_id)`, `experiments.manifest_hash`, `experiment_events` | T17 | T18 | Raw per-case outputs; metrics computed only by T18. |

Extra routes beyond spec §7/§20 that stay (D20), each needed by a screen: T05 `prompt-purposes`, clone, archive, `prompt-defaults`; T06 `config-schema`, `config-versions/{id}`, clone, reset, validate, compare, `snapshots/preview`, `settings/status`; T04 `documents/{id}/versions`, `sample-document`; T07 cancel, `documents/{id}/runs`; T08 run elements; T10 search-representations; T11 `chat-variant`, purge; T12 run chunk list, `overview/ingestion`; T13 `vectors/{record_id}`, `vectors/projection`; T15 message events, message retry; T16 archive, version detail, diff, import; T17 `ingestion-matrix`, cancel; T18 judge, case drilldown, reviews, `evaluation/overview`, `diagnostic-baseline`.

## Requirements traceability matrix

Every mandatory requirement in the spec maps to at least one owning ticket. T19 re-verifies all of them end to end.

| Spec | Requirement | Ticket(s) |
|---|---|---|
| §0 | Consult official docs, pin versions, no invented APIs | T01 (all tickets re-verify their libs) |
| §0 | Checklist, decisions and limitations recorded | T01 (docs/decisions.md, limitations.md), all |
| §0 | Simple Python and AGENTS.md guidelines | T01, all |
| §0 | No secrets, private docs or fabricated results | T01 (.gitignore, .env.example), T19, T20 |
| §1 | Stack: Next.js/TS/Tailwind/shadcn/TanStack, FastAPI/Pydantic, SQLite/SQLAlchemy/Alembic, Celery/Redis, Unstructured, PyMuPDF, LangChain/langchain-openai, ChromaDB/langchain-chroma, SSE, uv/Ruff/pytest/GHA/Compose | T01 |
| §1 | Configurable models; vision model and embedding model verified; embedding config tied to index version | T01, T06, T11 |
| §1 | Single-user local; no multi-tenant claims; auth before public deploy documented | T19, T20 |
| §2 | Modular monolith plus worker; SQLite authoritative; Redis queue only; Chroma derived; shared volume | T01, T07 |
| §3 | Run records config, pipeline version, doc version, status, timestamps, metrics, errors, artifacts | T07 |
| §3 | 9 stages exposed independently, no double embedding | T07 (runner), T08–T11 (stages) |
| §3 Upload | Per-format (PDF, DOCX, HTML, TXT, D23) signature/MIME/size, pages (PDF only); encrypted rejection; safe paths; checksum; dedupe per KB; reprocess; enqueue; 202 prompt return | T04, T07 |
| §3 Partition | partition_pdf hi_res for PDF, plus partition_docx/partition_html/partition_text for the other formats (D23); tables, images; raw JSON and assets; element fields; no equation assumption; native deps documented | T01 (spike), T08 |
| §3 Chunking | chunk_by_title defaults; settings recorded; association of figures/captions/tables/equations; tables standalone; no all-page images; association method recorded; formula crops; uncertainty flags | T09 (crops in T08) |
| §3 Original chunks | Canonical originals before AI; full provenance; stable UUIDs; no base64 in Chroma | T09, T11 |
| §3 Conditional summarization | Table rules; inspect original elements; no LLM classification; empty chunks; one structured multimodal call; record model/prompt/inputs/usage/status; concurrency, timeouts, retries; cache key; no silent substitution; retry failed | T09 (classify), T10 |
| §3 | Default search-text prompt seeded as immutable v1; no hardcoded fallback | T05, T10 |
| §3 Docs/embeddings | Document per chunk with page_content rule and metadata list; batched embeddings; persisted embedding info; deterministic IDs; cosine; collection per variant; validation before ready; chat only on selected validated versions; no partial exposure; orphan reconciliation; retryable deletion | T11 (page_content from T10 `search_text`; multi-document variants by carry-forward, D15) |
| §4 | Persist user message; optional rewrite with recorded prompt version | T14 (rewrite), T15 |
| §4 | Server-side collection resolution, mandatory KB/variant filters, top_k=8 | T14 |
| §4 | Original resolution, dedupe, ranking, token/image budgets, multimodal assembly | T14 |
| §4 | Source IDs, evidence-only answers, abstention, untrusted content | T14, T15 |
| §4 | SSE streaming, persisted answer and trace, server-side citation resolution, reject unknown IDs, valid reference vs support, clickable PDF page/bbox | T15 |
| §4 | Multiple conversations CRUD, history, interruption recovery, no cross-KB leakage, trace metrics, cost only with pricing, no hidden reasoning | T15 (pricing from T06) |
| §5 | Overview | T12 (ingestion), T18 (experiments) |
| §5 | Knowledge Bases screen | T03 (doc counts in T04) |
| §5 | Documents screen | T04, T07 (status and reprocess) |
| §5 | Pipeline Explorer | T07 (basic), T12 |
| §5 | Chunk Inspector | T12 |
| §5 | Vector Explorer | T13 |
| §5 | Chat Playground | T15 |
| §5 | Settings | T02 (shell), T06 |
| §5 | Prompt Studio | T05 |
| §5 | Experiments | T17, T18 |
| §5 | Evaluations | T16, T18 |
| §5 | Statuses incl. cancelled; summarization stage stats; skipped = success; upload vs ingestion separate; event sequence IDs, replay; sanitized rendering | T07, T12, T15 (sanitize), T19 |
| §6 | Migrations, FKs, timestamps, indexes; all listed tables | T03 (conventions) and each table's owner: T03 knowledge_bases (no `config` column, D19), T04 documents/versions, T07 runs/stages/events, T08 artifacts, T09 chunks, T10 search_representations, T11 index_records, T14 retrieval_runs, T15 conversations/messages/citations |
| §6 | Versioned safe artifact paths; citation evidence preserved or marked unavailable; no expiring URLs | T04, T08, T11, T15 |
| §7 | /api/v1 routes, schemas, pagination, errors, OpenAPI, 202, SSE event types, duplicate-retry safety, scope validation | each route's owner; T19 audit |
| §8 | Repository layout; AGENTS.md; one orchestration place; stage runner; CPU work in worker; sync/async boundaries | T01, T07 |
| §9 | Retries/backoff, idempotent upserts, checkpoints, concurrency limits, timeouts, rate limits, structured logs | T07, T10, T11, T19 |
| §9 | Crash and partial-index reconciliation; no DB txn during AI calls; durable enqueue | T07, T11 |
| §9 | Upload/page/pixel limits; path traversal; unsafe HTML; isolate PDF processing | T04, T08, T19 |
| §9 | Keys server-side, log redaction, OpenAI data notice, public/synthetic samples, trusted local deploy, backup/restore, cleanup | T06, T19, T20 |
| §10 | Paper download script with attribution and checksum; redistribution check | T01, T04 |
| §10 | Versioned dataset, ≥20 verified questions incl. the 10 listed | T16 |
| §10 | Metrics and raw-text diagnostic baseline comparison, actual results only | T18 (metrics, baseline route), T06/T10/T11 (baseline flag, D17), T19, T20 |
| §11 | Unit tests (listed) | T09, T10, T11, T14, T15 (each owns its own); T19 audit |
| §11 | Integration tests (listed) and opt-in live tests | T04, T07, T11, T15; T19 |
| §11 | Frontend E2E smoke | T19 (specs added by T12, T13, T15) |
| §11 | MVP completion definition | T19 verifies, T20 documents |
| §12 | Implementation order | board order |
| §13 | Post-MVP backlog: **not built**, except additional source formats DOCX, HTML, TXT, which D23 pulls in (owner decision) | T04, T08 (D23) |
| §14 | README content, `.env.example`, pins, migrations, volumes, health, CI, model download time and costs, license review | T01, T20 |
| §16 | All settings UI-editable without restart; validation, defaults, units, ranges, reset, save-as-version, clone, compare; effective values | T06 |
| §16 | Four chunk strategies with their controls; count unit element/token; tokenizer check; offsets; atomic visual assets; no dropped visuals; preview and distribution; recorded params | T09 (UI fields in T06; preview uses the auto-ingest partition, D16) |
| §16 | All config groups; unsupported params disabled; ingestion/embedding change → new variant; retrieval-only no re-embed; cost only with pricing | T06 (`index_variant_key`), T11, T14 |
| §17 | All LLM prompts UI-managed; registration before use; seed once; no overwrite; code-enforced security boundaries | T05 |
| §17 | Prompt Studio features (variants, templates, placeholders, preview, token estimate, immutable versions, diff, clone, archive, restore, run selection), restricted renderer, rendered-message records | T05, T06 (selection), T10 and T15 (records) |
| §17 | Run setup wizard; transactional snapshot before enqueue; worker reads only snapshot; snapshot contents and hash; retry reuses; rerun creates new run and variant | T06 (snapshot), T07 (wizard, enqueue) |
| §17 | SQLite pragmas, short txns, contention retries, write concurrency limit, single-writer docs, consistent backup | T03, T07, T19 |
| §17 | prompts, config, run_snapshots, index_variants, datasets, experiments tables; unique constraints; preserve history; explicit purge; per-variant collections; chats pin variant | T05, T06 (four snapshot kinds, D14), T11 (variants and `index_variant_documents`, D15), T15, T16, T17 (manifest on `experiments`) |
| §18 | Steps 1–7 of controlled comparison workflow | T04 (1), T05/T06 (2), T17 (3, 5, 6; run per document version, variant reuse by `index_variant_key`), T16 (4), T18 (7) |
| §18 | Metrics list, formulas, missing-data policy, judge controls, blinding, human review, sample sizes, separate ingestion/query cost, baseline labelling | T18 (baseline flag honoured by T10/T11, D17) |
| §18 | Required evaluation and experiment UI; unavailable ≠ zero | T16, T17, T18 |
| §19 | SVG extracted to docs/mockups; visual direction | T01, T02, T12 |
| §19 | Design tokens, typography, spacing, Lucide, focus, contrast | T02 |
| §19 | Shell, navigation list, listed components, URL-addressable selections | T02 (shell), screen owners |
| §19 | Per-screen layouts | T03, T04, T05, T06, T12, T13, T15, T16–T18 |
| §19 | Responsive breakpoints, a11y, skeletons, empty/error/retry with correlation ID, confirmations, no fake progress, screenshots, Playwright set | T02 (foundation), each screen, T19 (full suite), T20 (screenshots) |
| §20 | Additional endpoints | T05, T06, T09, T11, T16, T17 |
| §20 | Mandatory tests list | owners: T05, T07, T09, T10, T11, T16, T17, T18; T19 ensures all |
| §20 | Live smoke: 2 prompt versions × 2 chunk strategies, same paper and dataset, export lineage | T19 (key required, D11) |
| §20 | Final delivery README items | T20 |
| §21 | Chroma server in Compose, version pins, internal network | T01 |
| §21 | SQLite authoritative for collection metadata; publish after validation; never mutate published; staging upsert | T11 |
| §21 | Chroma record content and scalar metadata; explicit embed stage, then `Chroma.add_documents` re-upsert from cached vectors (D22) | T11 |
| §21 | Vector Explorer contents; distance labelled; PCA illustrative | T13 |
| §21 | Reconcile staging; purge protection; listed tests | T11, T19 |
| §22 | ≤20 tickets, native board, traceability, no implementation during planning | this plan |

Coverage check: no mandatory requirement is unmapped, and §13 is the only section deliberately excluded (the spec labels it post-MVP), except the extra source formats pulled in by D23. Deliberate simplifications of suggested spec items: no `knowledge_bases.config` (D19), no partition-only preview mode (D16).

## Technical risks and validating ticket

Risk details and their sources are in the research files. The ticket owning validation is listed here.

| Risk | Validated in |
|---|---|
| Unstructured hi_res native deps and model downloads (image size, first-run time, CI cost) | T01 |
| Unstructured extras per format (D23): `unstructured[pdf,docx]`, HTML via `partition_html`, TXT via `partition_text`; DOCX/HTML/TXT have no page coordinates (provenance is order, optional page, text offset); DOCX image extraction unverified | T01, T08 |
| Formula elements are not reliably classified; heuristic crop detection quality on the paper | T01 (spike), T08 |
| Unstructured coordinates (pixels, top-left) vs PyMuPDF points: crop alignment | T01, T08 |
| Count-based (element/token) chunking has no single native API; needs a minimal explicit implementation | T01, T09 |
| Structured output plus image blocks plus token usage in one ChatOpenAI call (include_raw) | T01, T10 |
| ChromaDB client/server version compatibility; cosine configuration API; metadata type limits | T01, T11 |
| Chroma via LangChain (D22): `Chroma` cosine setting in the pinned version, `add_documents` must not re-embed (resolved in T11 with a small `StoredVectors` embedder, not `CacheBackedEmbeddings`), score semantics (distance), `Chroma.get` include/embeddings | T01 (S6), T11, T13 |
| SQLite write contention between API and Celery worker (WAL, busy_timeout) | T01, T03, T19 |
| SSE through Next.js rewrites may buffer; POST streaming needs fetch-based SSE | T02, T07, T15 |
| PyMuPDF AGPL license constrains the project license | T01 (review), T20 (decision) |
| Hosted-model nondeterminism; cost of live evaluation runs | T17, T18 (budget ceilings) |
| Ground-truth evidence anchors must be verified against the actual arXiv edition | T16 |
| OpenAI key availability for live work | D11 |
| Carry-forward variants (D15): `variant_busy` retries under concurrent same-key runs, copy time for large KBs, one new variant per run grows the variant list | T11 (measures copy time, sets the retry bound) |

## Assumptions

- Local single-user deployment on one host (spec §1). There's no auth in the MVP; this is documented as a limitation.
- The arXiv PDF is not committed until redistribution rights are confirmed. A download script with a checksum is always provided.
- Each ticket ships when its own acceptance criteria pass. MVP completion is verified in T19.
