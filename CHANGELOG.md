# Changelog

## [0.44.1] - 2026-12-25

### Fixed
- Formulas in chat answers now show as real math instead of raw LaTeX code, both inside a sentence and on their own line, on desktop and mobile. While an answer is still being written, a formula appears once it is complete. Code, prices such as $5 and source links beside a formula look as before. A formula written with single dollar signs stays plain text.

## [0.44.0] - 2026-12-25

### Added
- When a document finishes processing, its pipeline page now shows "Document ingested successfully" by itself, with the document size, partitions, chunks, summaries, embeddings, indexed records, AI tokens and processing time of that run. A Go to Chat Playground button opens the chat for its knowledge base. A number the run did not record reads "unavailable", and failed or cancelled runs show no success message.

## [0.43.0] - 2026-12-25

### Added
- When a document does not answer a question, the app now says so with one fixed refusal and shows no citations; questions it can answer keep their cited answers. Databases with the untouched default answer prompt get the new version at startup; edited prompts and past results stay as they were.

## [0.42.1] - 2026-12-24

### Fixed
- The GitHub CI passes again: the backend job now runs in test mode with the same document tools and libraries as the worker image, and the concurrent-writers test sets its own write limit. No test was skipped and no production limit changed.

## [0.42.0] - 2026-12-23

### Added
- v0.42.0, the initial public release of RAG Studio.
- **What it does**
- Upload PDFs and other documents and run an inspectable pipeline: partition, chunk, summarize only the chunks with tables or images, embed, index.
- Chat with citations. Search runs on searchable text; the answer model gets the original text, tables and images.
- Every prompt edit is a new version, and every run keeps its configuration snapshot.
- Compare prompts and settings with evaluation datasets, experiments and an LLM judge.
- **New in this release**
- New README with architecture diagrams, setup, trade-offs and evaluation method; generated API and configuration references, checked by a test.
- Results, screenshots and a demo video from one real run on "Attention Is All You Need".
- Default output limits for summaries, answers and question rewriting are now 4096 tokens. With 1024, 5 summary calls of the first real run were cut off and it failed.
- Licence: AGPL-3.0-only, with third-party notices.
- `pytest -m integration` no longer selects tests that call OpenAI.
- **Measured results:** [docs/results.md](docs/results.md). One paper, 24 questions, two answer prompts: judge correctness 0.854 and 0.875, faithfulness 1.0 for both, recall@8 0.968 for both. Neither prompt is shown to be better.
- **Known limitations:** [docs/limitations.md](docs/limitations.md)
- The structural check counted no abstention on the 3 unanswerable questions, for either prompt.
- No login: run it on your own machine only. Document content is sent to OpenAI.
- Vector search only, no keyword search or reranking.
- Recorded cost leaves out calls cut off at their output limit.
- **Install:** clone the repository, run `./start.sh`, then follow the quick start in [README.md](README.md). Needs Docker. Summaries, answers and judging need an OpenAI API key. The worker image is 8.33 GB.

## [0.41.0] - 2026-12-22

### Added
- Reliability, security and end-to-end verification of the whole app.
- Request limits: per-client read, write and expensive limits answer 429 with Retry-After; bodies over the JSON cap get 413 whatever the content type. New settings, passed by compose: RATE_LIMIT_READ_PER_MIN, RATE_LIMIT_WRITE_PER_MIN, RATE_LIMIT_EXPENSIVE_PER_MIN, MAX_JSON_BODY_BYTES. Search now falls under the expensive limit.
- Uploads: PDFs with huge pages are rejected; filenames lose angle brackets. Embedding base URLs with credentials are refused; rows saved earlier are not re-validated.
- Recovery: an experiment whose worker was killed is now reconciled instead of staying running.
- UI fixes found by the sweep: axe violations, dialog focus, a dataset page crash.
- Tests: secret and injected-PDF canaries, cross-KB 404 sweep from OpenAPI, Playwright sweep at 1440, 1024 and 390. docs/test-matrix.md maps each property to a test and a unit test enforces it.
- Not run: live OpenAI tests, sample-paper tests, the network upload spec (docs/limitations.md). Backup/restore is out of scope.

