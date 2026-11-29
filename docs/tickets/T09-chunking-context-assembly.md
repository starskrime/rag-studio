# T09 — Configurable chunking, classification and context assembly

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T08 (T07, T06 transitively)

## Objective
Turn the partition artifacts into canonical original chunks with four selectable strategies, associate every figure, table and equation with a logical text context without dropping any visual, persist chunks with stable IDs and full provenance, classify each chunk's modality from its original elements and assets, and let users preview the result and its size distribution before launching a run.

## Context
Spec §3 (chunk_by_title defaults, association of figures, captions, tables, equations; tables may be standalone; no all-page images; association method recorded; original chunk persistence; classification inspects original elements, not the `CompositeElement` category; empty chunks skipped with reasons), §16 (four strategies, controls, count unit, tokenizer verification, offsets, atomic assets, preview and distribution, recorded parameters), §6 (`chunks` columns), §20 (`POST /chunk-preview`, mandatory test "all chunk strategies preserve source references and visual assets"). T08 delivers `elements.json` (enriched elements, modality flags, assets). T06 delivers the `chunking` and `visual_association` groups. T10 consumes `chunks.summarization_required`. T11 consumes chunk IDs.

## Scope
- `ingestion/chunk.py`: one pure function per strategy plus the shared visual association and section-path code, registered as stages `chunk` and `classify`.
- `chunks` table and migration; deterministic UUID5 IDs; content hash.
- `POST /chunk-preview` and the preview panel inside the T07 run setup wizard (strategy fields come from T06's `ConfigEditor`; this ticket adds the preview, histogram and chunk list).
- Documentation of association policy and limitations.

## Out of scope
Partitioning and asset extraction (T08). AI search-text generation and prompts (T10). Wizard shell, runs, snapshots (T07, T06). Chunk Inspector UI (T12). Embeddings, Documents and Chroma (T11). Config schema fields (T06 owns them; this ticket reads them).

## Dependencies
T08 (enriched elements, artifacts, element IDs), T07 (stage registry and events, wizard), T06 (config versions, `index_variant_key`). Libraries: `unstructured.chunking.title.chunk_by_title`, `unstructured.chunking.basic.chunk_elements`, `langchain-text-splitters` 1.2.0 `RecursiveCharacterTextSplitter`, `tiktoken` 0.14.0 (add explicitly), unstructured element deserialisation helpers.

## Technical implementation guidance
### Libraries & native APIs
- `chunk_by_title(elements, max_characters=4000, new_after_n_chars=3000, combine_text_under_n_chars=0, multipage_sections=True, include_orig_elements=True, overlap=..., overlap_all=...)` with every value from the snapshot, not literals. Always pass `combine_text_under_n_chars` explicitly (the library default is `max_characters`).
- `chunk_elements(elements, max_characters, new_after_n_chars, overlap, include_orig_elements=True)` for the basic strategy.
- Token mode exists natively in 0.27.38 (`max_tokens`, `new_after_n_tokens`, `tokenizer="cl100k_base"` or a model name; `tokenizer` required; mutually exclusive with `max_characters`) but is undocumented on the docs site.
- `RecursiveCharacterTextSplitter(chunk_size, chunk_overlap, separators, keep_separator, add_start_index=True)`; token sizing via `RecursiveCharacterTextSplitter.from_tiktoken_encoder(encoding_name="o200k_base", ...)`.
- `tiktoken.get_encoding(name)` explicitly; do not use `encoding_for_model` (gpt-6 models are unmapped).
- Decoding originals from a chunk: `metadata.orig_elements` via `elements_from_base64_gzipped_json`.
- Files: `backend/app/ingestion/chunk.py`, `backend/app/api/chunk_preview.py`. Plain functions; draft chunks are Pydantic models.
### Constraints
- Strategy functions are pure: `(elements, params) -> list[ChunkDraft]`. The stage and the preview call the same function, so the preview equals what a run would produce.
- Original text is never rewritten. A split chunk's text equals a slice of the source text, with offsets recorded.
- Visual and table elements are atomic: never split, never duplicated across chunks, never dropped. Tables are standalone chunks (`isolate_table` default; oversized tables become `TableChunk`).
- No whole-page images are attached to every chunk.
- Classification reads elements and assets only. No LLM call, no regex on text to guess modality except the T08 formula flags.
- Chunk and classify are separate stages: `chunk` writes `modalities=NULL`, `classify` fills them.
### Data contracts
`chunks(id, run_id FK, document_version_id FK, ordinal, strategy, section_title, section_path JSON, original_text, pages JSON, page_start, page_end, source_elements JSON, asset_refs JSON, table_html, bboxes JSON, association JSON, content_hash, modalities JSON NULL, summarization_required BOOL NULL, classification JSON NULL, status, skip_reason, created_at)`; `UNIQUE(run_id, ordinal)`; indexes on `(run_id)`, `(document_version_id)`.
- `id = uuid5(NS, f"{run_id}|{chunking_params_hash}|{ordinal}|{content_hash}")` (the run identifies the document version), so a retry of the same run reproduces identical IDs, and two runs of the same version (identical chunk settings but different search-text prompts in T17's matrix) never collide on the primary key. The chunk ID is also the Chroma record ID (T11), unique per variant because a variant holds each document version once. `chunking_params_hash` hashes the `chunking` and `visual_association` groups and the partition artifact hash.
- `source_elements`: ordered `[{element_id, char_start, char_end, split_index}]` (offsets into the element text; `null` offsets for atomic elements). `asset_refs`: `[{artifact_id, kind: image|table_image|formula_crop, element_id, role}]`. `bboxes`: `[{page, bbox_pts}]` copied from enriched elements. `association`: `{method, policy, source_element_ids, reason}` for every attached visual.
- `content_hash = sha256(original_text + "\x1f" + table_html + "\x1f" + sorted asset sha256s)`.
- `classification`: `{modalities, triggers:[{element_id|artifact_id, modality}], uncertain}`; `status` in `classified`, `skipped`; `skip_reason` = `empty` for chunks with no non-whitespace text and no assets.
- `POST /chunk-preview` body `{document_version_id, config_version_id? | chunking?: {...}, visual_association?: {...}, limit?, offset?}` returns 200 `{strategy, effective_params, tokenizer, library_versions, chunk_count, distribution:{unit, min, max, mean, median, histogram:[{from,to,count}]}, modality_counts, visual_elements:{total, associated, standalone, dropped}, chunks:[{ordinal, preview, chars, tokens|null, pages, section_path, modalities, source_element_ids, asset_refs, association}], total, limit, offset}`. `dropped` must be 0 (the endpoint computes it from input versus output element IDs). 404 for an unknown version, 409 `partition_required` (T01 envelope, `details:{document_version_id, partition_config_hash}`) when no completed partition artifact exists for the version with the same partition config hash, 422 for invalid params. Preview writes nothing and calls no AI.
- No "partition only" run mode (plan D16): every upload auto-ingests with the `default` profile (T07), whose `partition` stage runs first and needs no OpenAI key, so a partition for the default partition settings exists shortly after upload, even when a later stage fails. The preview uses the newest completed partition artifact of that version with a matching partition config hash. Previewing a changed partition config is not supported before a run with that config has partitioned; the 409 message says so and the wizard shows "Preview available after the first run partitions this document with these partition settings".
### Persistence
Chunk rows are written in one short transaction per batch after the pure function returns. Rerun of a failed `chunk` stage deletes rows of that run and inserts again (idempotent by deterministic IDs). The preview is computed on request, nothing is persisted. Record strategy, effective parameters, tokenizer name, and `unstructured`, `langchain-text-splitters`, `tiktoken` versions in the stage result (`stage_executions.counts` and `artifact_refs`) and snapshot reference.
### Configuration options
From T06 `chunking` (title: max_characters 4000, new_after_n_chars 3000, combine_text_under_n_chars 0, multipage_sections true, overlap; count: `count_unit` element|token, `target_count`, `overlap` in the same unit, `tokenizer`; recursive: chunk_size, chunk_overlap, separators, keep_separator; basic: max_characters, new_after_n_chars, overlap) and `visual_association` (`policy`: `caption_then_nearest_in_section` default or `standalone`).
### Edge cases
- Section reconstruction: walk elements in order, maintain a stack from `Title` elements using `category_depth` (fall back to depth 0). `section_path` is the stack at the chunk's first text element, and the visual inherits the section of its anchor.
- Association (default policy), applied in order: (1) a `Caption` element, or an element whose text begins with `Figure N`/`Table N`, adjacent in order and on the same page: attach the visual to the chunk containing that caption; (2) otherwise the nearest text chunk in the same section on the same page by vertical distance from `bbox_pts`; (3) otherwise the nearest in the same section; (4) otherwise a standalone visual chunk. Record the method and IDs. Never attach to more than one chunk.
- Formula candidates stay in the text flow (text and formula crop together). A chunk containing a formula element is formula-modal even though its category is `CompositeElement`.
- Images have empty text and may be dropped by the native chunkers: remove visual elements from the text flow before calling the chunker, then attach them with the policy; confirm in Research.
- Count-based, element unit: group N consecutive text-flow elements, overlap repeats the last K elements; a table or visual breaks the group. Token unit: use the native token chunker only if its overlap semantics match "overlap in tokens" (Research); otherwise explicit windows over the section text stream using tiktoken, mapping character spans back to elements.
- Recursive: build a text stream per section (join text-flow elements with a separator, keep per-element spans), run the splitter, map `start_index` back to element IDs. `add_start_index` is approximate with overlap or whitespace stripping: verify `stream[start:start+len]` equals the chunk text and otherwise search from the cursor; record `offsets_verified` in `association`/source data. Flush the stream at tables and visuals.
- Empty or whitespace-only chunk: `status=skipped`, `skip_reason=empty`; counted, listed, never silently removed.
- Page-spanning text: `pages` lists all pages; `page_start`/`page_end` derive from them.
- Non-PDF sources (D23): elements have no bounding boxes and may have no `page_number`; `pages`/`page_start`/`page_end` and `bboxes` are null or empty, "same page" association falls back to adjacency in element order, and `source_elements` offsets (char_start/char_end) are the provenance.
### Research first
- Does `chunk_by_title` retain an empty-text `Image` element in `orig_elements` or drop it? Test with a real element from T08 output.
- Does the native token chunker (`max_tokens`, `new_after_n_tokens`, `tokenizer`) measure `overlap` in tokens or characters? Read source and test. Choose native versus explicit tiktoken windows based on the result, and record it in `docs/decisions.md`. Verify the chosen tokenizer name works offline (tiktoken downloads encodings on first use; pre-seed `TIKTOKEN_CACHE_DIR` in the worker image).
- How do elements round-trip from enriched JSON back to Unstructured objects (`elements_from_dicts` or equivalent)? Confirm field coverage (`category_depth`, `parent_id`).
- Confirm `RecursiveCharacterTextSplitter` default separators and `add_start_index` accuracy on this paper.
- Check whether `chunk_by_title(overlap=...)` applies only to oversized-element splits (research) and decide the UI label ("overlap where supported").
### Security & reliability
Document text is untrusted; the preview API returns plain strings and `table_html` as untrusted (UI sanitises). Preview has a size cap (max chunks returned per page 100, 422 above). No raw document text in logs. Preview computation runs in a threadpool (`def` route), bounded by a deployment timeout, so a huge document cannot block the event loop.

## Acceptance criteria
- AC1. Given the title strategy with defaults, when the `chunk` stage runs on the paper, then `stage_executions.counts` and `chunks` record `max_characters=4000`, `new_after_n_chars=3000`, `combine_text_under_n_chars=0`, `multipage_sections=true`, `include_orig_elements=true`, and the Unstructured version.
- AC2. Given each strategy variant (title, count with element unit, count with token unit, recursive, basic) on the same partition, then every non-empty text element's ID appears in at least one chunk's `source_elements`, and every visual element ID appears in exactly one chunk's `asset_refs` or `source_elements` (`dropped == 0`).
- AC3. Given a split text element (recursive or oversize), then each part records `char_start`/`char_end`, and `source_text[start:end]` equals the chunk text slice (or `offsets_verified=false` is stored).
- AC4. Given the paper, then Figure 1 and Figure 2 images are each attached to exactly one chunk whose `association.method` is recorded, the chunk contains the matching caption text when a caption exists, and no chunk carries every image of a page.
- AC5. Given each Table, then it appears as a standalone chunk with `table_html` equal to the element's `text_as_html` and a table image asset ref.
- AC6. Given a text chunk whose source elements include a formula-flagged element, when `classify` runs, then `modalities` includes `formula`, `summarization_required=true`, and `classification.triggers` names the element. Given a plain text chunk, then `modalities=["text"]` and `summarization_required=false`.
- AC7. Given an empty chunk, then it is stored with `status=skipped`, `skip_reason=empty`, and counted in the stage result.
- AC8. Given the same version and parameters, when `chunk` runs twice (retry), then chunk IDs and content hashes are identical and no duplicate rows exist. A different strategy on the same version yields different IDs, and a second run with identical settings on the same version inserts its own rows without a primary-key error.
- AC9. Given `POST /chunk-preview` with the recursive strategy, then 200 returns `chunk_count`, the histogram, `visual_elements.dropped == 0`, and the same chunk count the stage later produces for that config. No row is written to `chunks` and no AI call is made.
- AC10. Given a version with no completed partition, then preview returns 409 `partition_required`; invalid overlap returns 422 with field paths.
- AC11. Given the wizard (UI), when the user switches strategy, then only that strategy's fields are shown (from T06), the preview refreshes after a debounce showing count, histogram (with a text-alternative table), modality badges, page and section, and association per visual; with no matching partition it shows the D16 empty state (wait for the auto-ingest partition, or launch the run without a preview). It works at 390 px without horizontal page overflow.
- AC12. Given original chunks and a serialise-then-load round trip of `source_elements`, `asset_refs`, `bboxes`, `association`, then all values are equal.

## Testing requirements
- Unit (no network, canned elements): each strategy preserves source refs and visual assets (mandatory §20 test, parametrised over strategies; guards invariant 6); section-path reconstruction; association order (caption, nearest, standalone) with fixtures for figure, table and equation; offset verification and the fallback; deterministic UUID5 and content hash; empty-chunk handling; classification of a text-plus-formula chunk (the key regression against `CompositeElement` category); serialisation round trip.
- Integration (file-backed SQLite): `chunk` then `classify` stages through the runner with canned T08 artifacts; idempotent rerun; preview parity with stage output; preview 409 and 422; no writes from preview.
- Slow or manual with the real paper after T08 output exists: association spot checks for Figures 1 and 2 and the main equation, results recorded under `docs/` only from real runs.
- Frontend E2E (`frontend/e2e/chunk-preview.spec.ts`): switch strategies, see preview update, empty state, at 1440 and 390.
- Failure recovery: interrupt the chunk stage mid-write and retry; rows end consistent.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- The association policy, its order and known failure modes are in `docs/limitations.md`; the native versus explicit token decision is in `docs/decisions.md`.
- The `chunk` and `classify` stages are registered in `STAGES`, and the preview shares the strategy function.
- Chunk rows contain everything T10, T11, T12 and T15 need (no later ticket must alter the schema for provenance).

## Verification steps
```bash
cd backend && uv run ruff check . && uv run ruff format --check .
uv run pytest tests/unit -k "chunk or classify or association" -q && uv run pytest tests/integration -k "chunk or preview" -q
curl -s -X POST localhost:8000/api/v1/chunk-preview -H 'content-type: application/json' \
  -d '{"document_version_id":"<dv>","chunking":{"strategy":"recursive","chunk_size":1500,"chunk_overlap":150,"separators":["\n\n","\n"," ",""],"keep_separator":true},"limit":5}' \
  | jq '.chunk_count,.distribution,.visual_elements,.chunks[0].source_element_ids'
curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/api/v1/chunk-preview -H 'content-type: application/json' \
  -d '{"document_version_id":"<dv>","chunking":{"strategy":"recursive","chunk_size":100,"chunk_overlap":500}}'      # 422
sqlite3 <db> "select strategy,count(*),sum(summarization_required),sum(status='skipped') from chunks where run_id='<run>' group by 1;"
sqlite3 <db> "select count(*) from chunks where run_id='<run>' and id in (select id from chunks group by id having count(*)>1);"   # 0
cd ../frontend && npx tsc --noEmit && npm run lint && npx playwright test e2e/chunk-preview.spec.ts
```
UI path: Documents, Reprocess, wizard step Chunking, pick Title, read the preview count and histogram, switch to Count (token unit) and Recursive, compare counts, open a chunk with a figure and confirm its caption and association method, launch the run, then confirm the same chunk count in the run result.
