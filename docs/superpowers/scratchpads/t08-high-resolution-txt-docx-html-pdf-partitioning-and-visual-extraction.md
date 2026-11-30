# Scratchpad: T08 High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction

## Card
user: "Implement Unstructured-based PDF partitioning. Preserve element categories, original text, titles, page numbers, coordinates, hierarchy, images, table HTML, captions, and original metadata. Implement mathematical equation detection and PDF region rendering where native extraction is insufficient. Expose actual partitioning outputs and artifacts for inspection. Validate the implementation against the Transformer paper."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T08-pdf-partitioning-visual-extraction.md (AC1..AC15). Depends on T07 (shipped v0.7.0).
Spec: docs/superpowers/specs/2026-11-29-t08-partitioning-design.md
Plan: docs/superpowers/plans/2026-11-29-t08-partitioning.md

## Branch
feat/t08-high-resolution-txt-docx-html-pdf-partitioning-and-visual-extraction

## Worktree
.claude/worktrees/t08-high-resolution-txt-docx-html-pdf-partitioning-and-visual-extraction

## Head
6c4cb5054f37c5c760d6c9945ce5fc8c29887f83

## Step
7 Review: final whole-branch review (opus)

## Steps
none

## Done
- [x] Size: project
- [x] Spec + plan — 79bb4b4; lead drift check added caption/title checks to Task 9
- [x] Isolate worktree
- [x] Task 1 verify UNVERIFIED APIs, docx extra, settings, fixtures — c75c6f2
- [x] Task 2 pure elements.py + render.py (geometry, modality, formula heuristics) — 613f24e
- [x] Task 3 artifacts table 0006, ctx.write, StageError, safe paths, delete+sweep — 6d4758f
- [x] Task 4 PDF stage (child process, raw+enriched JSON, crops, counts, rerun) — af908f7
- [x] Task 5 DOCX, HTML, TXT through the same stage — 15c45ca
- [x] Task 6 /artifacts/{id} + elements list/detail API — 041e075
- [x] Task 7 actionable failures + kill-child-and-retry recovery — 7b25e07
- [x] Task 8 run-view counts + elements link + Playwright project — db748af
- [x] Task 9 validate on the Transformer paper + docs — 6c4cb50
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip (stack: worker integration, slow hi_res on the paper, run e2e)
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): 116-line ticket, unstructured/pymupdf APIs to verify inside the worker image (pdf group is container-only), 15 ACs.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = file serving (path traversal, nosniff, 410), user file deletion (AC12), migration, change well over 300 lines.
- Lead: drift check, diff checks, QA on the worktree stack, ship (release finished by hand: tag).

## In flight
none

## Next action
Dispatch final_review agent (opus) on the whole branch.

## Decisions
- my call (drift check): captions and titles were only in the quote; added explicit caption/title assertions to plan Task 9 — why: user asked to preserve captions and titles.
- my call: Size project — why: new stage, artifacts table + migration, file-serving API, coordinate math, four formats, UI counts.
- my call: Accept line condensed from ticket AC1-AC15 (see card).