## [0.40.0] - 2026-12-08

### Added
- Embeddings: the app hosts downloaded models with llama.cpp. Download a GGUF embedding model from Hugging Face on the Local models page; the compose `embeddings` service (llama.cpp router, starts with the stack) serves it with no manual command and it appears in the ingestion Embedding model drop-down. Replaces HF TEI and its `local-embeddings` profile. Older safetensors downloads show "needs GGUF re-download". Dimensions and max tokens come from the GGUF (n_embd, n_ctx_train); token counting uses the router's /tokenize.

## [0.39.0] - 2026-12-08

### Added
- Run Setup now has an Embedding model drop-down grouped OpenAI / Connected servers / In-app models. Models that cannot be used right now are disabled with the reason shown. The chosen model is frozen in the run's configuration snapshot, and a rerun keeps it.

## [0.38.0] - 2026-12-08

### Added
- You can now connect your own OpenAI-compatible embedding server: on the Embeddings page enter a name, its URL, the model name and a secret key. Test connection embeds one sentence and shows the vector size, or a clear error if the server is unreachable or the key is rejected. The key stays on the server: it never appears in responses, logs or run snapshots. A connected server shows up as an embedding model in the configuration, so you can index documents and search through it; a connection an index still uses cannot be deleted.

## [0.37.0] - 2026-12-08

### Added
- Retrieval snapshots now embed queries with the index variant's own model and dimensions, so OpenAI and local (hf:) variants compare fairly in one experiment.
- Local hf: embedding models cost 0, so a cost ceiling no longer stops experiments that use them.
- Docs: measured OpenAI vs local TEI comparison (decisions, limitations, README local-embeddings section).

## [0.36.0] - 2026-12-07

### Added
- Shipped: a ready local model (hf:) is in the catalog; the embed stage, search and chat use it through TEI; /embeddings/runtime and settings_status report the running model; the Embeddings page has "Set as running model" (start command, copy, runtime polling) and lists variants per model; delete refuses with 409 model_in_use; Configuration shows a "local" badge.
- Version: assigned by board.py ship.
- Limits (docs/limitations.md): one TEI model runs at a time and an index built with another model is gated, not re-embedded; oversize chunks are skipped as exceeds_embedding_context; the app shows the start command because it has no Docker socket.

## [0.35.0] - 2026-12-07

### Added
- Embeddings menu page and local model registry: add a Hugging Face sentence-transformers repo, preview it (dimensions, max tokens, license, size, gated/allowlist/disk checks), download it in the background on the worker into hf_models, see progress/ready/failed (with correlation id and Retry) and delete it. HF_TOKEN stays server-side (only a configured flag reaches the browser). TEI capped at 2g. Proven by 553 unit tests, a slow real MiniLM-L3 download, UI-state and real-stack Playwright specs.

## [0.34.0] - 2026-12-07

### Added
- Opt-in TEI `embeddings` service under Compose profile `local-embeddings` (hf_models volume, healthcheck, TEI_TAG/LOCAL_EMBEDDINGS_MODEL in .env.example) and spike S14: all-mpnet-base-v2 on this Mac, 768 dims via /embed and OpenAI-compatible /v1 (cosine 0.9999999999998), 2.4 docs/s, peak RSS 664 MiB. Default stack unchanged. Plan corrected (auto-truncate defaults true, single-arch tags).

## [0.33.0] - 2026-12-06

### Added
- Docs-only: docs/superpowers/plans/local-embeddings-plan.md, the full plan for an Embeddings menu with local Hugging Face models (TEI under Compose profile, download via Celery snapshot_download pinned to a sha, hf: catalog ids, 4 vertical-slice cards). No app code changed.

## [0.32.0] - 2026-12-06

### Added
- The dataset page now has a Run experiment button that opens the experiment builder on the saved version being viewed, and an Experiments tab that lists that version's experiments with links to their results.

