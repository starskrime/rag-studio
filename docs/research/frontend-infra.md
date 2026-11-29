# Frontend and infra research (pre-planning)

Date: 2026-11-29. Spec: RAG_STUDIO_SPEC.md sections 1, 5, 14, 19, 21.
Versions marked "npm" come from `https://registry.npmjs.org/<pkg>/latest` (registry JSON, primary source) fetched today; PyPI from `https://pypi.org/pypi/<pkg>/json`; GitHub from `api.github.com/repos/<org>/<repo>/releases/latest`. Re-run before pinning; a lockfile is the real pin.

## 1. Next.js
- Version: 16.4.6 (npm `latest`, published 2026-11-09); engines node >=20.9.0; peers react ^18.2 || ^19. https://registry.npmjs.org/next/latest
- Next 16 minimums: Node 20.9+, TypeScript 5.1+, Chrome/Edge/Firefox 111+, Safari 16.4+. https://nextjs.org/docs/app/guides/upgrading/version-16
- Key usage / App Router conventions (v16): Turbopack default for dev and build (a custom `webpack` config makes `next build` fail unless `--webpack`); `params`/`searchParams`/`cookies()`/`headers()` are async only; `middleware.ts` renamed `proxy.ts` (nodejs runtime); `next lint` removed (run ESLint/Biome directly); parallel-route slots need `default.js`; `serverRuntimeConfig`/`publicRuntimeConfig` removed (use env vars; `NEXT_PUBLIC_*` is inlined at build time, server env read at runtime after `await connection()`). Same upgrade page; env: https://nextjs.org/docs/app/guides/self-hosting
- Proxy `/api/v1` to FastAPI: `rewrites()` in next.config returning `{source:'/api/v1/:path*', destination:'http://api:8000/api/v1/:path*'}`; external destinations are supported; rewrites act as a URL proxy. Use `beforeFiles`/`afterFiles`/`fallback` for ordering. https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites
- Env gotcha: `destination` is evaluated at build time (config load), so with `output:"standalone"` the backend host must be baked in at `next build` (or use a Route Handler/proxy reading runtime env). UNVERIFIED for 16.4 standalone behavior; validate.
- SSE through rewrites/dev server: NO official statement that rewrites stream without buffering. Official docs say streaming works self-hosted but any nginx-like proxy must disable buffering (`X-Accel-Buffering: no`) and the whole chain must pass chunked responses. https://nextjs.org/docs/app/guides/self-hosting (Streaming and Suspense). Next gzips responses by default under `next start`; `compress:false` is documented, and community reports say gzip buffers SSE. https://nextjs.org/docs/app/api-reference/config/next-config-js/compress ; https://github.com/vercel/next.js/discussions/48427 (not specifically about rewrites). Reports of a ~30 s proxy timeout on rewrites exist in GitHub issues (secondary; UNVERIFIED for 16.x): https://github.com/vercel/next.js/issues/36251
- `output: "standalone"`: emits `.next/standalone` with minimal `server.js`; `public/` and `.next/static` are NOT copied automatically (copy them in the Dockerfile); `PORT`/`HOSTNAME` env control binding (set `HOSTNAME=0.0.0.0` in containers); `.env`/`.env.production` copied in as defaults (keep secrets out). https://nextjs.org/docs/app/api-reference/config/next-config-js/output
- Deprecated/changed: middleware->proxy, `next lint`, sync request APIs, `experimental.turbopack` -> top-level `turbopack`.
- Risks: SSE buffering/timeout through rewrites is unproven; build-time destination in standalone; TypeScript on npm `latest` is 7.0.2 (see section 12) while Next docs only state ">= 5.1".
- Recommendation: do not rely on rewrites for SSE. Either (a) browser calls the API origin directly for the stream endpoint (CORS configured in FastAPI), or (b) a Route Handler (`runtime='nodejs'`, `dynamic='force-dynamic'`) that returns the upstream `fetch` body unmodified, plus `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no` from FastAPI. Add a Playwright test that asserts first token arrives before stream end through the Compose stack.
- Sources: URLs above.

