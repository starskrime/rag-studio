# Backend library research (as of 2026-11-29)

Versions come from the PyPI JSON API (`https://pypi.org/pypi/<pkg>/json`). API signatures come from primary-repo source at the cited tag or branch. Items marked UNVERIFIED could not be confirmed from an official source.

---

## 1. unstructured (open source)

**Version:** 0.27.38 (2026-11-24). `requires-python >=3.11,<3.14`, so Python 3.14 is NOT supported. Apache-2.0. Sources: https://pypi.org/project/unstructured/ , https://raw.githubusercontent.com/Unstructured-IO/unstructured/0.27.38/pyproject.toml
Companion `unstructured-inference` 1.6.18 (`>=3.11,<3.14`): https://pypi.org/project/unstructured-inference/

**Install:** `uv add "unstructured[pdf]"`. Extras are `pdf`, `image`, `all-docs` and others. Source: https://docs.unstructured.io/open-source/installation/full-installation

**Native system deps** (same page): `poppler-utils` (PDF rasterisation, pdf2image), `tesseract-ocr` (+ `tesseract-lang` for non-English), `libmagic-dev` (file typing). libreoffice and pandoc are not needed for PDF only.

**Model downloads:** hi_res uses `unstructured-inference` with default model `yolox`, overridable via env `UNSTRUCTURED_HI_RES_MODEL_NAME` (pdf.py `default_hi_res_model`). `yolox` is ONNX, fetched lazily from the Hugging Face Hub repo `unstructuredio/yolo_x_layout` (`yolox_l0.05.onnx`) via `hf_hub_download` into the HF cache on first use. The Docker image and CI need network on first run, or a pre-warmed `HF_HOME`. Other options are `yolox_tiny`, `yolox_quantized` and `detectron2_onnx`. Table structure uses a separate table model, also HF-fetched (UNVERIFIED which repo). Sources: https://raw.githubusercontent.com/Unstructured-IO/unstructured-inference/main/unstructured_inference/models/yolox.py , https://raw.githubusercontent.com/Unstructured-IO/unstructured-inference/main/unstructured_inference/utils.py

