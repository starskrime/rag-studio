# Scratchpad: T09 Configurable chunking and multimodal context assembly

## Card line

- ~~**T09 Configurable chunking and multimodal context assembly**~~ (asked 2026-11-29) — user: "Implement all chunking strategies required by the specification: Title-based chunking; Element-count-based chunking; Token-count-based chunking; Recursive character chunking; Basic character chunking. Expose strategy selection and strategy-specific parameters through the UI. Preserve source element relationships, original content, page numbers, coordinates, titles, and citation metadata across all strategies. Associate relevant images, tables, diagrams, and equations with their logical text context. Ensure no visual or mathematical content is silently discarded during chunking.". Size: project. Phase: build. Scratchpad: `docs/superpowers/scratchpads/t09-configurable-chunking-and-multimodal-context-assembly.md`. Spec: `docs/superpowers/specs/2026-11-30-t09-chunking-design.md`. Plan: `docs/superpowers/plans/2026-11-30-t09-chunking.md`. Branch: `feat/t09-configurable-chunking-and-multimodal-context-assembly`. Ticket: `docs/tickets/T09-chunking-context-assembly.md`. Depends on: T08.
  Accept: all five strategies (title, element count, token count, recursive, basic) chunk the paper keeping source element ids, text offsets, pages, coordinates, titles and citation metadata (AC1-AC3, AC12); every image, table, diagram and equation is attached to its text context or kept as its own chunk, none silently dropped, and classify marks formula and visual chunks (AC4-AC7); reruns are idempotent, chunk preview matches the stage, and the wizard shows only the chosen strategy fields with a live preview (AC8-AC11)

## Card

user: "Implement all chunking strategies required by the specification: Title-based chunking; Element-count-based chunking; Token-count-based chunking; Recursive character chunking; Basic character chunking. Expose strategy selection and strategy-specific parameters through the UI. Preserve source element relationships, original content, page numbers, coordinates, titles, and citation metadata across all strategies. Associate relevant images, tables, diagrams, and equations with their logical text context. Ensure no visual or mathematical content is silently discarded during chunking."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T09-chunking-context-assembly.md (AC1..AC12). Depends on T08 (shipped v0.8.0).
Spec: docs/superpowers/specs/2026-11-30-t09-chunking-design.md
Plan: docs/superpowers/plans/2026-11-30-t09-chunking.md

## Steps

none

## Done

- [x] Size: project
- [x] Spec + plan + drift check — eaf6363
- [x] Isolate worktree
- [x] Task 1 deps, tokenizer warm-up, research S13 — 7e84a9b
- [x] Task 2 five strategy functions with offsets — 55a6083
- [x] Task 3 association, tables, empty chunks, coverage, parametrised preservation test — 3ffb868
- [x] Task 4 chunks table (0007) + chunk stage — dafd0dc
- [x] Task 5 classify stage — 928fb49
- [x] Task 6 POST /chunk-preview — 7b7ad31
- [x] Task 7 wizard chunking fields, preview panel, overrides on ingest + snapshot preview — 0f8bb3a
- [x] Task 8 real-paper validation, Playwright, docs — f8c6b0d
- [x] Final whole-branch review (opus): 1 Important, 4 Minor
- [x] Review fix round — 835907a (rebased a93acd0)
- [x] Fix mobile run e2e flakiness — 691d49c (playwright workers: 1)
- [ ] QA tests on rebased tip (stack: worker integration, slow chunk on the paper, wizard e2e)
- [ ] Ship

## Decisions

- my call: fix round updates the AGENTS.md pdf-group line to match the accepted dependency move — why: keep the binding doc true; tell the user at ship.
- my call (accepting spec): base `unstructured==0.27.38` (no extras) + langchain-text-splitters move to main deps so /chunk-preview calls the same function as the stage (no Celery result backend); hi_res extras stay in the worker-only pdf group — why: preview parity (AC9) without adding a result backend; tension with AGENTS.md pdf-group line -> tell the user at ship, do not edit AGENTS.md.
- my call: Size project — why: new chunk + classify stages, chunks table, preview API, five strategies, wizard UI.
- my call: Accept line condensed from ticket AC1-AC12 (see card).