## 2. Tailwind CSS and shadcn/ui
- Tailwind: 4.3.5 (npm). Install for Next: `npm i tailwindcss @tailwindcss/postcss postcss`, `postcss.config.mjs` with `"@tailwindcss/postcss": {}`, and `@import "tailwindcss";` in globals.css. https://tailwindcss.com/docs/installation/framework-guides/nextjs ; https://registry.npmjs.org/tailwindcss/latest
- Config model: CSS-first; tokens in `@theme { --color-brand: ... }` generate utilities; no `tailwind.config.js` needed. Same Tailwind page and theme docs (https://tailwindcss.com/docs/theme, not fetched, UNVERIFIED detail). Map spec section 19 tokens (#101722 etc.) to `--color-*` theme variables.
- shadcn CLI: package `shadcn` 4.23.1 (node >=20.18.1). `npx shadcn@latest init` (flags: `-t next`, `-b base|radix|aria`, `-d` defaults = template next + preset nova, `-y`, `--css-variables`); `add <component>` (`--dry-run`, `--diff`, `--overwrite`). https://ui.shadcn.com/docs/cli ; https://registry.npmjs.org/shadcn/latest
- Tailwind v4 + React 19: supported; new projects start on v4/React 19; `forwardRef` removed, `data-slot` attributes, OKLCH colors, `tw-animate-css` replaces `tailwindcss-animate`, `@theme inline`, `toast` deprecated in favor of `sonner`, `default` style deprecated for `new-york`. https://ui.shadcn.com/docs/tailwind-v4
- Resizable: `npx shadcn@latest add resizable` wraps react-resizable-panels; exports `ResizablePanelGroup`, `ResizablePanel`, `ResizableHandle`. Library is v4 (npm 4.27.0): primitives renamed (`PanelGroup`->`Group`, `PanelResizeHandle`->`Separator`, `direction`->`orientation`, `defaultSize` takes percentage strings like "50%", `onLayout`->`onLayoutChange`); shadcn wrappers unchanged. https://ui.shadcn.com/docs/components/radix/resizable ; https://registry.npmjs.org/react-resizable-panels/latest
- Known limitations: shadcn components are copied into the repo (you own upgrades); spec wants Inter/system font and Lucide (lucide-react 1.84.0 npm; peers React 16-19).
- Risks: v4 `@theme`/OKLCH conversion of the dark-only token palette needs a contrast check (spec requires WCAG AA); split panes must collapse below 1280px per spec (library has no responsive collapse; implement with a media-query hook).
- Sources: URLs above.

## 3. TanStack Query
- Version: @tanstack/react-query 5.108.4 (npm), peers react ^18 || ^19. https://registry.npmjs.org/@tanstack/react-query/latest
- App Router pattern: `'use client'` providers file creating one QueryClient per browser (new per request on server) with default `staleTime` ~60 s; server components `prefetchQuery` then `<HydrationBoundary state={dehydrate(qc)}>`; streaming of pending queries since v5.40 via `shouldDehydrateQuery` + `useSuspenseQuery`; do not use Server Actions as `queryFn`; avoid sequential awaited prefetches (waterfalls). https://tanstack.com/query/latest/docs/framework/react/guides/advanced-ssr
- Risks: for a local single-user studio most screens can be pure client `useQuery`; SSR prefetch adds complexity with little gain. Live pipeline state arrives via SSE, so use `queryClient.setQueryData`/`invalidateQueries` from the SSE handler rather than polling (and keep snapshot refetch as fallback per spec "SSE reconnect/replay or snapshot recovery").
- Recommendation: client-side `useQuery` by default; use HydrationBoundary only where first paint matters.

## 4. PDF viewing (react-pdf)
- Version: react-pdf 11.1.0 (npm, 2026-11-14), MIT; peers React ^19 only; depends on pdfjs-dist exactly 6.5.438 (Apache-2.0, engines node >=22.13 || >=24). https://registry.npmjs.org/react-pdf/latest ; https://registry.npmjs.org/pdfjs-dist/latest
- Docs: v11 branch needs React 19 and Node 22.13+. https://github.com/wojtekmaj/react-pdf
- Worker setup in Next: in the SAME module that renders `<Document>/<Page>`, set `pdfjs.GlobalWorkerOptions.workerSrc = new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url).toString()`; load that component with `next/dynamic({ssr:false})`; import `react-pdf/dist/Page/AnnotationLayer.css` and `TextLayer.css`; installed `pdfjs-dist` must match react-pdf's exact version (pin or don't install directly); pnpm may need hoisting. https://github.com/wojtekmaj/react-pdf
- Browser support: Chrome 125 and Safari 18 need legacy pdf.js builds / polyfills (docs). Same URL.
- Bounding-box overlays: render an absolutely positioned layer (sibling of the canvas inside a `position:relative` wrapper) sized to the rendered page; convert Unstructured coordinates by `x/layout_width`, `y/layout_height` (percent), so overlays survive zoom/resize. Unstructured `metadata.coordinates.points` are 4 corners starting top-left going counter-clockwise, origin top-left, y downward, with a `system` carrying layout width/height (field names not shown in docs, UNVERIFIED); `page_number` present for PDF. https://docs.unstructured.io/open-source/concepts/document-elements . If PyMuPDF renders pages server-side, coordinates should come from the same page size the layout was computed on; validate rotation/cropbox cases.
- `customTextRenderer` returns HTML; docs say sanitizing is the caller's responsibility. Avoid it.
- Licensing: react-pdf MIT; pdfjs-dist Apache-2.0 (registry). Spec's PyMuPDF (AGPL/commercial) is a separate backend decision; PyMuPDF licence is UNVERIFIED here (not in scope of this file).
- Risks: pdf.js version coupling; Node 22.13+ for build; Next.js SSR crashes if not dynamically imported; Turbopack worker URL handling must be validated in `next build` and standalone image. Alternative: serve PyMuPDF-rendered page PNGs and skip pdf.js (simplest overlay, no worker) at the cost of no text selection.

