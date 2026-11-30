# T09 design: configurable chunking, classification and context assembly

Card (verbatim, source of truth): "Implement all chunking strategies required by the specification: Title-based chunking; Element-count-based chunking; Token-count-based chunking; Recursive character chunking; Basic character chunking. Expose strategy selection and strategy-specific parameters through the UI. Preserve source element relationships, original content, page numbers, coordinates, titles, and citation metadata across all strategies. Associate relevant images, tables, diagrams, and equations with their logical text context. Ensure no visual or mathematical content is silently discarded during chunking."

Ticket: `docs/tickets/T09-chunking-context-assembly.md` (AC1..AC12). Spec: RAG_STUDIO_SPEC.md section 3 (chunking, persistence, conditional summarization) and section 16. Depends on T08 (v0.8.0). No questions were asked; every open point below is "my call: ... why: ...".

## 1. What is built

Two stages, `chunk` and `classify`, in `STAGES`; one pure function `build_chunks` they and `POST /chunk-preview` all call; the `chunks` table (migration `0007_chunks`); a chunking step in the run wizard with a live preview. Out of scope: search-text summaries (T10), embeddings and Chroma (T11), Chunk Inspector (T12), partition changes (T08), config fields (T06 owns them, this ticket only reads them).

## 2. Inputs and where the code lives

- Input is the run's own `elements_enriched` artifact (T08 `elements.json`) plus the run's `image`, `table_image`, `formula_crop` artifact rows (id, kind, sha256). Elements are dicts; there is no second element model.
- `backend/app/ingestion/chunk.py`: pydantic `SourceRef`, `ChunkDraft`; pure functions `section_paths`, the four strategy functions in the dict `STRATEGIES = {"title", "basic", "count", "recursive"}` (count handles both units), `build_chunks`, `classify_chunk`, `coverage`; the two stage functions at the bottom. No factory, registry class or base class: a dict of functions.
- `backend/app/api/chunk_preview.py`: the route, calls `build_chunks` and `classify_chunk`.
- my call: `unstructured==0.27.38` (no extras) and `langchain-text-splitters==1.2.0` move into the main dependencies; the `pdf` group keeps `unstructured[pdf,docx]`. why: the preview must run the same function as the stage, the API image has no result backend to ask the worker (Celery `backend=None`), and measured in the worker image the base import `unstructured.chunking.title` loads only pandas, numpy and lxml (no torch, cv2, onnx, magic). The AGENTS rule "pdf group is container-only" is about hi_res models, which stay worker-only. Task 1 re-verifies by building the API image and records the decision. Fallback if the API image cannot import it: none that is simple; stop and report.
- my call: tokenizers are pre-warmed for both T06 names (`cl100k_base`, `o200k_base`) in both image targets. why: the Dockerfile warms only `o200k_base`, T06 offers both, and tiktoken downloads on first use.

## 3. Element roles (one rule, applied before any strategy)

Each enriched element falls in exactly one role, in this order:

1. `table` (`modality.table`): becomes a standalone chunk, never split, never merged, and ends the current text segment. `table_html` = element `text_as_html`; its `table_image` artifact is in `asset_refs` (role `own`).
2. `visual` (`modality.image`, or any element with no usable text but with assets, e.g. a `Formula` whose text is empty and whose crop exists): attached to a text chunk or standalone (section 6). Diagrams are `Image` elements in Unstructured; there is no separate diagram category, so figures and diagrams follow one path.
3. `empty` (no non-whitespace text, no assets): a skipped chunk (section 8).
4. `text flow`: everything else, including formula candidates that have text (`modality.formula` true, category `NarrativeText` or `Formula`). A flowing formula keeps its `formula_crop` as an `own` asset of whichever chunk contains it, so text and crop travel together.

my call: only tables break a text segment; images do not. why: the ticket also flushes at visuals, but a figure sits between two paragraphs of one section and cutting the text there would split the very context the figure is being attached to. Tables are chunks of their own, so they are a real boundary (matches native `isolate_table` behaviour, spike S3: tables atomic 4/4).