## Open findings

none (mobile flake root cause: playwright fullyParallel with no worker limit ran run-setup and run-view specs at once; both write the shared stage-control file -> workers: 1, 691d49c)

## Tests

After 691d49c: stack-runs-mobile 12/12 x3, stack-runs 12/12 x2; frontend lint/typecheck clean.
QA on a93acd0: worker integration 337 passed 2 skipped; stack-runs 12/12; stack-runs-mobile 1 failed 7 passed (+2 reruns: 1 failed each, different tests); stack-partition 4/4, mobile 4/4; slow chunk paper 1 passed (208 s).
T8 on f8c6b0d: host unit 255, ruff clean; frontend lint/typecheck/vitest 60/build; worker integration 207 passed 2 skipped (1 stale stage-list fixed); slow paper 1 passed (320 s); stack-partition + mobile 8/8; stack-runs 12/12 (after fix + rerun), stack-runs-mobile 12/12 (2nd attempt).
T1 7e84a9b: host unit 218 passed, ruff clean

## External state

none

## Notes

- T8 (f8c6b0d, measured t09-paper.json): paper 246 elements at render_dpi 200 (264 in S1/S13 spikes = 350 dpi). Chunks: title 36, basic 17, count/element 35, count/token(500/50) 24, recursive 16; dropped 0 all. Fig1/Fig2 attached by caption with own caption text in all 5; 4 tables standalone with table_html==text_as_html + table_image; formula chunks summarization_required true. Fixed: chunk stage count 'tables' -> 'table_chunks' (run-view Tables metric summed across stages); stale 4-stage expectations -> 5 (classify).
- T7 (0f8bb3a): snapshots.ChunkingOverrides (chunking, visual_association only) on IngestIn + /snapshots/preview, forwarded via create_run to build_snapshot; same key + changed overrides -> 409. Frontend chunking-fields.tsx, chunk-preview.tsx, lib/chunk-preview.ts; FieldRow extracted from config-form.tsx; 'Previews' tab; histogram with table alternative. Live: TXT upload, strategy switch, 0 dropped, 390 no overflow. Unexercised live: 409 empty state, table iframe, Show more paging, stage-detail nested counts. Group-level errors show under fieldset.
- T6 (7b7ad31): api/chunk_preview.py sync def route POST /api/v1/chunk-preview {document_version_id, config_version_id?, chunking?, visual_association?, limit 1..100 (20), offset}; response {strategy, effective_params, tokenizer, library_versions, chunk_count, skipped, distribution{unit,bins[10]}, modality_counts, visual_elements, chunks[ordinal,status,chars,tokens,preview 300,modalities,source_elements,asset_refs(url),table_html,association], total, limit, offset}; 404, 409 partition_required {document_version_id, partition_config_hash}, 422 field paths. partition.partition_inputs(effective); chunk.asset_map, chunk_params shared with stage. Parity tested all 5 strategies. Enriched artifact picked newest by created_at. limitations.md preview-timeout entry in Task 8.
- T5 (928fb49): chunk.py classify_chunk (pure, no AI), classify_stage, STAGES['classify'], shared load_enriched; fake_stages has classify. Text-only -> ['text'], summarization_required false; image/table/formula (flag or asset kind) -> true; classification {triggers, uncertain}; skipped -> [] false. Unit 255 passed.
- T4 (dafd0dc): migration 0007_chunks (UNIQUE(run_id, ordinal), status CHECK, cascade FKs; chunks_original_immutable blocks UPDATE of original columns, chunks_no_replace; modalities/summarization_required/classification/status/skip_reason writable for classify); Chunk model; chunk_stage registered; StageError on dropped ids; one ctx.write delete+reinsert per run; extra `params` JSON column (AC1). Fixed canned partition fixture (duplicate image ids). test_partition_import now asserts hi_res stack (torch, cv2, onnxruntime) not loaded in API. partition_inputs(effective) deferred to Task 6. decisions.md entries for params column + loosened import test pending (Task 8).
- T3 (3ffb868): chunk.py build_chunks, coverage (dropped_ids), chunk_id, content_hash; section_proximity: caption -> nearest bbox same page -> nearest in section -> standalone; none: standalone. asset_refs {artifact_id, kind, sha256, element_id, role own|attached}. build_chunks never raises; Task 4 chunk stage must raise StageError when dropped_ids non-empty. Unit 248 passed.
- T2 (55a6083): app/ingestion/chunk.py SourceRef, ChunkDraft, section_paths, STRATEGIES {title, basic, count(element|token), recursive}, by_title/by_basic map orig_elements; _from_ranges verified when stream[a:b]==text else offsets_verified=false + null offsets; pages/bboxes from bbox_pts; non-PDF doc_char_start/end; tests/unit/test_chunk_strategies.py (13), conftest byte_encoding. Task 3 build_chunks fills ordinal, strategy, section_*, asset_refs, association, table_html.
- T1 (7e84a9b, spike.md S13): base unstructured + langchain-text-splitters==1.2.0 in main deps; Dockerfile pre-warms cl100k_base + o200k_base in api and worker; keep_separator True/False/start/end accepted, start_index exact 54/54 (True); decode_with_offsets slice = window 119/119 cl100k, 118/119 o200k (replacement char at multibyte boundary; slice is truth); elements_from_dicts round-trips ids/categories/text, category_depth never present; title overlap affects only 18 continuation chunks; isolate_table=True leaves no mixed table chunk. API image 901 MB -> 1.35 GB (+~450 MB; no torch/cv2/unstructured_inference/pdf2image). Host arm64 uv at ~/.local/bin/uv.
- Spec my-calls: optional `overrides` (chunking, visual_association only) on ingest + /snapshots/preview so the wizard can change chunking; T06 policy names win (section_proximity, none); tables/images removed from text flow before strategies, only tables end a segment; count strategy explicit in both units; chunks get `chunked` status, element_id in bboxes, doc_char_* offsets for non-PDF; one transaction for chunk write; no preview timeout (deviation, limitations.md); e2e in e2e/stack-partition/. Unverified -> Task 1: keep_separator=True, decode_with_offsets slice, elements_from_dicts coverage on paper, API image build after dep move.
- Board set to pause after T09 (user /kanban pause, 2026-11-30): ship T09, then stop.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done". Finish by hand: git tag -a vX.Y.Z, board.py archive, Shipped line, commit, push main + tag, cleanup (done for v0.6.0-v0.8.0).
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG).
- Stack: stack-runs / stack-runs-mobile need APP_ENV=test RAG_TEST_STAGES=true and must run sequentially; stack-partition projects need test stages OFF. Slow tests on the paper run in the worker via backend/spikes/compose.spikes.yaml (repo at /repo). Worktree compose is its own project; never -p openrag.
- T08 facts: enriched elements carry ids, category, text, page_number, coordinates {points, system PixelSpace, layout_width/height}, parent_id (category_depth absent), modality and uncertainty flags; artifacts table immutable (no UPDATE/REPLACE, DELETE ok); StageError cause+fix; StageContext.write ownership-guarded; partition child in subprocess. Paper: 246 elements, 7 images, 4 tables, 7 equations in 5 Formula elements; captions: Fig1/Table2/Table4 FigureCaption, Fig2/Table1/Table3 NarrativeText.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config.

