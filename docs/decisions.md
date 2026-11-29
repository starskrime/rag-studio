# Decisions

Consequential decisions made in T01, with why. Evidence is in [`spike.md`](spike.md); known limits are in [`limitations.md`](limitations.md). Plan decisions (D1..) live in `docs/implementation-plan.md`.

## Stack and pins

- **No compose-smoke job in CI (owner, 2026-11-29).** Building the ~8GB worker image on every push made CI slow. CI keeps `backend` and `frontend`; the full stack is checked locally with `./start.sh` in QA.

- **Chroma through `langchain_chroma` (D22), not Qdrant.** The card says Qdrant; the spec and the owner chose Chroma. Pinned `chromadb==1.5.9`, `langchain-chroma==1.2.0`, `langchain-core==1.8.5`, server image `chromadb/chroma:1.5.9` (client = server; the tag exists for amd64 and arm64, S6). Cosine is set with `collection_configuration={"hnsw": {"space": "cosine"}}`, the 1.x way; `hnsw:space` metadata also works but is legacy (S6).
- **`CacheBackedEmbeddings` for the embed stage.** One embed call per text, and `add_documents` afterwards does not re-embed (S6: calls `[10]` instead of `[10, 10]`), so no hand-written fallback. It lives in `langchain-classic`, now a direct pin (`==1.1.0`). Query embeddings are not cached by default and we do not rely on that.
- **No list metadata in Chroma.** Lists are accepted, but deleting a collection that held a list leaks that key into records of collections created earlier (S6, same result in 4 runs). Use scalars or a joined string; omit keys instead of passing `None` (not stored).
- **Redis `redis:8.12.0`**, the latest 8.x tag on Docker Hub with a verified manifest. **uv image `ghcr.io/astral-sh/uv:0.13.10`**, the latest release with a verified manifest. Python `>=3.12,<3.13`, base image `python:3.12-slim`.
- **Node 24 (`node:24-alpine`), `next@16.4.6`, `typescript@5.9.3`, Tailwind 4.3.3, TanStack Query 5.108.4.** TypeScript stays on 5.x: npm `latest` is 7, which the Next and typescript-eslint stack is not validated against. Next is an exact pin; TypeScript is `~5.9.3` (patch updates only).
- **GitHub Actions pinned by commit SHA** (checkout v7.0.1, setup-uv v10.4.0, setup-node v7.1.0); CI service images mirror compose.
- **One lock, no platform fork; `celery[redis]==5.7.0` and `unstructured[pdf]==0.27.38` pinned in `pyproject.toml`** as the ticket lists them. The dev host is an Apple-silicon Mac whose shell runs under Rosetta, so `/usr/local/bin/uv` is x86_64 and cannot install onnxruntime (via chromadb), which has no x86_64 macOS wheel. An earlier `tool.uv.required-environments` line worked around this by forking the lock (older unstructured, torch and onnxruntime on the host). It is removed: the lock now holds one resolution, and the Linux packages (Docker, CI) are identical to before. On such a host, run the backend commands with an arm64 uv (`arch -arm64 ~/.local/bin/uv ...`). The `pdf` group (unstructured, torch) is container-only: the worker image installs it, the host does not need it.
- **`langchain-text-splitters` and `pymupdf` in the `pdf` dependency group.** The api image syncs without it (719 MB), the worker with it (8.31 GB).

## Containers

- **Separate `api` and `worker` image targets**, one Dockerfile and one lockfile. The api stays slim; the heavy hi_res stack is only where it runs.
- **Model downloads at first use, cached in the `hf_cache` volume** (`HF_HOME=/hf_cache`), not baked into the image and not triggered by healthchecks. Cold cost measured in S1: 332,122,538 bytes in 9.07 s on this connection.
- **`API_URL` is fixed at build time.** Next evaluates `rewrites()` during `next build`; a runtime env var is ignored (S10 test: the baked 9101 won over a runtime 9102). The frontend Dockerfile takes it as a build arg, default `http://api:8000`.
- **Healthchecks.** The api checks `/health` (liveness), not `/ready`, so a stopped chroma does not restart-loop the api. Chroma's image has only bash, so its probe is a hand-written HTTP GET over `/dev/tcp` (S6).
- **Only `api:8000` and `frontend:3000` publish host ports.** Redis and Chroma stay on the compose network.
- **`UV_NO_SYNC=1` in the worker image** so `uv run` does not re-sync at runtime.

## Backend

