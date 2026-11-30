# T08 design: partition stage (PDF hi_res, DOCX, HTML, TXT) and visual extraction

Card (verbatim): "Implement Unstructured-based PDF partitioning. Preserve element categories, original text, titles, page numbers, coordinates, hierarchy, images, table HTML, captions, and original metadata. Implement mathematical equation detection and PDF region rendering where native extraction is insufficient. Expose actual partitioning outputs and artifacts for inspection. Validate the implementation against the Transformer paper." The card title and the ticket also cover DOCX, HTML and TXT through the same stage (plan D23).

Sources: `docs/tickets/T08-pdf-partitioning-visual-extraction.md` (AC1 to AC15), plan "Cross-ticket contracts" (wins over ticket text), D10, D14, D16, D21, D23, spec section 3 Partition, `docs/spike.md` S1, S2, S4, S11, T07 stage contract (`docs/architecture.md`, `backend/app/ingestion/pipeline.py`).

No questions are asked. Every assumption is written as "my call: ... why: ...".

## 1. Goal and non-goals

One registered stage `partition` that turns the stored original of a document version into (a) a raw Unstructured JSON that is never edited, (b) an enriched JSON with derived facts (points, modality, formula candidates, uncertainty), (c) image, table and formula crops, all as `artifacts` rows plus files, with real counts for the run view, and safe read APIs.

Out of scope: chunking, section paths, visual-to-chunk association (T09); AI transcription of formulas (T10); Pipeline Explorer, PDF viewer, bbox overlay (T12); upload validation and page limits (T04); Docker image and system packages (T01) except a missing dependency found here (see 3.1).

## 2. Verified facts (read in the worker image, unstructured 0.27.38, pymupdf 2.2)

Verified now, read-only against the running worker (`docker compose exec worker python`):

- `partition_pdf(filename, file, include_page_breaks, strategy, infer_table_structure, ocr_languages, languages, detect_language_per_element, metadata_last_modified, chunking_strategy, hi_res_model_name, extract_images_in_pdf, extract_image_block_types, extract_image_block_output_dir, extract_image_block_to_payload, starting_page_number, extract_forms, form_extraction_skip_tables, password, pdfminer_*, **kwargs)`. It has a `password` parameter and no DPI parameter.
- `PDF_RENDER_DPI` is a property on `env_config` that reads `os.environ` on each access (`unstructured/partition/utils/config.py`), default 350. So it can be set in the child's environment before the call; a per-call parameter does not exist. `PDF_RENDER_MAX_PIXELS_PER_PAGE` exists too.
- `check_element_types_to_extract` accepts any `ElementType` name case-insensitively (a warning for unknown names). `Formula` accepted: S2.
- `partition_html(filename, *, file, text, encoding, url, headers, ssl_verify, skip_headers_and_footers, ..., image_alt_mode='to_text', extract_image_block_to_payload, extract_image_block_types, languages, ...)`; `partition_text(filename, *, file, encoding, text, paragraph_grouper, ...)`; `partition_docx(filename, *, file, include_page_breaks=True, infer_table_structure=True, starting_page_number=1, strategy=None, **kwargs)`.
- `unstructured.partition.auto.partition` takes `pdf_infer_table_structure`, not `infer_table_structure`, and detects the type with libmagic.
- `unstructured.staging.base.elements_to_dicts(elements) -> list[dict]` is the element-to-dict helper (keys `type`, `element_id`, `text`, `metadata`); `elements_to_json` and `elements_from_dicts` also exist.
- Real HTML run (worker): `Title`, `NarrativeText`, `ListItem` (with `category_depth` and `parent_id`), `Table` with `metadata.text_as_html`, `Image` with `metadata.image_url` and alt text as `text`; no `page_number` and no `coordinates`; `<script>` content did not appear in the sampled output. Real TXT run: `Title`, `NarrativeText`, `ListItem`, `parent_id` set, no page and no coordinates.
- The `docx` extra was not installed in the worker: `import docx` raised `ModuleNotFoundError`. Task 1 changed the `pdf` group to `unstructured[pdf,docx]==0.27.38` and `import docx` plus `partition_docx` now import.
- `partition_docx` has a pluggable picture partitioner whose class attribute `_PicturePartitionerCls` defaults to `None` (read in `docx.py`): by default no `Image` elements come from DOCX.
- The stage context's `artifact_dir` is `<storage_root>/runs/<run_id>/<stage>` and `StageContext.attempt` is the stage row's attempt, not the run's attempt. T07's ownership guard (`_owned`) is used by `emit` and `save_checkpoint` only.
- `run_stage` stores a generic message `"<ExcType> in stage partition"` for any failure; nothing carries cause and fix. AC10 needs a change in `pipeline.py` (section 8).
- Worker memory: S1 measured peak RSS about 2.2 GiB for the paper; compose runs `--concurrency=2` with `--max-memory-per-child=1500000` (KiB). A grandchild process is outside that limit, which is one more reason to isolate.
- `fake_stages.py` registers fake `partition`, `chunk`, `embed` when `RAG_TEST_STAGES` is on, by `STAGES.update`. Existing T07 e2e specs rely on that.