## 5. Markdown + math + sanitize
- Versions (npm): react-markdown 10.1.0, remark-math 6.0.0, rehype-katex 7.0.1, rehype-sanitize 6.0.0, remark-gfm 4.0.1, katex 0.19.1 (rehype-katex README cites CSS 0.16.8 only as an example). All MIT, ESM-only.
- react-markdown is safe by default (HTML escaped, `urlTransform` allows http/https/irc/ircs/mailto/xmpp); do not enable `rehype-raw` or replace `urlTransform` with something permissive. https://github.com/remarkjs/react-markdown
- Math: `remarkPlugins={[remarkGfm, remarkMath]}`; `rehypePlugins` with sanitize BEFORE katex; import `katex/dist/katex.min.css` yourself (not auto-imported). https://github.com/remarkjs/react-markdown ; https://github.com/remarkjs/remark-math/tree/main/packages/rehype-katex
- Safe combination (per rehype-sanitize README): run `rehype-sanitize` before `rehype-katex`, extending `defaultSchema` so `code.className` allows `language-*`, `math-inline`, `math-display`; KaTeX output (inline styles, MathML/SVG) would be stripped if sanitize ran after. https://github.com/rehypejs/rehype-sanitize
- KaTeX: do not set `trust` (it enables `\includegraphics`, `\htmlClass`); set `maxSize`, `maxExpand` limits; error messages may include unescaped LaTeX source (use `throwOnError:false` is NOT configurable via rehype-katex per its README, which omits `throwOnError`; check behavior). https://katex.org/docs/security ; https://github.com/remarkjs/remark-math/tree/main/packages/rehype-katex
- Risks: streaming partial Markdown/LaTeX re-parses on every token (throttle renders to ~50-100 ms; render unterminated `$$` as plain text until closed); the sanitize schema extension is exactly the type of change that silently breaks; add unit tests with XSS payloads (`<img onerror>`, `javascript:` links, `\href`, `\htmlClass`). Citation markers like `[1]` need a custom remark plugin or component override.

