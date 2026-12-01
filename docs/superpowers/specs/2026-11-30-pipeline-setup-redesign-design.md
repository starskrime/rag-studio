# Pipeline setup redesign: real stage order, sample partition, run progress

Date 2026-11-30. Card: "Pipeline setup redesign: real stage order with partitioning, stepper design". Follow-up of the v0.13.0 UI restructure (`docs/superpowers/cards/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration.md`).

## 1. The user's complaint, in one paragraph

The wizard at `/pipeline` starts at Chunking, its stepper tiles look poor, the chunk preview says "Preview needs a partition" with no way forward, and after Run nothing shows which stage is running or finished. To an expert it looks like a fake pipeline. Goal: the setup walks the real ingestion order (Files, Partitioning, Chunking, Profile and prompts, Review and run), partitioning really happens, every label is true to the backend, and the run view shows live per-stage progress with notifications.

## 2. Current state (facts, verified in the code)

| Fact | Where |
|---|---|
| Wizard has 3 steps `Files, Chunking, Profile and prompts`; Start run is on step 3 | `frontend/src/app/pipeline/run-wizard.tsx:29-33` (`STEPS`), `:253-263` (Start run) |
| Stepper reuses the run-timeline tile class `TILE` (`min-h-12 min-w-22`, `rounded-md`, status icon + label, sr-only place) | `frontend/src/components/stepper.tsx:6-35`, `stage-timeline.tsx:6` |
| Status styles (`border-brand bg-running-bg` etc.) already come from the mockup colours, but icons are static (`CircleDot` for running, no spin) | `frontend/src/components/status-badge.tsx:7-15` |
| The wizard uploads with `start_run=false`, so no run and no partition exist after "Upload and continue" | `files-phase.tsx:29` (`uploadDocument(..., false)`), `backend/app/api/documents.py:243,195` |
| `POST /chunk-preview` only reads the `elements_enriched` artifact of a finished run with equal partition inputs, else 409 `partition_required` | `backend/app/api/chunk_preview.py:111-139` |
| The empty state text says "wait for the upload's automatic partition", which does not exist for wizard uploads (D16 assumed auto-ingest on upload; v0.13.0 turned it off) | `chunk-preview.tsx:92-100`; `docs/implementation-plan.md` D16; `docs/limitations.md:83` |
| Run overrides can only touch `chunking` and `visual_association`; `partition` cannot be edited in the wizard (it comes from the config version) | `backend/app/snapshots.py:100-113` (`ChunkingOverrides`), `frontend/src/lib/runs.ts:55` |
| Partition settings already have a ui group "Partitioning" (strategy, infer_table_structure, extract_image_block_types, languages, hi_res_model_name, render_dpi), with `enabled_when strategy=hi_res` | `backend/app/pipeline_config.py:67-84`, `backend/app/api/config.py:35-37` |
| `partition_inputs(effective)` is the reuse key: `partition` group + `crop_padding_pts`, `formula_crop_dpi`, `formula_heuristics_enabled` | `backend/app/ingestion/partition.py:47-60` |
| Partition runs `unstructured` in a subprocess (`run_child`) under the Celery worker, 1800 s timeout, kill on cancel; stage derives enriched elements, stores crops, formula clips and artifacts tied to `run_id` | `partition.py:63-98, 100-150, 190-420` |
| `run_child(ctx, spec)` only uses `ctx.check_cancelled` | `partition.py:100-125` |
| No page-range parameter is used anywhere; `pymupdf` is a main dependency (no `pypdf`) | `backend/pyproject.toml:21`, grep `partition_pdf` |
| `build_chunks` reads `assets[i]` for every `element["asset_ids"]` entry (KeyError if missing); `enrich` starts with `asset_ids: []` and the stage appends crop ids | `chunk.py:277-286`, `partition.py` crop loops |
| Run view = `Explorer` (`/pipeline?run=`): `StageTimeline` tiles from `latestPerStage`, one `StatusAnnouncer` for the focus stage only, no spinner, no toast; `/runs/[id]` redirects here | `explorer.tsx:92-96,147-156`, `stage-timeline.tsx` |
| Run rows already list all stages: `plan()` = upload + every registered stage in `PIPELINE_ORDER`; the upload row is created completed | `pipeline.py:39-48,98-100,236-246` |
| Live data: SSE `/pipeline-runs/{id}/events` (types `run.created, stage.updated, chunk.progress, partition.phase, run.retrying, run.completed|failed|cancelled`), every event refetches `["run"]` and `["run-stages"]`; polling fallback 2 s | `frontend/src/lib/runs.ts:44,102-142`, `explorer.tsx:54-66` |
| Stale "Run history" label: the history query `["run-history", documentId]` is invalidated only by the manual `refresh()`, not by stream refetches, so the dropdown keeps `running` | `explorer.tsx:67-74,112-116`; `runs.ts:111-114` |
| No toast library (`sonner` not installed); only `StatusAnnouncer` (`components/status-announcer.tsx`, sr-only `role=status`) | `frontend/package.json`, `components/` |
| Stack test stages replace real stages (`fake_stages.py`), so real partition e2e lives in `stack-partition` with test stages OFF | `playwright.config.ts` projects, `e2e/stack-partition/chunk-preview.spec.ts:1-3` |