## [0.31.0] - 2026-12-06

### Added
- Evaluations has a "New dataset" button next to "Import dataset": it opens a dialog for a name and a description and creates an empty dataset with no file.
- The new dataset's page starts empty, and the user adds cases one at a time. Each save is an immutable version: the first has no parent (r1), and each later save builds on the one before.
- New endpoint GET /api/v1/evaluation-datasets/{id} reads a dataset that has no versions yet (404 for an unknown id).
- Not in this part: running a real eval from the dataset page (part 2).

## [0.30.0] - 2026-12-06

### Added
- v-next (set by board.py ship), 2026-12-06, commits d471998..c4cab64

## [0.29.0] - 2026-12-06

### Added
- Run view stage tiles: equal width at every breakpoint, arrows between stages, and running stages show live progress or elapsed seconds without a reload.

## [0.28.0] - 2026-12-06

### Added
- v-next (set by board.py ship), 2026-12-06, commits 012bd60..012bd60

## [0.27.0] - 2026-12-06

### Added
- Frontend only. /pipeline now lands on the knowledge base's past-runs list with a New run button (opens Run Setup). Rerun on a past run (list row or run view) opens the same Run Setup wizard from step 1, pre-filled from the run's snapshot (document version, profile, config version, prompt version, overrides), and starts a new run without re-upload. Retry is unchanged.

## [0.26.0] - 2026-12-06

### Added
- Pipeline Explorer setup now lists the selected knowledge base's past runs newest first (file, version, status, start time). Each row opens the full run view with its snapshot, stages, logs and chunks. New endpoint GET /knowledge-bases/{kb_id}/runs.

## [0.25.0] - 2026-12-06

### Added
- The Configuration screen is now called Pipeline Configuration: sidebar sub-item under Pipeline Explorer, page heading, the Vector Explorer link text and the spec. The route stays /configuration. The sidebar widens from 232px to 240px (spec range 220-240) so the longer label is not clipped, and the navigation e2e asserts no sidebar label truncates.

## [0.24.0] - 2026-12-06

### Added
- The product is now called RAG Studio: browser tab title, OpenAPI title (FastAPI docs) and the README, CLAUDE.md and AGENTS.md headings. Directory, git remote, Docker volumes, compose project and other data-bearing identifiers keep the old name on purpose, so existing data and running stacks are untouched (docs/decisions.md).

## [0.23.0] - 2026-12-06

### Added
- Frontend-only nav reorder: Chat Playground is the second sidebar item, right after Overview. Patch release. Retest: frontend npm ci, lint, typecheck, vitest, build.

## [0.22.0] - 2026-12-06

### Added
- next version after v0.21.0 (set by ship), 2026-12-06, commits 2e97456..6318f67

## [0.21.0] - 2026-12-06

### Added
- next version after v0.20.0 (set by ship), 2026-12-06, commits d45ee49..825c8e2

## [0.20.0] - 2026-12-01

### Added
- Experiment results and comparison (/experiments/{id}/results): metrics computed from stored results, side by side per variant.
- Deterministic metrics persisted per result: Recall@K, MRR, citation validity, evidence accuracy (bbox overlap), structural abstention, p50/p95 latency, tokens, query, judge and ingestion cost, failure rate. Checked against a hand-calculated fixture. Missing data is null with a reason, never zero.
- LLM judge (faithfulness, correctness, judged abstention): one blinded judgment per succeeded result, idempotent, failed rows retried, budget stop, prompt version, model, usage and cost stored, candidate answer fenced as data. Human reviews override it and are labelled human.
- Results page: sortable leaderboard with deterministic, judge and human badges and config hash chips, filters in the URL, accessible charts with data tables, per-question drilldown with answer, prompt and config diffs (ingestion, retrieval, generation), blinded review tab, judge progress, fake-provider banner.
- CSV, JSON and Markdown exports (aggregate or cases) with dataset, config and prompt hashes, CSV injection guard. Overview shows recent experiments. Diagnostic raw-text baseline route.
- Live judge run not done (paid, documented Blocked). New migration 0015. No new dependencies. Docs: docs/evaluation.md.