## 6. SSE in the browser
- Native `EventSource`: GET only, no custom headers or body, automatic reconnect sending `Last-Event-ID` from the last `id:`; `retry:` sets delay; ~6 connections per domain over HTTP/1.1 across tabs ("Won't fix"; HTTP/2 allows ~100). https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events (the GET-only/no-headers/Last-Event-ID lines are marked in the page as coming from the spec, not the page itself).
- `@microsoft/fetch-event-source` 2.0.1 (npm, last published 2021-04-25; MIT; no dependencies): supports POST, headers, body, `onopen/onmessage/onerror/onclose`, retry by returning from `onerror` (default 1000 ms), re-sends `last-event-id` header on retry (source), closes on tab hidden unless `openWhenHidden:true`. https://github.com/Azure/fetch-event-source ; source https://github.com/Azure/fetch-event-source/blob/main/src/fetch.ts . Unmaintained but small and works.
- `eventsource-parser` 4.1.3 (npm, 2026-10-25, actively maintained): only the parser; you write `fetch` + reconnect loop. engines node >=22.12 (Node-side; browser fine, UNVERIFIED for the bundler path). https://registry.npmjs.org/eventsource-parser/latest
- Design for spec ("persist events with sequence IDs, support reconnect/replay or snapshot recovery"): pipeline/status streams are GET with sequence `id:` -> native EventSource is enough and gets Last-Event-ID for free (FastAPI must honor the header and replay from persisted events). Chat answer stream is `POST /messages` -> use fetch streaming (write ~60 lines with `eventsource-parser`, or use fetch-event-source). On drop, do not re-POST (would duplicate the message); reconnect with GET `/messages/{id}/stream` + Last-Event-ID or fall back to snapshot fetch.
- Risks: proxy buffering (section 1); reconnect after tab-hidden; HTTP/1.1 connection cap if several EventSource streams are open (use one multiplexed stream per page or HTTP/2); server heartbeats (`: keep-alive`) needed so idle proxies do not cut streams.
- Recommendation: eventsource-parser + own fetch loop for POST streams (maintained dependency); native EventSource for GET streams.

## 7. Charts and PCA
- Recharts 3.11.3 (npm, published today 2026-11-29); peers React 16.8-19 incl. 19, needs `react-is` matching React; MIT. https://registry.npmjs.org/recharts/latest
- shadcn `chart` component is built on Recharts v3 (CSS vars `var(--chart-1)` without `hsl()`); `accessibilityLayer` prop on the chart gives keyboard and screen-reader support; `ChartContainer` needs `min-h-*`. https://ui.shadcn.com/docs/components/radix/chart ; https://recharts.org/en-US/guide/accessibility (fetch returned no usable content, UNVERIFIED beyond shadcn page)
- Scatter: Recharts `ScatterChart` with a few thousand points is fine; above ~5k points use canvas or downsample. Spec needs selectable points and an explicit "projection" label; also text alternative tables (spec: accessible tables and charts with text alternatives).
- PCA: ml-pca 4.1.1 (npm, last published 2022-11-11, MIT, depends on ml-matrix): `new PCA(matrix)`, `getExplainedVariance()`, `predict()`. https://github.com/mljs/pca ; https://registry.npmjs.org/ml-pca/latest . Stale but works; client-side SVD on N x 1536 is heavy (blocks main thread for thousands of vectors).
- Recommendation: compute PCA server-side (numpy/scikit-learn in FastAPI worker, or `numpy.linalg.svd` on the page of records, return 2D coords + explained variance + a fixed seed/method label). It keeps 1536-d vectors off the wire (only the paginated records the user inspects), is deterministic and testable. Client uses Recharts only for plotting. If a client-only fallback is wanted, ml-pca in a Web Worker.
- Risks: PCA is illustrative only (spec section 21: never imply 2D distance equals ranking metric); recompute stability between pages; cosine vs L2 collection metric.