my call: tables and images are removed before calling Unstructured's chunkers (each text segment is chunked on its own). why: confirmed in the worker image that an empty `Image` stays in `orig_elements` (it would leak into text chunks), and native table handling returns `TableChunk` for oversize tables (S3), which would split an atomic asset. One rule for all five strategies is simpler than per-strategy table logic.

## 4. The five strategies

All take `(segment: list[dict], params: dict) -> list[ChunkDraft]` with `original_text` and `source_elements` set; `build_chunks` completes the rest. Parameters come from the snapshot (`effective["chunking"]`), never literals.

| T06 strategy | Implementation | Parameters used |
|---|---|---|
| `title` | `chunk_by_title(elements, max_characters, new_after_n_chars, combine_text_under_n_chars, multipage_sections, include_orig_elements=True, overlap)` | all passed explicitly (`combine_text_under_n_chars` default would be `max_characters`) |
| `basic` | `chunk_elements(elements, max_characters, new_after_n_chars, overlap, include_orig_elements=True)` | |
| `count`, unit `element` | windows of `target_count` consecutive flow elements, step `target_count - overlap`; text is `"\n\n".join` of element texts | `target_count`, `overlap` |
| `count`, unit `token` | explicit tiktoken windows over the segment text stream | `target_count`, `overlap`, `tokenizer` |
| `recursive` | `RecursiveCharacterTextSplitter(chunk_size, chunk_overlap, separators, keep_separator, add_start_index=True)` over the segment stream | all four |

- Native input: enriched dicts become Unstructured elements with `elements_from_dicts` (`type`, `element_id`, `text`, metadata `page_number`, `category_depth`, `parent_id`). Task 1 confirms the field coverage. Outputs are read from `metadata.orig_elements` (objects in memory, so no base64 decoding).
- my call: the count strategy is explicit code in both units; the native `max_tokens` mode is not used. why: spec section 16 defines count-based as an explicit count; the native token mode mixes overlap units (tokens for split text, characters for `overlap_all`, spike S3), and T06 gives title/basic no token fields, so nothing would ever call it. Recorded in `docs/decisions.md`.
- Token windows: encode the stream once, `decode_with_offsets` gives each token's character start, so a window is the exact slice `stream[offset[a]:offset[b]]` (no decode round trip, so no replacement characters at token boundaries). Windows advance by `target_count - overlap` and stop at the first window that reaches the end.
- Recursive: the splitter's `start_index` is trusted only after `stream[start:start+len(text)] == text`; otherwise `stream.find(text, cursor)` with the cursor at the previous start plus one; a chunk that still cannot be placed gets `offsets_verified=false` and null offsets (AC3 fallback). Spike S3 measured 12/12 exact in character mode.
- Title overlap: spike S3 shows `overlap` applies to mid-text splits of oversized elements only (we never pass `overlap_all`). The UI label stays T06's "Overlap when splitting mid-text".

## 5. Provenance kept by every strategy

One shared mapping turns "this chunk text is this slice of this stream" into references; native chunkers use `orig_elements` instead.

- `source_elements`: ordered `[{element_id, char_start, char_end, split_index, offsets_verified, doc_char_start, doc_char_end}]`. Whole elements have `0..len(text)`; a split element has the slice offsets into the element text and an increasing `split_index`; atomic elements (tables, attached visuals) have null offsets. `doc_char_start/end` = the element's T08 `char_offset[0]` plus the slice offset for DOCX, HTML and TXT, null for PDF. my call: these two fields. why: the card names citation metadata and non-PDF citations have no coordinates (D23), so the document offset is their only locator; it costs two numbers per element.
- Native chunks: one `orig_elements` entry whose text differs from the chunk text is a split: the chunk text is searched in that element's text from a per-element cursor (`offsets_verified=false` when not found); several entries means whole elements and the text must equal their `"\n\n"` join.
- `pages`: sorted distinct `page_number` of source elements (including attached visuals); `page_start` and `page_end` are its min and max; null or empty for formats without pages.
- `bboxes`: `[{element_id, page, bbox_pts}]` copied from the enriched elements (points, same coordinate system as T08). my call: `element_id` added to the ticket's `{page, bbox_pts}`. why: T12 and T15 highlight the element a citation points at, not the union of the chunk; page sizes stay in `elements.json` (`pages`), so T12 derives page fractions.
- `section_path` and `section_title`: one pass over the elements keeps a stack of `Title` elements by `category_depth` (missing depth is 0). `section_path` is the stack at the chunk's first source element, `section_title` its last entry. Known limit: on the paper `category_depth` is absent (T08 notes), so every `Title` has depth 0 and the path has one entry; no numbering heuristics are added.
- Titles, original text and ids are never rewritten: `original_text` is the stream slice or the native chunk text. `content_hash = sha256(original_text + "\x1f" + table_html + "\x1f" + sorted asset sha256s joined by ",")`.
- Citation metadata in a chunk = `document_version_id`, `run_id`, element ids with offsets, pages, `bboxes`, section path, plus the immutable `elements.json` of the same run; nothing else is needed by T12, T15.