Mockup (`docs/mockups/pipeline-original.svg`, 760x435 viewBox) stage tiles, exact elements to match:

| State | Element | Fill | Stroke | Mark |
|---|---|---|---|---|
| done | `<rect width=88 height=48 rx=5>` at y=188, x pitch 96 (8 gap) | `#163c33` (token `success-bg`) | `#347b64` (`success-line`) | `✓` 12px `#6ee7b7` at (cx, y+17), centred |
| running | same rect | `#173a53` (`running-bg`) | `#38bdf8` (`brand`) | `◉` 12px `#7dd3fc` |
| waiting | same rect | `#202b3a` | `#344153` (`line`) | `○` 12px `#64748b` |
| label | `<text>` 10px, `text-anchor=middle`, y+35 | `#dbe5ef` | | |
| panel | `<rect rx=6>` | `#182231` (`panel`) | `#344153` | title 12px bold `#e2e8f0` |
| metric card | `<rect 134x57 rx=6>` | `#1d2939` (`card`) | `#344153` | label 10px `#9aaec2`, value 21px bold `#f1f5f9` |
| section title | `<text>` 12px bold `#e2e8f0` ("Pipeline execution") | | | |
| page / sidebar | `<rect rx=9>` | `#101722` / `#182231` | | |

The existing CSS tokens already carry those colours (`globals.css:9-27`: canvas, panel, card, raised, line, success-bg, success-line, running-bg, brand, success, warning, error). No new colours are needed. The failed tile has no mockup counterpart: use the existing `border-error text-error` family (my call).

## 3. The real stage table (grounds every UI sentence)

`PIPELINE_ORDER` (`pipeline.py:39`): upload, partition, chunk, classify, summarize, prepare_documents, embed, index, validate. Models appear only where the stage really calls one.

| Stage | What it really does | Reads / writes | Settings | UI label | One-line explanation |
|---|---|---|---|---|---|
| upload | File was validated and stored at upload; the run row is created completed | file on disk | none | Upload | "File stored and validated." |
| partition | Unstructured partitions the file (PDF: `strategy`, layout model `hi_res_model_name`, tables inferred, Image/Table crops) in a subprocess; derives enriched elements (bbox, modality flags, formula candidates), stores crops and formula clips | file -> `raw_partition_json`, `elements_enriched`, `image`, `table_image`, `formula_crop` artifacts; counts: elements, by_category, pages, images, tables, formula_candidates, uncertain | `partition.*`, `visual_association.crop_padding_pts/formula_crop_dpi/formula_heuristics_enabled` | Partition | "Splits the file into typed elements (title, text, table, image) with page and position." |
| chunk | Pure function `build_chunks` over the enriched elements with the chosen strategy (title, basic, count, recursive); attaches visuals by policy; stores chunks | elements -> `Chunk` rows; counts: chunks | `chunking.*`, `visual_association.policy` | Chunk | "Groups elements into retrieval-sized chunks; keeps original text, tables and images." |
| classify | Marks each chunk's modalities and whether it needs a model summary (no model call; text-only chunks never need one, invariant 7) | chunks -> flags | none | Classify | "Flags which chunks contain tables, images or formulas and need an AI summary." |
| summarize | For multimodal chunks only: skip, copy from cache or call the chat model with the prompt version; writes the search representation | chunks -> `search_representations` | `summarization.*` (model, prompt, image detail, concurrency) | Summarize | "Writes a search-optimised text for multimodal chunks; text-only chunks need no model call." |
| prepare_documents | One LangChain `Document` per chunk (search text + metadata), or a skip with reason; all or nothing | representations -> index records; counts eligible, skipped | `embedding.*` (model, dimensions) | Prepare documents | "Builds the LangChain documents that will be embedded." |
| embed | Embeds pending records in concurrent batches, reusing vectors by hash; stored per batch | records -> vectors; usage | `embedding.*` (model, batch_size, concurrency) | Embed | "Turns each document into a vector with the embedding model." |
| index | Upserts documents and vectors into the variant's own Chroma collection | vectors -> Chroma; counts upserted | `vector_index.*` (metric, hnsw) | Index | "Writes the vectors to this index version's ChromaDB collection." |
| validate | Checks Chroma against SQLite, publishes the variant only if every check passes | Chroma + SQLite | none | Validate | "Verifies the collection matches the database, then publishes the index version." |

