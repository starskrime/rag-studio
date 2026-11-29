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

## Spike machine and how S1, S2 and S4 were run

- Host: Apple M5 Max, 128 GiB RAM, macOS (the host shell reports `x86_64`, i.e. runs under Rosetta; the container is native `aarch64`). Docker Desktop (Engine 29.9.3) VM: 8 CPUs, 7.65 GiB RAM, no container memory limit (`memory.max` = max). Worker image: Python 3.12, unstructured 0.27.38, unstructured-inference 1.6.18, PyMuPDF 2.2 (`pymupdf.__version__` prints `2.2`), tesseract 5.5.0, poppler 25.03.0, opencv 5.1.0.
- The scripts run inside the worker container, with the repo bind-mounted at `/repo` by `backend/spikes/compose.spikes.yaml` (the paper and the results are then shared with the host; `OPENRAG_ROOT=/repo`):

```
python3 examples/download_transformer_paper.py
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec worker sh -c 'cd /repo/backend/spikes && python s01_partition.py cold-dpi350 --cache'
```

- Raw JSON of every run: `examples/data/spike-results/*.json` (git-ignored). Peak RSS is `resource.getrusage(RUSAGE_SELF).ru_maxrss` (KiB on Linux, bytes on macOS; the scripts convert to MiB). Each S1 run is its own process so its peak belongs to that run.

## S1: hi_res partition of the paper

- Command: `python s01_partition.py <label> [--dpi N] [--cache]` (see above). Call: `partition_pdf(strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=..., languages=["eng"])`. Paper: 15 pages, 612 x 792 pt.
- Machine: see "Spike machine" above (8 CPUs, 7.65 GiB Docker VM).

| run | `PDF_RENDER_DPI` | hf_cache | wall (s) | peak RSS (MiB) | elements |
|---|---|---|---|---|---|
| cold | 350 (default) | empty, models downloaded during the run | 48.95 | 1963.4 | 264 |
| warm | 350 (default) | populated | 37.63 | 2243.8 | 264 |
| warm | 200 | populated | 28.55 | 2112.8 | 246 |

- Cold vs warm: the cold wall time includes fetching the models; the download is not timed separately, so the difference (48.95 - 37.63 = about 11.3 s) is an estimate from one cold and one warm run. Peak RSS was not higher on the cold run (the 280 MiB difference is run-to-run variation, not a download cost). Both fit the 7.65 GiB VM with a wide margin; no OOM or failure occurred.
- Models fetched into `/hf_cache/hub` (Hugging Face, unauthenticated; a HF_TOKEN notice was printed): `unstructuredio/yolo_x_layout` (`yolox_l0.05.onnx`, 216,625,723 bytes, layout detection) and `microsoft/table-transformer-structure-recognition` (`model.safetensors`, 115,434,268 bytes, table structure; plus two small json files). `/hf_cache` totals 332,124,150 bytes (about 317 MiB) after the run, 0 before. No other download directory appeared (no `~/nltk_data`).
- Element counts at 350 dpi (264, 15 pages): UncategorizedText 86, NarrativeText 80, ListItem 43, Title 25, Footer 7, Image 7, FigureCaption 5, Formula 4, Table 4, Header 3. At 200 dpi (246): NarrativeText 80, UncategorizedText 66, ListItem 43, Title 25, Footer 8, Image 7, FigureCaption 5, Formula 5, Table 4, Header 3. Unstructured wrote 11 crops (7 figure, 4 table).
- `import cv2` works in the worker image with only the installed `libgl1` (+ `libglib2.0-0`): cv2 5.1.0 imported without error.
- `PDF_RENDER_DPI` effect: lowering 350 -> 200 cut wall time by about 24 percent (37.63 -> 28.55 s) and peak RSS by about 6 percent; element counts changed (264 -> 246: UncategorizedText 86 -> 66, Formula 4 -> 5, Footer 7 -> 8), so the dpi alters classification, not only speed. The default 350 is kept for the later tasks. Only one run per setting, so differences of a few percent are within noise.
- The 350 dpi run wrote `examples/data/partition.json` (the cache read by S2 to S4 via `common.cached_partition()`).
- Verdict: confirmed (the two HF repos, the model sizes and the cv2 answer, which were UNVERIFIED in the research notes, are now measured).

## S2: formula detection

- Command: `python s02_formulas.py` (reads the cached partition, then re-runs hi_res once with `"Formula"` added).
- `extract_image_block_types=["Image","Table","Formula"]` is accepted (no error). hi_res (warm) took 36.9 s, peak RSS 2223.6 MiB; element counts identical to the run without it. All four `Formula` elements carry an `image_path`, but the crop files are named `figure-<page>-<n>.jpg` (`figure-4-1.jpg`, `figure-5-2.jpg`, `figure-6-3.jpg`, `figure-7-4.jpg`), not `formula-...`.
- Ground truth: the author read pages 4 to 7 of the PDF. The paper has 7 display equation lines: attention (1) on p4; `MultiHead(Q,K,V)` and `where head_i = ...` on p5 (not numbered); FFN (2) on p5; the two positional-encoding lines on p6 (not numbered); learning rate (3) on p7. (Inline math such as `d_k = d_v = d_model/h = 64` was not counted.)