Verified in the plan's Task 1 (worker image, 2026-11-29; command, numbers and verdicts in `docs/spike.md` S12, raw results in `examples/data/spike-results/t08-s12-*.json`):

1. changed: `multiprocessing.get_context("spawn")` from a Celery prefork child fails with `AssertionError: daemonic processes are not allowed to have children` (`celery -A probe worker -c 1`, task calling `ctx.Process(...).start()`). A plain `subprocess.run([sys.executable, "-m", ...])` from the same task works and runs `partition_text` (rc 0). The subprocess fallback is chosen: `partition_child` is run as `python -m app.ingestion.partition <args>`; it still sets `PDF_RENDER_DPI` before the Unstructured import and writes `elements_raw_unstructured.json` and `child.json` into `out_dir`.
2. confirmed: paper, hi_res, `PDF_RENDER_DPI=200`: 246 elements, `page_number` on 246, `parent_id` on 239, `category_depth` on 0 (this version never sets it for hi_res PDF), no duplicate `element_id` (0 of 246). Crops are named `figure-<page>-<n>.jpg` and `table-<page>-<n>.jpg` where `<n>` is the 1-based element index among all crops of the run, JPEG only; 7 `Image` and 4 `Table` elements all carry `metadata.image_path`, `FigureCaption` and `Formula` carry none. Counts: 5 `Formula` (pages 4,5,6,7), 5 `FigureCaption` (pages 3,8,10,13,15), `Table` pages 6,8,9,10. Serialized coordinates are `{points, system: "PixelSpace", layout_width, layout_height}` (`system` is a string, the layout size sits next to it, not inside it): changed from the shape written in 5.1.
3. confirmed with limits: real `partition_docx` on the fixture gives `Title`, `NarrativeText`, `Table` (with `text_as_html`), no `page_number` anywhere, no `PageBreak` element even with an explicit page break, no `Image` for an embedded picture (as the picture partitioner is off by default). HTML with `<img src="data:image/png;base64,...">` gives an `Image` element with the alt text and no payload (the base64 string is in no element); `<script>` and `<style>` marker strings never appear in any element. TXT gives `Title`/`NarrativeText`, no page, no coordinates.
4. changed: rotation: `/Rotate` 90 gives the same layout size as the unrotated page (1700 x 2200 at 200 dpi), the same boxes, and crops showing the right content, in the unrotated orientation (not turned like the display); no PyMuPDF re-render is needed for correctness, so image/table crops stay `unstructured_crop` on rotated pages and formula crops use `rotation_matrix` (the decision rule in 5.3 resolves to "keep Unstructured's crops"). CropBox (36,200,500,640): elements that come from the layout model are in the cropped frame (layout 1289 x 1223) and their crops are right, but an embedded-image element and 9 table-cell text elements come from the native layer in a different frame (y up to 1611 px, beyond the 1223 px layout height) and the crop of that image shows the wrong region (table text). So on CropBox pages some Unstructured boxes and crops are wrong; the stage flags boxes outside the layout (`bbox_out_of_page`) and the limitation is recorded in `docs/limitations.md`. Not fixed in this ticket.
5. confirmed: `strategy="fast"` on the paper: 393 elements, all with coordinates, `system` `PixelSpace`, layout size 612 x 792 (equal to the page in points, scale 1.0), x up to 505.7, y up to 752.0. The generic conversion in 5.1 holds; `fast` is still not run through the full stage.
6. confirmed: unreachable hub (`HF_HUB_OFFLINE=1`, or `HF_ENDPOINT=http://127.0.0.1:9`, with an empty `HF_HOME`): `huggingface_hub.errors.LocalEntryNotFoundError` (a `FileNotFoundError`/`OSError`). Missing `tesseract`: `unstructured_pytesseract.pytesseract.TesseractNotFoundError` (an `OSError`), raised even for a vector-text page that has an image. Missing `pdftoppm` with `tesseract` present: no exception (hi_res on the synthetic PDF returned 6 elements), so the hint for `pdftoppm` is not needed. Section 8 maps `LocalEntryNotFoundError` to the transient hub error and `TesseractNotFoundError` to a final `StageError`.
7. confirmed by looking at the rendered pages: title p1; Figure 1 p3; Figure 2 p4; Table 1 p6, Table 2 p8, Table 3 p9, Table 4 p10; display equations: (1) p4, MultiHead and head_i p5, (2) p5, two positional-encoding lines p6, (3) p7 (7 lines, S2 was right). Written to `backend/tests/fixtures/transformer_expectations.json`. Pages 13 to 15 hold more figures, not viewed, not asserted.