**`partition_pdf` signature (0.27.38):** https://raw.githubusercontent.com/Unstructured-IO/unstructured/0.27.38/unstructured/partition/pdf.py
```python
partition_pdf(filename=None, file=None, include_page_breaks=False,
  strategy="auto", infer_table_structure=False, ocr_languages=None,  # ocr_languages deprecated -> languages
  languages=None, detect_language_per_element=False, metadata_last_modified=None,
  chunking_strategy=None, hi_res_model_name=None,
  extract_images_in_pdf=False,            # marked for deprecation
  extract_image_block_types=None,         # e.g. ["Image","Table"]
  extract_image_block_output_dir=None, extract_image_block_to_payload=False,
  starting_page_number=1, extract_forms=False, form_extraction_skip_tables=True,
  password=None, pdfminer_line_margin=None, pdfminer_char_margin=None,
  pdfminer_line_overlap=None, pdfminer_word_margin=0.185, **kwargs)
```
- Docstring: `infer_table_structure`, `extract_image_block_*` apply only to `strategy="hi_res"`. `extract_image_block_output_dir` works only if `extract_image_block_to_payload=False`. With payload=True the element gets `image_base64` and `image_mime_type`. Docs say the type is always `image/jpeg` (https://docs.unstructured.io/open-source/core-functionality/partitioning).
- Image-crop padding env vars: `EXTRACT_IMAGE_BLOCK_CROP_HORIZONTAL_PAD` / `..._VERTICAL_PAD` (same doc). Rasterisation DPI env `PDF_RENDER_DPI` defaults to 350 (utils/config.py), so pixel coordinates are at 350 dpi unless overridden.
- Recommended call: `partition_pdf(filename=p, strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=dir, languages=["eng"])`. Add `"Formula"` to `extract_image_block_types` to crop equations (UNVERIFIED that the type name is accepted; test it).
- `languages` takes Tesseract codes (`eng`, `deu`).
- Encrypted PDFs: use `password=` or reject at upload.

**Element categories:** `Formula` exists (`class Formula(Text)`, category `"Formula"`, elements.py). The hi_res YOLOX label map includes `FORMULA` among 11 layout classes (Caption, Footnote, Formula, List-item, Page-footer, Page-header, Picture, Section-header, Table, Text, Title). Sources: https://raw.githubusercontent.com/Unstructured-IO/unstructured/0.27.38/unstructured/documents/elements.py , yolox.py above. Formula reliability: no official accuracy figure found, so UNVERIFIED. Treat it as a detector hint; the spec already says not to rely on it. Formula `text` is OCR/pdfminer text, not LaTeX.

**Metadata fields** (https://docs.unstructured.io/open-source/concepts/document-elements):
- `coordinates` = `{points: ((x,y) x4, starting top-left, counter-clockwise), system: {name, layout_width, layout_height}}`.
- Hi_res gives `PixelSpace` (origin top-left, y down) in pixels of the rendered page image.
- `PointSpace` is the PDF-style Cartesian system, with origin bottom-left. fast-strategy coordinates are PDF points (UNVERIFIED which system fast emits).
- `parent_id`, `category_depth` (set by the partitioner/hierarchy post-processor), `text_as_html` (Table, with `infer_table_structure`), `image_path` (when saved to dir), `image_base64` (payload mode, hi_res only, NOT retained after chunking), `page_number`.
- Conversion helpers: `unstructured.documents.coordinates.CoordinateSystem.convert_coordinates_to_new_system` goes through a 1x1 relative space (https://raw.githubusercontent.com/Unstructured-IO/unstructured/0.27.38/unstructured/documents/coordinates.py).

**Chunking** (`unstructured.chunking.title.chunk_by_title`, `unstructured.chunking.basic.chunk_elements`). Sources: https://raw.githubusercontent.com/Unstructured-IO/unstructured/0.27.38/unstructured/chunking/title.py , .../basic.py , .../base.py , https://docs.unstructured.io/open-source/core-functionality/chunking
```python
chunk_by_title(elements, *, combine_text_under_n_chars=None, include_orig_elements=None,
  max_characters=None, max_tokens=None, multipage_sections=None, new_after_n_chars=None,
  new_after_n_tokens=None, overlap=None, overlap_all=None, tokenizer=None,
  repeat_table_headers=None, skip_table_chunking=None, isolate_table=None)
chunk_elements(elements, *, include_orig_elements=None, max_characters=None, max_tokens=None,
  new_after_n_chars=None, new_after_n_tokens=None, overlap=None, overlap_all=None,
  tokenizer=None, repeat_table_headers=None, skip_table_chunking=None)
```
- Defaults per docs: `max_characters=500`, `new_after_n_chars=max_characters`, `combine_text_under_n_chars=max_characters`, `overlap=0`, `overlap_all=False`, `multipage_sections=True`, `include_orig_elements=True` (docstring). The spec's 4000/3000/0 is valid. Set `combine_text_under_n_chars=0` explicitly. `new_after_n_chars` is capped at `max_characters`.
- `overlap` applies only to splits of oversized elements unless `overlap_all=True`, which pollutes boundaries.
- **A native token mode exists** in 0.27.38. `max_tokens` and `new_after_n_tokens` are measured with tiktoken via `tokenizer="cl100k_base"` or a model name. `max_tokens` is mutually exclusive with `max_characters`, and `tokenizer` is required with `max_tokens`. The docs page does NOT mention token chunking; only the source/docstrings do. Whether `overlap` is then in tokens or characters: UNVERIFIED, read the source or test. tiktoken must be installed (lazy import in base.py `TokenCounter`).
- **No native element-count chunker.** The spec's "count of original elements" strategy must be custom (group the partition list by N elements, respecting atomic Table/Image).
- Tables are isolated (`isolate_table=True` default). Oversized tables become `TableChunk`. Output types are `CompositeElement`, `Table`, `TableChunk`.
- `include_orig_elements=True` stores the originals gzip+base64 in `metadata.orig_elements`. Decode with `elements_from_base64_gzipped_json`. A chunk's own metadata drops non-consolidatable fields (including per-element coordinates), so bounding boxes must come from orig_elements or from your persisted raw partition JSON.
- Chunking drops `image_base64`, so persist crops to disk at partition time.

**Deprecated / changed:** `ocr_languages` -> `languages`. `extract_images_in_pdf` -> `extract_image_block_types`. `model_name` -> `hi_res_model_name`. The `unstructured` package pins a narrow Python range (`<3.14`).

**Risks:**
- Heavy install, with torch-free ONNX hi_res but large deps (onnxruntime, opencv, pikepdf, pdfminer).
- First-run model download.
- hi_res is slow (CPU) and RAM-heavy at 350 dpi. Set `PDF_RENDER_DPI` for big pages.
- Pixel-space coordinates need conversion for PDF viewer overlays.
- `chunk_by_title` can merge a Formula or Image into text chunks (non-atomic), so the association step must inspect `orig_elements`.
- Token mode is undocumented (could change).
- Celery prefork + ONNX/OpenCV threads: set low `worker_concurrency` (UNVERIFIED memory per process).

---

## 2. PyMuPDF

**Version:** 2.2 (2026-11-25), `requires-python >=3.11`. License is dual: GNU AGPL-3.0 or Artifex commercial. Imports as `import pymupdf` (`fitz` is the legacy alias). Sources: https://pypi.org/project/PyMuPDF/ , https://pymupdf.readthedocs.io/en/latest/about.html
- AGPL implication: network use triggers source-offer obligations (AGPL section 13). Decide the repo license before choosing, or buy a commercial license. The fallback is `pypdfium2` (not researched, UNVERIFIED).

**Key API:** https://pymupdf.readthedocs.io/en/latest/page.html
```python
Page.get_pixmap(*, matrix=pymupdf.Identity, dpi=None, colorspace=pymupdf.csRGB,
                clip=None, alpha=False, annots=True)
```
- `dpi` overrides `matrix`. `clip` is intersected with the page rect/cropbox. Save with `pix.save("x.png")` or `pix.tobytes("png")`.
- Coordinates: PyMuPDF uses points (1/72 inch) with origin top-left, y down, on the unrotated page. The docs state methods expect coordinates relative to the unrotated page; `Page.rect`/`bound()` reflect rotation, and `Page.rotation_matrix`/`derotation_matrix` convert (same page.html). The explicit "72 units/inch, top-left" statement is not spelled out on the pages I read (recipes-images.html), so UNVERIFIED verbatim, though it is standard.

**Conversion from Unstructured hi_res:** points = pixel * (page_width_pts / `coordinates.system.layout_width`), and likewise y with `layout_height`. This avoids assuming the DPI (equals 72/PDF_RENDER_DPI when unrotated and un-cropped). Then `clip = pymupdf.Rect(x0,y0,x1,y1)` plus a padding margin, clipped to `page.rect`. Rotated pages and non-zero CropBox are the validation risks: the sample paper may not exercise them, so add a rotated-page test. Unstructured's own crop (`extract_image_block_*`) is the alternative.

**Risks:** AGPL licensing. Pixel to point conversion errors on rotated or cropped pages. The native library is bundled in wheels (no system dep).

---

## 3. LangChain OpenAI (`langchain-openai`) and OpenAI models

**Versions:** langchain-openai 1.8.5 (2026-11-19, `>=3.11,<4`), depends on `langchain-core>=1.8.4,<2`, `openai>=2.45.0`, `tiktoken>=0.7.0`. langchain-core 1.8.5. openai SDK 3.60.0 (PyPI). `langchain` 1.5.2 is not required by this project. Sources: https://pypi.org/project/langchain-openai/ , https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/openai/pyproject.toml

**Key APIs** (https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/openai/langchain_openai/chat_models/base.py):
```python
ChatOpenAI(model=..., temperature=None, timeout=None /*alias of request_timeout; float|tuple|httpx.Timeout*/,
           max_retries=None /*None -> openai SDK default*/, stream_usage=None, use_responses_api=None, ...)
ChatOpenAI.with_structured_output(schema, *, method: Literal["function_calling","json_mode","json_schema"]="json_schema",
           include_raw=False, strict=None, tools=None)
```
- On `ChatOpenAI` the default method is `"json_schema"` (class at line ~3003 of base.py). The `BaseChatOpenAI` default is `"function_calling"`, so set `method="json_schema"` explicitly.
- Pydantic schema returns a Pydantic instance. `include_raw=True` returns a dict `{"raw": AIMessage, "parsed": Model|None, "parsing_error": ...}`. Refusals raise `ModelRefusalError`, or appear in `parsing_error` when include_raw. Token usage: `result["raw"].usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`, details). Without include_raw usage is lost, so use include_raw=True in every pipeline call.
- `strict=True` makes OpenAI validate the schema (all fields required; optionals expressed as `T | None`). Limits: max 5,000 properties, 10 nesting levels, root must be an object, no `allOf/not/if/then/else` (https://developers.openai.com/api/docs/guides/structured-outputs). Pydantic defaults and `Optional` fields need care under strict mode.
- Multimodal message (Chat Completions content blocks):
```python
HumanMessage(content=[{"type":"text","text":"..."},
  {"type":"image_url","image_url":{"url":f"data:image/png;base64,{b64}","detail":"high"}}])
```
  (the same format appears in base.py around lines 456-468, 3542). LangChain's standard `{"type":"image","base64":...,"mime_type":...}` blocks are also converted (base.py line ~456).
- Streaming usage: `stream_usage` is enabled by default for the default base URL. Use `.astream` and read `usage_metadata` on the final chunk.
- Reasoning models: ChatOpenAI auto-enables the Responses API in some cases (base.py ~1441), and for gpt-5 non-chat models only `temperature=1`/unset is allowed (lines ~1396-1417). The UI must disable temperature for such models, matching spec section 16.

**OpenAI models** (https://developers.openai.com/api/docs/models , `/models/gpt-6-luna` , `/models/gpt-6.2-sol`):
- Docs list `gpt-6.2-astra` (most capable), `gpt-6.2-sol` (balanced), `gpt-6.1-terra` (fast), `gpt-6-luna` (small).
- All accept text and image input, with text output.
- Structured outputs are explicitly "Supported" on the luna and sol pages. astra and terra: the pages were not fetched individually (UNVERIFIED, but the guide says the latest models support it and recommends `gpt-6.2-astra` for new projects).
- gpt-6-luna: 1.05M context, 128k max output, $0.10 in / $0.50 out per 1M tokens, reasoning effort none..max. gpt-6.2-sol: $2 / $10 per 1M, 128k max output.
- Temperature support: not stated on the pages, UNVERIFIED. The sol page says the API rejects effort `none`.
- Pricing is date-sensitive. Spec says costs only from configured pricing, so do not hardcode it.
- Model IDs here differ from my training memory; always read the model list from config.

**OpenAIEmbeddings** (https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/openai/langchain_openai/embeddings/base.py):
```python
OpenAIEmbeddings(model="text-embedding-ada-002" /*DEFAULT IS ADA-002: always set model*/, dimensions=None,
  chunk_size=1000 /*texts per request*/, embedding_ctx_length=8191, max_retries=2, request_timeout=None,
  tiktoken_enabled=True, check_embedding_ctx_length=True, show_progress_bar=False, skip_empty=False,
  retry_min_seconds=4, http_client=None)
.embed_documents(texts: list[str], chunk_size: int|None=None, **kw) -> list[list[float]]
.embed_query(text: str, **kw) -> list[float]     # + aembed_documents / aembed_query
```
- `text-embedding-3-small`: 1536 dims, 8192 max input tokens. `text-embedding-3-large`: 3072 dims. `dimensions` shortens (v3 models only). If shortening manually, re-normalise (https://developers.openai.com/api/docs/guides/embeddings).
- **No token usage is returned by OpenAIEmbeddings** (no `usage` handling in embeddings/base.py). Record usage by counting tokens with tiktoken (`o200k_base`/`cl100k_base`; the v3 embedding models use `cl100k_base`, UNVERIFIED in the page) or by calling the `openai` client directly.
- With `tiktoken_enabled=True` and `check_embedding_ctx_length=True`, LangChain sends token-id arrays to OpenAI and truncates/splits at `embedding_ctx_length`; long inputs are split and averaged. Set `check_embedding_ctx_length=False` if you want raw text and your own limits.
- Per-request max inputs (OpenAI limit, believed 2048) and max tokens per request: UNVERIFIED (not in fetched text). `chunk_size=1000` default is below it.

**Risks:**
- Spec's "usage when available" for embeddings means estimated counts only.
- Structured-output strict-schema pitfalls.
- Model ID churn.
- Default embedding model is ada-002 (silent dimension mismatch if the model is not passed).
- Parallelism: use bounded semaphores, since the OpenAI SDK retries internally, so `max_retries` x your own retry can multiply.

---

## 4. langchain-text-splitters

**Version:** 1.2.0 (2026-11-23), `requires-python >=3.11,<4`, depends on `langchain-core>=1.4.7`. tiktoken is not a hard dependency: it is in extras/test groups, so add `tiktoken` explicitly. Sources: https://pypi.org/project/langchain-text-splitters/ , https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/text-splitters/pyproject.toml

**API** (https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/text-splitters/langchain_text_splitters/character.py , base.py):
```python
TextSplitter(chunk_size=4000, chunk_overlap=200, length_function=len,
             keep_separator: bool|Literal["start","end"]=False, add_start_index=False, strip_whitespace=True)
RecursiveCharacterTextSplitter(separators=None /*default ["\n\n","\n"," ",""]*/,
             keep_separator=True, is_separator_regex=False, **TextSplitter kwargs)
TextSplitter.from_tiktoken_encoder(encoding_name="gpt2", model_name=None, allowed_special=None,
             disallowed_special="all", **kwargs) -> Self      # classmethod
.split_text(str) / .create_documents(texts, metadatas) / .split_documents(docs)
```
- `add_start_index=True` writes `metadata["start_index"]` in `create_documents`. It is located by `str.find` and is approximate when overlap or `strip_whitespace` is on, so verify offsets against the source text; it is not an exact provenance guarantee.
- **Token-based use:** `RecursiveCharacterTextSplitter.from_tiktoken_encoder(encoding_name="o200k_base", chunk_size=..., chunk_overlap=...)` sets `length_function` to tiktoken token counts, so chunk_size and overlap are tokens. A single separator-less span can still exceed the size only when no separator fits (rare). This satisfies the spec's tokenizer option for the recursive strategy. For `count-based` tokens, either use this on text or Unstructured's `max_tokens`.
- Splitter works on strings. For Unstructured elements, split text elements individually and map offsets back to the element ID, with tables and images kept atomic.

**Risks:** the offset approximation above. The encoding must be recorded per run (spec section 16).

---

## 5. chromadb and langchain-chroma

**Versions:** chromadb 1.5.9 (PyPI, 2026-05-05, `>=3.9`). Docker `chromadb/chroma:1.5.9` exists (pushed 2026-05-05) and so does `latest`. Newer 1.5.10.dev* tags are dev builds, so avoid them. Repo `main` shows `__version__ = "1.6.0"` (unreleased). langchain-chroma 1.2.0 (2026-11-23, `>=3.11`, depends on `chromadb>=1.5.5`, numpy). Sources: https://pypi.org/project/chromadb/ , https://hub.docker.com/r/chromadb/chroma/tags , https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/chroma/pyproject.toml

**Client/server compatibility:** no official matrix found. A GitHub issue says mismatched versions are generally unsupported (older clients usually work with newer servers); a version-warning PR is unmerged (https://github.com/chroma-core/chroma/pull/6827). Pin client == server == 1.5.9, and test in CI against the compose image. Treat blog claims about cross-version index format breaks as UNVERIFIED.

**Server deploy:** image `chromadb/chroma:1.5.9`, port 8000. The default config `docker_single_node.yaml` sets `persist_path: "/data"` (mount a named volume there). Healthcheck `GET /api/v2/heartbeat`. Sources: https://raw.githubusercontent.com/chroma-core/chroma/main/docker-compose.yml , https://raw.githubusercontent.com/chroma-core/chroma/main/rust/frontend/sample_configs/docker_single_node.yaml
Client: `chromadb.HttpClient(host="localhost", port=8000, ssl=False, headers=None, settings=None, tenant=DEFAULT_TENANT, database=DEFAULT_DATABASE)` (https://raw.githubusercontent.com/chroma-core/chroma/main/chromadb/__init__.py). The official getting-started page did not mention HttpClient (https://docs.trychroma.com/docs/overview/getting-started).

**Collection config for cosine:** `client.create_collection(name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None, metadata=...)`. Allowed spaces are `l2` (default), `cosine`, `ip`. `space`, `ef_construction`, `max_neighbors` are creation-time (immutable, implied, not explicit in docs). `ef_search`, `num_threads`, `batch_size`, `sync_threshold`, `resize_factor` are modifiable. Source: https://docs.trychroma.com/docs/collections/configure . The 1.0 docs/cookbook moved index settings from metadata `hnsw:space` into `configuration` (https://cookbook.chromadb.dev/core/configuration/). An explicit deprecation notice for `hnsw:space` was not found, so the legacy metadata key's current behaviour is UNVERIFIED. Use `configuration` only. When passing explicit embeddings, set `embedding_function=None` to avoid the default ONNX MiniLM EF. Verify by reading back `collection.configuration`.

**Data API** (https://raw.githubusercontent.com/chroma-core/chroma/main/chromadb/api/models/Collection.py):
```python
col.upsert(ids, embeddings=None, metadatas=None, documents=None, images=None, uris=None)  # create-or-update by id
col.add(...)   # duplicate ids are silently ignored (docs), so use upsert for idempotency
col.get(ids=None, where=None, limit=None, offset=None, where_document=None, include=["metadatas","documents"])
col.query(query_embeddings=None, query_texts=None, ..., ids=None, n_results=10, where=None, where_document=None, include=[...])
```
- `include` literals: `documents, embeddings, metadatas, distances, uris, data`. `get` default excludes embeddings, so add `"embeddings"` explicitly. `query` returns `distances` when requested (and by default, UNVERIFIED default for query include; request it explicitly). Pagination for Vector Explorer: `get(limit=, offset=)`.
- Client batch ceiling: `client.get_max_batch_size()` exists (api/__init__.py) and `max_batch_size` is enforced (api/types.py), so chunk upserts under it. The numeric value is server-dependent, UNVERIFIED.
- Embedding dimension mismatch on an existing collection raises (https://docs.trychroma.com/docs/collections/add-data).
- **Metadata types:** str, int, float, bool, and homogeneous non-empty arrays of those (empty arrays rejected, no nested arrays, mixed types rejected). The docs now allow lists, so older "no lists" guidance is outdated. Array filtering uses `$contains` / `$not_contains` with scalar values. `None` metadata values: UNVERIFIED (assume rejected; omit keys). Sources: https://docs.trychroma.com/docs/querying-collections/metadata-filtering , add-data page above.
- **`where` operators:** `$eq, $ne, $gt, $gte, $lt, $lte, $in, $nin, $and, $or, $contains, $not_contains` (validated in chromadb/api/types.py). `where_document` supports `$contains, $not_contains, $regex, $not_regex, $and, $or`. Several top-level keys need an explicit `$and`.
- Distance: for cosine, `distance = 1 - cosine_similarity` (Chroma docs; not on the fetched pages, so UNVERIFIED here). Spec already forbids labelling it normalised similarity.

**langchain-chroma** (https://raw.githubusercontent.com/langchain-ai/langchain/master/libs/partners/chroma/langchain_chroma/vectorstores.py):
```python
Chroma(collection_name="langchain", embedding_function: Embeddings|None=None, persist_directory=None,
       host=None, port=None, headers=None, ..., collection_metadata=None,
       collection_configuration: CreateCollectionConfiguration|None=None,
       client: chromadb.ClientAPI|None=None, relevance_score_fn=None, create_collection_if_not_exists=True, *, ssl=False)
```
- It accepts an existing `client=` and `collection_configuration={"hnsw":{"space":"cosine"}}`. `add_documents`/`add_texts` call the `embedding_function` internally and then `collection.upsert` (it does not accept precomputed vectors; only `similarity_search_by_vector` takes a vector). Hence it cannot do separate "embed" then "index" stages without reaching into `._collection`.
- `similarity_search_with_score` returns raw distances (lower is better); `relevance_score_fn` auto-selects from the collection's configured space.
- **Note (D22, 2026-11-29): superseded.** The owner decided to use Chroma through `langchain_chroma.Chroma` (see docs/implementation-plan.md D22); the recommendation below is kept as research history.
- **Recommendation: use the `chromadb` client directly** for ingestion (explicit `OpenAIEmbeddings.embed_documents` stage, then `collection.upsert(ids, embeddings, documents, metadatas)`) and for retrieval (`embed_query`, then `collection.query(query_embeddings=..., where=..., include=["documents","metadatas","distances"])`). It is simpler, exposes raw vectors for the Explorer, and avoids double embedding. Optionally keep langchain-chroma only for producing `Document` objects; it is not required.

**Risks:**
- Unofficial client/server version pairing.
- Persistence: the volume must be mounted at `/data` and stay on a local disk.
- Chroma `get` pagination with large offsets: perf UNVERIFIED.
- Deleting a collection while a query is running.
- No transactional multi-collection publish (staging pattern lives in SQLite, as the spec says).
- `hnsw` config is immutable, so changing metric requires a new collection (matches the spec).

---

## 6. Celery + Redis

**Versions:** celery 5.7.0 (2026-11-05, `>=3.10`, BSD-3). redis-py 8.2.0 (`>=3.11`). Sources: https://pypi.org/project/celery/ , https://pypi.org/project/redis/ . Install `celery[redis]` (https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html). The supported Redis server version and the redis-py pin used by kombu: UNVERIFIED. Test with the exact redis-py that `celery[redis]` resolves.

**Settings** (https://docs.celeryq.dev/en/stable/userguide/configuration.html):
- `task_acks_late` default off. Messages ack just before execution by default, so a worker crash loses the task. With acks_late, tasks may run twice and must be idempotent (https://docs.celeryq.dev/en/stable/userguide/tasks.html).
- `task_reject_on_worker_lost` default off. Even with acks_late the message is acked if the child process is killed, so enable this to redeliver. The docs warn about message loops. 5.7 adds `task_retry_on_worker_lost`, which takes precedence.
- `worker_prefetch_multiplier` default 4. Use 1 for long ingestion tasks. `worker_concurrency` defaults to the CPU count (`"auto"` added in 5.7). `task_time_limit` / `task_soft_time_limit` have no default.
- `task_acks_on_failure` / `task_acks_on_timeout` are new in 5.7, apply only with acks_late, and default to the deprecated `task_acks_on_failure_or_timeout`.
- Redis `visibility_timeout` default 1 hour (`broker_transport_options={"visibility_timeout": N}`). If a task runs longer than that without ack, Redis redelivers it to another worker, causing duplicate ingestion. Set it above the longest possible ingestion run (and set the same in `result_backend_transport_options`). `worker_soft_shutdown_timeout` helps requeue on shutdown. Cold shutdown leaves unacked messages waiting for the visibility timeout.
- `broker_connection_retry_on_startup=True` (explicit; becomes required behaviour in 6.0).
- `result_expires` default 1 day (cleanup needs beat for DB/filesystem backends only; Redis expires natively). Store authoritative status in SQLite, not in the result backend.

**Retry:** `@app.task(bind=True, autoretry_for=(TransientError,), retry_backoff=True, retry_backoff_max=600, retry_jitter=True, max_retries=3)`. `self.retry(exc=exc, countdown=...)` keeps the same task id. Defaults: `max_retries=3`, `default_retry_delay=180s`, backoff starts at 1 s, `retry_backoff_max` 600, jitter on (tasks.html).

**Revoke / cancel** (https://docs.celeryq.dev/en/stable/userguide/workers.html):
- `app.control.revoke(task_id)` only skips not-yet-started tasks.
- `terminate=True` (+ `signal="SIGTERM"/"SIGKILL"`) kills the running child. The docs list prefork, eventlet and gevent as supporting it, not threads/solo. It is a last resort and discouraged to call programmatically, since the child may have moved on to another task.
- The revoked list is in memory and lost on restart of all workers (use `--statedb`). It keeps at most 50,000 ids, and entries expire after 3 hours.
- **Cooperative cancellation is the recommended design:** a `cancel_requested` flag in SQLite, checked between stages and per-chunk, with revoke(terminate) only as a fallback.
- With acks_late plus a terminated child, check redelivery behaviour (`reject_on_worker_lost`) so a cancelled run is not resurrected (UNVERIFIED, must be tested).

**Pools:** prefork (default) supports soft and hard time limits, `--max-tasks-per-child` and `--max-memory-per-child` (useful against ONNX/OpenCV leaks). threads: warm shutdown cancels queued futures (5.7). gevent does not implement soft limits.

**Celery + SQLite:** no official statement found. Practical issue sources: SQLAlchemy engines/pools must not cross `fork`, so create the engine lazily per process or call `engine.dispose()` in a `worker_process_init` handler (pattern in Apache Superset, https://apache.googlesource.com/superset/+/refs/heads/master/superset/tasks/celery_app.py ; https://docs.pylonsproject.org/projects/pyramid_cookbook/en/latest/deployment/forked_threaded_servers.html). "database is locked" is a SQLite writer-contention issue (see section 7), so limit worker write concurrency. Do NOT use SQLite as the Celery result backend or broker.

**Risks:**
- Visibility-timeout duplicates.
- Idempotent stages and run-level locks are required.
- Cancellation semantics.
- Memory per prefork child with hi_res.
- redis-py 8.x vs kombu compatibility (UNVERIFIED).

---

## 7. SQLAlchemy 2.x, Alembic, SQLite

**Versions:** SQLAlchemy 2.1.9 (2026-11-16, `>=3.11`), Alembic 1.20.1 (2026-10-22, `>=3.10`). Sources: https://pypi.org/project/SQLAlchemy/ , https://pypi.org/project/alembic/

**SQLite dialect notes** (https://docs.sqlalchemy.org/en/21/dialects/sqlite.html):
- File databases use `QueuePool` (2.0+) with `check_same_thread=False`. `:memory:` uses `SingletonThreadPool`. `timeout` is a sqlite3 connect parameter; per the docs it can be set in the URL query (`?timeout=30`) and URI-style params placed only in `connect_args` may not work for some keys.
- The pysqlite legacy transaction mode does not emit BEGIN for SELECT/DDL/SAVEPOINT. Fixes: on Python 3.12+, `connect_args={"autocommit": False}`, or the `isolation_level=None` + `begin` event recipe. Python 3.11 users must use the event recipe. This matters for Alembic DDL transactions.
- `PRAGMA foreign_keys=ON` must run on every connection. The documented listener briefly sets autocommit True around the pragma.
- 2.1: deprecation about `mode=memory` pool selection (not relevant).

**Recommended connect listener** (pattern; WAL and pragmas):
```python
@event.listens_for(engine, "connect")
def _pragmas(dbapi_con, _):
    cur = dbapi_con.cursor()
    cur.execute("PRAGMA journal_mode=WAL")      # persistent in the DB file
    cur.execute("PRAGMA foreign_keys=ON")       # per connection
    cur.execute("PRAGMA busy_timeout=5000")     # per connection (ms)
    cur.execute("PRAGMA synchronous=NORMAL")    # safe in WAL
    cur.close()
```
Check the interaction between `foreign_keys` and autocommit mode as the SQLAlchemy docs describe (pragma silently no-ops inside a transaction). Add a test that asserts `PRAGMA foreign_keys` returns 1 on every pooled connection.
- WAL facts (https://sqlite.org/wal.html): readers do not block the writer, but there is only one writer. WAL mode persists in the file. All processes must be on the same host (shared-memory `-shm`); no network filesystems, which includes some Docker bind mounts on macOS/Windows hosts (UNVERIFIED, test). Auto-checkpoint at 1000 pages. A long-lived reader can cause WAL growth ("checkpoint starvation"). Copying the DB needs the `-wal` file too.
- Python `sqlite3.connect(timeout=5.0)` default. Python 3.12+ has the `autocommit` attribute, and the default stays LEGACY_TRANSACTION_CONTROL (https://docs.python.org/3/library/sqlite3.html).

**Backup:** `src.backup(dst, *, pages=-1, progress=None, name="main", sleep=0.250)` (Python 3.7+). It works while other clients use the DB (https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup). `pages=-1` copies in one step and may block writers briefly; use e.g. `pages=100` for incremental. `VACUUM INTO 'file'` is an alternative (UNVERIFIED, not fetched). Page size cannot change in WAL on restore (wal.html). Back up the DB together with the artifacts directory and the Chroma volume snapshot, as spec section 17 requires.

**Alembic batch mode** (https://alembic.sqlalchemy.org/en/latest/batch.html):
- `with op.batch_alter_table("t") as b:`. SQLite is auto "move and copy" (reflect, create new, INSERT..SELECT, drop, rename) unless the ops are only `add_column`.
- Set `render_as_batch=True` in `context.configure()` in env.py.
- Give a `naming_convention` to `MetaData` so unnamed FK/UQ/CHECK constraints can be dropped by name.
- Batch fails when enforced FKs reference the table being dropped, so disable `PRAGMA foreign_keys` during migration (outside a transaction).
- Unnamed CHECK constraints are dropped (warning since Alembic 1.20), so name Enum/Boolean constraints. Prefer `native_enum=False, create_constraint=True, name=...`.
- Schema migrations must run once (API startup or a one-shot compose service), never concurrently by API and worker.

**Risks:** single-writer contention (API writes, worker writes, event stream status updates). Keep transactions short, use a bounded retry on `OperationalError: database is locked`. Fork-safety (section 6). FK pragma silently off. WAL on Docker Desktop volumes.

---

## 8. FastAPI (+ Starlette, SSE)

**Versions:** fastapi 0.165.0 (2026-11-18, `>=3.11`), starlette 1.10.0, sse-starlette 3.7.1 (`>=3.11`), uvicorn 0.55.0, python-multipart 0.0.34. Sources: https://pypi.org/project/fastapi/ , https://pypi.org/project/sse-starlette/

**Native SSE** (added in FastAPI 0.135.0; https://fastapi.tiangolo.com/tutorial/server-sent-events/):
```python
from fastapi.sse import EventSourceResponse, ServerSentEvent
@app.post("/chat/stream", response_class=EventSourceResponse)
async def stream(...) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=obj, event="token", id="12", retry=5000)
    yield ServerSentEvent(raw_data="[DONE]", event="done")
```
- Pydantic models in `data` are JSON-encoded. `raw_data` and `data` are mutually exclusive. Works with POST. Automatic 15 s keepalive ping, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
- Last-Event-ID: read it as a header, `last_event_id: Annotated[int | None, Header()] = None`, and resume from stored events. Resumption requires the server to persist events (e.g. an event table keyed by run/message id and sequence). Browser `EventSource` only issues GET, so a POST-based chat stream needs `fetch` streaming and manual resume (spec: persist final answer and recover interrupted requests). A GET `/messages/{id}/stream` resume endpoint is the clean pattern.
- sse-starlette is therefore optional (only needed for older FastAPI or extra features).

**Upload limits:**
- FastAPI docs show `FastAPI(max_body_size=...)`, `APIRouter(max_body_size=...)` and a per-operation `max_body_size`, applied to the whole multipart body, counted while reading, returning 413 (https://fastapi.tiangolo.com/advanced/request-body-limits/). The default is unlimited if unset. `form_limits` (`max_fields`, `max_files`, `max_part_size` for text fields, default 1 MiB; exceeding gives 400) is also documented there. The page shows `file.size` on UploadFile.
- `UploadFile` wraps a `SpooledTemporaryFile` (memory up to a threshold, then disk). Stream to disk in chunks while hashing (sha256) and counting bytes (https://fastapi.tiangolo.com/tutorial/request-files/). Validate `%PDF-` magic bytes plus PyMuPDF open (page count, `needs_pass`/encrypted).
- Also cap at a reverse proxy if one is used.

**Risks:** the `max_body_size` and `form_limits` APIs are only on the new docs, so check them against the pinned FastAPI version in a test. SSE through proxies needs buffering off. Uvicorn worker restarts drop streams, so use resume. SQLite writes from async handlers must use a threadpool or a sync session (do not block the event loop).

---

## 9. tiktoken

**Version:** 0.14.0 (2026-08-17, `>=3.9`, MIT). Source: https://pypi.org/project/tiktoken/
- `tiktoken.get_encoding("o200k_base")`, `tiktoken.encoding_for_model(name)` (raises `KeyError` for unknown models). The mapping covers `gpt-5*`, `gpt-4.1*`, `gpt-4o*`, `o1/o3/o4-mini` -> `o200k_base`, `gpt-4`/`gpt-3.5-turbo` -> `cl100k_base`, `text-embedding-ada-002` -> `cl100k_base` (https://raw.githubusercontent.com/openai/tiktoken/main/tiktoken/model.py). **`gpt-6*` is not in the mapping I could read, so `encoding_for_model("gpt-6-luna")` likely raises**; use `get_encoding("o200k_base")` explicitly and treat counts as estimates (UNVERIFIED which encoding gpt-6 uses).
- Encoding files are downloaded on first use from the OpenAI blob store (needs network or `TIKTOKEN_CACHE_DIR` pre-seeded; UNVERIFIED in the fetched sources, well-known behaviour). Pre-warm in the Docker image.
- It counts text tokens only. Image tokens must be estimated from OpenAI's image-token rules (not researched, UNVERIFIED), or taken from `usage_metadata`.

---

## Deprecated / changed API summary

| Area | Change | Action |
|---|---|---|
| unstructured | `ocr_languages`, `extract_images_in_pdf`, `model_name` deprecated | use `languages`, `extract_image_block_types`, `hi_res_model_name` |
| unstructured | token chunking added (`max_tokens`, `tokenizer`), undocumented on docs site | wrap behind our own adapter + test |
| chromadb | index settings in `configuration` (1.x) instead of `hnsw:*` metadata | use `configuration` |
| chromadb | metadata arrays now supported | fine, but keep scalars for portability |
| Celery 5.7 | `task_acks_on_failure_or_timeout` deprecated; `task_retry_on_worker_lost` added | use the new settings |
| FastAPI | native SSE (0.135+), `max_body_size`, `form_limits` | no sse-starlette needed |
| langchain-openai | `ChatOpenAI.with_structured_output` default is `json_schema` (BaseChatOpenAI: `function_calling`) | set method explicitly |
| OpenAIEmbeddings | default model is ada-002 | always set `model` |

---

## Technical risks and which area must validate them

1. **AGPL licence of PyMuPDF** vs the repo licence. Area: repo and licensing (before first release).
2. **Chroma client/server version pairing is unofficial.** Pin 1.5.9 for both and run a CI smoke test (heartbeat, create with cosine config, upsert, query, restart persistence). Area: vector store and Docker Compose.
3. **Unstructured hi_res install weight, first-run HF model downloads, memory and speed at 350 dpi.** Area: ingestion (partition spike on the sample paper, in Docker, offline after warm-up).
4. **Coordinate conversion** (hi_res PixelSpace to PyMuPDF points; rotated and cropped pages). Area: ingestion and citation viewer; test with a rotated page.
5. **Formula and image detection reliability** is unquantified. Chunking can merge visual elements into text chunks. Area: association step (validate on the sample paper, mark uncertain).
6. **Token-based chunking in Unstructured is undocumented**, and the overlap unit is unknown. No element-count chunker exists (custom). Area: chunking strategies and the preview endpoint.
7. **Celery duplicates and cancel.** Redis visibility timeout (1 h) vs long runs, `acks_late` re-execution, `terminate` caveats, and the revoked list lost on restart. Area: job orchestration (idempotent stages, cooperative cancel, run lock, visibility_timeout larger than max run).
8. **SQLite single-writer contention** across API, workers and SSE status writes. Per-connection pragmas, fork-safe engines, and WAL on a local volume only. Area: persistence layer. Test with concurrent writers.
9. **Alembic batch migrations** on SQLite: unnamed constraints, FK pragma, and concurrent migration runs. Area: persistence layer (naming convention, migration-on-start in one process).
10. **Structured output and model facts** (gpt-6.x IDs, temperature support, strict-schema limits, usage capture). Area: summarization and models config (live capability probe or config-driven parameter flags).
11. **Embedding usage is not returned by LangChain.** Count with tiktoken (estimate) or use the raw `openai` client for exact `usage`. Area: embed stage and cost tracking.
12. **tiktoken offline download and unknown gpt-6 encoding.** Area: tokenizer service and Docker image.
13. **SSE resume and POST**: `EventSource` is GET-only, so persist events and offer a GET resume endpoint. Area: chat API and frontend.
14. **Upload limits**: configure `max_body_size`, stream-hash to disk, check encrypted PDFs. Area: upload API.
15. **Python version**: unstructured requires `<3.14`. Pin Python 3.12 everywhere (uv, Docker, CI). Area: tooling.

---

## Recommended pinned versions

Python 3.12 (supported by all listed packages; unstructured caps at <3.14). Use `uv lock`; the versions below are the latest stable on PyPI as of 2026-11-29 and have not been integration-tested together.

| Package | Pin | Note |
|---|---|---|
| python | 3.12.x | `unstructured` needs `>=3.11,<3.14` |
| unstructured[pdf] | 0.27.38 | + unstructured-inference 1.6.18 (transitive) |
| pymupdf | 2.2 | AGPL or commercial |
| langchain-openai | 1.8.5 | brings openai>=2.45, tiktoken |
| langchain-core | 1.8.5 | |
| langchain-text-splitters | 1.2.0 | add tiktoken explicitly |
| langchain-chroma | 1.2.0 | optional; direct chromadb client preferred |
| chromadb (client) | 1.5.9 | must equal server |
| chromadb/chroma (Docker) | 1.5.9 | mount volume at `/data` |
| celery[redis] | 5.7.0 | |
| redis (py) | 8.2.0 | verify with kombu (UNVERIFIED) |
| redis server | UNVERIFIED | choose current stable, test with Celery 5.7 |
| sqlalchemy | 2.1.9 | |
| alembic | 1.20.1 | |
| fastapi | 0.165.0 | native SSE (>=0.135) |
| starlette | 1.10.0 | transitive |
| uvicorn | 0.55.0 | |
| python-multipart | 0.0.34 | |
| sse-starlette | not needed | 3.7.1 if required |
| pydantic | UNVERIFIED | take the version resolved by fastapi/langchain-core |
| tiktoken | 0.14.0 | |
| openai (SDK) | 3.60.0 available; langchain-openai needs >=2.45.0 | let the resolver pick, then lock |