## [0.19.0] - 2026-12-01

### Added
- Experiments (/experiments): controlled comparisons of prompt versions, chunking configs, models and index variants against one evaluation dataset version.
- Ingestion variants tab: preview and launch a bounded matrix of search-text prompts x chunk configs with planned runs, reuse of identical index variants by index_variant_key, run cap, budget and cost shown as unavailable when unknown.
- Experiment builder (Dataset, Variants, Settings, Plan): explicit, one-factor or Cartesian variants, validation of source manifest, readiness and prompt purpose, plan with planned results, LLM calls and cost before Create, idempotent create.
- Each experiment freezes a manifest (resolved configs, prompt, dataset and index versions, model ids, methodology) and snapshots: later edits never change history.
- Batch execution in one Celery task: V x R x C result rows, fresh context per case, follow-up history, live SSE progress with replay, cancel, retry of failed rows only, budget stop, per-question results and manifest tabs.
- Live run not done: needs a paid ingestion of the paper. New migration 0014 (experiments, experiment_variants, evaluation_runs, evaluation_results, experiment_events). No new dependencies. Docs: docs/experiments.md.

## [0.18.0] - 2026-12-01

### Added
- Evaluations (/evaluations): versioned evaluation datasets managed through the UI.
- Create, import (CSV or JSON, dry run with a per-row error table, nothing saved until valid), edit and archive datasets; cases carry question, expected answer, answer criteria, evidence anchors (document sha256, page, section, figure/table/equation label, bbox, verbatim quote), category, difficulty, modality and an answerable flag, plus follow-up links.
- Every save is a new immutable version: SQLite triggers abort UPDATE, DELETE and INSERT OR REPLACE on versions and cases, identical content returns the existing version, a stale parent gets 409, and History compares any two revisions with +/- markers.
- Bundled Transformer dataset (24 hand-written cases from arXiv 1706.03762v7: text, diagram, formula, table, cross-section, unanswerable), checked against the PDF by backend/scripts/verify_dataset.py.
- New migration 0013 (evaluation_datasets, dataset_versions, evaluation_cases). No new dependencies. Docs: docs/evaluation-datasets.md.

## [0.17.0] - 2026-12-01

### Added
- Chat Playground (/chat): multiple persistent conversations per knowledge base, each pinned to a chosen index variant, with streamed answers over SSE.
- Answers are generated from the original evidence (text and images) with the selected answer prompt version and generation profile; every answer stores a generation snapshot.
- Citations [S1] are checked against the sources actually supplied: unknown IDs are rejected and shown as invalid, valid chips open the PDF at the cited page with element boxes.
- Sanitized Markdown with tables and KaTeX math; retrieval inspector with candidates and distance, selected context, prompt and config versions, model, latency, token usage and cost or unavailable.
- Idempotent sends, resume with Last-Event-ID, retry of failed or interrupted answers, startup recovery of interrupted streams.
- New migration 0012 (conversations, messages, message_events, citations). New frontend dependencies: react-markdown, remark-gfm, remark-math, rehype-sanitize, rehype-katex, katex.

## [0.16.0] - 2026-12-01

### Added
- Evidence mode for POST /retrieval/search: variant-scoped search with mandatory KB and variant filters, typed metadata filters, optional history-based query rewrite with a recorded prompt version and visible fallback.
- Retrieved records resolve to original chunks (text, table HTML, assets); distance threshold, content-hash dedupe, shared-asset reuse and rank-preserving token and image budgets; sources S1..Sn.
- Every run is persisted in retrieval_runs with candidates, distances, selected evidence, budgets, latencies and a retrieval snapshot; GET /retrieval-runs/{id}.
- build_evidence_content for T15: escaped <evidence> wrappers and image blocks.
- Vector Explorer: Resolve evidence toggle and a Sources tab with a link to the run JSON.
- Live check (AC14) not run: needs a paid ingestion of the paper; Blocked per D11.