## 6. Visual association

Policy comes from T06 `visual_association.policy`. my call: use T06's values `section_proximity` (default) and `none`, not the ticket's names `caption_then_nearest_in_section` and `standalone`. why: the contracts table says T06 owns config names and wins over ticket text; `section_proximity` is implemented as the ticket's ordered rules, `none` as "always standalone".

For each visual, in element order, `section_proximity` tries:

1. `caption`: the nearest neighbour in element order that is a caption (category `Caption`/`FigureCaption`, or text matching `^(Figure|Fig\.|Table)\s*\d+`), skipping other visuals, on the same page when pages exist. The visual joins the text chunk that contains that caption element. (The paper has captions typed `FigureCaption` and `NarrativeText`, T08 notes; both match.)
2. `nearest_same_page`: among text chunks of the same section (innermost `Title` element) with source elements on the visual's page, the smallest vertical gap between `bbox_pts` boxes (0 when they overlap); ties go to the lower ordinal.
3. `nearest_in_section`: same section, smallest element-order distance (also the only rule for formats without boxes or pages, so non-PDF falls back to adjacency, D23).
4. `standalone`: no text chunk in the section; the visual becomes its own chunk.

A visual is attached to exactly one chunk, found by construction (one pass, one decision per visual). An attached visual is added to that chunk's `source_elements` (null offsets, so AC2 holds) and its artifacts to `asset_refs` (`role: attached`). No page-level image is ever attached to all chunks. `association` is a list with one entry per visual or table in the chunk: `{element_id, method, policy, anchor_element_ids, reason}` where `method` is `caption | nearest_same_page | nearest_in_section | standalone | table_standalone`. A table chunk records the same caption search with `method: table_standalone`, so a table has its context named (caption element id) while staying atomic.

## 7. "Nothing silently dropped"

`coverage(elements, drafts)` is the guard: `dropped` = ids of elements with non-empty text, tables and visuals that are in no chunk's `source_elements`, plus asset artifact ids (images, table images, formula crops) in no chunk's `asset_refs`. It is computed from input versus output, not counted along the way. The stage raises `StageError` naming the number when `dropped` is not empty (a violation means a bug, not a state to tolerate); the preview returns the true number. Stage counts record `visual_elements: {total, associated, standalone, dropped}` and `tables`, `empty_elements`.

## 8. Persistence

`chunks` columns as in the ticket plus: `status` in `chunked | classified | skipped` (my call: `chunked` is the state between the two stages; the ticket lists only the last two). `UNIQUE(run_id, ordinal)`, indexes on `run_id` and `document_version_id`, FKs `ondelete CASCADE`. Triggers: `chunks_no_replace` (like artifacts) and `chunks_original_immutable` aborting an `UPDATE` of any original column (text, section, pages, source_elements, asset_refs, table_html, bboxes, association, content_hash, ordinal); `classify` may update only `modalities`, `summarization_required`, `classification`, `status`. DELETE stays allowed (rerun, cascade). why: invariant 6, and `modalities` NULL must be fillable.

