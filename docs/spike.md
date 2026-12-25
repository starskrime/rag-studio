# T01 spike results

Only results from real runs are recorded here.

## S10: Next.js scaffold, standalone image, rewrites

- Host: Node v26.7.0 (x86-64 under Rosetta), npm 11.19.0. Image: node:24-alpine (Node v24.22.3).
- Built with: Next 16.4.6 (Turbopack), React 19.3.0, TypeScript 5.9.3, Tailwind 4.3.3, @tanstack/react-query 5.108.4.
- `npm ci && npm run lint && npx tsc --noEmit && npm run build`: all pass, no warnings other than the Rosetta notice.
- `output: "standalone"` image builds (204MB), runs as user `node`, serves `/` with 200 on :3000; compose healthcheck (node fetch) goes healthy. Full stack via `docker compose up -d --build`: redis, chroma, api, worker, frontend all healthy; `/api/v1/ready` returned 200.
- `rewrites()` destination from `API_URL` is fixed at build time. Test: built with `API_URL=http://localhost:9101`, ran standalone `server.js` with `API_URL=http://localhost:9102`; a request to `/api/probe` hit the 9101 server (1 request) and 9102 got none. The Dockerfile therefore takes `API_URL` as a build arg (default `http://api:8000`); `localhost:3000/api/v1/health` proxied to the api container and returned 200.
- `create-next-app@16.4.6` generates `LayoutProps<"/">` (types emitted by `next build`/`typegen`), which fails a bare `tsc --noEmit` on a clean checkout, so the layout uses an explicit props type.

## S11: Attention Is All You Need paper (version, checksum, redistribution)