## 8. Diff view
- `diff` (jsdiff) 9.0.0 (npm, 2026-04-13, BSD-3-Clause, no deps). https://registry.npmjs.org/diff/latest ; https://github.com/kpdecker/jsdiff
- `react-diff-viewer-continued` 4.4.0 (npm, 2026-07-14, MIT): peers include React ^19; deps diff ^9, @emotion/css/react, refractor ^5, js-yaml; `splitView` (default true), `compareMethod` (CHARS default, LINES/WORDS/JSON/YAML), `disableWorker` for bundler issues; dark-theme variables via `styles`. https://registry.npmjs.org/react-diff-viewer-continued/latest ; https://github.com/Aeolun/react-diff-viewer-continued . React 19 declared in peers; SSR/Next guidance not documented (UNVERIFIED) and accessibility not documented.
- Options: (a) `diff` + ~80 lines of custom render (side-by-side table, `<ins>/<del>` plus +/- icons so color is not the only signal; full control of the spec's dark tokens and a11y; no Emotion runtime); (b) react-diff-viewer-continued (faster, heavier, web worker).
- Recommendation: `diff` (`diffLines` + `diffWordsWithSpace`) with a custom component; prompt templates are short so perf is no issue, and WCAG/keyboard needs are easier. Fallback: the viewer lib behind `next/dynamic` client-only.

## 9. Playwright
- @playwright/test 1.65.1 (npm; engines node >=20; Apache-2.0). Docs example CI uses `actions/setup-node@v6`, `node-version: lts/*`, `npx playwright install --with-deps`, `actions/upload-artifact` with `if: ${{ !cancelled() }}`. https://playwright.dev/docs/ci-intro ; https://registry.npmjs.org/@playwright/test/latest
- Viewports: define projects in `playwright.config.ts` with `use.viewport` AFTER spreading `devices[...]`; sizes 1440x900, 1024x768, 390x844 (+ `isMobile`/`hasTouch` for 390). `test.use({viewport})` per file. https://playwright.dev/docs/emulation
- Against Compose: `webServer: {command:'docker compose up -d --wait', url:'http://localhost:3000', reuseExistingServer:!process.env.CI}` plus `use.baseURL`; ready on 2xx/3xx/400-403; url must be the host-mapped port. https://playwright.dev/docs/test-webserver . In CI it is simpler to run `docker compose up -d --wait` as a workflow step and set `reuseExistingServer:true`.
- Docker image (if tests run in a container): `mcr.microsoft.com/playwright:v<version>-noble`, version must equal the npm package; use `--ipc=host` for Chromium. https://playwright.dev/docs/docker
- Risks: the OpenAI-dependent flows (ingestion, chat) need a deterministic stub (fake LLM/embedding provider via env flag) in CI; no secrets/real costs in PR runs. Chrome-only is enough for MVP; add WebKit only if cheap.
- Spec test list (section 19): nav desktop/mobile, prompt version creation, run selection, stage drilldown, vector search, citation opening, experiment comparison; also assert `scrollWidth <= clientWidth` at 390/1024 (no horizontal overflow).

## 10. Docker Compose, ChromaDB, Redis, uv, CI
- Compose spec: top-level `version` is obsolete (warns if present); `name` optional. https://docs.docker.com/reference/compose-file/version-and-name/ . Latest Compose release v5.8.1 (GitHub). https://api.github.com/repos/docker/compose/releases/latest
- `depends_on: {db: {condition: service_healthy, restart: true}}` with a `healthcheck` (`test`, `interval`, `retries`, `start_period`, `timeout`); `service_completed_successfully` for one-shot jobs (e.g. migrations). https://docs.docker.com/compose/how-tos/startup-order/
- ChromaDB: image `chromadb/chroma` (Docker Hub, also ghcr.io/chroma-core/chroma); data dir `/data`; port 8000; optional `/config.yaml`; heartbeat `GET /api/v2/heartbeat`. https://docs.trychroma.com/guides/deploy/docker.md . Cookbook healthcheck: `["CMD","curl","-f","http://localhost:8000/api/v2/heartbeat"]` interval 30s, with `chromadb/chroma:1.5.3`. http://cookbook.chromadb.dev/running/health-checks/
- Chroma versions: latest GitHub release 1.5.9 (2026-05-05); PyPI chromadb 1.5.9; langchain-chroma 1.2.0 (requires Python >=3.11). Docker Hub tag list is dominated by `1.5.10.devNNN` builds, so use an explicit release tag, not `latest`. https://api.github.com/repos/chroma-core/chroma/releases/latest ; https://hub.docker.com/v2/repositories/chromadb/chroma/tags . Existence of tag `chromadb/chroma:1.5.9` UNVERIFIED (not seen in the first page of tags); verify with `docker manifest inspect`.
- Chroma risks: whether `curl` exists in the image is UNVERIFIED (docs do not say); if absent use a python-based healthcheck or `bash -c '</dev/tcp/localhost/8000'`. Client and server versions must match (spec requires pinning). No authentication by default; keep on the internal network only (no host port publish in prod compose) per spec.
- Redis: image not researched (UNVERIFIED); use `redis:7-alpine` or newer official tag after checking Docker Hub; healthcheck `redis-cli ping`; persistence via volume only if jobs must survive restarts.
- uv in Docker (official guide): `COPY --from=ghcr.io/astral-sh/uv:<version> /uv /uvx /bin/`; env `UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1`; layer 1 `uv sync --frozen --no-install-project` with cache mount and bind-mounted `uv.lock` (+pyproject), layer 2 `COPY . /app` then `uv sync --locked`; pin version tag (or digest); `.dockerignore` must include `.venv`. Example uses `python:3.12-slim-trixie` and uv 0.13.10 (latest uv release is 0.13.10 per GitHub). https://docs.astral.sh/uv/guides/integration/docker/ ; https://api.github.com/repos/astral-sh/uv/releases/latest
- GitHub Actions: `astral-sh/setup-uv` latest v10.4.0 (2026-11-20); README pins by commit SHA with version comment; `enable-cache` default `auto`. https://github.com/astral-sh/setup-uv . `actions/checkout` v7.0.1, `actions/setup-node` v7.1.0, `actions/upload-artifact` v7.0.2 (GitHub releases API; Playwright docs still show v5/v6). Pin by SHA.
- Node: LTS per nodejs.org index is v26.13.1 ("Lithium"), previous LTS v24.22.3 ("Krypton"). https://nodejs.org/dist/index.json . Use Node 24 (satisfies react-pdf/pdfjs >=22.13 || >=24, eventsource-parser >=22.12, Next >=20.9) or 26; verify Next 16.4 + Turbopack on the chosen one.
- Shared volume: API and worker must share the artifact filesystem volume (spec section 1); SQLite file on a shared volume across two containers has locking limits (WAL, same host only; busy_timeout).
- Compose services: api, worker (same image, different command), redis, chromadb, frontend; use `--wait` in CI so healthchecks gate Playwright.

## 11. Unstructured hi_res native dependencies
- PyPI: unstructured 0.27.38, requires Python >=3.11,<3.14; unstructured-inference requires Python >=3.11,<3.14, Apache-2.0. https://pypi.org/pypi/unstructured/json ; https://github.com/Unstructured-IO/unstructured-inference (so API/worker base image must be Python 3.11-3.13, not 3.14).
- System deps from official docs: `libmagic-dev` (file type), `poppler-utils` and `tesseract-ocr` (PDF/images; `tesseract-lang` for more languages), `libreoffice` only for Office docs (skip), pandoc comes via `pypandoc-binary`. Install extra `unstructured[pdf]`. https://docs.unstructured.io/open-source/installation/full-installation ; https://github.com/Unstructured-IO/unstructured
- `libgl1` (+ `libglib2.0-0`) is needed for OpenCV import on slim Debian images; not in official docs, only in community Dockerfiles. `libgl1-mesa-glx` no longer exists on current Debian. Source: search results (https://huggingface.co/spaces/Gallant/diffBIR/commit/d5afe14b730ff9479538dc48147ad7ab73af5323). Treat as UNVERIFIED for Debian trixie; confirm by `python -c "import cv2"` in the built image.
- Models: hi_res downloads the layout model on first use (default model selectable by `UNSTRUCTURED_HI_RES_MODEL_NAME` or `hi_res_model_name`; YOLOX weights hosted at https://huggingface.co/unstructuredio/yolo_x_layout/tree/main). https://docs.unstructured.io/open-source/concepts/models . Implication: image build vs first-run download is a choice; to avoid a slow/failed first ingestion, pre-download in the Dockerfile (cache under a known `HF_HOME`) or mount a named volume for the HF cache. Download size and exact default model are UNVERIFIED (size not retrieved).
- Image size: torch/onnxruntime/opencv plus models make the worker image large (order of GBs; not measured, UNVERIFIED). Recommend a separate worker image from the API image so the API stays slim, and the README must document first-build time (spec section 14).
- Risks: CPU-only hi_res is slow on large PDFs; tesseract OCR only used for scanned pages; spec requires "Document initial model download time and OpenAI costs", so measure it in CI or on a reference machine and publish only measured numbers.

## 12. Other versions noted
- TypeScript npm `latest` is 7.0.2; Next docs state only ">= 5.1". Compatibility of Next 16.4, shadcn and typescript-eslint with TS 7 is UNVERIFIED; pin `typescript@~5.9` (or the latest 5.x checked on npm) until proven.
- lucide-react 1.84.0; @types/node 26.6.11 (match the Node major used, e.g. @types/node@24).

## Technical risks and which area must validate them
| # | Risk | Area that must validate |
|---|---|---|
| 1 | SSE through Next rewrites/dev server may buffer or time out; gzip on `next start` can buffer | Frontend + Infra: Playwright streaming-latency test through Compose; decide direct-to-API vs Route Handler proxy |
| 2 | `rewrites()` destination baked at build time in standalone image | Infra/Frontend: build image once, change `API_URL` at runtime, confirm proxy target |
| 3 | pdf.js worker and exact-version coupling under Turbopack/standalone; Node >=22.13 | Frontend: spike `next build` + standalone Docker run opening a PDF |
| 4 | Bounding-box coordinate system mismatch (Unstructured pixel space vs rendered page, rotation) | Backend (ingestion) + Frontend: golden test with the sample paper overlaying known elements |
| 5 | Markdown+KaTeX sanitization schema regressions; XSS via LaTeX/links | Frontend: unit tests with payload corpus; security review |
| 6 | Streaming partial Markdown/LaTeX flicker and performance | Frontend: throttled rendering, long-answer perf test |
| 7 | POST stream reconnect duplicates messages; Last-Event-ID replay correctness | Backend (event persistence/sequence IDs) + Frontend (reconnect UI state) |
| 8 | fetch-event-source unmaintained (2021); eventsource-parser Node >=22.12 | Frontend: choose parser, verify bundle |
| 9 | PCA client-side cost; misleading 2D distances | Backend (server-side PCA) + Frontend labeling |
| 10 | Chroma image tag/curl availability for healthcheck; client/server version match; no auth | Infra + Backend: pin tag, test healthcheck, restart persistence test (spec 21) |
| 11 | Unstructured hi_res image size, libgl/poppler/tesseract in Debian image, model download on first run | Infra/Backend: build worker image, `import cv2`, run hi_res on sample PDF, record timings |
| 12 | SQLite shared between api and worker containers (locking) | Backend |
| 13 | TypeScript 7 / newest majors untested with shadcn+Next | Frontend: pin and run `tsc`, lint, build in CI |
| 14 | CI needs deterministic stub for OpenAI; no secrets in PRs | Infra + Backend: fake provider flag |
| 15 | Tailwind v4 token palette AA contrast, responsive pane collapse (<1280px) | Frontend/design: contrast check and Playwright at 1440/1024/390 |

## Recommended pinned versions (verified from registries on 2026-11-29; confirm in lockfile)
| Item | Pin | Note |
|---|---|---|
| Node | 24.x LTS (v24.22.3) or 26.13.1 | 24 satisfies all engines seen; validate Next 16.4 on chosen |
| next | 16.4.6 | engines >=20.9 |
| react / react-dom | 19.3.1 | next peers allow ^19 |
| typescript | 5.x (latest 5, ~5.9, UNVERIFIED exact) | npm latest is 7.0.2, not validated |
| tailwindcss + @tailwindcss/postcss | 4.3.5 | @tailwindcss/postcss version not fetched, match 4.3.5 (UNVERIFIED) |
| shadcn (CLI) | 4.23.1 | |
| react-resizable-panels | 4.27.0 | v4 API |
| @tanstack/react-query | 5.108.4 | |
| lucide-react | 1.84.0 | |
| react-pdf | 11.1.0 | pdfjs-dist 6.5.438 exact (transitive) |
| react-markdown | 10.1.0 | |
| remark-gfm / remark-math | 4.0.1 / 6.0.0 | |
| rehype-katex / rehype-sanitize | 7.0.1 / 6.0.0 | sanitize before katex |
| katex | 0.19.1 | CSS version must match |
| eventsource-parser | 4.1.3 | or @microsoft/fetch-event-source 2.0.1 |
| recharts | 3.11.3 | via shadcn chart |
| diff | 9.0.0 | custom side-by-side render |
| ml-pca | 4.1.1 (only if client PCA) | prefer server-side PCA |
| @playwright/test | 1.65.1 | image tag must match |
| chromadb (py) / langchain-chroma | 1.5.9 / 1.2.0 | server image `chromadb/chroma:1.5.9` (tag UNVERIFIED) |
| unstructured / python | 0.27.38 / 3.11-3.13 | not 3.14 |
| uv | 0.13.10 | `COPY --from=ghcr.io/astral-sh/uv:0.13.10` |
| astral-sh/setup-uv | v10.4.0 | pin SHA 1db35dd8eee11c5894872e0b383ae6c406cf738d (from README example) |
| actions/checkout, setup-node, upload-artifact | v7.0.1, v7.1.0, v7.0.2 | pin SHAs |
| Docker Compose | v5.8.1 (no `version:` key) | |
| Redis image | UNVERIFIED | check Docker Hub official tag |