- **`BEGIN IMMEDIATE` for every SQLite write transaction**, `busy_timeout` 30 s, WAL, `synchronous=NORMAL` (S7). A read-then-write transaction opened with a plain `BEGIN` fails at once and ignores `busy_timeout` (300 of 600 short transactions lost with 2 writers). With `BEGIN IMMEDIATE` and 30 s, 0 locked in 14 cells. Keep write transactions free of model or network calls. One writing task per worker process.
- **Celery: `acks_late`, `reject_on_worker_lost`, prefetch 1, `visibility_timeout` 4 h.** 4 h is above any single run (T07 may tune it). `reject_on_worker_lost` is required: without it a SIGKILLed pool child's task is lost; with it the task was redelivered in 0.2 s and ran once (S8).
- **Settings in one `pydantic-settings` class** (environment only, no `env_file`: compose injects `.env`), key as `SecretStr`. Model ids come from env (`OPENAI_CHAT_MODEL`, `OPENAI_EMBEDDING_MODEL`), never code; they are listed in `.env.example` and read by the spike and T06, so `Settings` has no fields for them yet.
- **One logging path.** `configure_logging` installs a single root handler whose JSON formatter redacts `sk-` tokens in the whole line. The api calls it on import, the Celery worker from a `setup_logging` signal handler (which also stops Celery hijacking the root logger), and it removes uvicorn's private handlers so access and error lines use it too.
- **Error contract.** `ApiError(code, message, status_code, details)` is the documented way for routes to fail in T04 onwards; the handler and envelope are tested in T01. 500s get CORS headers because `app` is `CORSMiddleware(FastAPI(...))`, i.e. CORS sits outside Starlette's `ServerErrorMiddleware`.
- **`.env.example` lists only what a user sets.** `STORAGE_ROOT`, `REDIS_URL`, `CHROMA_HOST`, `CHROMA_PORT`, `HF_HOME` and `API_URL` are fixed in `compose.yaml` (container paths and service names) and would mislead if editable.
- **Default chat model `gpt-6.2-astra`** (OpenAI's recommended default, which its model page lists with image input and structured outputs). Documentation only: S5 is blocked until a key exists.
- **`pytest` default is `-m "not live and not slow and not integration"`.** The default run needs no network or services; integration runs against real Redis and Chroma in CI and compose.

## Spike results that changed a plan

- **Coordinates (S4):** hi_res emits `PixelSpace` at `PDF_RENDER_DPI`; scale by the layout size, not an assumed DPI. Rotated pages need the unrotated-size scale plus `Page.rotation_matrix` before `get_pixmap(clip=)`.
- **Chunking (S3):** native `chunk_by_title` and basic/token modes keep `orig_elements` with coordinates and keep tables whole; text splitters lose provenance. Token-mode overlap is tokens for split text but characters under `overlap_all`: do not combine them. `add_start_index` is only reliable with character overlap. Formula and Image are not atomic in `chunk_by_title`, so the association step reads `orig_elements`.
- **Formulas (S2):** native `Formula` covers 5 of 7 equation lines in the paper; a geometry heuristic recovers the rest (see limitations for how far to trust it).
- **`PDF_RENDER_DPI` stays 350** (S1): 200 is about 22 percent faster but changes the element classification.
- **PyMuPDF licensing (S9):** AGPL-3.0 or commercial; the project licence is not chosen here (T20 and the owner).

## Frontend (T02)

- **Proxy: keep `rewrites()`, narrowed to `/api/v1/:path*`; no Route Handler.** Measured on the standalone image (`node:24-alpine`, `output: standalone`): built with `API_URL=http://host.docker.internal:9101`, started with `-e API_URL=...:9102`, `GET /api/v1/ready` was served by 9101. The destination is baked at build, as S10 found. The compose destination is the fixed service name `api:8000`, so a runtime override has no consumer, and a hand-written Route Handler (method, header and body forwarding, streaming) would be more code and more risk for no gain. `API_URL` stays a build arg.
- **`compress: false`.** Next's gzip buffers response chunks. SSE probe (throwaway FastAPI `EventSourceResponse`, one event per second, outside the repo, deleted): `curl -N` with `Accept-Encoding: gzip` through the standalone server's `/api/v1` rewrite received events one second apart (seconds 36, 37, 38, 39), the same cadence as direct to the API, with `Content-Type: text/event-stream` and no `Content-Encoding`. Not measured: the real stream route, Last-Event-ID and reconnect behaviour, a browser `EventSource`; no streaming endpoint exists in the backend yet, so those are deferred to T07.
- **Security headers on all routes:** `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Content-Security-Policy: frame-ancestors 'none'`. A fuller CSP is not set: Next inlines scripts and styles, so it needs nonces; out of T02's scope.
- **`fg-muted` is `#8b9db1`, not the spec's `#8193a8`.** On `raised` the spec colour measures 4.31:1, below WCAG AA for normal text (4.5:1); `#8b9db1` measures 4.88:1. Tests in `src/lib/contrast.test.ts` hold the ratios. Measured ratios (canvas / panel / card / raised): `fg` 16.42 / 14.61 / 13.42 / 12.38; `fg-2` 8.42 / 7.49 / 6.88 / 6.35; `fg-muted` 6.47 / 5.76 / 5.29 / 4.88. `brand` on canvas 8.39; `success` on card 9.64; `warning` on card 8.81; `error` on card 5.31; `on-nav-active` on `nav-active` 8.64.
- **shadcn base is Radix** (`style: radix-nova`, `radix-ui` package). Generated components: alert-dialog, badge, button, resizable, sheet, skeleton, tabs, tooltip. Shell components in `src/components` compose them.
- **`src/` layout:** `src/app` (routes), `src/components` (shell and state components, `ui/` for shadcn), `src/lib` (api client, nav, utils), `src/hooks`.
- **Playwright runs locally in QA, not in CI (owner).** Its web server runs the standalone output (`node .next/standalone/server.js`, with `.next/static` copied in as the Next output docs require; there is no `public` dir), so the tests exercise what ships.