## 3. Decisions (my call)

### 3.1 Dispatch and dependencies

- my call: explicit per-format functions, `{"pdf": partition_pdf, "docx": partition_docx, "html": partition_html, "txt": partition_text}`, not `auto.partition`. why: the PDF call stays exactly the snapshot-driven hi_res call (the auto signature renames `infer_table_structure`), `documents.format` (checked at upload by T04) stays the single authority instead of a second libmagic opinion, and a four-entry dict is the whole dispatcher. A `documents.format` outside the dict raises the AC15 error; bytes that do not parse as their format are mapped to the same error class (section 8). Recorded in `docs/decisions.md`.
- my call: change the `pdf` group to `unstructured[pdf,docx]==0.27.38` (re-lock with `uv lock`, rebuild the worker image). why: `partition_docx` does not import without `python-docx`; HTML and TXT need no extra (verified above). The API image is unaffected (the group is worker-only).
- my call: DOCX and HTML images are not extracted as artifacts. DOCX: no default picture partitioner (AC14 allows the documented limitation); HTML: no remote fetching, `Image` elements keep `image_url` and alt text in the raw JSON. why: writing a picture partitioner is new code for a case the ticket marks optional. Recorded in `docs/limitations.md`.
- my call: Unstructured is imported only inside the child entry function and only when it runs. why: the API image has no `pdf` group and imports `pipeline.py` (which registers the stage), so `partition.py` imports `pymupdf` (main dependency) at module level and Unstructured lazily.

### 3.2 Stage contract with T07

- Inputs: only `ctx.snapshot["config"]["effective"]` (`partition`, `visual_association`), `ctx.document_version_id` and deployment settings. The stage reads the document row (path, format, `knowledge_base_id`, `id`) through the version because the snapshot has no file location; this is T04 data, not configuration. Parameter names come from the snapshot (`strategy`, `infer_table_structure`, `extract_image_block_types`, `languages`, `hi_res_model_name`, `render_dpi`); nothing is hardcoded and no deprecated `extract_images_in_pdf`, `ocr_languages`, `model_name`.
- my call: registration is a plain `STAGES["partition"] = partition_stage` at the bottom of `pipeline.py` (`import app.ingestion.partition`), before the `fake_stages` import, so the test stage still overrides it under `RAG_TEST_STAGES`. why: the existing T07 e2e specs keep working; the real stage is exercised by integration tests and a separate Playwright project on a stack with test stages off (Task 8).
- Checkpoint: after the raw JSON is written into the staging directory the stage calls `ctx.save_checkpoint({"phase": "partitioned", "raw_sha256": ...})`. A retry whose checkpoint matches the file in `ctx.artifact_dir` skips the child; otherwise the staging directory is wiped first. why: the child costs 36 s on the paper, asset extraction costs milliseconds, and checkpoints exist for this.
- Phase events: `ctx.emit("partition.phase", {"stage": "partition", "phase": "partitioned"|"assets_extracted", "elements": n})`. my call: a stage-defined type, not `stage.updated`. why: `stage.updated` is the runner's event with `status`; reusing it would make consumers read a half-formed row. The frontend refetches rows on stage events anyway. No fabricated percentages.
- Cancellation: `ctx.check_cancelled()` before spawning, after the child returns, and immediately before the final swap. A cancelled run while the child runs: the child is terminated (parent polls `Popen.wait(timeout)` in slices of a few seconds and checks cancel between slices). why: a 36 s to several minute child must not outlive a cancel.
- Attempt ownership: files are built in `ctx.artifact_dir` (per run and stage, shared by attempts of the run). The final directory swap and the artifacts-row write happen only after `ctx.check_cancelled()` (which raises when the heartbeat has marked this attempt lost). The DB write goes through a new `ctx.write(fn)` on `StageContext`, built exactly like `save_checkpoint` (`write_with_retry` guarded by `_owned`), so a stale attempt's rows are a no-op. This is a small T07-owned change (`pipeline.py`, with its own test). A residual window between the check and the rename is documented: both attempts produce the same bytes from the same inputs and the rename is atomic.
- Transient versus final: `TransientStageError` for a model download that cannot reach the hub (retry with backoff is useful), nothing else. Everything else is final and uses the new `StageError` (section 8).