## [0.15.2] - 2026-12-01

### Fixed
- Summarize: a model reply cut by the output limit (finish_reason length, e.g. a reasoning model spending the whole limit on reasoning) is now a failed chunk with code output_truncated and a cause-and-fix message, instead of crashing the whole summarize stage with LengthFinishReasonError.
- Summarize: a reply stopped by the provider content filter is a failed chunk with code content_filter.
- Docs: decisions.md corrected (truncation raises LengthFinishReasonError, not ValidationError); limitations.md notes such failed calls store no tokens.

## [0.15.1] - 2026-12-01

### Fixed
- Fixed: Redis no longer logs `100 changes in 300 seconds. Saving...` every 5 minutes on an idle stack. The cause was the worker healthcheck (`celery inspect ping` every 5 s, about 5 broker key changes per ping); it now pings every 60 s once healthy, with `start_interval: 5s` so `start.sh --wait` stays fast. Measured before and after in docs/decisions.md.

## [0.15.0] - 2026-12-01

### Added
- Pipeline setup follows the real ingestion order and shows real work.
- Run setup has five steps drawn like the mockup tiles: Files, Partitioning, Chunking, Profile and prompts, Review and run; each says what the stage does and what it waits for.
- Partitioning runs a real sample partition of the first 2 pages in the worker (pymupdf slice, same partition code as a run); the chunk preview uses it and says it is a sample of pages 1-2 of N.
- Review and run lists the real backend stages in PIPELINE_ORDER with their key settings.
- Run view: spinner on the running stage, Waiting, done with time, failed; progress line; a toast and a screen-reader announcement on each stage change; Run history no longer stays at running.
- Backend: POST/GET /partition-samples, partition_samples table (migration 0010), partition as a run override; stage modules register with setdefault so test stages win in any import order.

## [0.14.0] - 2026-11-30

### Added
- Vector Explorer page (/vectors): pick a KB index variant, see its Chroma collection, record count, dimensions, metric, model and configuration, browse records with modality, document, page and representation filters.
- Record inspector: vector id, raw vector values and norm, text, metadata payload, lineage (snapshot, run, prompt version, chunk strategy) and a link to the original chunk.
- Raw similarity search (POST /retrieval/search, mode raw): the query is embedded with the variant's own model and results are ranked by raw Chroma distance, labelled Distance (metric, lower is closer).
- Illustrative 2D PCA projection with a literal label saying its distances do not equal retrieval distances; points and table rows share the selection, search hits are highlighted.
- Cross-KB isolation: every vector read is filtered by KB and variant; another KB's variant is 404, a purged one 410; in-memory search rate limit (429).
- Not run: the live AC12 check with a real key (needs the paper indexed with real embeddings); recorded as Blocked.

## [0.13.0] - 2026-11-30

### Added
- Navigation: the Documents menu item is gone; clicking a knowledge base name opens its documents. The knowledge base selector moved from the top right to the top left, next to the menu.
- Pipeline Explorer is now a three-phase setup with a stepper: 1 Files (drag-and-drop or choose several files, pick the target knowledge base, upload), 2 Chunking, 3 Profile and prompts. No document or document-version dropdowns. Each uploaded file gets exactly one run, the one you configure (upload API: optional start_run flag).
- Configuration: a profile shows one tab per settings group (Partitioning, Chunking, Multimodal summarization, ...) instead of one long list; a tab with problems shows a count.
- Fixes found in review: retry after a partial multi-file start, KB locked after upload, unapplied JSON text kept across tab switches.

## [0.12.0] - 2026-11-30