## Evidence

- Tests: `cd backend && uv run pytest -q; docker compose exec worker uv run pytest tests/integration -m integration; worker -m slow test_chunk_paper; npx playwright test --project=stack-runs; stack-runs-mobile; stack-partition; stack-partition-mobile` -> 257 passed (unit); 337 passed 2 skipped (integration); 1 passed (slow paper); stack-runs 12/12 x2, stack-runs-mobile 12/12 x3 after workers: 1; stack-partition 4/4, mobile 4/4 (on 33d3af5)
- Diff: 45 files changed, 3116 insertions(+), 120 deletions(-)
- Commits: 33d3af5 fix(e2e): run Playwright with one worker so stack specs stop sharing control files; 9f5fc33 fix(chunk): section on every chunk, assetless images counted, preview drop count, stage-scoped run metrics; 3d91848 test(t09): paper validation, wizard e2e and docs; 5b947fa feat(t09): wizard chunking step with live preview; 9cb5b01 feat(t09): chunk preview endpoint; 0d45b18 feat(t09): classify stage; 51737d3 feat(t09): chunks table and chunk stage; 7ff29e9 feat(t09): visual association, tables, empty chunks and no-drop coverage; +2 more
- Open findings: none (mobile flake root cause: playwright fullyParallel with no worker limit ran run-setup and run-view specs at once; both write the shared stage-control file -> workers: 1, 691d49c)
- Note: branch not rebased on main
- [x] all five strategies (title, element count, token count, recursive, basic) chunk the paper keeping source element ids, text offsets, pages, coordinates, titles and citation metadata (AC1-AC3, AC12) — tests/integration/test_chunk_paper.py (slow, worker) on the Transformer paper: title 36, basic 17, count/element 35, count/token 24, recursive 16 chunks, measured in t09-paper.json; test_chunk_strategies.py offsets (char_start/char_end, offsets_verified); test_chunk_build.py section on every chunk incl. tables and skipped (fix 835907a) and JSON round trip
- [x] every image, table, diagram and equation is attached to its text context or kept as its own chunk, none silently dropped, and classify marks formula and visual chunks (AC4-AC7) — paper: dropped 0 for all five strategies, Fig1/Fig2 attached by caption with their own caption text, 4 tables standalone with table_html==text_as_html + table_image; chunk stage raises StageError on any dropped id; assetless images counted as visuals (no_asset); test_classify.py / test_classify_stage.py formula and visual chunks summarization_required, text-only never
- [x] reruns are idempotent, chunk preview matches the stage, and the wizard shows only the chosen strategy fields with a live preview (AC8-AC11) — test_chunk_stage.py rerun same ids and hashes, no duplicates; test_chunk_preview.py parity for all five strategies, no writes, 409 partition_required, 422 field paths, dropped count; e2e stack-partition chunk-preview.spec.ts strategy switch, histogram text alternative, 0 dropped, no overflow at 1440/390 (4/4 desktop, 4/4 mobile)

## Retro

- Slowed us: Mobile run browser tests flaked across T07-T09 because Playwright ran two spec files in parallel against one shared stage-control file; found by root-cause debugging at QA.
- Fix waves: 1
- Open findings at ship: none (mobile flake root cause: playwright fullyParallel with no worker limit ran run-setup and run-view specs at once; both write the shared stage-control file -> workers: 1, 691d49c)
Lesson candidate: Browser specs that share stack-global test controls (one worker container, one control file) must run in a single Playwright worker.

## Release

- Five chunking strategies: by title, by element count, by token count, recursive character and basic character, each with its own settings in the run wizard and a live chunk preview (count, size histogram, content types, dropped elements).
- Every chunk keeps its source element ids, exact text offsets, pages, coordinates, section title and citation data; reruns give the same chunks.
- Images, tables, diagrams and equations are attached to their text by caption, position or section, or kept as their own chunk; tables keep their HTML and image; the chunk step fails loudly if anything would be dropped.
- A classify step flags chunks with images, tables or formulas for AI summarization; text-only chunks never need an AI call.
- Runs can override chunking settings, and the snapshot records the values used.
- Fixed: the run browser tests no longer interfere with each other (one test worker), and the run view counts each metric from its own stage.