### 3.3 Child process

- `partition_child(path, fmt, params, out_dir)` is a module-level function in `partition.py` run as `subprocess.run([sys.executable, "-m", "app.ingestion.partition", ...])` (spawn from a Celery prefork child fails, section 2 item 1). It sets `os.environ["PDF_RENDER_DPI"]` from `render_dpi` before the Unstructured import (PDF only), calls the partitioner, writes `out_dir/elements_raw_unstructured.json` (via `elements_to_dicts`) and `out_dir/child.json` (`{unstructured, unstructured_inference, python}` versions, and `{"error": {"type", "message"}}` when it raised), then exits.
- The parent joins with `partition_timeout_s` (new deployment setting, my call default 1800 s: S1 measured 36 s for 15 pages, so 200 pages stay far below; the number is not measured and is documented as a ceiling), kills the child on timeout, and maps exit code and `child.json` to a `StageError` (section 8). A negative exit code (SIGKILL) maps to the OOM hint.
- No class; two functions (`partition_child`, `partition_stage`) plus small pure helpers that live in `elements.py` and `render.py`.
- Cleanup of PDF-only temp crops: `extract_image_block_output_dir` is a directory inside the staging directory (`ctx.artifact_dir/unstructured_crops`), removed after registration.

### 3.4 Layout of modules

- `app/ingestion/partition.py`: stage, dispatch dict, child, raw wrapper, orchestration of assets. 
- `app/ingestion/elements.py`: pure functions on dicts: `bbox_pts`, `enrich` (modality, hierarchy passthrough, `char_offset`, formula heuristics, uncertainty), `counts`. No Unstructured, no PyMuPDF, no I/O. Unit tested on canned JSON.
- `app/ingestion/render.py`: PyMuPDF only: `page_infos(doc)`, `render_clip(page, bbox, padding, dpi, max_pixels)`.
- `app/api/artifacts.py`, `app/api/elements.py`: routes. `app/storage.py`: artifact path builder and delete/sweep extension. `app/models.py` + migration `0006_artifacts`: the table. Three new ingestion modules, two new route modules, no classes except the ORM model.

## 4. Artifacts

### 4.1 Table (migration `0006_artifacts`, revises `0005_pipeline_runs`)

`artifacts(id TEXT PK, run_id FK pipeline_runs ON DELETE CASCADE, document_version_id FK document_versions ON DELETE CASCADE, kind CHECK IN ('raw_partition_json','elements_enriched','image','table_image','formula_crop'), relative_path TEXT, mime TEXT, sha256 TEXT, bytes INT, width_px INT NULL, height_px INT NULL, page_number INT NULL, element_id TEXT NULL, bbox_pts JSON NULL, provenance JSON, created_at UTC)`; index `(run_id, kind)`, index `(document_version_id)`. This is exactly the architecture.md contract table, so no doc drift. `schema_version` lives inside the JSON files.

### 4.2 Paths and names

- Final directory: `artifacts/{kb_id}/{document_id}/{document_version_id}/{run_id}/partition/` relative to the storage root. Files: `elements_raw.json`, `elements.json`, `el_{order}_{sha8}.{jpg|png}`. Names come from generated values only, never from element text or PDF content. `storage.py` gets one function that builds this path from the four ids and returns the relative string; `safe_path` (existing, rejects absolute, `..`, symlinks) is used for every read and write; the builder rejects an id containing a path separator.
- Image and table crops from Unstructured keep their JPEG bytes (`image/jpeg`, provenance `unstructured_crop`), not re-encoded. Formula crops are PNG (`image/png`, provenance `pymupdf_clip`). my call: no PNG re-encode of Unstructured crops. why: re-encoding changes pixels for no gain and the allowlist already has jpeg; the ticket's "crop is image/png" holds for PyMuPDF crops (AC7 uses a formula crop).
- A crop path returned by Unstructured is accepted only if `Path(p).resolve().is_relative_to(crops_dir.resolve())`; otherwise the stage fails with an actionable error.

