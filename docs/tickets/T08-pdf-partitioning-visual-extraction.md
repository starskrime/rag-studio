# T08 — High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T07 (T04, T06 transitively)

## Objective
Register the `partition` stage, which dispatches by document format (plan D23): for PDF run Unstructured `hi_res` on the stored file, persist the raw partition JSON and every extracted visual asset as artifacts, detect formula candidates with deterministic heuristics, and render PyMuPDF crops with correct pixel-to-point conversion. Expose the results through safe artifact serving and a paginated element API. Everything downstream (chunking, summarization, citations) depends on this evidence being faithful and inspectable.

## Context
Spec §3 Partition (use `partition_pdf` directly, preserve element ID, category, text, page, coordinates and system, order, hierarchy, HTML tables and image references; do not assume equations or charts are classified; document native deps and model downloads with actionable failures), §3 chunking last paragraph (render crops when text is unreliable, heuristics documented, uncertainty flags), §9 (pixel limits, path traversal, isolate untrusted PDF processing), §6 (versioned artifact paths relative to the storage root), §10 (validate on the real paper). Plan D23: the stage also accepts DOCX, HTML and TXT; everything about bounding boxes, PyMuPDF rendering and formula crops below is PDF only. Plan D10: no `elements` table; the raw JSON artifact is the store. T07 provides the runner and registry, T06 the `partition` and `visual_association` config groups, T01's `docs/spike.md` the measured findings on this paper.

## Scope
- `ingestion/partition.py` with the stage function registered in `STAGES`, dispatching on `documents.format`: `partition_pdf` (hi_res), `partition_docx`, `partition_html`, `partition_text` (or `unstructured.partition.auto.partition` if simpler; see Research first). Non-PDF elements carry no bounding boxes: provenance is element `order`, `page_number` if Unstructured provides one, and a `char_offset` into the source text.
- Artifacts: raw partition JSON, enriched elements JSON, image and table crops, formula crops, `artifacts` table and migration.
- Coordinate normalisation and PyMuPDF region rendering.
- Element modality flags and uncertainty flags.
- `GET /artifacts/{id}` and the element list and detail API.
- Minimal artifact and element surface in the live run view from T07 (counts for elements, images, tables, formulas, uncertain). The full inspector is T12.
- Actionable errors for missing native deps and model download failures, and documentation updates for them.

## Out of scope
Chunking, section paths and associating visuals with chunks (T09). AI transcription of formulas (T10). Pipeline Explorer split pane, bounding-box overlay and PDF viewer (T12). Upload validation, page limits at upload time, source PDF storage (T04). Docker image and system packages (T01), except fixing a missing dependency found here.

## Dependencies
T07 (`STAGES` registry, `StageContext`, events, run-scoped artifacts), T06 (config groups, snapshot), T04 (stored PDF path, document_version). Libraries: `unstructured[pdf,docx]==0.27.38` (HTML and text need no extra; confirm in Research) with Python 3.12 (3.14 unsupported), `unstructured-inference`, `pymupdf` 2.2 (`import pymupdf`), system `poppler-utils`, `tesseract-ocr`, `libmagic-dev`, and `libgl1` verified by `import cv2`.