The UI text lives in one map keyed by stage (`STAGE_INFO` in `frontend/src/lib/stages.ts`); setup steps and run view both read it (no duplicate strings). Dynamic text ("hi_res layout model", "model gpt-...") comes from the resolved snapshot, never hard-coded.

## 4. Design by ask

### (a) Stepper redesign

One `Stepper` for setup (replace the file's tile markup; keep the component name and props, add optional `description`). Draw each step like the mockup tile, but wider so labels never wrap awkwardly:

- Tile: `rounded-[5px] border` min 88 px tall 48 px (mockup rect 88x48 rx5; real tile `min-h-12`, flex-1 on >=768, equal width, `gap-2`), label 12px (`text-meta`) `#dbe5ef` (`text-fg`), step number inside the glyph position as the mockup's mark: done `✓` (lucide `Check`, `text-success`), current `◉` (the mockup mark, `CircleDot`, `text-brand`), upcoming `○` (`Circle`, `text-fg-muted`).
- Colours exactly per section 2 table: done `bg-success-bg border-success-line`, current `bg-running-bg border-brand`, upcoming `bg-raised(#202b3a) border-line`. Done tiles stay buttons (go back); upcoming are not clickable (as today).
- A connector line between tiles: 1px `bg-line` (done segments `bg-success-line`) so it reads as a sequence, not 5 floating boxes (my call, not in mockup).
- Under 768 px: horizontally scrollable row with the current tile scrolled into view (`scrollIntoView({inline:"center"})`), tiles 88 px wide like the mockup; no horizontal page overflow (only the list scrolls).
- `StageTimeline` (run view) keeps `TILE` but shares the same tile classes via one exported constant so setup and run look identical.
- A step header under the stepper: `h2` "2. Partitioning" plus two muted lines `What this step does` and `Waiting for` (see (c)).

### (b) Step order and content

`STEPS` = Files, Partitioning, Chunking, Profile and prompts, Review and run. The lead's interpretation keeps these names; the code has no step after Profile and prompts, so `Review and run` is new (Start run moves there).

| Step | Content (real data) |
|---|---|
| 1 Files | unchanged (`files-phase.tsx`); a "Reprocess" entry (`?document=`) shows the file as today |
| 2 Partitioning | Partition settings group (`visibleFields(schema.ui_fields, draft, "partition")`, same `FieldRow`s as the config form); right pane: sample result (see (c)) |
| 3 Chunking | existing `ChunkingFields` + `ChunkPreview` (now backed by the sample) |
| 4 Profile and prompts | existing profile, version, prompt selects. Choosing another profile or version resets overrides (existing behaviour); a one-line note says so |
| 5 Review and run | read-only list of the stages that will run (from `PIPELINE_ORDER` via the preview snapshot): partition, chunk, classify, summarize, prepare documents, embed, index, validate, each with `STAGE_INFO` line and its key setting (model, strategy, metric) from `preview.canonical`; the resolved snapshot JSON as today; Start run |

Partition edits need a backend change: add `partition` to the overrides group (rename `ChunkingOverrides` to `SetupOverrides`; used in `api/runs.py:38`, `snapshots.py:100`, plus `PreviewIn`). `check_config` already validates any overlay (`snapshots.py:164`). My call: because the profile is chosen last, switching profile resets partition and chunking edits; the note on step 4 says it (chosen over reordering, which the user rejected).

Spec section 19 (Pipeline Explorer row, `RAG_STUDIO_SPEC.md:382`) says "three phases"; update it to the five steps (task 5).

### (c) Partitioning must really happen: the sample partition

Decision (my call): a **sample partition** is a real Unstructured run on the first 2 pages of the file, executed by a new Celery task on the worker, stored as a file, keyed by document version + partition-inputs hash. It is not a run and not a "partition only run mode" (D16 rejected that shape); D16 and `limitations.md:83` are amended in task 5.

Page limiting (verified): `partition_pdf` in unstructured 0.27.38 takes no page-range argument that the code uses (the code passes none; "verify in the worker" is task 1 step 1, using `docker compose exec worker python -c "import inspect,unstructured.partition.pdf as p; print(inspect.signature(p.partition_pdf))"`). So slice with `pymupdf` (already installed, used in `partition.py`): `doc = pymupdf.open(path); doc.select(list(range(min(2, len(doc))))); doc.save(sample_pdf)`; then call the existing `run_child` on the sliced file. For docx/html/txt there are no pages: partition the whole file (cheap, no hi_res), the UI says "whole file (no pages in TXT)".

Backend pieces:

- Table `partition_samples` (Alembic `0010_partition_samples`): `id`, `document_version_id` FK cascade, `inputs_hash`, `status` (`running|completed|failed`), `pages_sampled` (int or null), `page_count`, `settings` JSON (the resolved partition inputs the task needs, so it never re-reads a config), `counts` JSON (same `counts(enriched)` as the stage), `error` JSON, `created_at`, `finished_at`; unique `(document_version_id, inputs_hash)`. SQLite is the authority for state, matching the project rule; chosen over a bare file because the API needs running/failed/timeout and idempotent enqueue (smallest reliable choice, my call).
- Elements file: `{storage_root}/samples/{document_version_id}/{inputs_hash}/elements.json` in the same shape as the `elements_enriched` file (`{schema_version, pages, elements}`), written with the existing atomic `.part` + `os.replace` pattern. Deleted with the document version (storage cleanup path used by `test_artifact_cleanup`; find and extend it in task 1).
- Sample elements carry no crops: `extract_image_block_types=[]` for the sample and no formula clips, so every `asset_ids` stays `[]` and `build_chunks` never touches the asset map (verified need, `chunk.py:277-286`). The preview therefore says "image crops are produced by the full run"; image/table elements still appear as elements with their types.
- `sample_partition(sample_id)` in `partition.py`: read row, slice, `run_child(check_cancelled=lambda: None, spec)`, `enrich`, write file, update row. To avoid duplication, extract from `partition_stage` the block that turns `raw` + the PyMuPDF doc into `enriched` (pages, layout sizes, `enrich(...)`, `partition.py:~262-276`) into a function `enriched_elements(raw, doc, fmt, heuristics)` used by the stage and the sample. Change `run_child(ctx, spec)` to take `check_cancelled` (callable) instead of `ctx` (its only use). The Celery task `app.sample_partition` in `worker.py` mirrors `app.run_pipeline` (lazy import). Runs on the worker, never the API loop (AGENTS section 3). Failures write `status=failed` with `{code, message, correlation_id}` using the same `StageError` messages (missing pdftoppm, timeout, killed).
- API (new `api/partition_samples.py`): `POST /partition-samples` body `{document_version_id, config_version_id, partition?, visual_association?}` resolves the config with the same overlay and `check_config` as `chunk_preview`, computes `inputs_hash = canonical_hash(partition_inputs(effective))`, inserts-or-returns the row in one `BEGIN IMMEDIATE` write (`write_with_retry`), enqueues `app.sample_partition` only for a new row or a retry of a `failed` row (or a `running` row older than `partition_timeout_s`), outside the transaction; returns 202 + row. `GET /partition-samples/{id}` returns status, counts, `pages_sampled/page_count`, first 8 elements `{category, page, text[:160]}`, error. Broker down: same behaviour as `dispatch` (`pipeline.py:253-290`): the row stays `running` and the retry path covers it; if enqueue raises `OperationalError`, return 503 with the shared error shape (my call: no outbox for a throwaway sample).
- `chunk_preview`: after the run lookup (`candidates`, lines 111-139), if none matches look up a `completed` sample with the same hash and chunk its file with an empty asset map; else 409 `partition_required` as today (kept so the UI can start a sample). Response gains `source: {kind: "run"|"sample", pages_sampled, page_count}`. A full run always wins when it exists (it is the real thing). Extract the shared "elements + asset map" loader so the endpoint has one chunking path (no duplicate of lines 141-146).

Frontend flow: on entering step 2 (and whenever the partition inputs change, debounced like `settled`), the wizard calls `POST /partition-samples` and polls `GET` every 1.5 s (TanStack `refetchInterval` until terminal). Step 2 right pane states:

| State | Shown |
|---|---|
| running | spinner + "Partitioning pages 1-2 of N with hi_res (layout model, OCR). First run loads the model, this can take a while." elapsed seconds counter |
| completed | counts by type (chips), pages sampled, 8 element rows styled like the mockup "Partition output" (`rect 250x25 rx3 #222f40`, category 9px `#7dd3fc`, text 9px `#cbd5e1`), note "A sample of pages 1-2; the full run partitions all N pages" |
| failed | `ErrorState` with message, correlation ID, Retry (re-POST) |
| empty (no file) | "Upload a file first" with action to step 1 |

The Chunking step's `ChunkPreview` waits on the sample: while running it shows the same spinner line ("Waiting for the sample partition of pages 1-2"), then previews. The "Preview needs a partition" EmptyState is removed; a 409 now triggers the POST instead of a dead end. Chunk preview header shows `Preview of a 2-page sample` from `source`.

Every step shows two lines under its `h2` (a small `StepStatus` component): "What this step does" (static, from `STAGE_INFO`/step copy) and "Waiting for" (derived: Files "a file", Partitioning "the sample partition to finish" / "nothing, sample ready", Chunking "the sample partition" or "nothing", Profile "a valid configuration" from `preview`, Review "nothing, ready to start" or the blocking reason). My call: derived only from query state already in the wizard, no new polling.

### (d) Expert-grade labels

All wording comes from section 3 and `STAGE_INFO`; partition step names the real parameters (strategy, layout model, table inference, OCR languages, render dpi) because they are the actual ui fields; the Review step lists exactly `plan()` stages. Wording rules: say "chunks", "elements", "search text", "embedding model", "collection"; no "magic". The page header subtitle becomes "Choose the file and how each ingestion stage runs; the resolved snapshot is frozen when you start." Remove claims the code does not back (the "automatic partition" text).

### (e) Run progress and notifications

In `explorer.tsx` / `stage-timeline.tsx`:

- Per tile state from the API rows (`latestPerStage`): running = spinning icon (`Loader` / `animate-spin motion-reduce:animate-none`, with `motion-reduce` falling back to the static `◉`), done = `✓` with duration (`1.4 s`), waiting = `○` "Waiting", failed = `X` red with error, skipped = `SkipForward`, retrying = `RotateCw` with attempt. The tile sub-line shows `done/total` for stages emitting `chunk.progress` (`stageLine`, already), else the duration or the state word.
- A header progress line above the timeline: `Stage 5 of 9 · Summarize running` (index of the first unfinished stage in `PIPELINE_ORDER`) and a `progressbar` (`role=progressbar`, `aria-valuenow` completed/total).
- Notifications: pure function `stageChanges(prev, next): {stage, from, to}[]` in `frontend/src/lib/runs.ts` (Vitest). A `useStageNotices(rows)` hook keeps the previous rows in a ref and, on each change, (1) sets a `StatusAnnouncer` message ("Partition completed in 31.2 s. Chunk started.") and (2) pushes visible toasts. One small `Toasts` component (`components/toasts.tsx`, fixed bottom-right, max 3, auto-dismiss 5 s, `role=status`, `motion-reduce` no slide, token colours: done `success-bg/success-line`, failed `border-error`, running `running-bg/brand`) replaces a library (no new dependency; `sonner` is not installed). Failed toasts stay until dismissed. The first load never toasts (previous rows unknown), and a reload of a finished run stays silent.
- Source of truth stays the API rows (v0.13.0 decision): events trigger refetches, the diff runs on the refetched rows, so SSE and polling behave the same and missed events cannot desynchronise toasts.
- Stale Run history fix (part of this view): invalidate `["run-history"]` in `useRunStream`'s `refetch` (`runs.ts:111-114`) so the dropdown label follows the run; unit-irrelevant, covered by an e2e assertion.
- The existing single `StatusAnnouncer` message (`explorer.tsx:147`) is replaced by the notice message; the `Reconnecting` badge stays.

## 5. Data and API summary

| Change | Where |
|---|---|
| table `partition_samples` | `backend/app/models.py`, `backend/migrations/versions/0010_partition_samples.py` (`down_revision = "0009_index_variants"`) |
| `partition` in overrides | `snapshots.py:100` (rename `SetupOverrides`), `api/runs.py:38`, `PreviewIn`, `frontend/src/lib/runs.ts:55`, `lib/chunk-preview.ts` |
| `POST/GET /partition-samples` | new `backend/app/api/partition_samples.py`, include router in `app/main.py` |
| task `app.sample_partition` | `backend/app/worker.py`, function in `ingestion/partition.py` |
| `chunk-preview` falls back to sample, returns `source` | `api/chunk_preview.py` |
| no change to snapshots, runs, stages, `PIPELINE_ORDER` | invariants 4, 5 unaffected |

Invariants: 14 (results originate from execution): the sample is a real partition and labelled as a sample; 15 secrets: `run_child` already strips secrets from the subprocess env; 16 simplicity: one table, one task, one endpoint pair, reuse of `run_child`, `enrich`, `counts`, `build_chunks`.

## 6. Test plan (no live OpenAI anywhere; the sample partition needs no key)

| Level | Test |
|---|---|
| unit (`backend/tests/unit`) | `inputs_hash` equal for equal partition inputs and different when `render_dpi` changes; page-slice helper returns 2 pages for a 5-page doc, all for 1 page |
| unit (`frontend`, Vitest) | `stageChanges` (running->completed, failed, first load empty, replay no-op), `waitingFor` derivation |
| integration (worker: `docker compose exec -T worker uv run pytest tests/integration -m integration -k sample`) | task on `tests/fixtures/tiny.pdf` (1 page, real hi_res as `test_partition_pdf_real.py` does, or the `child` fake fixture of `test_chunk_stage.py` for speed) produces a `completed` row, elements file and counts; a multi-page fixture is sliced to 2 pages (generate in the test with pymupdf, not committed); failed child gives `failed` + error; POST idempotent (second POST no second enqueue); changed `render_dpi` creates a second row; `/chunk-preview` 200 with `source.kind=="sample"`; a finished run wins over the sample; 409 only when neither exists (adapt `test_chunk_preview.py:44-60`) |
| Playwright `ui` projects (desktop 1440, tablet 1024, mobile 390; need only `API_URL`, mock-free as the existing ui specs, no stack) | stepper order and tile states (screenshot-free assertions on names and `aria-current`) |
| Playwright `stack-partition` + `-mobile` (real worker, test stages OFF, no AI key needed) | extend `chunk-preview.spec.ts`: upload TXT, step 2 shows counts, step 3 preview has chunks and says sample; new PDF case (generated 3-page PDF) shows "pages 1-2 of 3" |
| Playwright `stack-runs` + `-mobile` (`APP_ENV=test RAG_TEST_STAGES=true`) | `pipeline-live.spec.ts`/`run-view.spec.ts`: running tile has the spinner, tiles go waiting -> running -> done in `PIPELINE_ORDER`, toast and live-region text appear per change, failed stage shows failed toast, reduced-motion emulation has no `animate-spin`, run history label turns `completed` |
| `stack-explorer` (`RAG_FAKE_AI=true`) | keep drill-down passing; Review step lists the real stages |

Run Playwright with `--workers=1` per project. Gates: `cd backend && uv run ruff check . && uv run ruff format --check .`, `cd frontend && npm run lint && npm run typecheck && npm test`.

## 7. Assumptions ("my call")

1. Sample = first 2 pages sliced with pymupdf (no new dependency); non-PDF formats partition whole.
2. Sample stored as a JSON file under the storage root plus a `partition_samples` row; no crops in samples.
3. Cache key = `canonical_hash(partition_inputs(effective))` + document version (reuses the existing function, so editing crop padding also re-samples; accepted for one shared hash).
4. Full run wins over the sample in the preview.
5. Fifth step named "Review and run" (no existing step after Profile and prompts).
6. `partition` becomes an allowed override; profile change resets overrides (already the behaviour).
7. In-house `Toasts` (no dependency); toasts derive from API rows, not raw events.
8. Broker-down on sample enqueue returns 503 rather than an outbox.
9. Sample page count `2` is a code constant, not a config field (config fields are snapshot-hashed and part of profiles).
10. Concurrency: a sample and a full run can use the worker at once (hi_res peaks near 2.2 GB per `docs/spike.md`); stated as a limitation, not engineered around.

## 8. Not covered / risks

- Time and memory of a 2-page hi_res sample on the worker are not measured here; task 1 records the real figure in `docs/spike.md` terms only if measured, otherwise the UI shows elapsed time without a promise.
- `partition_pdf` page-range support in 0.27.38 is unverified (we avoid depending on it).