### 4.3 Identity and idempotency (AC9)

- `artifact_id = uuid5(NAMESPACE, f"{run_id}|{kind}|{order or name}|{sha256}")`. my call: the element's `order` instead of `element_id` in the seed. why: Unstructured ids are content hashes and can repeat (page footers); `order` is unique. Unchanged content gives an unchanged id; a second run of the same version gets different ids (run id in the seed, D21).
- Order of operations in a stage attempt: (1) build everything in `ctx.artifact_dir` (wipe it first unless the checkpoint is reusable); (2) `ctx.check_cancelled()`; (3) swap: rename any existing final directory to `trash/` then `os.replace` the staging directory onto the final path; (4) in one `ctx.write` transaction `DELETE FROM artifacts WHERE run_id = ?` then insert all new rows; (5) remove the old tree. A rerun after a failure therefore replaces the output fully: no mixed generations, no duplicate rows, no partial files (the failed attempt's staging directory is wiped by the next attempt).
- Why delete-then-insert and not upsert: the stage owns every row of its run; an upsert would leave rows of elements that disappeared on the rerun.
- The stage returns `artifact_refs` for `raw_partition_json` and `elements_enriched` and each crop (`{kind, path, sha256, bytes, artifact_id}`; the existing contract has `kind, path, sha256, bytes`, `artifact_id` is an addition the run view ignores). `stage_executions.artifact_refs` therefore lists the artifact IDs, as the ticket requires.

### 4.4 Cleanup (AC12)

- `remove_documents` stages `artifacts/{kb_id}/{document_id}/` into `trash/` (name `<document_id>.artifacts`) together with `documents/<id>/`, then deletes both after the DB commit; on failure both are restored. The DB side is already complete: `artifacts.document_version_id` and `run_id` cascade. Callers pass the `kb_id` with the stored `file_path` (the document delete route and the KB delete route both have it). After the KB delete, an empty `artifacts/{kb_id}/` is removed.
- `sweep()` additionally: restores a trash entry `<id>.artifacts` whose document row still exists (delete died before commit) to `artifacts/<kb>/<id>` using the row's `knowledge_base_id`, deletes trash entries without a row, deletes `artifacts/<kb>/<doc>` directories whose document row is gone (the "next startup sweep" of AC12), and deletes `runs/<run_id>` staging directories whose run row is gone.
- `GET /artifacts/{id}` after the delete is 404 because the row cascaded.

## 5. Geometry and rendering

### 5.1 Coordinates

- Unstructured gives `metadata.coordinates = {points: [[x,y]x4], system: "PixelSpace", layout_width, layout_height} (changed: verified shape, section 2 item 2)`. In hi_res this is `PixelSpace` at `render_dpi` (S4: 2975 x 3850 at 350 dpi for a 612 x 792 pt page; the default config `render_dpi` is 200).
- `bbox_pts(points, layout_w, layout_h, page_w_pts, page_h_pts)` returns `[x0, y0, x1, y1]` (min and max of the four points) scaled by `page_w_pts / layout_w` and `page_h_pts / layout_h`. Never `72 / dpi`. This is generic across systems whose layout size is given; only hi_res is tested.
- `page_w_pts`, `page_h_pts` are the page size in the unrotated space (S4): `page.rect` width and height, swapped when `page.rotation` is 90 or 270. `page.rect` already reflects the CropBox (S4: CropBox 350 x 440 gives `page.rect` 350 x 440 and hi_res layout matches). Rule, tested in AC6: bbox in "PDF points, top-left origin, unrotated, CropBox-relative space" (the space `page.get_text()` also uses). This is the space T09 and T12 receive in `bbox_pts`.
- The wrapper `pages` list holds, per page, `{page_number, width_pts, height_pts, rotation, layout_width, layout_height}` (layout size from the first element's coordinate system on that page, `null` for a page with no element).

### 5.2 Rendering a region

`render_clip(page, bbox, padding, dpi, max_pixels)`: expand `bbox` by `crop_padding_pts`, map to displayed space with `rect * page.rotation_matrix` (identity at rotation 0), intersect with `page.rect`; empty or zero-area result returns `None` (the element gets `uncertain_reasons += ["bbox_out_of_page"]`, no exception). `pix = page.get_pixmap(dpi=dpi, clip=clip)`; if `width*height` would exceed `max_crop_pixels` the dpi is lowered to `floor(dpi * sqrt(max_pixels / pixels))` for that crop only and recorded in provenance (`dpi_requested`, `dpi_used`, `downscaled: true`). Output `pix.tobytes("png")`, width and height from the pixmap. `max_crop_pixels` is a new deployment setting (my call default 25,000,000, about 5000 x 5000; why: above any real figure at 200 dpi on a letter page, which is 1.4 megapixels, and still bounded).

### 5.3 Which crops come from where

- `image` and `table_image`: Unstructured's `image_path` (from `extract_image_block_types` in the snapshot), registered as `unstructured_crop`, if the page is unrotated. Task 1 measured item 4 of section 2: crops are right on rotated pages (unrotated orientation), so the decision is changed to: keep Unstructured's crops for all pages, no `pymupdf_clip` for images and tables. On CropBox pages some Unstructured crops are wrong (a documented limitation, section 2 item 4).
- `formula_crop`: always `render_clip` at `formula_crop_dpi` (default 110, S4) for every element with `modality.formula`, native `Formula` or heuristic. Unstructured's crop of a `Formula` (if `Formula` is in the config list) is ignored and deleted with the temp directory. why: Formulas are exactly where native extraction is insufficient and the ticket says "PDF region rendering where native extraction is insufficient"; a single path also makes AC5 uniform.
- Table crops: only when `extract_image_block_types` contains `Table`; same for `Image`. An element whose crop is expected but missing gets `uncertain_reasons += ["image_crop_missing"]`.

## 6. Raw and enriched JSON

### 6.1 `elements_raw.json` (kind `raw_partition_json`), never edited

```
{schema_version: 1,
 partitioner: {unstructured, unstructured_inference|null, strategy, format, params},
 pages: [{page_number, width_pts, height_pts, rotation, layout_width, layout_height}],   // [] for non-PDF unless page_number exists
 elements: [<elements_to_dicts item as returned, including metadata.image_path as returned>]}
```
`params` records the snapshot-derived call parameters (and `render_dpi`). `image_path` is a temp path and appears as returned; the enriched file never repeats it. Secrets cannot be here (the stage reads no secrets).

### 6.2 `elements.json` (kind `elements_enriched`), derived

`{schema_version: 1, pages: [...same as raw], elements: [...]}` with per element: `element_id, order, category (raw "type"), text, page_number, parent_id, category_depth, text_as_html, coordinates (raw dict or null), bbox_pts|null, char_offset|null, modality {text,image,table,formula}, asset_ids [...], formula_candidate {method, signals}|null, uncertain, uncertain_reasons [...], metadata (the raw metadata minus coordinates, text_as_html, image_path, so no field is lost and nothing is duplicated)`. Elements with empty text (Image) remain. `order` is the index in the raw list.

- Non-PDF: `bbox_pts` and `coordinates` are `null`; `char_offset = [start, end]` into `"\n\n".join(element texts)` (elements with empty text get `null`); `formula_candidate` stays `null`; no crops, no PyMuPDF, `provenance` records `format`. my call: the concatenation uses `"\n\n"`. why: it is deterministic from the stored raw texts so T09 can recompute it, and offsets point into text a viewer can rebuild.
- Modality: `image = category in {Image, Picture}`; `table = category == Table`; `formula = category == Formula or formula_candidate`; `text = text.strip() and not (image or table or formula)`. Booleans only; an element can have several (a heuristic formula keeps `text` false).
- `parent_id` and `category_depth` are passed through exactly as Unstructured gave them (null when absent); the plan's Task 1 records how many the paper has.

### 6.3 Formula heuristics and uncertainty (`formula_heuristics_enabled`)

Constants live in `elements.py` with a module docstring and are copied to `docs/limitations.md`. Starting values are the S2 rule (written after reading that partition, so treated as an upper bound; Task 4 re-tunes against the real output and records what changed):

- Candidate categories: `Formula`, `NarrativeText`, `UncategorizedText`, `Text`; needs `bbox_pts`.
- Signals, evaluated in this fixed order and recorded as strings in `formula_candidate.signals`: `native_category` (category is `Formula`); `equation_number` (text ends with `\(\d{1,3}\)` after strip); `math_density` (math symbols, `= + - * / ^ _ < > | ∑ √ − × ≤ ≥ ∈` and similar, over non-space characters, at least 0.07); `math_unicode` (at least 2 characters in the Unicode Math Operators block or Greek block); `short_display_line` (at most 160 characters, at most 4 words of 4 or more letters, left edge at least 0.2 of the page width, horizontally centered within 0.1 of the page width).
- Rule: native `Formula` is a candidate by itself (`method: "native"`). Otherwise an element is a candidate (`method: "heuristic"`) when it has `=` or `math_unicode`, and `short_display_line`, and (`equation_number` or `math_density`).
- Uncertainty: `heuristic_only_formula` for every heuristic candidate; `formula_text_empty` for a native `Formula` with empty text; `formula_text_garbled` when text contains `U+FFFD` or `(cid:`; `bbox_out_of_page`; `image_crop_missing`. `uncertain = bool(uncertain_reasons)`. The count `uncertain` is the number of elements with at least one reason. Thresholds are named constants (no config field; the T06 group has only the on/off switch, per the contract table).
- Disabled switch: only the native `Formula` category is a candidate.

## 7. APIs

- `GET /api/v1/artifacts/{id}`: lookup by row only. Unknown id: 404 `artifact_not_found`. Mime not in `{image/png, image/jpeg, application/json}`: 404 (never served). Path resolved by `safe_path(row.relative_path)` and checked `is_relative_to(storage_root)`; any failure, or a missing file: 410 `artifact_unavailable` (envelope from T01). Success: 200 streaming the file with the stored mime, `X-Content-Type-Options: nosniff`, `Cache-Control: private, max-age=31536000, immutable`, `ETag: "<sha256>"` (my call; why: lets AC7 and a client compare the stored sha256 without an extra route), `Content-Security-Policy: default-src 'none'; sandbox`. No request-derived path exists; the id is a path parameter used only as a key (a value containing `../` is just an unknown id, 404). The original document is not an artifact (D14) and stays on `GET /documents/{id}/file`.
- `GET /api/v1/pipeline-runs/{run_id}/elements?limit=50&offset=0&category=&modality=&page=`: `limit` 1 to 200 (422 above, via FastAPI validation and the existing error envelope); `modality` in `text|image|table|formula` (422 otherwise); `category` exact match; `page` an int. Reads the run's `elements_enriched` artifact. 404 `run_not_found` for an unknown run (existing `existing_run` dependency), 404 `partition_not_run` when the run has no `elements_enriched` row. Response `{items, total, limit, offset, pages}`; `total` is the count after filters; items sorted by `order`; `text` is truncated to 500 characters with `text_truncated`; each item has `assets: [{artifact_id, kind, width_px, height_px, url: "/api/v1/artifacts/{id}"}]`. Text and `text_as_html` are untrusted data and the OpenAPI description says so.
- `GET /api/v1/pipeline-runs/{run_id}/elements/{element_id}`: the enriched element (full text) plus `raw` (the raw dict at the same `order`). 404 `element_not_found` for an unknown id (first match when ids repeat; limitation).
- Both read the JSON file per request. my call: no cache. why: 264 elements parse in milliseconds, and any cache is state to invalidate.
- Registered in `main.py` next to the other routers. No SVG or HTML artifact is ever written or served.

## 8. Errors (AC10)

- my call: add `class StageError(Exception)` beside `TransientStageError` in `pipeline.py`; `run_stage` stores `str(exc)` as the message for `StageError` and `TransientStageError` (code `stage_failed` / `retries_exhausted`), and the generic text for every other exception. why: today the stored message is `"<ExcType> in stage partition"`, which cannot name cause and fix; a stage must be able to hand over text it wrote on purpose, and arbitrary exceptions must still never leak text. A unit test pins both behaviours.
- Detected before the child where possible (cheap and exact): PyMuPDF open of the stored PDF in the parent: corrupt (`pymupdf.FileDataError`) -> "The PDF is corrupt. Upload a valid copy." and `needs_pass` -> "The PDF is password-protected. Remove the password and upload again."; `shutil.which("pdftoppm")` and `shutil.which("tesseract")` for hi_res/ocr strategies -> "poppler-utils is not installed in the worker image; rebuild it with `docker compose build worker`". For DOCX a zip signature check; format not in the dispatch dict -> "Unsupported format '<fmt>'.".
- Detected from the child: unreachable model hub or partial cache -> `TransientStageError("Could not download the layout model ... Check network access and the HF_HOME cache volume")` (retry with backoff, then the final `retries_exhausted` message still carries the text); child killed by signal -> "The partitioner was killed (likely out of memory). Lower `render_dpi` or raise worker memory"; timeout -> "...exceeded PARTITION_TIMEOUT_S...". Any other child exception -> `StageError` with the exception class name and a pointer to the worker log (never extracted text). Exception types (section 2, item 6): `huggingface_hub.errors.LocalEntryNotFoundError` for the hub, `TesseractNotFoundError` for a missing tesseract.
- The run view already shows the stage error with correlation ID and Retry (T07); nothing new in the UI.
- Logs carry `run_id`, `document_id`, `stage`; never extracted text.

## 9. Counts and run view (AC11)

- `StageResult.counts` for `partition`: `{elements, by_category: {name: n}, pages, images, tables, formula_candidates, uncertain}`, computed from the written enriched file (real data, invariant 14): `images` = elements with `modality.image`, `tables` = `modality.table`, `formula_candidates` = `modality.formula`, `pages` = distinct page numbers (0 when none), `uncertain` as 6.3.
- Frontend (T07's `/runs/[id]`): the Elements, Images and Tables metric cards already sum the real counts, so they work as is. Two real defects found while reading `stage-detail.tsx`: the generic counts list renders every value with `{value}` and `by_category` is an object (React throws on object children), and `formula_candidates` and `uncertain` have no label. Change: render nested count objects as a small inline list, human labels for the new keys (Formulas, Uncertain), and for a completed `partition` stage a link "View elements (JSON)" to `/api/v1/pipeline-runs/{id}/elements?limit=50`. `RunStage.counts` type becomes `Record<string, number | Record<string, number>>`. No new route, no `nav.ts` change (the full inspector is T12). `total()` in `run-view.tsx` already ignores non-numbers only by accident; it is narrowed to numeric keys.
- Test stack: a Playwright project on a stack with test stages off, uploading small real documents (TXT, HTML, and the generated PDF) and, in the last task, the paper, at 1440 and 390 widths.

## 10. Fixtures and tests

- `backend/tests/fixtures/` (new directory): `tiny.docx` (heading, paragraph, 2x2 table; generated once with python-docx inside the worker image and committed, a few KB), `tiny.html` (heading, list, table, `<script>` and `<style>`), `tiny.txt` (paragraphs), `transformer_expectations.json`. No PDF is committed. The synthetic PDFs (known rectangle, `/Rotate` 90, CropBox, an embedded image plus table-like block) are generated at test time with PyMuPDF by a helper in `tests/conftest.py`.
- `transformer_expectations.json` is written by the implementer after viewing the downloaded v7 pages (render pages to PNG in the scratchpad, open them, never commit the PNGs): `{source: {arxiv: "1706.03762v7", sha256: <from examples/transformer-paper.sha256>, verified_visually: <date>}, pages: 15, figures: [{id, page}], tables: [{id, page}], equations: [{id, page, label|null, text_hint}]}` (7 display equation lines per S2: attention (1) p4, MultiHead and head_i p5, FFN (2) p5, positional encoding sin and cos p6, learning rate (3) p7; the implementer checks, S2 is a pointer not the truth). After the real run, an `observed` block records which equations were native, heuristic or missed, copied from the run's JSON output, not typed.
- Marks: unit tests need no Unstructured and run on the host. Integration tests with PDF stub, API and DB run on the host too if services are up, otherwise in the worker. Real Unstructured on DOCX/HTML/TXT (no model download) are `integration` and run in the worker image only (the pdf group). Real hi_res on the paper is `slow`, worker image only, `tests/integration/test_partition_paper.py`, writes its measured numbers to `examples/data/spike-results/t08-paper.json`; docs quote that file.
- AC to test map is in the plan.

## 11. Documentation changes

`docs/decisions.md` (dispatch, extra, my-calls above), `docs/limitations.md` (heuristic constants and measured misses, DOCX/HTML images, `fast` strategy unverified, duplicate element ids, PyMuPDF AGPL note carried from S9), `docs/spike.md` S12 (measured items from section 2 and the real run, with command and verdict), `docs/architecture.md` (stage contract additions: `ctx.write`, `StageError`, phase events, final path, counts keys; artifacts routes), `README` only if it lists supported formats or native deps.

## 12. Risks

- Spawn from a billiard child may not work: Task 1 decides, fallback is a plain subprocess, both keep the same pure functions.
- Heuristics are tuned on one paper: stated in limitations; the probability of overfitting is the reason for the fixed constants and the `uncertain` flag.
- A hi_res partition near the 1.5 GiB `max-memory-per-child` is not an issue (the grandchild is outside it), but two concurrent partitions need about 4.5 GiB; documented with the measured RSS.