## Technical implementation guidance
### Libraries & native APIs
- `unstructured.partition.pdf.partition_pdf(filename=..., strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=<run tmp dir>, languages=["eng"], hi_res_model_name=<config>)`. Parameter names come from the snapshot `partition` group, never hardcoded. Do not use deprecated `extract_images_in_pdf`, `ocr_languages`, `model_name`.
- Element serialisation: Unstructured's own element-to-dict helper (confirm name in Research); do not hand-roll fields.
- `pymupdf.open(path)`, `page.rect`, `page.rotation`, `page.cropbox`, `page.get_pixmap(dpi=..., clip=pymupdf.Rect(...))`, `pix.save()`/`tobytes("png")`.
- Process isolation: run `partition_pdf` in a spawned subprocess (`multiprocessing.get_context("spawn")`) with a timeout from deployment config, so a parser crash or hang fails the stage and not the worker. Plain function plus a small result file; no class.
- Files: `backend/app/ingestion/partition.py`, `backend/app/api/artifacts.py`, `backend/app/api/elements.py`, additions to `storage.py` for safe path building.
### Constraints
- Non-PDF formats (D23): `pages` in the wrapper is empty or has only a `page_number` when Unstructured sets one; `bbox_pts` and `coordinates` are `null`; enriched elements add `char_offset: [start, end]|null` into the concatenated element text; no PyMuPDF rendering, no formula crops (`formula_candidate` stays null), no `table_image` (table `text_as_html` is kept). `provenance` of any asset records its source format.
- The raw JSON is written as returned by Unstructured plus a wrapper (below) and is never edited afterwards. Derived data goes into the enriched file only.
- Artifact paths are relative to the storage root: `artifacts/{kb_id}/{document_id}/{document_version_id}/{run_id}/partition/...`. Names are generated (`el_{index}_{sha8}.png`), never derived from element text or PDF content.
- Hi_res coordinates are `PixelSpace` (origin top-left, y down) at the render DPI (`PDF_RENDER_DPI`, default 350 in the library, process-wide env var). Convert with `x_pt = x_px * page_width_pts / system.layout_width` (same for y with `layout_height`), per page. Do not assume 72/DPI.
- Partitioning is CPU and memory heavy: never in the API process; honour deployment ceilings on pages and pixel counts.
- Stage idempotency: write into a temp dir, then atomic rename; a rerun of the same run replaces the stage output fully (no mixed generations); artifact IDs are `uuid5(NAMESPACE, f"{run_id}|{kind}|{element_id or name}|{sha256}")` so retries of the same run upsert, while a second run of the same document version (another config in T17's matrix) gets its own rows instead of a primary-key collision.
### Data contracts
- `elements_raw.json` (artifact kind `raw_partition_json`): `{schema_version: 1, partitioner: {unstructured, unstructured_inference, strategy, params}, pages: [{page_number, width_pts, height_pts, rotation, layout_width, layout_height}], elements: [<unstructured dict as returned>]}`.
- `elements.json` (kind `elements_enriched`, derived): per element `{element_id, order, category, text, page_number, parent_id, category_depth, text_as_html, coordinates (raw), bbox_pts [x0,y0,x1,y1] in PDF points top-left origin, modality {text, image, table, formula} (booleans), asset_ids [...], formula_candidate: {method, signals}|null, uncertain: bool, uncertain_reasons: [...]}`. Elements with empty text (Image) still appear.
- `artifacts(id, run_id FK, document_version_id FK, kind, relative_path, mime, sha256, bytes, width_px, height_px, page_number, element_id, bbox_pts JSON, provenance JSON, created_at)`; kinds: `raw_partition_json`, `elements_enriched`, `image`, `table_image`, `formula_crop`. `provenance` records the source (`unstructured_crop` or `pymupdf_clip`), render DPI, padding and the heuristic signals. Index on `(run_id, kind)` and `(document_version_id)`.
- Stage result counts: `elements`, `by_category`, `pages`, `images`, `tables`, `formula_candidates`, `uncertain`. Emit `stage.updated` at phase boundaries (partitioned, assets_extracted) only; no fabricated progress.
- `GET /artifacts/{id}`: 200 streams the file with the stored mime, `X-Content-Type-Options: nosniff`, `Cache-Control: private, max-age=31536000, immutable`. 404 for unknown ID. If the row exists but the file is gone, 410 with the T01 envelope, `code:"artifact_unavailable"`. This route is the only way any screen or later ticket (T10, T12, T14, T15, T18) reads a derived asset; the original PDF is not an artifact (plan D14) and stays on `GET /documents/{id}/file`. Only mimes in an allowlist (png, jpeg, application/json) are served. JSON is served as `application/json`, never as HTML.
- `GET /pipeline-runs/{run_id}/elements?limit=50&offset=0&category=&modality=&page=` returns `{items:[{element_id, order, category, text, text_truncated, page_number, bbox_pts, coordinates, modality, uncertain, uncertain_reasons, assets:[{artifact_id, kind, width_px, height_px, url:"/api/v1/artifacts/{id}"}], parent_id, text_as_html}], total, limit, offset, pages:[...page sizes]}`. `limit` max 200 (422 above). `GET /pipeline-runs/{run_id}/elements/{element_id}` returns the enriched element plus the raw element dict. 404 for a run without a partition artifact (`partition_not_run`).
### Persistence
Raw and enriched JSON plus asset files on the shared artifact volume, rows in `artifacts` in SQLite. The `stage_executions.artifact_refs` for `partition` list the artifact IDs. Original PDF is untouched. Deleting a document removes these through T04's delete path: `artifacts.document_version_id` is `ondelete CASCADE`, and this ticket extends T04's handler and startup sweep to trash `artifacts/{kb_id}/{document_id}/` the same way as `documents/<id>/` (AC12).
### Configuration options
From the snapshot `partition` and `visual_association` groups (T06): strategy (hi_res default), `infer_table_structure`, `extract_image_block_types`, `languages`, `hi_res_model_name`, `render_dpi`; `crop_padding_pts`, `formula_crop_dpi`, `formula_heuristics_enabled`. Deployment: max pages, max crop pixels, partition timeout, HF cache location.
### Edge cases
- Formula detection: elements categorised `Formula` are candidates. Additionally, text elements are candidates by deterministic signals, applied in a fixed order and recorded in `formula_candidate.signals`: math-symbol density above a documented ratio, a trailing equation number such as `(3)`, short line length with sub/superscript-like characters, or a Unicode math/Greek character set. Thresholds are constants documented in the module docstring and `docs/limitations.md`; tune them using real output from the paper and record what changed. A heuristic-only candidate is `uncertain=true` with reasons; a `Formula` category element with empty or garbled text is also uncertain.
- Crops: clip = bbox padded by `crop_padding_pts`, intersected with `page.rect`. A zero-area or out-of-page box gives no crop and an `uncertain_reasons` entry (`bbox_out_of_page`), not an exception. Rotated pages and non-zero CropBox are covered by fixtures.
- Unstructured's own `image_path` crops live in a temp dir: copy into the artifact tree, hash, register, then delete the temp dir. If a path points outside that temp dir, reject it.
- Table elements with `text_as_html` keep it verbatim (sanitisation is a rendering concern, but the API doc states the value is untrusted).
- Oversized crops over the pixel ceiling are downscaled by lowering DPI for that crop and recorded in `provenance`, never silently skipped.
- Encrypted or corrupt PDF reaching the worker: stage fails with a non-transient actionable error.
### Research first
- Verify, with the pinned Unstructured, whether to dispatch with `partition_pdf`/`partition_docx`/`partition_html`/`partition_text` or the single `unstructured.partition.auto.partition` (file-type detection via libmagic, kwargs passthrough, whether the hi_res PDF parameters still reach `partition_pdf`); pick the simpler one that keeps the PDF path unchanged and record it in `docs/decisions.md`. Confirm the extras per format (`unstructured[pdf,docx]`; HTML and TXT) and what `page_number`, `coordinates` and `text_as_html` each non-PDF partitioner emits (UNVERIFIED).
- Does `partition_docx` extract embedded images (to a directory or payload)? UNVERIFIED; extract them as `image` artifacts if supported, otherwise record the limitation in `docs/limitations.md` and treat DOCX as text and tables only. Same check for HTML `<img>` (no remote fetching in any case).
- Confirm `partition_pdf` accepts `"Formula"` in `extract_image_block_types` in 0.27.38 (research: UNVERIFIED). If not, rely on PyMuPDF crops for formulas.
- Confirm the element-to-dict helper (`unstructured.staging.base` or equivalent) and its output field names, `coordinates.system` keys (`layout_width`, `layout_height`) and whether `parent_id` and `category_depth` are populated for this paper.
- Confirm which table-structure model is downloaded and its Hugging Face repo and size (research: UNVERIFIED) so the missing-model error message and docs are accurate. Measure first-run download time and record only measured numbers.
- Verify pixel-to-point conversion on a rotated page and on a page with a non-zero CropBox using fixture PDFs; document the behaviour of `page.rect` versus unrotated coordinates.
- Verify `partition_pdf` works inside a `spawn` subprocess with ONNX and OpenCV in the worker image; if not, fall back to in-process execution with Celery time limits and record the decision.
- Check whether `PDF_RENDER_DPI` can be set per call; if it is only process-wide, set it in the child process environment before import.
- Read T01's `docs/spike.md` for known formula behaviour on this paper before writing heuristics.
### Security & reliability
Never open paths taken from request input; `GET /artifacts/{id}` resolves only by DB row and verifies `resolved.is_relative_to(storage_root)`. No SVG or HTML artifacts are produced or served. Structured logs carry `run_id` and `document_id`, never extracted text. The worker child runs with the timeout and memory ceilings; a killed child is reported as a stage failure with a hint (OOM, model download, missing dependency).

## Acceptance criteria
- AC1. Given the stored sample paper and a run snapshot with hi_res defaults, when the `partition` stage runs, then `elements_raw.json` exists with the wrapper fields, one entry per Unstructured element, and the stage records counts by category taken from that file.
- AC2. Given the raw JSON, then each element preserves `element_id`, category, text, `page_number`, `coordinates.points`, `coordinates.system`, original order, `parent_id` and `category_depth` where Unstructured provided them, and each Table preserves `text_as_html`.
- AC3. Given the paper, then Figure 1 and Figure 2 each correspond to an element or crop artifact on the page where they appear (the expected page numbers are recorded in `backend/tests/fixtures/transformer_expectations.json` after visual verification against the downloaded edition), and the crop image visibly shows the figure.
- AC4. Given the paper, then each Table has an element with `text_as_html` and a `table_image` artifact, and the expected table pages match the fixture file.
- AC5. Given the paper's displayed equations, then every equation present in the fixture list is either an element flagged `formula`, or a heuristic candidate with a crop artifact. Any candidate classified only by heuristics has `uncertain=true` with reasons. The fixture records which equations were missed, and the counts reported in the docs come from the real run.
- AC6. Given a synthetic PDF with a known rectangle at known point coordinates (also with 90 degree rotation and a CropBox), when converting layout pixels to points and rendering, then the crop contains the expected region within a tolerance of 1 pt.
- AC7. Given `GET /artifacts/{id}` for a crop, then 200 with `image/png`, `nosniff`, and bytes whose sha256 equals the stored `sha256`. Given an unknown ID, 404. Given a deleted file, 410. Given a request containing `../` anywhere, no filesystem path is derived from it.
- AC8. Given `GET /pipeline-runs/{id}/elements?limit=5&offset=5&modality=formula`, then 200 returns only formula-flagged elements, `total` equals the full filtered count, and `limit=500` returns 422.
- AC9. Given the stage is re-run after a failure, then no duplicate artifact rows exist, artifact IDs are unchanged for unchanged content, and partial files from the failed attempt are gone; given a second run of the same document version, then it succeeds with its own artifact rows.
- AC10. Given a corrupt PDF, an encrypted PDF, a missing poppler binary or an unreachable model hub, then the stage fails with an error whose message names the cause and the fix, and the run shows it with retry available.
- AC11. Given the live run view (UI), when partition completes, then the timeline shows element, image, table, formula and uncertain counts from the stage result, and a link lists the first page of elements from the API. No count is hardcoded.
- AC13. Per format (D23): given tiny fixtures (`backend/tests/fixtures/`: a DOCX with a heading, paragraph and table; an HTML page with heading, list, table and a script tag; a TXT with paragraphs), when the `partition` stage runs, then each yields `elements_raw.json` and enriched elements with categories and `order`, `bbox_pts` null, `char_offset` set, tables keep `text_as_html`, and HTML `<script>` content never appears as an element.
- AC14. Given a DOCX with an embedded image, then either an `image` artifact exists (if Research found support) or the element list records the documented limitation; no format other than PDF produces a `formula_crop` or PyMuPDF render.
- AC15. Given the dispatcher and a file whose `documents.format` is unknown or whose bytes do not match, then the stage fails with a non-transient error naming the format; the PDF path (AC1 to AC10) is unchanged.
- AC12. Given a document with partition artifacts, when it is deleted (or its KB is deleted), then its `artifacts` rows and `artifacts/{kb_id}/{document_id}/` are gone and `GET /artifacts/{id}` returns 404; an artifact directory left without rows is removed by the next startup sweep.

## Testing requirements
- Unit: pixel-to-point conversion (normal, rotated, CropBox) guards the citation highlight accuracy; formula heuristic on fixture strings (positive, negative, and the equation number pattern); artifact ID determinism; artifact path builder rejects traversal; element enrichment from a canned raw JSON (no model needed).
- Integration (file-backed SQLite, real PyMuPDF, small generated PDF fixture with text, an embedded image and a table-like block, Unstructured stubbed at the `partition_pdf` boundary with canned output): stage persists artifacts, rows, counts and events; idempotent rerun; artifact serving and element API (pagination, filters, 404, 410, 422); failure mapping to actionable errors.
- Unit/integration per format: real Unstructured (not slow, no model download) on the small DOCX, HTML and TXT fixtures covering AC13 to AC15; dispatch table test with stubs.
- Slow (`-m slow`, real hi_res on the Transformer paper; PDF validation stays on the paper): AC1 to AC5, verifying against the fixture expectations; records elapsed time.
- Frontend E2E: run view shows partition counts and the element list from the API at 1440 and 390 widths (stubbed stage output via test flag is not acceptable for AC11; use the slow stack or canned integration data seeded through the API).
- Failure recovery: kill the child during partition, then retry.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- `docs/limitations.md` documents the formula heuristics, thresholds, known misses on the paper, and the PyMuPDF AGPL note carried from T01.
- Native dependencies and first-run model download are documented with real measured times.
- The transformer expectations fixture was produced by visually checking the downloaded PDF, not from model output.
- The `partition` stage appears in `STAGES` and in the run timeline only after this ticket.

## Verification steps
```bash
cd backend && uv run ruff check . && uv run ruff format --check .
uv run pytest tests/unit tests/integration -k "partition or artifact or element" -q
uv run pytest -m slow tests/integration/test_partition_paper.py -q    # real hi_res, first run downloads models
docker compose up -d --wait
curl -s -X POST localhost:8000/api/v1/documents/<docId>/ingest -H 'content-type: application/json' -H 'Idempotency-Key: p-1' -d '{"config_version_id":"<cfgVer>"}'
curl -s localhost:8000/api/v1/pipeline-runs/<runId>/stages | jq '.[] | select(.stage=="partition") | .counts'
curl -s "localhost:8000/api/v1/pipeline-runs/<runId>/elements?limit=5&modality=table" | jq '.total,.items[0].assets'
curl -s -D- -o /tmp/crop.png localhost:8000/api/v1/artifacts/<artifactId> | head -n 8; shasum -a 256 /tmp/crop.png
curl -s -o /dev/null -w '%{http_code}\n' "localhost:8000/api/v1/pipeline-runs/<runId>/elements?limit=500"   # 422
curl -s -o /dev/null -w '%{http_code}\n' localhost:8000/api/v1/artifacts/does-not-exist                      # 404
```
UI path: upload the sample paper, open the run, wait for partition to complete, confirm the counts, open the element list link, and open a figure crop and an equation crop in the browser to compare with the PDF page.