| equation | page | arrives as |
|---|---|---|
| attention (1) | 4 | Formula |
| MultiHead(Q,K,V) | 5 | UncategorizedText |
| head_i = Attention(...) | 5 | UncategorizedText (only the first fragment "where headi = Attention(QW Q"; the rest is split into more UncategorizedText fragments) |
| FFN (2) | 5 | Formula |
| PE sin and PE cos | 6 | one Formula element holding both lines |
| learning rate (3) | 7 | Formula |

  So 5 of 7 equation lines (4 of 6 elements) arrive as `Formula`; the multi-head pair arrives as `UncategorizedText`, none as `NarrativeText`, none is missed outright. The partition text is garbled linearisation (`QKT √ dk`, `d−0.5 model`), not LaTeX.
- Heuristic (`looks_like_display_equation` in `s02_formulas.py`): a text-like element (Formula, NarrativeText, UncategorizedText, ...) is flagged when it has an `=`, is at most 160 characters, starts right of 0.2 of the page width (display equations are indented), and either ends in an equation number `(n)` or is horizontally centered with math-symbol density at least 0.07 and at most 4 words of 4+ letters. Counts: TP 6 flagged elements contain a ground-truth equation, FP 0, FN 0 equations missed (7 of 7 equations covered; 2 of the 6 TP, `MultiHead` and `where head_i`, are ones native `Formula` missed).
- Limitation: n = 7 equations on one paper, and the rule and its thresholds were written after reading this partition (a first version that required centering failed on the numbered equations, whose boxes include the number and run to the right margin, and covered only 3 of 7 equations, TP 2 elements, FN 4). Treat 6/0/0 as an upper bound; it says nothing about precision on other papers. The native `Formula` label alone already gave TP 4 elements, FP 0, FN 2 equation lines (the multi-head pair).
- Verdict: confirmed (Formula accepted; 5/7 equation lines native; heuristic recovers the rest on this paper only).

## S4: coordinates and crops

- Command: `python s04_coords.py` (needs the cached partition). Output: `examples/data/spike-results/s04-coords.json`; crops in `docs/spike-assets/` (git-ignored, see below).
- Coordinate system: all 264 elements have coordinates, `system` is `PixelSpace`, `layout_width x layout_height` = 2975 x 3850 on every page, which is exactly 350/72 (4.8611) times the 612 x 792 pt page.
- Conversion (`px_to_pt` in `s04_coords.py`): `x_pt = x_px * page_width_pt / layout_width`, same for y. Check on the real paper against PyMuPDF `get_text("words")`: for 148 text elements (NarrativeText, ListItem, Title) the converted box vs the union of words whose centre lies inside it has IoU median 0.969, min 0.875, none below 0.5. Example: Figure 1 px `(955.5, 350.0)-(2019.5, 1917.3)` -> `(196.6, 72.0)-(415.4, 394.4)` pt.
- Origin (tested, unrotated page): a red square drawn at `Rect(0,0,50,50)` renders red at pixel (5,5) and white at (5, height-5); a word inserted at baseline y=100 has `y0` = 87.1. Top-left origin, y grows downward.
- Crops: `Page.get_pixmap(clip=Rect, dpi=110)`. Figure 1 (p3, 335 x 493 px, 47,186 bytes), Figure 2 (p4, union of the two Image boxes, 447 x 283 px, 28,198 bytes), equation (1) (p4, 445 x 41 px, 4,326 bytes) were opened and show the intended content (full architecture diagram; the two attention diagrams, with some white margin; `Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V (1)`). The PNGs are git-ignored (the arXiv licence does not confirm redistribution, S11): `docs/spike-assets/{fig1-transformer-architecture,fig2-attention,eq1-attention}.png`, regenerate with the command above.
- Synthetic rotated and CropBox PDFs (PyMuPDF-generated, 612 x 792 page, red square at 100,100 to 200,160 and a text paragraph), `Page.rotation_matrix` verified on the red square for all five cases:
  - hi_res honours the CropBox: with CropBox (50,60,400,500) the layout size is 1702 x 2139 px (= 350 x 440 pt at 350 dpi) and `page.rect` is `(0,0,350,440)`; scaling by `page.rect` works (IoU with `get_text` words 0.906).
  - hi_res does not follow `/Rotate`: with `set_rotation(90)` the layout stays 2975 x 3850 (portrait) and the element box is identical to the unrotated page, i.e. it is in the unrotated space that `get_text()` also uses, while `page.rect` is 792 x 612. Scaling by `page.rect` (naive) gives IoU 0.161 against the displayed text (0.229 with CropBox + rotate 90); scaling by the unrotated size and then mapping with `page.rotation_matrix` gives 0.981 (0.934 with CropBox).
  - `get_pixmap(clip=)` takes displayed (rotated) coordinates; the red box read from a render, used as clip, gave a 100 percent red crop in all five cases. `rotation_matrix` maps the unrotated, CropBox-relative square onto the displayed one in all five cases (e.g. rotate90: `(100,100,200,160)` -> `(632,100,692,200)`).
  - Rule: scale by the unrotated page size (swap `page.rect` width and height when `page.rotation` is 90 or 270), then multiply by `page.rotation_matrix` before `get_pixmap(clip=)`; `derotation_matrix` is only needed to go from displayed back to unrotated coordinates. At rotation 0 and without a CropBox it is the identity, which is the case for the paper.
  - Side observation: bare `pdf2image.convert_from_path` (poppler default) renders the full MediaBox for the CropBox PDFs (612 x 792 px at 72 dpi) while hi_res reported CropBox-sized layouts, so do not assume a raw poppler render matches Unstructured's pixel space.
- Verdict: confirmed with a change: the documented formula holds for unrotated pages (the paper); rotated pages need the unrotated-size scale plus `rotation_matrix`, CropBox needs nothing extra.