### Added
- Pipeline Explorer at /pipeline?run=: real metric cards, clickable stage timeline with live SSE updates and a Reconnecting indicator, run history, snapshot sheet, Retry and confirmed Cancel; selections (stage, modality, item, pdf) live in the URL. /runs/{id} redirects here.
- Stage outputs: element and chunk lists with modality filters, element inspector (category, page, box fractions, table HTML sanitized, image crops, formula uncertainty), summarize panel with skipped (text-only) vs AI processed vs failed, side-by-side original vs generated text, usage and cost, per-chunk retry.
- Chunk Inspector at /chunks/{id} with eight tabs (Original, Search Text, AI Input, AI Output, LangChain Document, Embedding, ChromaDB Payload, Provenance); Chroma outages degrade only the payload tab.
- Shared PdfEvidenceViewer with page-fraction bounding-box overlays; non-PDF sources show the original document view.
- Overview screen with ingestion counts, runs by status, recent runs and failures, per-stage p50/p95.
- New read APIs: GET /chunks/{id}, GET /pipeline-runs/{id}/chunks, GET /overview/ingestion; elements carry bbox_frac.

## [0.11.0] - 2026-11-30

### Added
- LangChain Document per chunk: original text for text-only chunks, AI search text for multimodal chunks, scalar metadata with chunk, document, page and artifact references; deterministic ids (chunk id).
- Embed stage: batched, bounded-concurrency OpenAI embeddings (fake under RAG_FAKE_AI), vectors stored once in index_records, reuse by input hash, tiktoken token counts labelled estimated.
- Index and validate stages: one Chroma collection per immutable index variant (cosine read back), validation of counts, dimensions, ids, parents and KB metadata before atomic publish; a published collection is never mutated.
- Index versioning: carry-forward of earlier documents with zero re-embedding, variant_busy serialization per KB and key, auto chat selection that never moves a user choice, diagnostic variants never selectable.
- Lifecycle: purge with acknowledgement and typed collection name, orphan reconciliation on worker start and the API pass, vector cleanup tasks on document delete that survive a Chroma outage.
- API and UI: list and detail of index variants, chat-variant selection, purge, 503 vector_store_unavailable; Index variants page under Documents.
- Integration tests use their own Chroma database (CHROMA_DATABASE) so the API reconcile pass never deletes their collections.
- Commits 8e63058..26b183a.

## [0.10.0] - 2026-11-30

### Added
- Summarize stage: text-only chunks skip the model and keep their original text as search text; image, table, formula and mixed chunks get one structured ChatOpenAI call with the selected search_text prompt version.
- New search_representations table stores AI input (artifact ids and hashes, never base64), parsed output, search text, formula transcriptions, warnings, model and provider model, token usage, latency, cost (null without pricing), status and errors; failed chunks keep no fallback text.
- Bounded concurrency, per-chunk retries for transient errors only, a content cache that skips identical calls, and retry of only failed chunks.
- GET /pipeline-runs/{id}/search-representations and a run view panel with skipped, AI-processed, failed and cache-hit counts, token totals, cost and the failed-chunk list.
- One live run on the paper (3 calls, gpt-6-luna): all completed, 0.0014 USD at the documented list price; details in docs/spike.md.

## [0.9.0] - 2026-11-30

### Added
- Five chunking strategies: by title, by element count, by token count, recursive character and basic character, each with its own settings in the run wizard and a live chunk preview (count, size histogram, content types, dropped elements).
- Every chunk keeps its source element ids, exact text offsets, pages, coordinates, section title and citation data; reruns give the same chunks.
- Images, tables, diagrams and equations are attached to their text by caption, position or section, or kept as their own chunk; tables keep their HTML and image; the chunk step fails loudly if anything would be dropped.
- A classify step flags chunks with images, tables or formulas for AI summarization; text-only chunks never need an AI call.
- Runs can override chunking settings, and the snapshot records the values used.
- Fixed: the run browser tests no longer interfere with each other (one test worker), and the run view counts each metric from its own stage.

## [0.8.0] - 2026-11-29