- Ordinals: drafts sorted by the `order` of their first source element (stable), then numbered from 0.
- `chunking_params_hash = canonical_hash({"chunking", "visual_association", "partition": sha256 of the run's elements_enriched artifact})`. Chunk `id = uuid5(NAMESPACE_URL, f"{run_id}|{params_hash}|{ordinal}|{content_hash}")` (run-scoped, D21; same pattern as `artifact_id`). Retry of one run gives identical ids and hashes; another strategy gives other ids; a second run of the same version has its own run id so no primary key clash.
- The `chunk` stage reads artifacts, runs `build_chunks` (pure), then one `ctx.write` that deletes this run's rows and inserts all chunks. my call: one transaction, not batches. why: it is atomic (an interrupted stage leaves either the old rows or the new ones), and a few thousand small JSON rows insert in milliseconds, so no writer is held long; the ticket's "batch" wording is about short transactions, which this is.
- Empty chunk: no non-whitespace text and no assets. Every `empty` element becomes its own chunk (`status skipped`, `skip_reason empty`, `modalities []`, `summarization_required false`), counted in `counts.skipped` and listed in the preview with its element id. A native or windowed chunk that comes out empty is treated the same.
- Stage `counts`: `strategy`, `effective_params` (the full `chunking` group plus `visual_association.policy`; for title this includes `max_characters`, `new_after_n_chars`, `combine_text_under_n_chars`, `multipage_sections`, `include_orig_elements: true` as sent to the library, AC1), `tokenizer` (count/token only), `library_versions` {`unstructured`, `langchain-text-splitters`, `tiktoken`}, `chunks`, `skipped`, `tables`, `empty_elements`, `visual_elements`, `association_methods` {method: n}. `artifact_refs` holds one reference to the input `elements_enriched` artifact (sha256) so the partition behind the chunks is named. The snapshot already holds the config; nothing else is stored.

## 9. Classification

`classify_chunk(source_element_ids, asset_kinds, skipped, elements_by_id) -> (modalities, summarization_required, classification)`, pure, no model call, no regex on text (invariant 7). Modalities (ordered `text, image, table, formula`): `text` when any source element has `modality.text`, `image` for `modality.image` elements or `image` assets, `table` for `modality.table` or `table_image`, `formula` for `modality.formula` or `formula_crop`. `summarization_required` = any modality other than `text`; skipped chunks get `[]` and false. `classification = {modalities, triggers: [{element_id | artifact_id, modality}], uncertain}` with `uncertain` true when any source element is uncertain (T08 flag) or an image element has no asset. The `classify` stage loads the chunk rows and `elements.json`, calls the function, updates the four allowed columns in one write, and counts `classified`, `skipped`, `summarization_required`, `text_only`, `by_modality`, `uncertain`. It is idempotent (same values on retry). The preview calls the same function on drafts for `modality_counts` and per-chunk `modalities`. The key regression: a `CompositeElement`-typed text chunk containing a formula element is `["text","formula"]` and requires summarization.

Test-stage stacks (`RAG_TEST_STAGES`) get a fake `classify` next to the fake `chunk`, so their stage lists stay coherent.

## 10. POST /chunk-preview

Body: `{document_version_id, config_version_id?, chunking?, visual_association?, limit?, offset?}` (`limit` 1..100, default 20). The effective config is the config version's (or the schema defaults without one) overlaid with `chunking` and `visual_association` and run through `check_config`, so invalid input gives the same 422 with field paths T06 gives (AC10, for example overlap above size). The partition used is the newest `elements_enriched` artifact of that document version whose run snapshot has the same `partition_inputs` hash as the effective config (`partition` group plus the three crop and formula fields of `visual_association`; defined once in `partition.py`, used by both). None: 409 `partition_required`, `details {document_version_id, partition_config_hash}`, message "Preview available after the first run partitions this document with these partition settings" (D16). Unknown version: 404. The route is a plain `def` (threadpool), reads, calls `build_chunks`, writes nothing, calls no AI.

