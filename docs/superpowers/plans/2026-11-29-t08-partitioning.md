# T08 Partitioning (PDF hi_res, DOCX, HTML, TXT) and Visual Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Register the `partition` stage. For a PDF it runs Unstructured hi_res in an isolated child process and stores the raw element JSON, an enriched element JSON (points, modality, formula candidates, uncertainty), image and table crops and PyMuPDF formula crops as `artifacts` rows plus files. DOCX, HTML and TXT go through the same stage without coordinates. Add safe artifact serving, an element list and detail API, actionable failures, real counts in the run view, and validate on the Transformer paper.

**Architecture:** `app/ingestion/partition.py` (stage, dispatch dict, child, assets), `app/ingestion/elements.py` (pure functions on dicts), `app/ingestion/render.py` (PyMuPDF only), `app/api/artifacts.py`, `app/api/elements.py`, `artifacts` table (migration `0006_artifacts`), small T07-owned additions in `pipeline.py` (`StageContext.write`, `StageError`, registration line). No classes except the ORM model. Details and every "my call" are in the spec.

**Tech Stack:** unstructured 0.27.38 (`[pdf,docx]`), pymupdf 2.2, FastAPI 0.165.0, SQLAlchemy 2.1, Alembic, Celery 5.7.0, Next.js 16, react-query, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t08-partitioning-design.md` (its "my call" choices win over the ticket wording where they differ). Ticket: `docs/tickets/T08-pdf-partitioning-visual-extraction.md` (AC1 to AC15). Cross-ticket contracts in `docs/implementation-plan.md` win over both.

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline; `grep -n "def "` and reuse before writing one), no duplication, no patching (no band-aid try/except, flags, sleeps, special cases), delete what is unused. Classes only for ORM models and Pydantic schemas. No factories, managers, registries, abstract bases.
- Unstructured is imported only inside the child entry function; `partition.py`, `elements.py`, `render.py` must import in the API image (no `pdf` group). CPU-heavy work never runs in the API process.
- Never promote spike code (`backend/spikes/`) into `backend/app/`; read it only to learn which APIs worked. Verify every library API against the pinned version before use (spec section 2 lists what is verified and UNVERIFIED).
- Never commit a PDF, a full-page crop of the paper, or a `.env`. Synthetic PDFs are generated at test time. Measured numbers come from a JSON the measuring test writes (`examples/data/spike-results/t08-*.json`, git-ignored) and are copied into docs from that file; never typed from memory, never estimated.
- One status writer and one event writer stay as T07 left them; stage output rows are written only through `ctx.write` (Task 3).
- Errors a stage raises on purpose use `StageError` or `TransientStageError` with text written by this ticket (cause and fix, no extracted document text, no stack trace, no secrets); any other exception keeps T07's generic message.
- Tests: every test has a one-line docstring, every file a module docstring. Unit tests in `backend/tests/unit` (no network, temp files only). Integration in `backend/tests/integration`. Markers: tests needing real Unstructured but no model (DOCX, HTML, TXT) are `integration` and run in the worker image; real hi_res is `slow`, worker image only.
- Commands. Host backend check (end of every backend task): `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q`. Worker image (current code bind-mounted at `/repo`; run from the worktree root; compose project = directory name, never `-p openrag`):
  `export W="docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml"; $W up -d --build worker` (rebuild after any `pyproject.toml` or `uv.lock` change), then `$W exec -T worker sh -c 'cd /repo/backend && python -m pytest <path or -k> -m "integration" -q'` (integration needs redis and chroma, which `up -d --wait` starts) and, for slow tests, `-m slow`. QA stack in a worktree: `API_PORT=8100 WEB_PORT=3200 docker compose up -d --build --wait`.
- Frontend check (end of every frontend task): `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`. Frontend rules from AGENTS.md section 4 apply; reuse existing components; the UI task states the mockup element it matches.
- One commit per task, only files that task touched. Update the checklist in this file as tasks finish.

## Review Focus

1. A stale attempt never writes artifact rows or swaps the directory after a newer attempt owns the run (Tasks 3, 4, 7).
2. The raw JSON is byte-for-byte what Unstructured returned plus the wrapper, and nothing derived is written into it (Task 4).
3. Rotated and CropBox pages: `bbox_pts` is in unrotated space and crops use `rotation_matrix` (Tasks 2, 4).
4. No path is ever derived from request input or document content; every file read goes through `safe_path` (Tasks 3, 6).
5. A killed, timed-out or crashed child fails the stage with a hint and leaves no partial output under a final name (Tasks 4, 7).
6. Deleting a document or KB removes rows and files and a crash between staging and commit restores them (Task 3).
7. Counts shown in the UI equal the counts in the enriched file (Tasks 4, 8, 9).

## Task 1: Verify the UNVERIFIED items, add dependencies and settings, create fixtures

Spec section 2 and 10. Prerequisite for every other task. ACs: prerequisite for AC3, AC4, AC5, AC13 (fixtures).

**Files:** `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/config.py`, `backend/tests/fixtures/{tiny.docx,tiny.html,tiny.txt,transformer_expectations.json}`, `backend/tests/conftest.py` (PDF generator helper), `backend/tests/unit/test_config.py`, `docs/spike.md` (new section S12), `docs/superpowers/specs/2026-11-29-t08-partitioning-design.md` (answers written into section 2).

- [ ] Change the `pdf` group to `unstructured[pdf,docx]==0.27.38`; `cd backend && arch -arm64 ~/.local/bin/uv lock`; rebuild the worker (`$W up -d --build worker`); confirm `import docx` and `from unstructured.partition.docx import partition_docx` work in the worker.
- [ ] Add settings `partition_timeout_s: int = 1800` and `max_crop_pixels: int = 25_000_000` to `app/config.py` (validation: timeout positive and below `pipeline_max_run_s`); extend the existing settings unit test. Do not add them to `.env.example` unless a user is expected to set them.
- [ ] Probe scripts live in the scratchpad (not committed, not in `backend/spikes`). Each probe prints its raw result; the answers go into `docs/spike.md` S12 with the command and a verdict (`confirmed`, `changed`, `blocked`), using numbers read from a result JSON. Answer, in the worker image:
  1. spawn from a Celery prefork child: run a task-like call under `celery -A app.worker` (or a billiard child) that does `multiprocessing.get_context("spawn")` and imports unstructured plus runs `partition_text`; record works or the exact error. If it fails, record the subprocess fallback as chosen.
  2. the paper (download with `python3 examples/download_transformer_paper.py` on the host): hi_res at `PDF_RENDER_DPI=200` (the config default): counts of elements with `parent_id`, `category_depth`, `page_number`, duplicate `element_id` values, crop file names and extensions, `metadata.image_path` presence per category.
  3. DOCX fixture through the real `partition_docx`: categories, `page_number`, `PageBreak`, table `text_as_html`, presence of `Image` for an embedded picture. HTML with `<script>`, `<style>`, and `<img src="data:image/png;base64,...">`: elements and whether anything is produced from the data URI. TXT: categories.
  4. synthetic PDF with `/Rotate` 90 and with a CropBox run through real hi_res: look at the Unstructured crop files (open the PNG/JPEG) and say whether they show the right region. The decision rule in spec 5.3 is applied from this answer.
  5. `strategy="fast"` on the paper: coordinate system name and units.
  6. offline model download: run `partition_pdf` hi_res with `HF_HUB_OFFLINE=1` and an empty `HF_HOME`; record the exception class and message. Run with `pdftoppm` hidden from `PATH`; record the exception.
- [ ] Create fixtures: `tiny.docx` (generate once in the worker with python-docx: heading, paragraph, 2x2 table), `tiny.html` (heading, `<ul>`, table, `<script>` containing a unique marker string, `<style>`), `tiny.txt` (3 paragraphs). Add a PDF generator helper in `tests/conftest.py` using PyMuPDF: `make_pdf(path, rotation=0, cropbox=None, with_image_and_table=False)` drawing a filled rectangle at known point coordinates plus text; the helper is used by Tasks 2, 4, 7.
- [ ] Write `transformer_expectations.json` only after viewing the downloaded v7 pages: render the pages that hold figures, tables and equations to PNG in the scratchpad with PyMuPDF, open them with the image reader, record page numbers for Figure 1, Figure 2, every table and every display equation (S2 lists 7 equation lines as a pointer, check it). Schema in spec section 10. Do not commit images.
- [ ] Run host check and worker check. Commit: `chore(t08): docx extra, partition settings, fixtures, spike S12 verification`.

Done when: every UNVERIFIED item in spec section 2 has a written answer (or a stated `blocked`), the spec section 2 text is updated, `docs/spike.md` S12 exists with real numbers from result JSON, fixtures exist, settings test passes.

## Task 2: Pure element enrichment and PyMuPDF rendering (geometry, modality, formula heuristics)

Spec 5.1, 5.2, 6.2, 6.3. ACs: AC2 (enrichment preserves fields), AC5 (heuristics logic), AC6 (conversion and crop within 1 pt).

**Files:** `backend/app/ingestion/elements.py`, `backend/app/ingestion/render.py`, `backend/tests/unit/test_elements.py`, `backend/tests/unit/test_render.py`.

- [ ] `elements.py` (no Unstructured, no PyMuPDF, no I/O): `bbox_pts(points, layout_w, layout_h, page_w, page_h)`, `enrich(raw_elements, pages, fmt, settings)` returning enriched dicts exactly as in spec 6.2 (including `order`, hierarchy passthrough, `char_offset` for non-PDF over `"\n\n".join(texts)`, modality, `formula_candidate`, `uncertain_reasons`), and `counts(enriched)` (elements, by_category, pages, images, tables, formula_candidates, uncertain). Heuristic constants and signals exactly as spec 6.3 at module top with a docstring. Write the failing tests first.
- [ ] `render.py`: `page_infos(doc)` (per page `{page_number, width_pts, height_pts, rotation}` with width and height of the unrotated, CropBox-relative space) and `render_clip(page, bbox, padding, dpi, max_pixels)` returning `(png_bytes, width_px, height_px, provenance)` or `None` for a zero-area or out-of-page box; rotation via `page.rotation_matrix`; lowered dpi recorded in provenance.
- [ ] Unit tests (docstring says what each protects): conversion at layout 2975 x 3850 against 612 x 792 gives the S4 example box within 0.1 pt; conversion on a rotated page and a CropBox page uses the unrotated size (generated PDFs via `make_pdf`, render the page at 72 dpi, read the red rectangle position from pixels, assert the crop contains it within 1 pt of expected bounds, AC6 for rotation 0, 90, CropBox, and both); out-of-page box returns `None`; oversized crop is downscaled and provenance says so; heuristic positive (`Attention(Q,K,V) = softmax(...)V (1)` shaped string with bbox), negative (a prose sentence with an `=` in it, a list item, a title), the equation-number-only pattern, native `Formula` with empty text is uncertain `formula_text_empty`, heuristic-only candidate has `heuristic_only_formula`, switch off keeps only native; enrichment from a canned raw JSON preserves id, category, text, page, coordinates, `parent_id`, `category_depth`, `text_as_html` (AC2) and does not mutate its input.
- [ ] Host check. Commit: `feat(partition): pure element enrichment and PyMuPDF region rendering`.

Done when: unit tests pass on the host with no Unstructured installed.

## Task 3: `artifacts` table, runner seam, artifact paths, delete and sweep

Spec 3.2 (ownership), 4.1 to 4.4, 8 (first bullet). ACs: AC9 (deterministic ids, no duplicates), AC10 (message plumbing), AC12.

**Files:** `backend/migrations/versions/0006_artifacts.py`, `backend/app/models.py` (ORM `Artifact`), `backend/app/storage.py`, `backend/app/ingestion/pipeline.py`, `backend/app/api/documents.py`, `backend/app/api/knowledge_bases.py`, `backend/tests/unit/test_storage.py`, `backend/tests/unit/test_pipeline_core.py` (or the existing retry test), `backend/tests/integration/test_migrations.py`, `backend/tests/integration/test_artifact_cleanup.py`, `docs/architecture.md` (table already documented; add the seam).

- [ ] Migration `0006_artifacts` (`down_revision = "0005_pipeline_runs"`, hand-written `op.create_table`, columns and constraints per spec 4.1, CHECK on kind, both indexes); ORM `Artifact` in `models.py`; extend `test_migrations.py` (upgrade, downgrade, cascade from `document_versions` and `pipeline_runs` with `PRAGMA foreign_keys=ON`).
- [ ] `storage.py`: one path builder `artifact_dir_rel(kb_id, document_id, version_id, run_id)` returning `artifacts/{kb}/{doc}/{ver}/{run}/partition` and rejecting ids with separators (reuse `safe_path` for resolution); one deterministic id function `artifact_id(run_id, kind, key, sha256)` (uuid5, spec 4.3). Unit tests: determinism, run changes the id, content changes the id, traversal-shaped id rejected.
- [ ] `pipeline.py` (T07-owned, own tests): add `StageError`; `run_stage` stores `str(exc)` as the message for `StageError` and `TransientStageError` (and the generic text for anything else, unchanged); add `StageContext.write(fn)` mirroring `save_checkpoint` (owned `write_with_retry`; no-op once superseded); add the registration line `import app.ingestion.partition` before the `fake_stages` import (the module is created in Task 4, so land the line in Task 4's commit if the import would fail here). Unit tests pin: message passes for `StageError`, generic for `ValueError`, `write` is a no-op for a stale attempt.
- [ ] Delete and sweep (spec 4.4): extend `remove_documents` to stage `artifacts/{kb}/{doc}` as `trash/<doc>.artifacts` with `documents/<id>`, restore on failure, remove an empty kb dir; extend `sweep()` (restore trash whose document row exists, remove orphan `artifacts/<kb>/<doc>`, remove `runs/<run_id>` for missing runs). Callers in `documents.py` and `knowledge_bases.py` pass the kb id.
- [ ] Integration test (`test_artifact_cleanup.py`): create a document, a version, a run, two `artifacts` rows and files under the final path; delete the document: rows and directory gone; same for KB delete; an orphan directory without rows is removed by `sweep()`; simulated crash (directory in trash, row still present) is restored.
- [ ] Host check, worker integration for these files. Commit: `feat(artifacts): artifacts table, stage seam, safe paths, cleanup on delete`.

Done when: AC12 passes at the storage level, ids are deterministic, and the T07 tests still pass (`$W exec ... tests/integration -k "pipeline or documents or knowledge" -m integration`).

## Task 4: PDF partition stage (child process, raw and enriched JSON, crops, artifacts, counts)

Spec 3.2, 3.3, 4.2, 4.3, 5, 6, 9 (counts). ACs: AC1, AC2, AC3 (mechanics), AC4 (mechanics), AC5 (mechanics), AC6 (end to end), AC9.

**Files:** `backend/app/ingestion/partition.py`, `backend/app/ingestion/pipeline.py` (registration line), `backend/tests/integration/test_partition_stage.py` (stubbed boundary), `backend/tests/integration/test_partition_pdf_real.py` (slow, small generated PDF through real hi_res: rotated and CropBox crops).

- [ ] `partition.py`: `partition_stage(ctx)`; `partition_child(...)` at module level; dispatch dict `{"pdf": ..., "docx": ..., "html": ..., "txt": ...}` (all four entries now; only PDF is exercised here, Task 5 covers the rest); Unstructured imported inside the child only. PDF path: read parameters from `ctx.snapshot["config"]["effective"]` (`partition`, `visual_association`); parent opens the PDF with PyMuPDF once (page infos and later crops); child writes `elements_raw_unstructured.json` and `child.json` into `ctx.artifact_dir`; parent builds `elements_raw.json` (wrapper + elements exactly as returned), calls `ctx.save_checkpoint`, emits `partition.phase` events, enriches (Task 2), copies and hashes Unstructured crops after checking each `image_path` is inside the crops directory, renders formula crops, writes `elements.json`, then follows spec 4.3 order: `ctx.check_cancelled()`, swap directory, `ctx.write` replace rows, return `StageResult(counts, artifact_refs)`. Temp crops removed. Every file is written to a `.part` name then `os.replace`d.
- [ ] Register in `pipeline.py` before the fake-stage import; confirm `RAG_TEST_STAGES=1` still makes the fake `partition` win (existing `test_pipeline_runner.py` must stay green).
- [ ] Integration test with `partition_pdf` stubbed at the child boundary by a canned raw JSON (a function patched in the child entry is impossible across spawn, so the test calls the stage with a `partition_child` replacement that writes the canned files; design the seam as the single call `run_child(...)` that the test monkeypatches), real PyMuPDF on a generated PDF, file-backed SQLite: rows and files present, counts equal the enriched file, `elements_raw.json` equals canned elements plus wrapper (AC1, AC2), figure, table and formula artifacts exist with right `kind` and page (AC3, AC4 mechanics), a heuristic-only candidate has `uncertain=true` and a crop (AC5 mechanics), rerun of the same run after a simulated failure after the swap leaves exactly one set of rows with unchanged ids and no `.part` files (AC9), a second run of the same document version succeeds with different ids (AC9), cancel before the swap leaves no final directory, stale attempt writes nothing.
- [ ] Slow real test (`-m slow`, worker image): generated rotated (`/Rotate` 90) and CropBox PDFs through real hi_res and the real stage; assert the formula and image crops contain the known rectangle (AC6) and apply spec 5.3's decision rule from Task 1 item 4 (if Unstructured crops are wrong on rotated pages, render them with `render_clip` and test that).
- [ ] Host check; worker: `... -k partition_stage -m integration`, then `... test_partition_pdf_real.py -m slow`. Commit: `feat(partition): hi_res PDF partition stage with artifacts and crops`.

Done when: all of the above pass; the stage appears in `plan()`; no Unstructured import at module level (assert by importing the module in a test with `sys.modules` blocked or by running the API-image-equivalent import in the host unit test).

## Task 5: DOCX, HTML, TXT through the same stage

Spec 3.1, 6.2 non-PDF. ACs: AC13, AC14, AC15.

**Files:** `backend/app/ingestion/partition.py`, `backend/tests/integration/test_partition_formats.py` (worker image, real Unstructured, no model), `backend/tests/unit/test_partition_dispatch.py`.

- [ ] Complete the non-PDF branch: `partition_docx(filename=...)`, `partition_html(filename=...)`, `partition_text(filename=...)` with only the parameters the snapshot supplies that apply (`languages` for none of them unless Task 1 shows they accept it; do not pass hi_res parameters); raw wrapper `pages` is `[]` or built from `page_number`; enrichment gives `bbox_pts` and `coordinates` null, `char_offset`, `formula_candidate` null; no PyMuPDF, no crops, no formula crops; tables keep `text_as_html`; provenance of artifacts records `format`.
- [ ] `<script>`, `<style>` content never appears as an element (assert on the fixture's unique marker). DOCX embedded image: apply Task 1's answer; if Unstructured yields none, assert the element list has no `Image` and that the limitation is in `docs/limitations.md` (write it here). No `formula_crop` and no `pymupdf_clip` provenance for any non-PDF run.
- [ ] Unit test for dispatch with stubs: each format calls its function; an unknown `documents.format` raises `StageError` naming the format; a `.docx` whose bytes are not a zip raises `StageError` naming the format and the fix (AC15).
- [ ] Integration test per fixture: stage run yields `elements_raw.json` and `elements.json` with categories and `order`, `bbox_pts` null, `char_offset` set, table HTML kept, counts present (AC13); the PDF tests of Task 4 stay green (AC15 last clause).
- [ ] Host check; worker `-k "formats" -m integration`. Commit: `feat(partition): DOCX, HTML and TXT through the partition stage`.

## Task 6: Artifact and element APIs

Spec 7. ACs: AC7, AC8.

**Files:** `backend/app/api/artifacts.py`, `backend/app/api/elements.py`, `backend/app/main.py`, `backend/tests/integration/test_artifacts_api.py`, `backend/tests/integration/test_elements_api.py`.

- [ ] `GET /artifacts/{id}` exactly as spec 7: lookup by row, 404 unknown or non-allowlisted mime, 410 `artifact_unavailable` when the file is gone or the resolved path is not under the storage root, headers `X-Content-Type-Options: nosniff`, `Cache-Control: private, max-age=31536000, immutable`, `ETag`, CSP; no SVG/HTML. Tests: crop 200 `image/png` with bytes whose sha256 equals the row's (AC7); unknown id 404; deleted file 410 with the T01 envelope; id `..%2F..%2Fetc%2Fpasswd` and `../x` are 404 and no filesystem call uses them (assert by pointing the storage root at a temp dir containing a sentinel file); a row with a forged `relative_path` containing `..` is 410, not served; a JSON artifact is served as `application/json`.
- [ ] Element list and detail exactly as spec 7, reading the `elements_enriched` artifact: pagination (`limit=5&offset=5&modality=formula` returns only formula-flagged elements, `total` is the full filtered count, AC8), `limit=500` is 422 with the envelope, bad `modality` 422, `category` and `page` filters, text truncation flag, `assets` urls, `partition_not_run` 404, unknown run 404 `run_not_found`, detail returns the enriched element plus `raw`. Seed by running the real stage from Task 4 on a generated PDF with the child stubbed, not by hand-built rows.
- [ ] Register routers in `main.py`. Host check; worker integration `-k "artifacts_api or elements_api"`. Commit: `feat(api): artifact serving and run element list`.

## Task 7: Actionable failures and recovery

Spec 8, 3.3. ACs: AC10, AC9 (rerun after failure).

**Files:** `backend/app/ingestion/partition.py`, `backend/tests/unit/test_partition_errors.py`, `backend/tests/integration/test_partition_failures.py`, `docs/limitations.md` and `README.md` (native dependencies, only if README lists them).

- [ ] Pre-checks and child mapping as spec 8, using the exception types recorded in Task 1 item 6: corrupt PDF, encrypted PDF, missing `pdftoppm` or `tesseract` (monkeypatch `shutil.which`), unreachable hub (`TransientStageError` with fix text; retried by the runner, final `retries_exhausted` message carries the text), child SIGKILL (OOM hint), timeout (setting set to 1 s with a child that sleeps), unknown child exception (class name, no document text). Each asserts the stored message names the cause and the fix and the run row shows `failed` with Retry possible via the existing `retry_run`.
- [ ] Recovery: kill the real child mid-partition (a stubbed child that sleeps, killed with SIGKILL from the test), assert the stage fails with the OOM hint, then retry the run: attempt 2 completes, one set of rows, no leftover staging files (AC9). Checkpoint reuse: a failure after `partitioned` retries without spawning the child (assert the child function is not called).
- [ ] Document actionable failures and the first-run model download in `docs/limitations.md` and, only if it exists there, the README native-dependency list; the measured download numbers come from S1 (`332,122,538 bytes in 9.07 s`) and Task 1's S12 run, never new typed numbers.
- [ ] Host check; worker `-k partition_failures -m integration`. Commit: `feat(partition): actionable partition failures and retry recovery`.

## Task 8: Run view counts and element link (UI)

Spec 9. AC: AC11. Matches the mockup's metric cards row (Elements, Chunks, Images, Tables) and the "Partition output" panel region in `docs/mockups/pipeline-original.svg`; tokens per spec section 19; reuse `MetricCard`, `StageTimeline`, `Skeleton`, `ErrorState`.

**Files:** `frontend/src/lib/runs.ts` (types), `frontend/src/app/runs/[id]/run-view.tsx`, `frontend/src/app/runs/[id]/stage-detail.tsx`, `frontend/src/lib/runs.test.ts`, `frontend/e2e/stack-partition/partition-counts.spec.ts`, `frontend/playwright.config.ts` (new project `stack-partition`, desktop 1440 and mobile 390).

- [ ] `RunStage.counts` becomes `Record<string, number | Record<string, number>>`; `total()` sums numeric values only; `stage-detail.tsx` renders `by_category` as an inline list instead of a raw object, shows Formulas (`formula_candidates`) and Uncertain (`uncertain`) with labels next to Elements, Images, Tables, and for a completed `partition` stage a link "View elements (JSON)" to `/api/v1/pipeline-runs/{id}/elements?limit=50`. Nothing hardcoded; values come from `counts`. Vitest for the count helpers.
- [ ] Playwright project `stack-partition`: needs a stack with `RAG_TEST_STAGES` off (documented at the top of the spec and in the config comment; it must not run in the same stack session as the `stack` project). The spec uploads a small real TXT and HTML document (real Unstructured, no model) and, if models are cached, the generated PDF; opens `/runs/<id>`, waits for completion, asserts the Elements, Images and Tables cards equal the numbers returned by `GET /pipeline-runs/{id}/stages` for `partition`, the Formulas and Uncertain values are shown, the elements link returns 200 JSON with `total` equal to the Elements count, no horizontal overflow at 1440 and 390. No stubbed stage output.
- [ ] Frontend check; QA stack without test stages, then `cd frontend && E2E_STACK=... npx playwright test --project=stack-partition` with the same env pattern the existing stack projects use (`WEB_PORT` off 3100). Commit: `feat(runs-ui): partition counts and element link in the run view`.

## Task 9: Validate on the Transformer paper, record results, update docs

Spec 10, 11. ACs: AC1 to AC5 on the real paper (and AC11 once with the paper).

**Files:** `backend/tests/integration/test_partition_paper.py` (slow), `backend/tests/fixtures/transformer_expectations.json` (adds the `observed` block), `docs/spike.md` (S12 completion), `docs/decisions.md`, `docs/limitations.md`, `docs/architecture.md`, `docs/implementation-plan.md` only if a contract name changed (it should not).

- [ ] Slow test (worker image, paper at `/repo/examples/data/attention-is-all-you-need.pdf` after the host download script) runs the real stage with hi_res defaults from the seeded `default` profile and asserts against the expectations fixture: raw JSON wrapper and element count equal the counts; ids, categories, pages, coordinates preserved; each table has `text_as_html` and a `table_image` on its expected page (AC4); Figure 1 and Figure 2 have `image` artifacts on the expected pages and the crop PNG/JPEG is opened and viewed once by the implementer (AC3, never committed); each fixture equation is a native `Formula` element or a heuristic candidate with a `formula_crop` (AC5), heuristic-only ones uncertain; writes `examples/data/spike-results/t08-paper.json` with elapsed time, peak RSS (`resource.getrusage`), counts, by_category, native versus heuristic equation hits, misses and false positives (precision on elements, not only recall).
- [ ] Captions and titles (card: "titles ... captions"): the slow test also asserts that the paper's Figure 1 and Figure 2 captions and each table caption appear in the enriched elements with their original text and page (category `FigureCaption` where Unstructured gives it; otherwise record the observed category in `transformer_expectations.json` `observed` and in `docs/limitations.md`), and that the paper title and section headings appear as `Title` elements with `category_depth` where provided. Expected caption pages go in the fixture from the viewed pages, like the figure pages.
- [ ] If the heuristic misses an equation or flags a non-equation, tune the constants in `elements.py` against this real output (test strings added to the unit test first), re-run, and record in `docs/limitations.md` what changed and that n equals the paper's equations on one document. Copy the observed hits and misses from `t08-paper.json` into the fixture's `observed` block.
- [ ] Stack verification, QA stack in the worktree: `API_PORT=8100 WEB_PORT=3200 docker compose up -d --build --wait`, upload the paper through the UI (or `POST /documents` and the ingest route), wait for `partition`, then run the ticket's verification curls against port 8100: stage counts, `elements?limit=5&modality=table` with assets, artifact headers and `shasum -a 256` against `ETag`, `limit=500` is 422, unknown artifact is 404. Open one figure crop and one equation crop in a browser and compare with the PDF page. Run the Playwright `stack-partition` project once with the paper (real hi_res) at 1440 and 390 and confirm the counts on screen equal the stage `counts`.
- [ ] Delete the document through the UI or API and confirm `artifacts/<kb>/<doc>` is gone from the shared volume and `GET /artifacts/<id>` is 404 (AC12 on the real stack). `docker compose down` the QA stack (no `-v` on the owner's volumes; the worktree project is isolated).
- [ ] Docs: `docs/decisions.md` (dispatch by explicit functions not `auto.partition`, `docx` extra, process isolation result from Task 1, `StageError`, `ctx.write`, order of swap then rows, `order` in artifact ids, no re-encode of crops, no pass-through of DOCX or HTML images), `docs/limitations.md` (heuristic constants and measured result on the paper, DOCX and HTML images, `fast` strategy only as verified in Task 1, duplicate element ids if any, hi_res only tested on one paper, PyMuPDF AGPL note carried from S9, memory for two concurrent partitions from the measured RSS, `strategy` other than hi_res untested end to end), `docs/spike.md` S12 final numbers with command and verdict, `docs/architecture.md` (stage seam additions, new routes, final artifact path, counts keys). Update the T08 line on the board is the lead's, not this task's.
- [ ] Final checks: host backend check, worker `-m integration` for T08 files and the full pipeline and documents integration tests, frontend check. Commit: `test(partition): validate on the Transformer paper; docs`.

Done when: every row of the AC map below has its evidence recorded (commands and outputs summarized in the commit message or the board evidence), docs updated, and no number in the docs lacks a source file.

## AC map

| AC | Task(s) |
|---|---|
| AC1 raw JSON wrapper, counts from file | 4, 9 |
| AC2 fields preserved | 2, 4, 9 |
| AC3 Figure 1 and 2 on expected pages with visible crop | 4, 9 (fixture from Task 1) |
| AC4 tables with HTML and `table_image` on expected pages | 4, 9 |
| AC5 equations native or heuristic with crop, uncertain flagged, misses recorded | 2, 4, 9 |
| AC6 rendered region within 1 pt incl. rotation and CropBox | 2, 4 |
| AC7 artifact serving (200, nosniff, sha256, 404, 410, no path from input) | 6 |
| AC8 element list filter, total, 422 above 200 | 6 |
| AC9 rerun after failure, no duplicates, stable ids, second run own rows | 3, 4, 7 |
| AC10 actionable failure messages, retry available | 3, 7 |
| AC11 run view counts and element link, real data | 8, 9 |
| AC12 delete removes rows and files, sweep removes orphan dirs | 3, 9 |
| AC13 DOCX, HTML, TXT fixtures | 1 (fixtures), 5 |
| AC14 DOCX image artifact or documented limitation; no non-PDF crop | 5 |
| AC15 unknown or mismatched format fails non-transient, PDF path unchanged | 5 |

## Checklist

- [ ] Task 1 verify, deps, settings, fixtures
- [ ] Task 2 enrichment and rendering
- [ ] Task 3 artifacts table, seam, cleanup
- [ ] Task 4 PDF stage
- [x] Task 5 other formats
- [ ] Task 6 APIs
- [x] Task 7 failures and recovery
- [ ] Task 8 run view and Playwright
- [ ] Task 9 paper validation and docs