### Added
- PDF partitioning with Unstructured hi_res in the worker: raw and enriched element JSON keep element ids, categories, text, titles, captions, pages, coordinates, parent links and table HTML, and every figure, table and formula gets a crop artifact.
- Equation detection: native Formula elements plus deterministic heuristics; validated on the Transformer paper (all 7 displayed equations covered, 246 elements, 7 images, 4 tables).
- PyMuPDF region rendering with correct pixel-to-point conversion on rotated and CropBox pages.
- DOCX, HTML and TXT go through the same partition stage.
- Inspect real outputs: GET /artifacts/{id} (safe headers, checksum) and GET /pipeline-runs/{id}/elements with type, category and page filters; the live run view shows element, image, table, formula and uncertain counts.
- Failures name the cause and the fix (corrupt or encrypted PDF, missing OCR tools, unreachable model hub, out of memory, timeout); reruns are idempotent and deleting a document removes its artifacts.

## [0.7.0] - 2026-11-29

### Added
- Background ingestion runs in the Celery worker: one run per request (Idempotency-Key), tied to its immutable configuration snapshot, with stage history, timestamps, gap-free events, bounded retries with backoff, checkpoints, cancel and retry that reuse the same run and snapshot.
- Durable launch: the run and its outbox row commit together, and a recovery loop re-queues pending launches and runs whose worker died or stalled; a stalled worker can no longer write over the attempt that replaced it.
- Live progress over SSE (GET /pipeline-runs/{id}/events) that replays from Last-Event-ID without gaps or duplicates.
- Run setup wizard at /pipeline with a snapshot preview, live run view at /runs/{id} with Retry and Cancel, and run status plus Reprocess on the Documents screen.
- Uploading a document or the sample paper now starts a run automatically and returns 202 with run_id.

## [0.6.0] - 2026-11-29

### Added
- Configuration Studio at /configuration: profiles, every pipeline setting group (partitioning, chunking, models, summarization, embedding, vector index, retrieval, generation, evaluation) with effective values, prompt-version selectors per purpose, version history, compare, clone and reset.
- Immutable, hashed, schema-validated config versions (SQLite triggers block UPDATE, DELETE and INSERT OR REPLACE); concurrent saves get a 409 revision_conflict.
- Execution snapshots: create_snapshot, POST /snapshots/preview and GET /snapshots/{id} record resolved settings, exact prompt text, model ids, document version, git revision and dependency versions, with no secrets.
- Settings page: credentials (configured or not, never the value), model availability, limits and storage via GET /settings/status.

## [0.5.0] - 2026-11-29

### Added
- Prompt Studio: manage every LLM prompt in the UI at /prompts, with create, edit, live preview with a token estimate, version history, side-by-side diff, restore, clone, archive and per-purpose defaults.
- Every edit saves a new immutable version. Database triggers enforce this, including against `INSERT OR REPLACE`.
- Four prompt purposes are seeded once: multimodal search text (verbatim from the spec), query rewrite, answer and evaluation judge.

## [0.4.1] - 2026-11-29

### Fixed
- `./start.sh` failed with "Can't locate revision". Agent worktree test runs no longer share the main checkout's Docker volumes: the Compose project name now follows the directory.
- Host ports are configurable (`API_PORT`, `WEB_PORT`).

## [0.4.0] - 2026-11-29

### Added
- Upload PDF, DOCX, HTML and TXT files. The upload page has a file-select block with real progress.
- Each format is validated, and uploads are deduplicated by checksum, with versions.
- Files are stored safely and can be deleted.
- Previews, plus the Transformer paper as a one-click sample.

## [0.3.0] - 2026-11-29

### Added
- SQLite with WAL and `BEGIN IMMEDIATE` writes. Alembic migrations run before the API starts.
- Create, rename and delete knowledge bases in the UI, with a header selector.

## [0.2.0] - 2026-11-29

### Added
- The dark RAG Studio app shell, matching the design SVG and tokens:
  - a responsive sidebar, rail and drawer;
  - shared state and layout components;
  - a typed API client;
  - a Settings page showing live readiness.

## [0.1.1] - 2026-11-29

### Added
- GitHub repository wired up, with CI running the backend and frontend jobs.

## [0.1.0] - 2026-11-29

### Added
- The foundation: FastAPI, Celery and Next.js in Docker Compose behind `./start.sh`, plus CI and AGENTS.md.
- A measured technical spike on the Transformer paper (`docs/spike.md`).