Response as in the ticket (`strategy`, `effective_params`, `tokenizer`, `library_versions`, `chunk_count`, `distribution`, `modality_counts`, `visual_elements`, `chunks`, `total`, `limit`, `offset`). Details: `distribution.unit` is `tokens` for count/token and `characters` otherwise, 10 equal-width histogram bins over non-skipped chunks; per chunk `tokens` is filled only for count/token; `chunk_count` counts all chunks including skipped (it equals the stage's `chunks` count: parity test); each asset ref carries `url: /api/v1/artifacts/{id}`; `preview` is the first 300 characters. Untrusted text is returned as plain strings and `table_html` unsanitised (the UI sanitises with the existing `sanitize-html`).

my call: no separate preview timeout. why: a `def` route runs in a thread that cannot be cancelled safely; the input size is bounded by the T04 upload limits and `elements.json`. Recorded in `docs/limitations.md` (the ticket asks for a deployment timeout; this is a known deviation).

## 11. Wizard

- Backend seam first: `POST /documents/{id}/ingest` and `POST /snapshots/preview` accept optional `overrides`, only the groups `chunking` and `visual_association` (422 for any other key), passed through `launch_run` / `create_run` to `build_snapshot`, which already validates and hashes them. my call. why: the wizard picks a config version (immutable) and today cannot change chunking at all; overrides land in the frozen snapshot (invariants 3, 4), cost four lines, and avoid saving a config version per experiment. Without overrides behaviour is unchanged.
- UI: a "Chunking" fieldset in the run setup form (new `chunking-fields.tsx`): strategy select, then only the fields `visibleFields` returns for that strategy (the same function the Configuration page uses; `Control` is exported from `config-form.tsx` instead of copied), starting from `schema.chunking_defaults[strategy]` on a switch. Edited values are sent as `overrides.chunking` to the snapshot preview, the chunk preview and the launch.
- Preview panel (new `chunk-preview.tsx`, beside the snapshot panel; a third tab on small screens through the existing `SplitPane`): debounced like the snapshot preview (400 ms, existing pattern); shows count and skipped, a histogram drawn as plain SVG bars with a `<table>` text alternative, modality badges, the first page of chunks (page, section, chars or tokens, modalities, association method per visual, a table chunk's sanitised HTML), "Show more" using `offset`, and the true `dropped` value (a non-zero value renders as an error). States: skeleton, 409 empty state with the D16 message and the next action (launch the run or wait for the auto-ingest partition), 422 field messages next to the fields, error with correlation id and retry. At 390 px the histogram table and chunk list wrap; no horizontal page overflow; focus rings and a live-region announcement of the count.
- Run view: the existing stage detail already renders counts; Task 7 checks that nested count objects (`effective_params`, `visual_elements`) render as text and fixes it if not.

## 12. Tests

Unit (host, no network): mandatory parametrised "every strategy preserves source references and visual assets" over `title, basic, count/element, count/token, recursive` on one canned element list that has a figure with caption, a table, a formula with text, a formula with empty text and crop, an empty element and a split-forcing long paragraph; section paths; association order (caption, same page, section, standalone, `none`); offsets and the unverified fallback; ids and content hash; empty chunks; classification including the text-plus-formula regression; model round trip. The token tests use a byte-level offline `tiktoken.Encoding` patched in for `get_encoding`; the real encodings are checked once in a worker integration test (offline load of both names). Integration (worker image, file-backed SQLite, canned T08 run through the existing `run_stage` fixture): `chunk` then `classify` through the runner, idempotent rerun and a stage interrupted mid-write, preview parity and no writes, 404, 409, 422. Slow, real paper in the worker: Figures 1 and 2, four tables, equations. E2E: `frontend/e2e/stack-partition/chunk-preview.spec.ts` (my call: this folder, because the existing `stack-partition` projects already provide a real partition and both viewports; the ticket named `e2e/chunk-preview.spec.ts`).

## 13. Risks and limitations to write down

Flat section path when `category_depth` is missing; a caption typed `NarrativeText` far from its figure falls through to proximity; a figure with no text in its section becomes a standalone chunk; formula heuristics are T08's; attached visuals do not change `original_text`, so a figure's own alt or OCR text lives only in `elements.json`; preview needs a matching partition (D16) and has no timeout; token counts for non-count strategies are not shown in the preview.