- Command: `python3 examples/download_transformer_paper.py`, then `shasum -a 256 examples/data/attention-is-all-you-need.pdf` (run 2026-11-29, host macOS).
- Version: the arXiv listing (https://arxiv.org/abs/1706.03762) shows v1 (12 Jun 2017) through v7; v7 is the latest. The script pins `https://arxiv.org/pdf/1706.03762v7`. The unversioned URL `https://arxiv.org/pdf/1706.03762` was served as `1706.03762v7.pdf` (Content-Disposition) and has the same sha256 as the v7 URL.
- sha256 (2,215,244 bytes, PDF 1.5): `bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697`, stored in `examples/transformer-paper.sha256`. The second run skipped the download. With a wrong checksum the script exited 1 and left no file (AC10).
- Redistribution: the PDF is not committed (`examples/data/` is git-ignored; only the checksum is). The listing links the license "arXiv.org perpetual, non-exclusive license" (https://arxiv.org/licenses/nonexclusive-distrib/1.0/), which lets arXiv distribute the paper but does not grant redistribution rights to others. Nobody here relies on it, because we download from arXiv on demand.
- Mockup: `python3 examples/extract_spec_svg.py` wrote the section 19 svg block to `docs/mockups/pipeline-original.svg` (6,526 bytes); `cmp` against line 365 of the spec shows identical bytes (AC13) and the file parses as XML. It was not opened in a browser.
- Verdict: pass.

## Spike machine and how S1 to S4, S6 to S8 were run

- Machine (every result JSON carries this block from `common.machine_line()`): host `Apple M5 Max, 128 GiB RAM` and Docker engine `29.9.3` as given by the host (exported by the launching shell, see `compose.spikes.yaml`; they cannot be read from inside the container); inside the container: `aarch64`, Python 3.12.16, 8 visible CPUs, Docker VM memory 7.65 GiB, no container memory limit (`memory.max` = max), unstructured 0.27.38, unstructured-inference 1.6.18, pymupdf 2.2, opencv-python 5.1.0.95, tiktoken 0.14.0, langchain-text-splitters 1.2.0, tesseract 5.5.0, poppler `pdftoppm` 25.03.0.
- The scripts run inside the worker container, with the repo bind-mounted at `/repo` by `backend/spikes/compose.spikes.yaml` (the paper and the results are then shared with the host; `OPENRAG_ROOT=/repo`):

```
python3 examples/download_transformer_paper.py
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec worker sh -c 'cd /repo/backend/spikes && python s01_partition.py 350 cold'
```

The host exports `HOST_MACHINE` and `DOCKER_ENGINE` first (two lines at the top of `compose.spikes.yaml`).

- Raw JSON of every run: `examples/data/spike-results/*.json` (git-ignored). Peak RSS is `resource.getrusage(RUSAGE_SELF).ru_maxrss` (KiB on Linux, bytes on macOS; the scripts convert to MiB). Each S1 run is its own process so its peak belongs to that run.

## S1: hi_res partition of the paper

- Command: `python s01_partition.py <dpi> <run label>` (see above; run order `350 cold`, `350 warm`, `200 warm`, with the hf_cache volume deleted before the cold run). The call is `common.hi_res_partition()`: `partition_pdf(strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=..., languages=["eng"])`, shared by S1, S2, S4 and by `cached_partition()` when no cache exists. Paper: 15 pages (`pages` in the S1 JSON), 612 x 792 pt (`pdf_page_size_pt` in the S4 JSON).
- Machine: see "Spike machine" above (8 CPUs, 7.65 GiB Docker VM).
- Each run first fetches the four model files in a separate timed step (`model_download` in the JSON) and then partitions (`partition`), so the download is measured, not inferred.

| run | `PDF_RENDER_DPI` | hf_cache | model download (s) | partition wall (s) | partition peak RSS (MiB) | elements |
|---|---|---|---|---|---|---|
| cold | 350 (default) | empty | 9.07 | 38.14 | 2282.7 | 264 |
| warm | 350 (default) | populated | 0.28 | 36.24 | 2233.4 | 264 |
| warm | 200 | populated | 0.29 | 28.23 | 2111.1 | 246 |

- Cold vs warm: the model download (332,122,538 bytes in 9.07 s, about 35 MiB/s on this connection; the step peaked at 1048.9 MiB RSS in the cold run) is the only cold-run cost; the partition itself took 38.14 s cold and 36.24 s warm. The cache did not grow during the partition (`hf_cache_bytes.after_download` = `after_partition`), so the four files are everything hi_res loaded. Both fit the 7.65 GiB VM with a wide margin; no OOM or failure occurred.
- Models fetched into `/hf_cache/hub` (Hugging Face): `unstructuredio/yolo_x_layout` (`yolox_l0.05.onnx`, 216,625,723 bytes, layout detection) and `microsoft/table-transformer-structure-recognition` (`model.safetensors` 115,434,268 bytes, `config.json` 1,469 bytes, `preprocessor_config.json` 274 bytes; table structure). `/hf_cache` totals 332,122,538 bytes (about 317 MiB; sum of file sizes, symlinks excluded) after the cold run, 0 before.
- Element counts at 350 dpi (264, 15 pages): UncategorizedText 86, NarrativeText 80, ListItem 43, Title 25, Footer 7, Image 7, FigureCaption 5, Formula 4, Table 4, Header 3. At 200 dpi (246): NarrativeText 80, UncategorizedText 66, ListItem 43, Title 25, Footer 8, Image 7, FigureCaption 5, Formula 5, Table 4, Header 3. Each run wrote 11 crops (7 `figure-*`, 4 `table-*`; `image_crops_by_type` in the JSON).
- `import cv2` works in the worker image with only the installed `libgl1` (+ `libglib2.0-0`): cv2 5.1.0 imported without error.
- `PDF_RENDER_DPI` effect: lowering 350 -> 200 cut partition wall time by about 22 percent (36.24 -> 28.23 s) and peak RSS by about 5 percent (2233.4 -> 2111.1 MiB); element counts changed (264 -> 246: UncategorizedText 86 -> 66, Formula 4 -> 5, Footer 7 -> 8), so the dpi alters classification, not only speed. The default 350 is kept for the later tasks. One run per setting here; the 350 dpi runs differ by 2 s (38.14 cold, 36.24 warm), so differences of a few percent are within noise.
- Each run writes `examples/data/partition-dpi<dpi>.json`; S2 to S4 read the 350 dpi one via `common.cached_partition()`.
- Verdict: confirmed (the two HF repos, the model sizes and the cv2 answer, which were UNVERIFIED in the research notes, are now measured).

## S2: formula detection

- Command: `python s02_formulas.py` (reads the cached partition, then re-runs hi_res once with `"Formula"` added).
- `extract_image_block_types=["Image","Table","Formula"]` is accepted (no error). hi_res (warm) took 38.78 s, peak RSS 2393.7 MiB (`formula_in_extract_image_block_types` in the S2 JSON; an earlier run gave 36.81 s and 2227.6 MiB, so expect a few percent run to run); element counts identical to the run without it. `formula_crops_exist` is true for all 4 `Formula` elements. All four `Formula` elements carry an `image_path`, but the crop files are named `figure-<page>-<n>.jpg` (`figure-4-1.jpg`, `figure-5-2.jpg`, `figure-6-3.jpg`, `figure-7-4.jpg`), not `formula-...`.
- Ground truth: the author read pages 4 to 7 of the PDF. The paper has 7 display equation lines: attention (1) on p4; `MultiHead(Q,K,V)` and `where head_i = ...` on p5 (not numbered); FFN (2) on p5; the two positional-encoding lines on p6 (not numbered); learning rate (3) on p7. (Inline math such as `d_k = d_v = d_model/h = 64` was not counted.)

| equation | page | arrives as |
|---|---|---|
| attention (1) | 4 | Formula |
| MultiHead(Q,K,V) | 5 | UncategorizedText |
| head_i = Attention(...) | 5 | UncategorizedText (the partition holds only the fragment "where headi = Attention(QW Q") |
| FFN (2) | 5 | Formula |
| PE sin and PE cos | 6 | one Formula element holding both lines |
| learning rate (3) | 7 | Formula |

  So 5 of 7 equation lines (4 of 6 elements) arrive as `Formula`; the multi-head pair arrives as `UncategorizedText`, none as `NarrativeText`, none is missed outright. The partition text is garbled linearisation (`QKT √ dk`, `d−0.5 model`), not LaTeX.
- Heuristic (the inline loop in `s02_formulas.py`, scored by `score()`): a text-like element (Formula, NarrativeText, UncategorizedText, ...) is flagged when it has an `=`, is at most 160 characters, starts right of 0.2 of the page width (display equations are indented), and either ends in an equation number `(n)` or is horizontally centered with math-symbol density at least 0.07 and at most 4 words of 4+ letters. Counts (`heuristic` in the JSON): TP 6 flagged elements contain a ground-truth equation, FP 0, FN 0 equations missed (7 of 7 covered; 2 of the 6 TP, the `MultiHead` and `where head_i` elements, are `UncategorizedText` that native `Formula` missed). TP and FP count elements, FN counts equations.
- Limitation: n = 7 equations on one paper, and the rule and its thresholds were written after reading this partition. Treat 6/0/0 as an upper bound; it says nothing about precision on other papers. The native `Formula` label alone (`native_formula_label` in the JSON) gives TP 4 elements, FP 0, FN 2 equations (`multihead`, `head_i`).
- Verdict: confirmed (Formula accepted; 5/7 equation lines native; heuristic recovers the rest on this paper only).

## S3: chunker comparison

- Command: `python s03_chunkers.py` (same worker container as S1; reads the cached 350 dpi partition via `common.cached_partition()`, no re-partition; runs in 0.1 s). Output: `examples/data/spike-results/s03.json` (every number below is read from it). Source for the text strategies: the 264-element partition's non-empty texts joined with `"\n\n"` (42,216 chars). Tokens are counted with tiktoken `cl100k_base` (the `text-embedding-3` encoding); `o200k_base` counts are in the JSON and differ little (for example the (c) maximum is 868 with o200k against 875 with cl100k).
- Pinned 0.27.38 signatures (printed by the script into the JSON): `chunk_by_title(elements, *, combine_text_under_n_chars, include_orig_elements, max_characters, max_tokens, multipage_sections, new_after_n_chars, new_after_n_tokens, overlap, overlap_all, tokenizer, repeat_table_headers, skip_table_chunking, isolate_table)`; `chunk_elements` is the same without `combine_text_under_n_chars` and `multipage_sections`. So native token mode exists (`max_tokens`, `new_after_n_tokens`, `tokenizer`); the docs site does not mention it, only the docstrings do (`base.py`: "`max_tokens` ... Requires `tokenizer` to be specified. Mutually exclusive with `max_characters`"; `ChunkingOptions._validate` raises `'tokenizer' is required when using 'max_tokens'`).
- Spec §3 "4000/3000/0/True/True" maps to `max_characters=4000, new_after_n_chars=3000, combine_text_under_n_chars=0, multipage_sections=True, include_orig_elements=True` (plus `overlap=0`, the default). `combine_text_under_n_chars` must be passed: unset it defaults to `max_characters` and merges small pre-chunks (docstring). Token runs use `max_tokens=1000, new_after_n_tokens=750` (roughly 4000/3000 chars; my choice, not from the spec), `overlap=0`; basic uses `max_characters=4000, new_after_n_chars=3000, overlap=0`; recursive uses `chunk_size=4000, chunk_overlap=200` (chars) and `from_tiktoken_encoder("o200k_base", chunk_size=1000, chunk_overlap=100)`; element count uses `n=10, overlap=2`.

| strategy | chunks | chars min / median / max | tokens min / median / max | tables atomic | `orig_elements` with coordinates | visual-only dropped | conclusion |
|---|---|---|---|---|---|---|---|
| (a) `chunk_by_title` 4000/3000/0 | 37 (33 CompositeElement, 4 Table) | 9 / 657 / 3206 | 2 / 233 / 980 | 4/4 | yes, 264/264 | none | native API |
| (b) `chunk_elements` basic 4000/3000 | 18 (14 CompositeElement, 4 Table) | 235 / 2891.5 / 3540 | 82 / 652.5 / 1137 | 4/4 | yes, 264/264 | none | native API |
| (c) `chunk_elements` tokens 1000/750, `cl100k_base` | 19 (15 CompositeElement, 3 Table, 1 TableChunk) | 235 / 2308 / 4322 | 82 / 505 / 875 | 4/4 | yes, 264/264 | none | native API (overlap unit below) |
| (c) same, `o200k_base` | 19 (same types) | 235 / 2308 / 4322 | 82 / 505 / 875 (o200k: 84 / 506 / 868) | 4/4 | yes, 264/264 | none | native API; same boundaries as cl100k here |
| (d) `RecursiveCharacterTextSplitter` 4000/200 chars | 12 | 1529 / 3777.5 / 3984 | 715 / 856.5 / 1846 | 4/4 (substring test) | no | the 1 Image with empty text is absent from the input; the other 6 Images enter only as their text; no crops, no coordinates | explicit code (text only, provenance lost) |
| (d) `from_tiktoken_encoder("o200k_base")` 1000/100 | 13 | 1797 / 3343 / 4649 | 867 / 948 / 983 | 4/4 (substring test) | no | same as above | explicit code, and `add_start_index` breaks (below) |
| (e) `chunk_by_element_count` n=10, overlap=2 | 46 | 0 / 616.5 / 2940 | 0 / 263 / 766 | 4/4 (each alone) | yes, 312/312 (overlap copies counted twice) | none | explicit code, about 30 lines |

- "Tables atomic" for (a) to (c): for each of the 4 source Tables some chunk has `orig_elements` equal to that Table alone. The 4 tables are 235, 494, 497 and 602 characters (`table_chars`). In the two token-mode runs one of the 4 tables comes back typed `TableChunk` instead of `Table` (`chunk_types`); I did not investigate why, so treat table handling above the token limit as untested here.
- `chunk_by_title` with `combine_text_under_n_chars=0` keeps every title boundary, which gives many small chunks (min 9 chars, median 657): the 4 Formulas sit in 4 chunks and the 7 Images in 4 chunks, and no chunk consists only of Formulas or only of Images (`Formula_elements_chunks`, `Image_elements_chunks` in the JSON, read from `orig_elements`). So the T09 association step must read `orig_elements`; Formula and Image are not atomic in `chunk_by_title`.
- Chunk-level metadata drops per-element coordinates; they are only reachable through `metadata.orig_elements` (all 264 originals recovered with coordinates in (a) to (c)).
- Element-count: the 0-char minimum is a group holding only an empty-text element (the one Image with empty text). Images and Tables are one group each by design and never serve as overlap.
- Token-mode overlap unit (source + test; probes in `overlap_unit_probes`, one long NarrativeText cut by the oversized-text splitter, overlap measured as the longest suffix of a chunk that starts the next):
  - Source: `ChunkingOptions.overlap` docstring says "The number of characters to overlap text when splitting chunks mid-text". In token mode, `_TextSplitter._split_by_tokens` calls `_get_token_overlap_tail(fragment, overlap)` ("token-based overlap: find tail with ~overlap tokens"), so mid-text splits use tokens. The whole-element path with `overlap_all=True` uses `PreChunk.overlap_tail`, which is `self._text[-overlap:]`, characters, regardless of mode.
  - Test, mid-text split: `max_characters=400, overlap=50` shared 48 to 49 chars (6 to 17 tokens); `max_tokens=100, overlap=20, tokenizer=cl100k_base` shared 14 to 21 tokens (55 to 142 chars), so tokens, approximately and never above the value.
  - Test, `overlap_all=True` with `max_tokens=150, overlap=20`: shared 19 to 110 chars (3 to 20 tokens); with `max_characters=600, overlap=50, overlap_all=True` the shared text is 48 to 50 chars. So overlap in token mode is tokens for split oversized text and characters for `overlap_all` between whole-element chunks. Mixed units in one option: for T09, either do not use `overlap_all` with token mode or write explicit token windows.
- `add_start_index` (`RecursiveCharacterTextSplitter`, slicing the source at each reported index and comparing): characters mode 12/12 exact. `from_tiktoken_encoder` mode 7/13 exact; the other 6 chunks report `start_index = -1` (`start_index_minus_one` = 6). Cause (langchain-text-splitters 1.2.0, `base.py` `create_documents`): the search start is `index + previous_chunk_len - self._chunk_overlap`, which treats the overlap as characters; with a token overlap of 100 (about 400 chars) the search begins past the real start and `find` returns -1. So `add_start_index` is only reliable when the overlap is in characters.
- Verdict: confirmed with changes. Native (`chunk_by_title`, basic, token mode) keep `orig_elements` with coordinates and tables whole; text splitters lose provenance and need explicit code to map back; the element-count function is 30 lines of explicit code and keeps elements intact. The research note's open question (token overlap unit) is answered above. Caveats: one paper, tables never exceed the limit, token sizes chosen by me.

## S4: coordinates and crops

- Command: `python s04_coords.py` (needs the cached partition). Output: `examples/data/spike-results/s04-coords.json`; crops in `docs/spike-assets/` (git-ignored, see below).
- Coordinate system: all 264 elements have coordinates, `system` is `PixelSpace`, `layout_width x layout_height` = 2975 x 3850 on every page, which is exactly 350/72 (4.8611) times the 612 x 792 pt page.
- Conversion (`pt_rect` in `s04_coords.py`): `x_pt = x_px * page_width_pt / layout_width`, same for y. Check on the real paper against PyMuPDF `get_text("words")`: for 148 text elements (NarrativeText, ListItem, Title) the converted box vs the union of words whose centre lies inside it has IoU median 0.969, min 0.875, none below 0.5. Example: Figure 1 px `(955.5, 350.0)-(2019.5, 1917.3)` -> `(196.6, 72.0)-(415.4, 394.4)` pt.
- Origin (tested, unrotated page): a red square drawn at `Rect(0,0,50,50)` renders red at pixel (5,5) and white at (5, height-5); a word inserted at baseline y=100 has `y0` = 87.1. Top-left origin, y grows downward.
- Crops: `Page.get_pixmap(clip=Rect, dpi=110)`. Figure 1 (p3, 335 x 493 px, 47,186 bytes), Figure 2 (p4, union of the two Image boxes, 447 x 283 px, 28,198 bytes), equation (1) (p4, 445 x 41 px, 4,326 bytes) and Table 1 (p6, the first `Table` element, 577 x 113 px, 15,929 bytes) were opened and show the intended content (full architecture diagram; the two attention diagrams, with some white margin; `Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V (1)`; the four-row layer-type complexity table with its header). The PNGs are git-ignored (the arXiv licence does not confirm redistribution, S11): `docs/spike-assets/{fig1-transformer-architecture,fig2-attention,eq1-attention,table1}.png`, regenerate with the command above.
- Synthetic rotated and CropBox PDFs (PyMuPDF-generated, 612 x 792 page, red square at 100,100 to 200,160 and a text paragraph below it, each run through hi_res), `Page.rotation_matrix` verified on the red square for all five cases:
  - hi_res honours the CropBox: with CropBox (50,60,400,500) the layout size is 1702 x 2139 px (= 350 x 440 pt at 350 dpi) and `page.rect` is `(0,0,350,440)`; scaling by `page.rect` works (IoU with `get_text` words 0.895).
  - hi_res does not follow `/Rotate`: with `set_rotation(90)` the layout stays 2975 x 3850 (portrait) and the element box is identical to the unrotated page, i.e. it is in the unrotated space that `get_text()` also uses, while `page.rect` is 792 x 612. Scaling by `page.rect` (naive) gives IoU 0.161 against the displayed text (0.232 with CropBox + rotate 90); scaling by the unrotated size and then mapping with `page.rotation_matrix` gives 0.991 (0.930 with CropBox).
  - `get_pixmap(clip=)` takes displayed (rotated) coordinates; the red box read from a render, used as clip, gave a 100 percent red crop in all five cases. `rotation_matrix` maps the unrotated, CropBox-relative square onto the displayed one in all five cases (e.g. rotate90: `(100,100,200,160)` -> `(632,100,692,200)`).
  - Rule: scale by the unrotated page size (swap `page.rect` width and height when `page.rotation` is 90 or 270), then multiply by `page.rotation_matrix` before `get_pixmap(clip=)`; at rotation 0 and without a CropBox it is the identity, which is the case for the paper.
- Verdict: confirmed with a change: the documented formula holds for unrotated pages (the paper); rotated pages need the unrotated-size scale plus `rotation_matrix`, CropBox needs nothing extra.

## S5: structured output with an image (live)

**Blocked: waits on owner to add OPENAI_API_KEY to .env.** No `.env` and no key exist in the repo or the worktree, so nothing was called and no number is recorded.

- Script: `backend/spikes/s05_structured_vision.py` (marker `live`; it exits with a message when the key, the model or the S4 crop is missing). One `ChatOpenAI(model=$OPENAI_CHAT_MODEL, timeout=60, max_retries=1).with_structured_output(FigureSummary, method="json_schema", include_raw=True, strict=True)` call with a text block plus a `data:image/png;base64` `image_url` block (`detail: high`) of the Figure 2 crop (`docs/spike-assets/fig2-attention.png`, from S4). It records: the parsed object and `parsing_error`; `additional_kwargs["refusal"]`; `raw.usage_metadata` fields; the nullable optional field (`text_in_image: str | None`) under `strict=True`; whether `temperature=0` is accepted (`BadRequestError` text if rejected); `tiktoken.encoding_for_model(<id>)` or the `KeyError` plus the `o200k_base` fallback. The key is read by `ChatOpenAI` from the environment and never printed. A forced refusal is not provoked: refusals are only recorded if one occurs.
- Default model: `gpt-6.2-astra`, set in `.env.example` as `OPENAI_CHAT_MODEL`. Read on 2026-11-29: https://developers.openai.com/api/docs/models says "If you're not sure where to start, use GPT-6.2 Astra" and that the latest models take text and image input; https://developers.openai.com/api/docs/models/gpt-6.2-astra lists `image_input` and `structured_outputs` among its features. The page does not mention `temperature`, so that stays open until the run. This is documentation, not a measured result.
- Rerun (after adding the key to `.env`; compose passes it to the worker):

```
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec worker sh -c 'cd /repo/backend/spikes && python s05_structured_vision.py'
```

  (The task text's `docker compose run --rm -e OPENAI_API_KEY worker python -m spikes.s05_structured_vision` does not work: the worker image does not contain `backend/spikes`, which the spike override mounts at `/repo`.)
- Verdict: blocked. It is listed on the board card.

## S6: Chroma through langchain_chroma (D22)

- Command: `python s06_chroma.py`, then `docker compose restart chroma` and `python s06_chroma.py after-restart` (same worker-container setup as above; Chroma at `chroma:8000`, no OpenAI calls: fixed-seed random vectors and a deterministic fake `Embeddings`), and on the host `python3 backend/spikes/s06_image_checks.py`. Output: `examples/data/spike-results/s06.json`, `s06-restart.json`, `s06-image.json`. Packages (`s06.json` `packages`, all locked in `backend/pyproject.toml` and `uv.lock`; the worker image was rebuilt from that lock for this run): chromadb 1.5.9, langchain-chroma 1.2.0, langchain-core 1.8.5, langchain-classic 1.1.0, numpy 2.5.5. The server is the `chromadb/chroma:1.5.9` image tag; `client.get_version()` returns `1.0.0`, which is the API version, so the run does not show the server's own version beyond the tag. Script wall time 0.21 s, peak RSS 832.1 MiB.
- Image facts (`s06-image.json`): `docker manifest inspect` lists platforms ['linux/amd64', 'unknown/unknown', 'linux/arm64', 'unknown/unknown'] for `chromadb/chroma:1.5.9` (the `unknown/unknown` entries are attestation manifests), so the tag exists; `redis:8.12.0` also exists (16 manifest entries) and the compose redis reports `Redis server v=8.12.0`. `command -v` exit codes in the chroma container: {'bash': 0, 'curl': 1, 'python3': 1, 'wget': 1} (0 = found), so there is no curl, python3 or wget, only bash. The compose healthcheck (bash `/dev/tcp`, hand-written `GET /api/v2/heartbeat`, `grep ' 200 '`) already works with that, so `compose.yaml` was not changed: the same probe exits 0 for `/api/v2/heartbeat` and 1 for `/api/v2/nope`, and the container health is `healthy`.
- Cosine (raw client, `create_collection(name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)`): `collection.configuration` reads back `space: cosine` (the full readbacks are in `s06.json`); a collection created without it reads back `l2`. The legacy `metadata={"hnsw:space": "cosine"}` is **honoured** in 1.5.9: its `configuration` reads back cosine and its top-1 distance (0.412419) equals the cosine one. Passing both is accepted without an error (`accepted`). The l2 collection returned 5.2629 for the same query where the by-hand cosine distance is 0.412419.
- Distance: for the top 3 of 20 random 8-d vectors, Chroma distances `[0.41241896, 0.49245733, 0.8304642]` vs by hand `1 - a.b/(|a||b|)` `[0.41241896, 0.49245731, 0.83046419]`, max abs diff 1.7e-08. So cosine distance = 1 - cosine similarity (float32 precision).
- Metadata (raw `upsert`, `metadata_types`): str, int, float, bool accepted; lists of one type (str or int) **accepted** (they round-trip, and `{"tags": {"$contains": "x"}}` matched 20 of 20); empty list, mixed-type list, nested list and dict rejected with `ValueError`. `None` for a key is accepted and the key is **not stored** (`none_value_key_stored` False, the other key kept: True). `$and` of `{"kb": "a"}` and `{"page": {"$gte": 10}}` returned only matching rows (['v11', 'v13', 'v15', 'v17', 'v19']). `get_max_batch_size()` = 5461. A 9-d vector into an 8-d collection: `InvalidArgumentError: Collection expecting embedding with dimension of 8, got 9`.
- Anomaly, list metadata leaks across collections (`metadata_leak_after_delete_collection`): with a metadata key unique to the run, a collection holding a **list** value is deleted; a record then upserted into a collection that was created *before* that delete came back with the deleted collection's key (`True`), while one created *after* did not (`False`). The same test with a scalar value leaked nothing (`{'created_before_delete': False, 'created_after_delete': False}`). The result was the same in 4 consecutive runs. Earlier, while the none-value readback showed stray `tags` keys, ad hoc probes (not recorded in a JSON) saw the same on records of brand-new collections, and a fresh `chromadb/chroma:1.5.9` container without a volume showed it only after deleting a collection that held a list; the exact scope was not characterised. Practical rule for D22: do not put lists in metadata (use scalars, or a joined string), especially where collections are deleted and recreated.
- Restart (`s06-restart.json`): after `docker compose restart chroma` the 5-vector collection is still there: count 5 (before: 5), configuration still `cosine`.
- D22, `langchain_chroma.Chroma(client=HttpClient, collection_name=..., embedding_function=..., ...)`:
  - Cosine is set with **either** `collection_configuration={"hnsw": {"space": "cosine"}}` or `collection_metadata={"hnsw:space": "cosine"}`; both read back cosine through `client.get_collection(name).configuration` (`s06.json` `langchain.collection_configuration_readback` and `collection_metadata_readback`). Use `collection_configuration` (the 1.x way).
  - `add_documents(docs, ids=ids)` twice: 10 rows after two adds of 10 ids (idempotent), and the changed texts replaced the old ones (`c0` is now `chunk 0 v2`).
  - `similarity_search_with_score(q, k=3, filter={"kb": "b"})` returns `(Document, distance)`: all hits match the filter and the scores `[0.331349, 0.525636, 0.762273]` equal the by-hand `1 - cosine` `[0.331349, 0.525636, 0.762273]`. `similarity_search_with_relevance_scores` returns `1 - distance` here (`[0.6687, 0.4744, 0.2377]`), which must not be shown as a normalised similarity. A compound `{"$and": [...]}` filter works (3 hits).
  - `store.get(include=["embeddings","documents","metadatas"], limit=4, offset=0/4)`: pages of [4, 4], disjoint (True); `embeddings` is a numpy array (`ndarray`) of dim 8 equal to what the embedder produced (True); `where=` works (`['c1', 'c3', 'c5', 'c7', 'c9']`).
  - `CacheBackedEmbeddings`: without it the embedder was called twice with 10 texts (`[10, 10]`). With `CacheBackedEmbeddings.from_bytes_store(inner, InMemoryByteStore(), namespace=...)` as the store's `embedding_function`: the embed stage (`embed_documents(texts)`) made `[10]` underlying call; two `add_documents` calls afterwards left it at `[10]`. So the index step does not re-embed, and the ~10-line fallback is not needed. Query embeddings are **not** cached by default: two identical searches made 2 `embed_query` calls (`query_embedding_cache=True` exists; not tested).
  - Cleanup: `delete(ids=[...])` left 8 of 10; `delete_collection()` removed the collection (`listed_after_delete_collection` is `[]`, the s06 collections still listed after cleanup).
- Finding: `CacheBackedEmbeddings` is not in `langchain-core` or `langchain-chroma`; it lives in `langchain_classic.embeddings` (package `langchain-classic`). It is now a direct, pinned dependency in `backend/pyproject.toml` (with `langchain-chroma` and `langchain-core` pinned to the verified versions).
- Operations that needed the raw `chromadb` client: listing collections (`list_collections`), reading a collection's `configuration`, `get_max_batch_size()`, and `count()` (only via the private `store._collection`). Everything else (add with ids, search with score and filter, `get` with embeddings and pagination, `delete`, `delete_collection`) went through `Chroma`.
- Verdict: confirmed with changes: D22 works as planned on the pinned versions; changes: add `langchain-classic` for `CacheBackedEmbeddings` (done), set cosine with `collection_configuration`, avoid list metadata (leak above) and `None` values (not stored; omit the key), and do not rely on the default query-embedding cache.

## S7: SQLite WAL contention between processes

- Command: `python s07_sqlite_wal.py /data/s07 volume` (leg 1: the `app_data` compose named volume, ext4 in the Docker VM) and `python s07_sqlite_wal.py /repo/examples/data/s07-bind bind-mount` (leg 2: the repo bind mount, which Docker Desktop serves from macOS through the VM file sharing). Both legs ran inside the worker container; no run was made natively on macOS, so "host leg" here means the bind mount. Output: `s07-volume.json`, `s07-bind-mount.json`.
- Setup: one WAL database, N writer processes (`multiprocessing` spawn, one connection each, `synchronous=NORMAL`, started together at a barrier). Every transaction first reads (`SELECT count(*)`, as an ORM session does) and then inserts. `short` = 300 transactions of 1 row per writer (an API request); `long` = 3 transactions per writer, each 100 rows then the lock held 1.0 s before commit (a worker stage doing other work inside the transaction); `mixed` = one `long` writer and three `short` writers. Variables: `busy_timeout` 5000 and 30000 ms (`sqlite3.connect(timeout=)`), `BEGIN IMMEDIATE` vs plain (deferred) `BEGIN`, N = 2, 4, 8. A `locked` is one transaction that failed with `database is locked` (counted, rolled back, not retried).
- Findings (both legs, 28 cells each):
  - Deferred `BEGIN` + read first fails at once and ignores `busy_timeout`: with 2 writers (5000 ms, volume) one writer lost 300 of 600 short transactions and the 30000 ms cell lost the same number of transactions as the 5000 ms one (the table); the failed short transactions took at most 7.5 ms (max short-txn column over all deferred short cells). The plan's read-then-write sessions must therefore open write transactions with `BEGIN IMMEDIATE`. (Cause per the SQLite docs: a read transaction that cannot be upgraded to a write returns BUSY without calling the busy handler; not tested separately.)
  - With `BEGIN IMMEDIATE`, `busy_timeout` 30000 gave 0 locked in all 14 cells of both legs (short, long and mixed), including 8 writers each holding the lock 1 s (about 26.44 s wall). With 5000 ms, `short` and `mixed` never failed, but `long` failed once the queue exceeded 5 s: 0 of 6 transactions with 2 writers, 2 of 12 with 4, 9 of 24 with 8 (same on the bind mount: 0, 2, 9).
  - The queue is not fair: in `mixed` with `BEGIN IMMEDIATE`, the slowest short transaction took 3110.4 to 3251.7 ms while the worker held the lock for 3 x 1 s, though short transactions are fast otherwise (p99 in the JSON roles).
  - Throughput is bound by the lock, not by N: with `BEGIN IMMEDIATE`, short transactions 311 to 964 rows/s (more writers, more rows/s), long ones 76 to 91 rows/s whatever N.
  - The two legs are indistinguishable for `BEGIN IMMEDIATE`: long x8 at 30000 ms 26.44 s (volume) vs 26.35 s (bind mount); short x8 964 vs 873 rows/s. Deferred cells only differ in how many instantly failing transactions won a race. No storage-dependent behaviour was found on the bind mount.
- Recommendation for T03: open the connection with `timeout=30` (busy_timeout 30000 ms), `journal_mode=WAL`, `synchronous=NORMAL`; start every write transaction with `BEGIN IMMEDIATE` (SQLAlchemy: `isolation_level=None` plus an explicit `BEGIN IMMEDIATE` in the `begin` event); keep write transactions to the database work only (no model or network call inside); bound the worst-case wait as writers x longest hold < 30 s; on `database is locked` retry the whole transaction at most 3 times with a short backoff, then fail the task. Worker write concurrency: one writing task at a time per worker process (`-c 1`, as `celery_app` already has prefetch 1) is enough, since throughput does not rise with more long writers.
- Caveats: one machine, tiny rows, `time.sleep` stands in for the work done while holding the lock, and each cell ran once.

### S7 volume leg (`/data/s07`, compose volume)

| kind | writers | busy_timeout ms | BEGIN | locked | rows committed / expected | wall s | rows/s | max short-txn ms |
|---|---|---|---|---|---|---|---|---|
| short | 2 | 5000 | IMMEDIATE | 0 | 600 / 600 | 1.81 | 331 | 34.4 |
| long | 2 | 5000 | IMMEDIATE | 0 | 600 / 600 | 7.82 | 77 | - |
| short | 4 | 5000 | IMMEDIATE | 0 | 1200 / 1200 | 2.07 | 580 | 93.0 |
| long | 4 | 5000 | IMMEDIATE | 2 | 1000 / 1200 | 11.97 | 84 | - |
| short | 8 | 5000 | IMMEDIATE | 0 | 2400 / 2400 | 2.51 | 956 | 233.3 |
| long | 8 | 5000 | IMMEDIATE | 9 | 1500 / 2400 | 17.31 | 87 | - |
| short | 2 | 5000 | DEFERRED | 300 | 300 / 600 | 1.79 | 168 | 1.5 |
| long | 2 | 5000 | DEFERRED | 3 | 300 / 600 | 4.74 | 63 | - |
| short | 4 | 5000 | DEFERRED | 900 | 300 / 1200 | 1.97 | 152 | 5.2 |
| long | 4 | 5000 | DEFERRED | 9 | 300 / 1200 | 4.83 | 62 | - |
| short | 8 | 5000 | DEFERRED | 2100 | 300 / 2400 | 2.39 | 126 | 7.5 |
| long | 8 | 5000 | DEFERRED | 21 | 300 / 2400 | 5.08 | 59 | - |
| short | 2 | 30000 | IMMEDIATE | 0 | 600 / 600 | 1.82 | 330 | 34.0 |
| long | 2 | 30000 | IMMEDIATE | 0 | 600 / 600 | 7.78 | 77 | - |
| short | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 2.02 | 594 | 86.8 |
| long | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 13.9 | 86 | - |
| short | 8 | 30000 | IMMEDIATE | 0 | 2400 / 2400 | 2.49 | 964 | 237.5 |
| long | 8 | 30000 | IMMEDIATE | 0 | 2400 / 2400 | 26.44 | 91 | - |
| short | 2 | 30000 | DEFERRED | 300 | 300 / 600 | 1.8 | 167 | 2.0 |
| long | 2 | 30000 | DEFERRED | 3 | 300 / 600 | 4.8 | 62 | - |
| short | 4 | 30000 | DEFERRED | 900 | 300 / 1200 | 1.95 | 154 | 2.7 |
| long | 4 | 30000 | DEFERRED | 9 | 300 / 1200 | 4.83 | 62 | - |
| short | 8 | 30000 | DEFERRED | 2100 | 300 / 2400 | 2.39 | 126 | 3.5 |
| long | 8 | 30000 | DEFERRED | 21 | 300 / 2400 | 5.11 | 59 | - |
| mixed | 4 | 5000 | IMMEDIATE | 0 | 1200 / 1200 | 5.08 | 236 | 3125.7 |
| mixed | 4 | 5000 | DEFERRED | 900 | 300 / 1200 | 4.83 | 62 | 0.1 |
| mixed | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 5.2 | 231 | 3251.7 |
| mixed | 4 | 30000 | DEFERRED | 603 | 300 / 1200 | 1.94 | 155 | 6.5 |

### S7 bind-mount leg (`/repo/examples/data/s07-bind`)

| kind | writers | busy_timeout ms | BEGIN | locked | rows committed / expected | wall s | rows/s | max short-txn ms |
|---|---|---|---|---|---|---|---|---|
| short | 2 | 5000 | IMMEDIATE | 0 | 600 / 600 | 1.93 | 311 | 55.3 |
| long | 2 | 5000 | IMMEDIATE | 0 | 600 / 600 | 7.89 | 76 | - |
| short | 4 | 5000 | IMMEDIATE | 0 | 1200 / 1200 | 2.2 | 545 | 132.2 |
| long | 4 | 5000 | IMMEDIATE | 2 | 1000 / 1200 | 12.03 | 83 | - |
| short | 8 | 5000 | IMMEDIATE | 0 | 2400 / 2400 | 2.64 | 909 | 445.0 |
| long | 8 | 5000 | IMMEDIATE | 9 | 1500 / 2400 | 17.49 | 86 | - |
| short | 2 | 5000 | DEFERRED | 300 | 300 / 600 | 1.88 | 160 | 2.5 |
| long | 2 | 5000 | DEFERRED | 3 | 300 / 600 | 4.82 | 62 | - |
| short | 4 | 5000 | DEFERRED | 1186 | 14 / 1200 | 2.07 | 7 | 3.8 |
| long | 4 | 5000 | DEFERRED | 9 | 300 / 1200 | 4.92 | 61 | - |
| short | 8 | 5000 | DEFERRED | 2301 | 99 / 2400 | 2.47 | 40 | 3.6 |
| long | 8 | 5000 | DEFERRED | 21 | 300 / 2400 | 5.15 | 58 | - |
| short | 2 | 30000 | IMMEDIATE | 0 | 600 / 600 | 1.87 | 321 | 54.2 |
| long | 2 | 30000 | IMMEDIATE | 0 | 600 / 600 | 7.83 | 77 | - |
| short | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 2.19 | 548 | 192.5 |
| long | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 14.1 | 85 | - |
| short | 8 | 30000 | IMMEDIATE | 0 | 2400 / 2400 | 2.75 | 873 | 544.7 |
| long | 8 | 30000 | IMMEDIATE | 0 | 2400 / 2400 | 26.35 | 91 | - |
| short | 2 | 30000 | DEFERRED | 300 | 300 / 600 | 1.85 | 162 | 4.1 |
| long | 2 | 30000 | DEFERRED | 3 | 300 / 600 | 4.8 | 62 | - |
| short | 4 | 30000 | DEFERRED | 900 | 300 / 1200 | 2.07 | 145 | 6.2 |
| long | 4 | 30000 | DEFERRED | 9 | 300 / 1200 | 4.94 | 61 | - |
| short | 8 | 30000 | DEFERRED | 2291 | 109 / 2400 | 2.34 | 47 | 2.9 |
| long | 8 | 30000 | DEFERRED | 21 | 300 / 2400 | 5.2 | 58 | - |
| mixed | 4 | 5000 | IMMEDIATE | 0 | 1200 / 1200 | 5.25 | 229 | 3240.6 |
| mixed | 4 | 5000 | DEFERRED | 770 | 133 / 1200 | 2.11 | 63 | 3.8 |
| mixed | 4 | 30000 | IMMEDIATE | 0 | 1200 / 1200 | 5.2 | 231 | 3110.4 |
| mixed | 4 | 30000 | DEFERRED | 777 | 126 / 1200 | 2.09 | 60 | 3.9 |

## S8: Celery 5.7, redis-py and worker-loss redelivery

- Command: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -e PYTHONPATH=/app -e REDIS_URL=redis://redis:6379/1 worker sh -c 'cd /repo/backend/spikes && python s08_celery.py'`. It imports the product's `app.worker.celery_app` (so the settings below are the product's), starts its own `celery -A s08_celery worker -Q s08 -c 1` on Redis database 1 and its own queue (the compose worker is untouched), and kills processes mid-task. It refuses to run unless `REDIS_URL` is the compose `redis` host on a database other than 0, because it flushes that database. Output: `s08.json`.
- Versions: celery 5.7.0, kombu 5.7.0, redis-py 8.2.0, billiard 4.3.2, vine 5.1.0; Redis server 8.12.0. `redis.ping()` True, a kombu `SimpleQueue` put/get round trip returned `{'hello': 'kombu'}`, and a Celery task sent to the worker ran (`celery_task_roundtrip`: True). The locked redis-py works with Celery 5.7.0 and kombu 5.7.0.
- Settings in force (`conf`): `task_acks_late` True, `task_reject_on_worker_lost` True, `worker_prefetch_multiplier` 1, `broker_transport_options` {'visibility_timeout': 14400}.
- Kill tests (a task that records its start and its completion in Redis lists, sleeping 6 s in between; SIGKILL after it started; redelivery waited for up to 20 s):

| case | starts | completions | redelivered after | queue / unacked after |
|---|---|---|---|---|
| pool child killed, `acks_late` + `reject_on_worker_lost` (product settings) | 2 | 1 | 0.2 s | 0 / 0 |
| pool child killed, `acks_late` only (control) | 1 | 0 | never | 0 / 0 |
| whole worker (main + child) killed, product settings | 1 | 0 | never within 20 s | 0 / 1 |

  - With the product settings the task was redelivered 0.2 s after the kill and completed exactly once. Without `reject_on_worker_lost` the task is lost (no rerun), so the setting is needed.
  - If the whole worker process dies (container OOM-kill or `docker kill`), the message stays in Redis's `unacked` hash and was not redelivered within 20 s; it would come back only after `visibility_timeout` (14400 s), which was not waited out. The pipeline therefore needs its own recovery for stuck runs instead of relying on Celery for that case.
- Redis tag: `redis:8.12.0` is what compose uses; the manifest check and server version are in `s06-image.json` (above).
- Verdict: confirmed: the locked versions work together and `acks_late` + `reject_on_worker_lost` redelivers after a pool-child SIGKILL; whole-worker death is not covered by it.

## S9: PyMuPDF and dependency licences

Read on 2026-11-29.

- PyMuPDF 2.2 (the locked version): PyPI metadata (https://pypi.org/pypi/PyMuPDF/json) says "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License". https://pymupdf.readthedocs.io/en/latest/about.html says PyMuPDF and MuPDF are "available under both, open-source AGPL and commercial license agreements" and names Artifex as the exclusive commercial licensing agent.
- AGPL-3.0 section 13 (https://www.gnu.org/licenses/agpl-3.0.txt): "if you modify the Program, your modified version must prominently offer all users interacting with it remotely through a computer network ... an opportunity to receive the Corresponding Source". The clause applies to a modified PyMuPDF. Whether importing it into this application makes the application a covered work is a legal question this spike does not answer; the conservative reading is that distributing the application, or offering it as a network service, requires AGPL-compatible terms or a commercial licence.
- Other major dependencies (PyPI metadata of the locked versions, https://pypi.org/pypi/<name>/json; npm registry for next): unstructured 0.27.38 Apache-2.0; chromadb 1.5.9 Apache-2.0 (classifier); langchain-core 1.8.5, langchain-chroma 1.2.0, langchain-openai 1.8.5, langchain-classic 1.1.0, langchain-text-splitters 1.2.0 MIT; celery 5.7.0 BSD-3-Clause; fastapi 0.165.0 MIT; next 16.4.6 MIT (https://registry.npmjs.org/next/16.4.6). All permissive, so PyMuPDF is the only copyleft dependency found. Not checked: transitive dependencies (torch, onnxruntime, opencv, the other npm packages) and the licences of the Hugging Face model weights hi_res downloads (S1).
- Implication: if PyMuPDF stays, the repository would have to be AGPL-3.0 (or a commercial Artifex licence bought). A permissive licence (MIT, Apache-2.0) needs PyMuPDF replaced; `pypdfium2` (PyPI lists BSD-3-Clause and Apache-2.0) is the named fallback, and its rendering and clip API have not been researched or tried here. **No licence is chosen**: the decision stays with T20 and the owner.
- Verdict: confirmed (dual licence as stated in the research note; the AGPL fallback is named, not evaluated).

## S12: T08 partitioning checks (worker image)

Run on 2026-11-29 in the worker image built from this branch (`unstructured[pdf,docx]==0.27.38`), the paper `1706.03762v7` (sha256 in S11). Probe scripts are not committed; each wrote its result to `examples/data/spike-results/t08-s12-*.json` (git-ignored), and the numbers below are read from those files. Spec section 2 holds the same answers in design terms.

- Command pattern: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker python - < probe.py`, `PDF_RENDER_DPI=200`, `strategy="hi_res"`, `infer_table_structure=True`, `extract_image_block_types=["Image","Table"]`, `languages=["eng"]`.
- Item 1, spawn from a Celery prefork child: `celery -A probe worker -c 1 --max-memory-per-child=1500000`, a task that calls `multiprocessing.get_context("spawn").Process(...).start()`: `AssertionError: daemonic processes are not allowed to have children`. The same task with `subprocess.run([sys.executable, "-c", "... partition_text ..."])`: returncode 0, 2 elements. Verdict: changed (subprocess is the isolation mechanism).
- Item 2, the paper (`t08-s12-paper-dpi200.json`): 246 elements in 39.2 s; `page_number` 246, `parent_id` 239, `category_depth` 0, duplicate `element_id` values 0. Categories: UncategorizedText 66, NarrativeText 80, ListItem 43, Title 25, Footer 8, Image 7, FigureCaption 5, Formula 5, Table 4, Header 3. `image_path` on 7 of 7 `Image` and 4 of 4 `Table`, none on `Formula`/`FigureCaption`. Crop files: `figure-3-1.jpg`, `figure-4-2.jpg`, `figure-4-3.jpg`, `figure-13-4.jpg`, `figure-14-5.jpg`, `figure-15-6.jpg`, `figure-15-7.jpg`, `table-6-1.jpg`, `table-8-2.jpg`, `table-9-3.jpg`, `table-10-4.jpg` (the trailing number is a running index over the run's crops). Coordinates: `{points, system: "PixelSpace", layout_width: 1700, layout_height: 2200}`. Verdict: confirmed, with `category_depth` absent and the coordinate shape corrected.
- Item 3, formats (`t08-s12-formats.json`): DOCX `Title`, `NarrativeText`, `Table` (`text_as_html` present), no `page_number`, no `PageBreak` (even after `add_page_break()`), no `Image` for an embedded PNG. HTML `Title`, `ListItem` x2, `Table` with `text_as_html`; a data-URI `<img>` gives `Image` with the alt text and the base64 text in no element; `SCRIPT_MARKER` and `STYLE_MARKER` strings in no element. TXT `Title`, `NarrativeText` x2. Verdict: confirmed (DOCX has no page numbers and no images).
- Item 4, synthetic PDFs (`t08-s12-synthetic-fast.json`, crops viewed as a contact sheet): `/Rotate` 90 gives the same boxes and layout (1700 x 2200) as the unrotated page, and the crops show the right content in the unrotated orientation. CropBox (36,200,500,640): layout 1289 x 1223; one embedded image and 9 table-cell texts have y up to 1611 px (beyond the layout), and that image's crop shows table text instead of the picture; the layout-model crops are right. Verdict: changed (rotation fine, CropBox partly wrong).
- Item 5, `fast` on the paper (`t08-s12-fast.json`): 393 elements, all with coordinates, `PixelSpace`, layout 612.0 x 792.0, max x 505.7, max y 752.0. Verdict: confirmed (points, scale 1.0).
- Item 6, failures: `HF_HOME` empty with `HF_HUB_OFFLINE=1` or with `HF_ENDPOINT=http://127.0.0.1:9`: `huggingface_hub.errors.LocalEntryNotFoundError`. `tesseract` not on `PATH`: `unstructured_pytesseract.pytesseract.TesseractNotFoundError`. `pdftoppm` not on `PATH` (tesseract present): no exception, 6 elements. Verdict: confirmed.
- Item 7, pages (viewed renders at 100 dpi): title p1, Figure 1 p3, Figure 2 p4, Tables 1 to 4 on p6, p8, p9, p10, display equations p4 (1), p5 (MultiHead, head_i, (2)), p6 (two lines), p7 (3). Verdict: confirmed; recorded in `backend/tests/fixtures/transformer_expectations.json`.
- Completion (stage on the paper, `t08-paper.json`, written by `backend/tests/integration/test_partition_paper.py -m slow`, command `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend && python -m pytest tests/integration/test_partition_paper.py -m slow'`): 246 elements, 15 pages, images 7, tables 4, formula candidates 5 (native 5, heuristic 0), uncertain 0; artifacts {'elements_enriched': 1, 'formula_crop': 5, 'image': 7, 'raw_partition_json': 1, 'table_image': 4}; stage 40701 ms; peak RSS of the child 2203 MB. All 7 fixture equations found, 0 missed, 0 false positives. Captions: Figure 1, Table 2, Table 4 `FigureCaption`; Figure 2, Table 1, Table 3 `NarrativeText`. Title and 7 sample headings are `Title`. Figure 1 crop and the equation (1) crop were opened and match the page. Stack (`./start.sh -d --wait`, test stages off): the run view counts equal the stage counts at 1440 and 390 px, the elements link total equals 246, artifact ETag equals the SHA-256 of the body, `limit=500` is 422, unknown artifact is 404; after deleting the document the artifact is 404 and no `artifacts/<kb>` directory remains (`find` in the worker). Verdict: confirmed.

## S13: T09 chunking API checks (worker image)

Run on 2026-11-30 in the worker image built from this branch (unstructured 0.27.38, langchain-text-splitters 1.2.0, tiktoken 0.14.0), on the paper partition at `PDF_RENDER_DPI=350` (264 elements). Command: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend/spikes && PDF_RENDER_DPI=350 python s13_chunking_apis.py'`. The script `backend/spikes/s13_chunking_apis.py` wrote `examples/data/spike-results/s13.json` (git-ignored); the numbers below are read from it.

- Item 1, `elements_from_dicts` with only `type`, `element_id`, `text`, `metadata.{page_number, category_depth, parent_id}`: 264 of 264 elements built; ids, categories and texts equal the input; `page_number` kept on 264, `parent_id` on 257, `category_depth` on 0 (the partition output has none, as in S12); an extra metadata key (`image_path`) is accepted. After `chunk_by_title(include_orig_elements=True)`, the ids in `orig_elements` are a subset of the input ids and cover all of them (uncovered categories: none). Verdict: confirmed.
- Item 2, `RecursiveCharacterTextSplitter(keep_separator=...)`: accepts `True`, `False`, `"start"`, `"end"` (stored unchanged). `add_start_index` exact on the paper stream (chunk_size 1000, overlap 100): `True` 54/54, `False` 52/53. Default separators `['\n\n', '\n', ' ', '']`. Verdict: confirmed; `start_index` still needs the `stream[start:start+len]` check from the design (`False` already misses one chunk).
- Item 3, `tiktoken` `decode_with_offsets` (0.14.0): returns `(text, offsets)`; `text` equals the stream and `len(offsets)` equals the token count for both encodings (cl100k_base 11598 tokens, o200k_base 11550). The slice `stream[offsets[a]:offsets[a+100]]` equals `decode(ids[a:a+100])` in 119/119 (cl100k_base) and 118/119 (o200k_base) windows; the one difference is `decode` returning a replacement character where the window ends inside a multi-byte character, while the slice is the true text. Verdict: confirmed (the slice is the exact source text, the decode round trip is not).
- Item 4, `chunk_by_title(overlap=...)`, `max_characters=500`, `new_after_n_chars=400`: overlap 0 and 50 both give 117 chunks; 18 chunks differ, all 18 continuation chunks of a split element, 0 others. Signatures: `chunk_by_title(..., combine_text_under_n_chars, include_orig_elements, max_characters, max_tokens, multipage_sections, new_after_n_chars, new_after_n_tokens, overlap, overlap_all, tokenizer, repeat_table_headers, skip_table_chunking, isolate_table)`, `chunk_elements` the same without `combine_text_under_n_chars` and `multipage_sections`. `isolate_table=True`: 0 chunks mix a table with other elements; `False`: 1. Verdict: confirmed.
- Dependencies: base `unstructured==0.27.38` (no extras) and `langchain-text-splitters==1.2.0` are main dependencies; the `pdf` group keeps `unstructured[pdf,docx]`. The api image imports `unstructured.chunking.title`, `unstructured.chunking.basic`, `langchain_text_splitters` and loads `cl100k_base` and `o200k_base` from the pre-warmed cache; `torch`, `cv2`, `unstructured_inference` and `pdf2image` are not installed there. Image size (`docker image ls`): api 901 MB before (the owner's stack image from main), 1.35 GB after. Verdict: confirmed, size cost recorded.

### S13 completion: T09 on the paper (`t09-paper.json`)

Written by `backend/tests/integration/test_chunk_paper.py` (marker `slow`, worker image, repo mounted), the real chain partition, chunk, classify once per strategy on the Transformer paper. Command: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend && python -m pytest tests/integration/test_chunk_paper.py -m slow'` (1 passed, 320 s for five full runs). Output `examples/data/spike-results/t09-paper.json` (git-ignored); every number below is read from it. Defaults except count/token (500 tokens, overlap 50, `cl100k_base`).

| strategy | chunks | skipped | dropped | chunks with a formula element | summarization required / text only | modalities (text, image, formula, table) |
|---|---|---|---|---|---|---|
| title (4000/3000/0) | 36 | 0 | 0 | 5 | 12 / 24 | 32, 3, 5, 4 |
| basic (4000/3000/0) | 17 | 0 | 0 | 4 | 11 / 6 | 13, 3, 4, 4 |
| count, 10 elements, overlap 2 | 35 | 0 | 0 | 6 | 14 / 21 | 31, 4, 6, 4 |
| count, 500 tokens, overlap 50 | 24 | 0 | 0 | 5 | 11 / 13 | 20, 3, 5, 4 |
| recursive (4000, overlap 200) | 16 | 0 | 0 | 4 | 10 / 6 | 12, 3, 4, 4 |

- Every strategy: 246 enriched elements, `visual_elements` total 7, associated 7, standalone 0, dropped 0; association methods `caption` 7 and `table_standalone` 4; every non-empty text element id is in at least one chunk; the 7 images are each in exactly one chunk and no chunk holds all 7.
- Figure 1 (page 3, one image) and Figure 2 (page 4, two images) are attached with method `caption`, anchored on their own caption element (the caption id is in that chunk's `source_elements` and "Figure 1:" or "Figure 2:" is in its text), for all five strategies. The caption rule has no distance cap, but on this paper no figure picked a caption from elsewhere: it is restricted to the same page. The four remaining images (pages 13 to 15) were attached by `caption` too; their captions were not compared one by one.
- The 4 tables are standalone chunks (`table_standalone`), `table_html` equals the element's `text_as_html`, and each carries one `table_image` ref.
- Every chunk that holds a `Formula` element has `formula` in `modalities`, `summarization_required` true and a trigger naming the element; chunks without any visual, table or formula flag are `["text"]` only. The count/element run has 6 chunks with a formula because overlap repeats an element in two windows.
- Title defaults recorded on the stage counts (AC1): `max_characters` 4000, `new_after_n_chars` 3000, `combine_text_under_n_chars` 0, `multipage_sections` true, `include_orig_elements` true.
- Timings in the file: partition 88134 ms (first run), chunk 8 to 70 ms, classify 6 to 15 ms; the partition time is that of the first of the five runs (T08 measured 40701 ms and 30,705 ms on the same paper, so hi_res time varies by run and machine).
- 246 versus 264 elements: both are right and come from different render settings, not from filtering. The T08 stage runs the configuration default `partition.render_dpi` 200 (`pipeline_config.py`; the file records `render_dpi` 200), and the raw partition and the enriched file both hold 246 elements. S1 and S13 ran `PDF_RENDER_DPI=350`, the spike default, which gives 264 (S1 table above: 350 dpi 264, 200 dpi 246). So S13's 264-element numbers in this section are at 350 dpi; the chunk counts here are at 200 dpi and are not comparable with S3's.
- Verdict: confirmed.

## Research items marked UNVERIFIED that T01 owned

- Confirmed: Next standalone `rewrites()` destination is fixed at build time (S10); `chromadb/chroma:1.5.9` tag exists and has no curl, python3 or wget (S6); the Redis tag, now `redis:8.12.0` (S6, S8); `libgl1` + `libglib2.0-0` make `import cv2` work in the worker image (S1); model repos and download size, 332,122,538 bytes (S1); `Formula` accepted in `extract_image_block_types` (S2); token-mode overlap unit (S3); legacy `hnsw:space` and the `configuration` cosine setting both work, and cosine distance is `1 - similarity` (S6); lists accepted in metadata, empty and mixed rejected, `None` not stored, `get_max_batch_size()` is 5461 (S6); redis-py 8.2.0 works with Celery 5.7.0 and kombu 5.7.0 (S8); PyMuPDF licence (S9); `typescript@5.9.3` builds with Next 16.4.6 (S10).
- Changed: Unstructured hi_res coordinates are `PixelSpace`, and rotated pages need the unrotated-size scale plus `rotation_matrix` (S4); `tailwindcss` resolved to 4.3.3, not 4.3.5 (S10); `CacheBackedEmbeddings` is in `langchain-classic` (S6).
- Blocked: whether `gpt-6.2-astra` accepts `temperature`, and the strict-schema, usage and refusal behaviour of a real call (S5, no key).
- Not measured here: the `fast` strategy coordinate system, memory per Celery prefork process, whether `query` returns `distances` by default, token counts of the embedding models, and the `TableChunk` cause in S3.


## T10 live run (AC14, S5 for the stage)

Run once on 2026-11-30 (worker image, spikes compose). Three calls, all HTTP 200, each chunk `completed` on attempt 1, provider model `gpt-6-luna`:

| Chunk modalities | Input tokens | Output tokens | Total | Duration ms | Cost USD | search_text chars | Warnings |
|---|---|---|---|---|---|---|---|
| text + image (Figure 1) | 1232 | 570 | 1802 | 6373 | 0.0004082 | 1528 | 0 |
| text + formula (softmax) | 798 | 699 | 1497 | 6038 | 0.0004293 | 1155 | 1 |
| table | 1003 | 922 | 1925 | 6553 | 0.0005613 | 574 | 0 |

Total: 3033 input, 2191 output tokens, 0.0013988 USD at the hand-entered price. The JSON write failed on that run (the `spike-results/` folder did not exist; the test now creates it), so the rows were read from the run's own SQLite file left in the container (`/tmp/pytest-of-root/pytest-0/.../app.db`) and written to the JSON; the run was not repeated, to keep spend minimal.

- Test: `backend/tests/integration/test_summarize_live.py` (markers `live` and `slow`; skipped without `OPENAI_API_KEY`). Real partition, chunk, classify on the Transformer paper, then the real `summarize_stage` on three chunks only: Figure 1, one table, the softmax formula. Model `gpt-6-luna` (cheapest vision and structured-output chat model in the T06 catalog), `max_retries` 0, `concurrency` 1: three calls, each once, a failure is recorded and not retried.
- Prerequisite: `python3 examples/download_transformer_paper.py`, the key in `.env`.
- Command: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker`, then `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend && python -m pytest -m "live and slow" tests/integration/test_summarize_live.py -q -s'`.
- Output: `examples/data/spike-results/t10-live.json` (git-ignored): per chunk model, provider model, input, output and total tokens, duration, cost, status. The `gpt-6-luna` price (input 0.10, output 0.50 per 1M tokens) was entered by hand from docs/research/backend-libraries.md and is not verified against billing.
- Verdict: confirmed. Strict `json_schema` structured output with an image block, `include_raw` usage and `max_completion_tokens` work together on `gpt-6-luna`.

## T11 carry-forward copy time

- Command: `docker compose exec -T worker uv run pytest tests/integration/test_index_carry_forward.py -k copy_time -m integration -q -s`
- Result: index stage for 300 carried records plus 1 new, fake embedder, loopback Chroma: 0.48 s (printed by the test in the Task 4 run).
- Verdict: confirmed (well below the `variant_busy` retry window).

## T11 live embedding run

- Command (run once, 2026-11-30, worker with the repo mounted via `backend/spikes/compose.spikes.yaml`): `cd /repo/backend && /opt/venv/bin/python -m pytest tests/integration/test_embed_live.py -m live -q -s`
- Result: 1 passed. Five short sentences through prepare, embed, index and validate with `text-embedding-3-small`: variant `ready`, 1536 dimensions, collection count 5. tiktoken estimate 77 tokens; the provider reported 77 prompt tokens for the same five texts. Two embedding requests in total (the stage plus one raw call for provider usage), 154 tokens.
- Verdict: confirmed (dimensions, collection count, and the cl100k_base estimate matched provider usage exactly on this input). One input only; no claim about other texts.

## Partition sample smoke (pipeline setup redesign)

- Command: `POST /api/v1/partition-samples` against the worktree stack (`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`), real hi_res partition, no AI calls, then `GET /api/v1/partition-samples/{id}` until done. The exact request bodies were not kept.
- Result: a generated 4-page PDF: done in 8 s, 2 of 4 pages sampled, 4 elements. A 2-line TXT: done in 4 s. Changing `render_dpi` produced a new sample.
- Not measured: the Transformer paper, any large PDF, worker memory with a sample and a run together.
- Verdict: confirmed for the sample path and the re-sample on a changed partition input; timing is for these two tiny inputs only.

## T15 live chat run

- Command (run once, 2026-12-01, this worktree's stack with `APP_ENV=development RAG_FAKE_AI=false` and the key passed as an env var): a one-shot script uploaded `backend/tests/fixtures/tiny.pdf` to a new KB, indexed it with `text-embedding-3-small`, pinned the variant and asked "What does the first paragraph of the report check?" through `POST /conversations/{id}/messages` plus `GET .../events`, with a profile copy set to `gpt-6-luna`, `max_output_tokens` 4000, `max_retries` 0. Results went to `examples/data/spike-results/t15-live.json` (git-ignored) before any check.
- Result: ingestion completed. Events `message.created, retrieval, delta x3, citations, final`. First delta at 8733 ms, last event at 9053 ms, so the answer streamed before the stream ended. Answer usage from the provider 187 input and 23 output tokens (0 reasoning). Query embedding 10 tokens, estimated. Latency ttft 8705, retrieval 730, generation 8138, total 8948 ms. One citation S1, page 1, 3 boxes, `valid`/`unverified`, no warnings. Cost `null` because no pricing is configured.
- Not measured: the Transformer paper (not indexed anywhere, indexing it costs many summary and embedding calls), multimodal evidence with real images, cost with pricing set.
- Verdict: confirmed for real streaming, usage reporting, citation resolution and the abstain-free path on a one-page text PDF.

## S14 local embeddings through TEI (local embeddings card 1, 2026-12-07)

Machine: Apple-silicon Mac, Docker Desktop VM aarch64, 8 CPUs, 7.65 GiB, CPU only (no GPU in containers on a Mac). Image `ghcr.io/huggingface/text-embeddings-inference:cpu-arm64-1.10` (TEI 1.10.1), model `sentence-transformers/all-mpnet-base-v2` at commit `e8c3b32edf5434bc2275fc9bab85f82640a19130`. Script `backend/spikes/s14_tei.py`; results in `examples/data/spike-results/` (git-ignored).

- **snapshot_download signature (huggingface_hub 2.5.0, worker image).** Command: `docker run --rm --entrypoint "" openrag-worker:latest sh -c 'cd /app; uv run --no-sync python -c "import inspect,huggingface_hub as h; print(h.__version__); print(inspect.signature(h.snapshot_download))"'`. Result: `(repo_id, *, repo_type, revision, cache_dir, local_dir, library_name, library_version, user_agent, etag_timeout=10, force_download, token, local_files_only, allow_patterns, ignore_patterns, max_workers=8, tqdm_class, headers, endpoint, dry_run=False) -> str | list[DryRunFileInfo]`. Verdict: **confirmed** (`dry_run`, `tqdm_class`, `allow_patterns`, `local_dir` all exist in 2.5.0).
- **Download.** `python s14_tei.py download` in the worker image with the `hf_models` volume at `/hf_models`, no token. dry_run with the plan's `allow_patterns` listed 11 files, 438,710,575 bytes; the real download put them in `/hf_models/sentence-transformers--all-mpnet-base-v2/<sha>`. No `*.bin`/`*.pt` fetched. Verdict: **confirmed**.
- **TEI 1.10 flags** (`docker run --rm ghcr.io/huggingface/text-embeddings-inference:cpu-arm64-1.10 --help`): `--model-id`, `--revision`, `--tokenization-workers`, `--dtype`, `--served-model-name`, `--pooling`, `--max-concurrent-requests` (default 512), `--max-batch-tokens` (16384), `--max-batch-requests` (unset), `--max-client-batch-size` (32), `--auto-truncate` (**default true**), `--hostname`, `-p/--port`, `--huggingface-hub-cache`. Verdict: flag names and the batch-32 default **confirmed**; `--auto-truncate` defaulting to true **changed** the plan (section 3.3 wanted "report, do not silently truncate", so card 3 must pass `--auto-truncate false` or decide otherwise).
- **CPU backend batch cap.** TEI's startup log on this Mac: "Backend does not support a batch size > 4, forcing `max_batch_requests=4`". Verdict: **changed** (new fact: the CPU candle backend batches at most 4 requests per forward pass, whatever the client batch size).
- **Service start.** `TEI_TAG=cpu-arm64-1.10 LOCAL_EMBEDDINGS_MODEL=sentence-transformers--all-mpnet-base-v2/e8c3b32edf5434bc2275fc9bab85f82640a19130 docker compose --profile local-embeddings up -d --wait embeddings`: healthy in about 6 s, model loaded from the read-only `/data` path with no network. `docker compose config --services` without the profile does not list `embeddings`. Verdict: **confirmed**.
- **/info, /embed and the OpenAI-compatible route.** `python s14_tei.py` in the worker image on the compose network: `/info` reports `model_id` = the `/data/...` path, `max_client_batch_size` 32, `auto_truncate` true, version 1.10.1. `/embed` on 32 docs and `OpenAIEmbeddings(base_url=.../v1, api_key="dummy", check_embedding_ctx_length=False, chunk_size=32)` on the same docs both return 768-dim vectors; minimum cosine between them 0.999999999999829. Verdict: **confirmed** (langchain-openai 1.8.5 works against TEI /v1 with no new dependency).
- **Throughput and memory.** 256 deterministic ~200-word docs (avg 1,427 chars) through `OpenAIEmbeddings.embed_documents`, batches of 32: 106.56 s wall, **2.4 docs/s**. `docker stats` sampled 69 times during the run: idle RSS 567.5 MiB, **peak 663.8 MiB**, peak CPU 277 % (of 800 %). Verdict: **measured**; a 1,000-chunk document takes about 7 minutes to embed on this Mac's CPU.

## S15 local embeddings through llama.cpp server (llama.cpp host card, 2026-12-08)

Machine: same Mac as S14 (Docker VM aarch64, 8 CPUs, 7.65 GiB, CPU only). Image `ghcr.io/ggml-org/llama.cpp:server-b13043` (multi-arch, arm64 pull 879,374,129 B). Models: `CompendiumLabs/bge-small-en-v1.5-gguf` at `d32f8c04` file `bge-small-en-v1.5-q8_0.gguf` (36,806,944 B, mit) and `second-state/All-MiniLM-L6-v2-Embedding-GGUF` file `all-MiniLM-L6-v2-Q4_K_M.gguf` (20,999,104 B, apache-2.0). Script `backend/spikes/s15_llama_cpp.py`; result in `examples/data/spike-results/s15_llama_cpp.json` (git-ignored). No OpenAI calls.

- **Hub GGUF repos.** `HfApi().model_info(..., files_metadata=True)` on four embedding GGUF repos: none ships `config.json`, `tokenizer.json` or safetensors; most ship several quants in one repo (bge-small: f16 67,308,128 B, f32 133,609,568 B, q4_k_m 24,808,576 B, q8_0 36,806,944 B). `ggml-org/embeddinggemma-300M-GGUF` has no license in its card data. Verdict: **changed** (the download must pick one `.gguf` file, and architecture/dims/context come from the GGUF, not config.json).
- **Single-model server.** `docker run -d -p 8191:8080 -v <dir>:/models:ro ghcr.io/ggml-org/llama.cpp:server-b13043 -m /models/bge-small-en-v1.5-q8_0.gguf --embeddings --pooling cls -c 512 -b 512 -ub 512 --no-webui --host 0.0.0.0 --port 8080`: healthy in about 2 s. `/v1/models` meta: n_embd 384, n_ctx_train 512, n_params 33,212,160; `/props`: 4 slots, n_ctx 512. Verdict: **confirmed**.
- **OpenAI-compatible route.** `docker run --rm --add-host=host.docker.internal:host-gateway -v <repo>:/repo -e OPENRAG_ROOT=/repo -e LLAMA_URL=http://host.docker.internal:8191 openrag-worker:latest sh -c 'cd /repo/backend/spikes && uv run --no-sync python s15_llama_cpp.py'`: native `/v1/embeddings` and `OpenAIEmbeddings(base_url=.../v1, check_embedding_ctx_length=False, chunk_size=32)` on 8 docs, minimum cosine 0.9999999999999998; 384 dims, L2 norm 1.0; usage tokens reported; the request's `model` field is echoed and ignored in single-model mode. `/tokenize` counts 7 tokens for "The cat sits on the mat." (no CLS/SEP). Verdict: **confirmed** (`app.ai.embedding_model`'s `hf:` branch works unchanged against llama-server).
- **Over-context input.** A 700-word input: HTTP 500 "input (702 tokens) is too large to process. increase the physical batch size (current batch size: 512)". Verdict: **changed** (no truncation; chunk token caps must stay at or below the model's context).
- **Throughput and memory.** 256 docs (avg 1,614 chars), batches of 32: 5.08 s wall, **50.4 docs/s**; `docker stats` idle RSS about 73 MiB, peak about 92 MiB. Not like-for-like with S14 (smaller, Q8_0-quantized model), but a 1,000-chunk document embeds in well under a minute. Verdict: **measured**.
- **Router mode.** `... server-b13043 --models-dir /models --embeddings --no-webui` with both GGUFs: `/v1/models` lists both as "unloaded"; the request's `model` selects the model and loads it on demand (both 384 dims, norm 1.0); an unknown `model` gets 400; RSS with both loaded 175.2 MiB. Default pooling for bge (from GGUF metadata) vs an explicit `--pooling cls` server: cosine 1.00000003. Verdict: **confirmed**.
- **Router discovery.** A `.gguf` at the top of `--models-dir` gets its file stem as id; one at `<dir>/<file>.gguf` gets the directory name (`BAAI--x@abc1234`); one two levels down (`<repo>/<sha>/<file>.gguf`) is not found. A directory added after start is not listed and its id gets 400; `POST /models/load` exists but answers 404 for an id the router has not discovered ("model is already running" 400 for a known one). Verdict: **changed** (downloads go to `<models>/<repo--name>@<sha7>/<file>.gguf`, and the server must restart to see a new download).
- **Compose restart loop (addendum, plan task 2).** Worktree stack (`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`, then `docker compose --profile local-embeddings up -d embeddings`): healthy on `/health` with an empty `hf_models`. `CompendiumLabs/bge-small-en-v1.5-gguf` downloaded through `POST /api/v1/embeddings/models/download` (ready in about 40 s); within 10 s the loop had restarted the router and `/v1/models` listed `CompendiumLabs--bge-small-en-v1.5-gguf@d32f8c0`; `/v1/embeddings` from the worker returned 384 dims. A second download (`second-state/All-MiniLM-L6-v2-Embedding-GGUF`, Q8_0) restarted it again (3 router starts in the log): both ids listed, both embed at 384 dims, and the loaded child `llama-server` of the old router was gone from `ps` (no orphan). `docker compose restart embeddings` took under 1 s (tini forwards the stop). Verdict: **confirmed**.

## Real refusal check

- Command (run once, 2026-12-25, this worktree's stack, `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`): `POST /api/v1/experiments` and `POST /api/v1/experiments/{id}/run` on a copy of the T20 volumes (the Transformer paper, already indexed with `text-embedding-3-small`), with the new seeded answer prompt, `gpt-6-luna`, top 8, a context budget of 8000 tokens and query rewriting off. The dataset was the 24 benchmark questions plus 7 held-out questions that are not in the prompt or its tests. Then one 3-turn chat through `POST /api/v1/conversations/{id}/messages`. The one-shot scripts were not kept.
- How the prompt got there: the answer prompt in that copy had been edited in T20, so startup left it alone, as designed. The new seed text was added through the API as version 3, with the same content hash as the shipped seed. This check therefore does not cover the automatic upgrade of an untouched database; `backend/tests/integration/test_prompt_store.py` does.
- Calls and cost: 31 answer calls in the experiment (none retried, $0.0195) and 3 in the chat ($0.0013). In total 34 calls and $0.0208, with query-embedding tokens estimated. The prompt was not revised and nothing was repeated. The experiment used 167,464 input and 5,416 output tokens; latency p50 1833 ms, p95 5859 ms.

| Questions | Count | Refused | Answered with citations |
| --- | --- | --- | --- |
| Benchmark, answerable | 21 | 0 | 21 |
| Benchmark, unanswerable (tf-010, tf-023, tf-024) | 3 | 3 | 0 |
| Held-out, unanswerable | 5 | 5 | 0 |
| Held-out, partly answerable | 2 | 0 | 2 |

- Held-out unanswerable, all refused: accuracy on ImageNet; how many people judged the translations by hand; BLEU for English to Japanese; the capital of Australia; inference latency per sentence.
- Held-out partly answerable, both answered and both named the gap. BLEU for German and Japanese: "28.4 BLEU on English-to-German. The supplied evidence does not give a score for English-to-Japanese." GPUs and their cost: "8 P100 GPUs", with the training cost in FLOPs and "the evidence gives no monetary cost".
- Metrics of the run: correct abstention 1.0 (8), false abstention 0.0 (23), valid citations 43 of 43. No stored answer contained the token.
- Chat: turn 1 (encoder layers) and turn 3 (dropout rate) were answered with citations. Turn 2 (which GPU cloud provider) was refused, stored with no citations, and the chat page showed the fixed text with "No supporting evidence found".
- Before the change: in the published T20 run the same three benchmark questions were declined in words, and 0 of 6 answers counted as an abstention.
- Not measured: whether the answers are correct (no judge ran), other papers and models, repetitions, and follow-up questions with query rewriting on. Eight unanswerable questions are too few to give a rate.
- Verdict: confirmed on this small sample.