## Open findings
- stack-runs-mobile run-view.spec.ts:15 failed once (events request timeout), passed on rerun — flake to watch at QA.
- Run-view elements link points at the raw JSON API (/api/v1/pipeline-runs/{id}/elements?limit=50) — review whether AC11 'a link lists the first page of elements' wants a UI list.
- AC15 bytes-vs-format: only DOCX (zip check) validated; PDF/HTML/TXT accept any bytes — review whether a PDF magic check is needed for AC15.
- unknown-format test disables SQLite CHECK constraints for one write — review: test hack vs. real path.
- Stale attempt not yet lost-heartbeat can still swap the artifact dir (rows are guarded) — documented window; review.
- artifacts table has no immutability triggers (rerun deletes+reinserts the run's rows) — review against invariant 6/14.
- render.py downscaled crop can exceed max_crop_pixels by a few % (pymupdf rounds up); unit test tolerates 5% — review: compute scale so the ceiling holds instead of loosening the test.

## Tests
T9 on 6c4cb50: host unit 218, ruff clean; frontend lint/typecheck; worker -m integration 121 passed (T08, pipeline, documents, runs API); slow 4 passed (paper + real PDF); stack-partition projects pass. Stack on real paper: run view 246 elements, 7 images, 4 tables = stage counts at 1440/390; elements link total 246; ETag=sha256, nosniff, limit=500 422, unknown 404; delete -> artifacts 404, dir gone.
T1 c75c6f2: host unit 175 passed; worker test_config 11 passed; ruff clean

## External state
none

## Notes
- T9 (6c4cb50): all 7 equations covered by 5 native Formula elements (Unstructured merges MultiHead+head_i and the two PE lines); heuristic adds 0, 0 false positives; constants unchanged (unevidenced on paper, limitations.md). Captions: Fig1, Table2, Table4 FigureCaption; Fig2, Table1, Table3 NarrativeText (text+page kept; limitations.md). Title + 7 sample headings are Title; category_depth absent. Paper (t08-paper.json): 246 elements, 7 images, 4 tables, 0 uncertain; 40,701 ms (earlier 30,705); child peak RSS 2,203 MB. Committed e2e covers TXT+HTML only (paper e2e was throwaway).
- T8 (db748af): lib/runs.ts total() + counts type; stage-detail.tsx by_category rendered as text, Formulas/Uncertain cards, 'View elements (JSON)' link; Playwright stack-partition + stack-partition-mobile (TXT + HTML real upload, test stages off) 4/4. Real tiny.html run shown: 4 elements, 0 images, 1 table, 0 formulas, 0 uncertain. PDF/paper UI check left for Task 9.
- T7 (7b25e07): child writes only exception class name to child.json; stored errors are fixed cause+fix texts (corrupt, encrypted, missing pdftoppm/tesseract -> rebuild worker, hub unreachable -> transient then retries_exhausted, SIGKILL -> memory hint, timeout -> PARTITION_TIMEOUT_S, other -> class name). Worker log traceback may still hold paths (limitations.md). Real SIGKILL child + retry test; post-partitioned failure retries without spawning child. Worker 24 passed, host 218.
- T6 (041e075): api/artifacts.py GET /artifacts/{id} 200 (mime, nosniff, ETag sha256, CSP) / 404 artifact_not_found (unknown, ../ raw or encoded) / 410 artifact_unavailable; api/elements.py GET /pipeline-runs/{id}/elements (limit/offset/category/modality/page; 422; 404 run_not_found|partition_not_run; text cut 500 + assets) and /elements/{element_id} (+raw; 404). Items are plain dicts (loose OpenAPI). Tests written before code but not run red; host only.
- T5 (15c45ca): stage reads documents.format; non-PDF: no hi_res/PyMuPDF/crops, pages []. Fixture counts (worker): docx 3 (Title, NarrativeText, Table), html 4 (Title, 2 ListItem, Table), txt 3 (Title, 2 NarrativeText). limitations.md has DOCX/HTML image limitation.
- T4 (af908f7): app/ingestion/partition.py partition_stage, run_child (subprocess + timeout + cancel polling; test seam), partition_child; registered by import in pipeline.py before fake stages. Real paper (worker, measured, examples/data/spike-results/t08-stage-paper.json, git-ignored): 246 elements, 15 pages, 7 images, 4 tables, 5 formula, 0 uncertain; artifacts 5 formula_crop, 7 image, 4 table_image + raw/enriched JSON; 30,715 ms. Child failures mapped only to timeout/killed/exit code (Task 7 maps hub/tesseract/corrupt).
- T3 (6d4758f): migration 0006_artifacts + Artifact model; storage.py artifact_dir_rel artifacts/{kb}/{doc}/{ver}/{run}/partition (rejects separators/..), artifact_id uuid5(run,kind,key,sha256); remove_documents stages artifacts dir into trash and restores on failure; sweep restores/removes orphans; StageError + StageContext.write(fn) owned-guarded (emit, save_checkpoint go through it). Integration 96 passed (documents, KBs, runner, recovery, cleanup, migrations).
- T2 (613f24e): elements.py bbox_pts, enrich(raw, pages, fmt, formula_heuristics: bool), counts; render.py page_infos, render_clip (None for zero-area box -> Task 4 maps to bbox_out_of_page); image_crop_missing flag left to Task 4. Heuristic thresholds untuned (Task 4/9). Host unit 194 passed.
- T1 verified (spike.md S12): multiprocessing spawn from prefork child FAILS (daemonic) -> subprocess.run([sys.executable,...]) chosen; paper 246 elements, page_number all, parent_id 239, category_depth NONE, no duplicate ids; coordinates {points, system:'PixelSpace', layout_width, layout_height}; DOCX no page_number/PageBreak/Image, table text_as_html; HTML drops script/style, data-URI img -> Image alt text no payload; rotated pages: Unstructured crops correct (no pymupdf_clip for images/tables); CropBox pages: some elements outside layout, one wrong crop -> limitation (limitations.md in Task 9); fast strategy PixelSpace 612x792 = points scale 1.0; unreachable hub -> huggingface_hub.errors.LocalEntryNotFoundError; missing tesseract -> TesseractNotFoundError; missing pdftoppm raises nothing. Paper pages: title p1, Fig1 p3, Fig2 p4, Tables p6/8/9/10, 7 display equation lines p4-7. Fixture helper is make_layout_pdf (not make_pdf). Settings partition_timeout_s=1800, max_crop_pixels=25M.
- Board set to pause after T08 (user /kanban pause, 2026-11-29): ship T08, then stop.
- Spec my-calls: StageError carries cause+fix text (changes T07 rule that errors never carry str(exc), for these types only); StageContext.write so stale attempts can't write artifact rows; explicit per-format dispatch dict (not auto.partition); artifact ids seeded with element order; Unstructured crops JPEG, formula crops PyMuPDF PNG; event type partition.phase; real partition overridden by fake stage under RAG_TEST_STAGES so UI test needs a stack with test stages off. Existing bug: stage-detail.tsx renders count values as {value} -> object by_category crashes (Task 8 fixes). Verified in worker: python-docx missing -> need unstructured[pdf,docx]; partition_pdf has password param. Unmeasured ceilings: partition_timeout_s=1800, max_crop_pixels=25M. DOCX/HTML images deferred (documented limitation).
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done". Finish by hand: `git tag -a vX.Y.Z`, `board.py archive`, Shipped line, commit, push main + tag, cleanup. Done for v0.6.0 and v0.7.0.
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG).
- Stack Playwright run projects (stack-runs, stack-runs-mobile) must run sequentially (one restarts the worker); stack needs APP_ENV=test RAG_TEST_STAGES=true for fake stages.
- pdf dependency group is container-only (unstructured, hi_res models): verify unstructured 0.27.38 / pymupdf APIs inside the worker image; spikes run via backend/spikes/compose.spikes.yaml. Sample paper: python3 examples/download_transformer_paper.py (git-ignored; never commit PDFs or full-page crops).
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config.
- Worktree QA: API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; `docker compose exec -T worker uv run pytest tests/integration -m integration`; `docker compose down -v`, rm worktree .env after.

## Release
none

## Ledger
none
