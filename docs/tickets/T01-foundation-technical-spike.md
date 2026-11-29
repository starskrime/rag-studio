# T01 — Foundation and Technical Spike

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: none (first ticket)

## Objective
Create the runnable repository skeleton and prove the risky technical assumptions on the real paper before any feature is built. Every later ticket depends on a green toolchain, a one-command stack start (`./start.sh`), pinned versions and the findings in `docs/spike.md`. Spike results are measured and recorded, never assumed.

## Context
- §1 stack, §2 architecture, §8 layout, §12.1 (spike first), §14 (pins, `.env.example`, CI, compose), §20 last paragraph (spike must validate all chunkers, visual association, model parameters, SQLite contention), §21 (Chroma server in Compose, pinned client = server), §10 (sample paper script), §19 (SVG extraction), working instructions (AGENTS.md, decisions/limitations).
- Plan decisions: D2 (ChromaDB, not Qdrant), D7 (`start.sh`), D9 (test split and markers), D11 (live OpenAI opt-in).
- Research: `docs/research/backend-libraries.md` and `docs/research/frontend-infra.md`. Versions there are as of 2026-11-29; re-check before pinning, the lockfiles are the real pin.

## Scope
1. Repo skeleton per spec §8, created only where used: `backend/app/{main,config,worker}.py`, `backend/app/api/`, `backend/tests/{unit,integration}/`, `backend/pyproject.toml`, `uv.lock`, `backend/Dockerfile`, `frontend/` scaffold, `examples/`, `docs/`, `.github/workflows/`, `compose.yaml`, `.env.example`, `.gitignore`, `.dockerignore`, `start.sh`. No empty directories.
2. Backend: Python 3.12 pinned (`.python-version`, `requires-python = ">=3.12,<3.13"`, Docker base, CI), uv, Ruff (lint + format), pytest with markers `live` and `slow`, FastAPI app with `GET /api/v1/health` and `GET /api/v1/ready`, a Celery app with a `ping` task, structured JSON logging, consistent error envelope and `X-Correlation-ID` middleware.
3. Frontend scaffold only: Next.js (App Router, TypeScript, Tailwind v4), ESLint, `tsc --noEmit`, builds and lints. One placeholder-free root page is not required; the scaffold is the default Next route and T02 replaces it.
4. `compose.yaml`: services `api`, `worker`, `redis`, `chroma`, `frontend`, all with healthchecks and `depends_on: condition: service_healthy`; named volumes for data (`/data`, shared by api and worker), `chroma_data` (`/data` in the chroma container) and `hf_cache`; Chroma has no published host port.
5. `start.sh` (D7), `.env.example`, CI workflow, `AGENTS.md`, CLAUDE.md update, `docs/decisions.md`, `docs/limitations.md`, `docs/mockups/pipeline-original.svg`.
6. `examples/download_transformer_paper.py` with attribution and checksum.
7. `docs/spike.md` plus the runnable spike scripts in `backend/spikes/` (kept so findings are reproducible).

## Out of scope
- SQLite engine, migrations, models, `sqlite` readiness check: T03. Alembic: T03.
- Design system, AppShell, Playwright setup, Settings page: T02.
- Upload validation, page/size limits, `max_body_size`: T04. Pipeline runner, Celery task bodies, retry/cancel, SSE endpoints: T07.
- Production partition/chunk/summarize/index code: T08–T11. Spike scripts are throwaway evidence, not reused modules.
- License choice (decision recorded in T20; T01 only records the PyMuPDF AGPL finding).

## Dependencies
None. Needs on the dev machine: Docker with Compose v2, `uv`, Node 24 LTS, network for model downloads. `OPENAI_API_KEY` is needed only for spike item S5 (D11).

## Technical implementation guidance

### Libraries & native APIs
Pin from the research table, re-verified on PyPI/npm: `unstructured[pdf]==0.27.38`, `pymupdf`, `langchain-openai`, `langchain-core`, `langchain-text-splitters`, `tiktoken` (explicit), `chromadb==1.5.9` (client) and image `chromadb/chroma:1.5.9`, `celery[redis]==5.7.0`, `redis` (the version `celery[redis]` resolves), `fastapi`, `uvicorn`, `python-multipart`, `pydantic`, `pydantic-settings`; frontend `next@16.4.x`, `react@19`, `typescript@~5.9` (not npm `latest` 7.x), `tailwindcss@4` + `@tailwindcss/postcss`, `@tanstack/react-query`. FastAPI native SSE (`fastapi.sse.EventSourceResponse`) means no `sse-starlette`. `langchain-chroma` is required and pinned (plan D22: Chroma is used through `langchain_chroma.Chroma`); `chromadb==1.5.9` stays as its client.
- Celery: `Celery(..., broker=REDIS_URL, backend=None)`; `ping` task returns `"pong"`; `app.control.ping(timeout=1.0)` is used by `/ready`. Set `broker_connection_retry_on_startup=True`, `worker_prefetch_multiplier=1`, `task_acks_late=True`, `task_reject_on_worker_lost=True`, and a `visibility_timeout` in `broker_transport_options` above the longest expected run (value recorded in decisions.md; T07 tunes it).
- Chroma health: `GET /api/v2/heartbeat`; `chromadb.HttpClient(host, port)`.
- Dockerfile: one file, two targets `api` (slim) and `worker` (adds `poppler-utils`, `tesseract-ocr`, `libmagic1`, `libgl1`, `libglib2.0-0`). uv per the official guide: `COPY --from=ghcr.io/astral-sh/uv:<pinned>`, `UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy`, `uv sync --frozen --no-install-project` layer then `uv sync --locked`.

### Constraints
- Backend simplicity rules (AGENTS.md): functions first; no factories/managers/repositories; classes only for Pydantic schemas, settings and stateful clients.
- One modular monolith: `api` and `worker` run the same package (spec §2, §8). Redis is only the queue.
- `/ready` must not call OpenAI. Keys are read server-side from env only and never logged or returned.
- Python must stay `<3.14` because of `unstructured`.

### Data contracts
- `GET /api/v1/health` → 200 `{"status":"ok"}` (liveness only, no dependencies).
- `GET /api/v1/ready` → 200 when every check passes, else 503, same body shape:
  `{"status":"ok"|"degraded","checks":{"redis":{"ok":bool,"detail":str|null},"chroma":{...},"storage":{...},"worker":{...}}}`
  `storage` = `STORAGE_ROOT` exists and a temp file can be written and removed; `worker` = Celery ping reply. T03 adds a `sqlite` check; no other ticket adds checks (model-key status lives in T06 `GET /settings/status`, because a missing key must not make the stack unready). The shape is a contract used by T02's Settings page.
- Error envelope for all non-2xx API responses: `{"error":{"code":"snake_case","message":str,"correlation_id":str,"details":object|list|null}}`. Middleware reads `X-Correlation-ID` or generates a UUID4, sets it on the response and in log context. Validation errors (422) use the same envelope with `code:"validation_error"` and `details` as a list `[{"path":"body.name","message":str,"code":str|null}]`; later tickets put their own per-item errors (import rows, dataset cases) in that same `details` list with extra keys, never in a second body shape.
- `examples/download_transformer_paper.py` (stdlib only): downloads `https://arxiv.org/pdf/1706.03762v<N>` (explicit version, chosen after reading the arXiv listing) to `examples/data/attention-is-all-you-need.pdf`, prints title, authors, source URLs and sha256, compares against the checksum stored in `examples/transformer-paper.sha256`. Exit codes: 0 ok, 1 checksum mismatch (file deleted), 2 network error. `--out PATH` overrides the target; existing file with correct checksum is not re-downloaded.

### Persistence
No application database yet. Compose volumes: `app_data` (`/data`: future SQLite file and artifacts), `chroma_data`, `hf_cache` (`HF_HOME`). `examples/data/` and `*.pdf` are gitignored.

### Configuration options (`backend/app/config.py`, pydantic-settings, env-driven; mirrored in `.env.example`)
`APP_ENV=development` (`development|test|production`; test-only switches such as T07's `RAG_TEST_STAGES` and T10's `RAG_FAKE_AI` make the app refuse to start unless `APP_ENV=test`; `compose.yaml` passes `APP_ENV`, `RAG_TEST_STAGES` and `RAG_FAKE_AI` to api and worker as `${VAR:-<default>}` so `APP_ENV=test RAG_FAKE_AI=1 docker compose up` works), `OPENAI_API_KEY` (empty allowed), `STORAGE_ROOT=/data/storage`, `REDIS_URL=redis://redis:6379/0`, `CHROMA_HOST=chroma`, `CHROMA_PORT=8000`, `CORS_ORIGINS=http://localhost:3000`, `LOG_LEVEL=INFO`, `HF_HOME=/hf_cache`, frontend `API_URL=http://api:8000`. No default secrets; `.env` is gitignored; only `.env.example` is committed.
`start.sh`: `set -euo pipefail`; fails with a clear message if `docker` or `docker compose` is missing; if `.env` is absent, copies `.env.example` and warns that `OPENAI_API_KEY` is empty (live AI features disabled, stack still starts); then `exec docker compose up --build "$@"`.

### Edge cases
Compose started without `.env`; Redis or Chroma slow to start (healthchecks gate dependents); Chroma image may lack `curl` (use a Python or `bash /dev/tcp` check, per spike S6); first hi_res run downloads models and may exceed healthcheck windows (it must not run in a healthcheck); Docker Desktop bind mounts and SQLite WAL (S7); arXiv unreachable (script exit 2, tests skip).

### Research first
Record every answer in `docs/spike.md` with the command, the real output summary and a verdict (`confirmed`, `changed`, `blocked`). Use scripts in `backend/spikes/`.
- S1 Partition the real paper with `partition_pdf(strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=..., languages=["eng"])`. Record: wall time and peak RSS on the reference machine (state the machine), element counts by category, model download size and time (UNVERIFIED in research), which HF repo the table model comes from (UNVERIFIED), whether `libgl1` is enough for `import cv2` in the worker image (UNVERIFIED), `PDF_RENDER_DPI` effect.
- S2 Does `extract_image_block_types` accept `"Formula"`? (UNVERIFIED). Which equations on the paper (attention formula, positional encoding formulas, FFN formula) arrive as `Formula`, which as `NarrativeText` or inside text, and which are missed. Propose and run a deterministic heuristic (e.g. math-symbol density, short line with equation number `(1)`, layout gap) and record precision/recall as counts on this one paper, with the limitation that n is small.
- S3 Chunkers, each run on the S1 partition and compared (chunk count, min/median/max size, whether tables stay atomic, whether `orig_elements` are recoverable and carry coordinates, whether any visual-only element is dropped): `chunk_by_title` with the spec §3 params (4000/3000/0/True/True); `chunk_elements` (basic); Unstructured token mode (`max_tokens`, `new_after_n_tokens`, `tokenizer="cl100k_base"` and `"o200k_base"`; document that docs do not mention it, and determine the unit of `overlap` by reading source and testing); `RecursiveCharacterTextSplitter` by characters and via `from_tiktoken_encoder`, checking `add_start_index` accuracy against source text; a minimal element-count approach (group N consecutive partition elements, tables/images atomic, overlap in elements) written as a ~30 line function whose shape T09 can adopt. Conclusion: which strategies use native APIs and which need explicit code.
- S4 Coordinates: confirm hi_res emits `PixelSpace` with `layout_width/layout_height`; convert to PDF points with `x_pt = x_px * page_width_pt / layout_width` (same for y), crop with `pymupdf.Page.get_pixmap(clip=Rect, dpi=...)`, view crops of Figure 1, Figure 2 and an equation. Add a synthetic rotated-page and non-zero-CropBox test PDF (generated with PyMuPDF) and record whether `Page.rotation_matrix`/`derotation_matrix` is needed. Confirm PyMuPDF points are top-left origin on the unrotated page (UNVERIFIED verbatim).
- S5 (opt-in, needs key) One call: `ChatOpenAI(model=<config>, timeout=..., max_retries=...).with_structured_output(Schema, method="json_schema", include_raw=True, strict=True)` with a `HumanMessage` containing a text block plus an `image_url` data-URI block (Figure 2 crop). Record: whether the chosen model ID exists and accepts images + structured output (verify against the current OpenAI models page; research IDs `gpt-6*` are unverified), whether `temperature` is accepted, `raw.usage_metadata` fields, behavior of optional fields under `strict=True`, refusal handling (`ModelRefusalError` or `parsing_error`). Also check `tiktoken.encoding_for_model` for the chosen model (likely `KeyError`; fall back to `get_encoding("o200k_base")`). Without a key: mark S5 Blocked: waits on owner to add `OPENAI_API_KEY` to `.env`; do not stub results.
- S6 Chroma: against the compose `chroma` service with `chromadb.HttpClient`: `create_collection(name, configuration={"hnsw":{"space":"cosine"}}, embedding_function=None)`, read back `collection.configuration`, `upsert` deterministic vectors (random fixed-seed, no OpenAI), `query(..., include=["documents","metadatas","distances"])`, confirm distance = 1 − cosine similarity by hand calculation, metadata types (arrays, `None`, empty arrays), `$and` filters, `get_max_batch_size()`, dimension-mismatch error, restart the container and verify persistence, `docker manifest inspect chromadb/chroma:1.5.9`, whether `curl` exists in the image. Also verify D22 with `langchain_chroma.Chroma(client=..., collection_name=..., embedding_function=...)`: cosine via `collection_configuration`/`collection_metadata` as the pinned version supports, `add_documents(ids=)` re-upsert, `similarity_search_with_score` score meaning, `get(include=["embeddings",...])`.
- S7 SQLite: two OS processes (API-like and worker-like) writing the same WAL file with `busy_timeout` 5000 and 30000, short vs long transactions, N writers; record counts of `database is locked`, throughput, and repeat on the Compose shared volume and on a macOS bind mount (UNVERIFIED for Docker Desktop). Recommend `timeout`/`busy_timeout`, retry bounds and worker write concurrency for T03.
- S8 Celery: confirm the pinned `redis` py version works with Celery 5.7 and kombu (UNVERIFIED); confirm a killed worker child with `acks_late` + `reject_on_worker_lost` redelivers; record chosen Redis image tag after checking Docker Hub (UNVERIFIED).
- S9 PyMuPDF license: record AGPL-3.0/commercial dual license, section 13 network clause, implication for repo license, and fallback (`pypdfium2`, unresearched). No license is chosen here.
- S10 Frontend: Node 24 + Next 16.4 + TypeScript 5.9 + Tailwind 4 build and lint; standalone Docker image runs; record whether `rewrites()` destination is fixed at build time (UNVERIFIED) so T02 can decide.
- S11 Paper: confirm the arXiv version used, record sha256, and the redistribution position (PDF not committed unless rights are confirmed).

### Security & reliability
`.gitignore` covers `.env`, `*.pdf`, `examples/data/`, `data/`, `node_modules`, `.venv`, `graphify-out/`. Chroma and Redis are on the internal compose network only. No secrets in images or logs (log redaction filter for `OPENAI_API_KEY` pattern). CI uses no secrets and runs no live tests. Spike scripts read the key only from env.

## Acceptance criteria
1. Given a clean checkout with Docker and no `.env`, when `./start.sh` runs, then it creates `.env` from `.env.example`, warns that `OPENAI_API_KEY` is empty, builds, and `docker compose ps` shows all five services `healthy` within the documented time.
2. Given `docker` is not installed, when `./start.sh` runs, then it exits non-zero with a message naming the missing tool.
3. Given the stack is up, when `GET /api/v1/health` is called, then it returns 200 `{"status":"ok"}`.
4. Given the stack is up, when `GET /api/v1/ready` is called, then it returns 200 with `redis`, `chroma`, `storage`, `worker` all `ok:true`.
5. Given the Chroma container is stopped, when `/ready` is called, then it returns 503, `status:"degraded"`, `checks.chroma.ok:false` with a non-empty `detail`, and the other checks still report their own state.
6. Given any request sent with `X-Correlation-ID: abc`, when it fails (unknown route, invalid input), then the body uses the error envelope and `correlation_id` equals `abc`; without the header a UUID is generated and returned in the header.
7. Given `OPENAI_API_KEY=sk-test-123` is set, when the app logs a startup config summary and `/ready` runs, then neither log output nor any response contains the key.
8. Given the repo, when `uv run ruff check . && uv run ruff format --check . && uv run pytest` runs in `backend/`, then all pass with `live` and `slow` tests deselected by default, and `pytest -m live` skips with a clear reason when no key is set.
9. Given `frontend/`, when `npm run lint && npx tsc --noEmit && npm run build` runs, then all pass.
10. Given `examples/download_transformer_paper.py`, when run, then the PDF is saved and sha256 matches the stored checksum; when the stored checksum is altered, then exit code is 1 and the file is removed.
11. Given `docs/spike.md`, then each of S1–S11 has a command, measured results (real numbers with the machine stated) and a verdict; S5 is either measured or marked Blocked per D11; no number is estimated or copied from research.
12. Given the spike, then it lists for every strategy (title, basic, token, recursive, element-count) whether it needs custom code and records the Formula crop result with at least one saved crop path per example (figure, table, equation) under `docs/spike-assets/` (small PNGs, no PDF content beyond fair-use crops; if redistribution is unconfirmed, keep them gitignored and describe them).
13. Given `docs/mockups/pipeline-original.svg`, then it is the exact SVG from spec §19 (extracted programmatically, not retyped) and opens in a browser.
14. Given `AGENTS.md`, then it contains the spec's working instructions plus all rules from `docs/tickets/README.md` (backend, frontend, invariants, testing), and `CLAUDE.md` still has its existing graphify section and additionally references `AGENTS.md` (`@AGENTS.md`).
15. Given CI, when a PR is opened, then workflows run backend lint/format/tests, frontend lint/typecheck/build and a compose smoke job (`docker compose up -d --wait`, `curl /api/v1/ready`), with action versions pinned by SHA.

## Testing requirements
- Unit: `tests/unit/test_errors.py`, error envelope + correlation id behavior, including the 422 `details` list shape (contract used by T02 and every later API ticket); `test_config.py`, settings load from env and secret never appears in `repr`/log output (protects invariant 15).
- Integration: `tests/integration/test_ready.py`, `/ready` with real Redis and Chroma (compose or CI services) passes, and fails with 503 when Chroma host is wrong (proves the check is real, not constant).
- Integration: `tests/integration/test_celery_ping.py`, Celery ping round trip with a running worker (proves worker/broker wiring that T07 builds on).
- Download script: unit test of checksum mismatch path with a local file URL (protects the delete-on-mismatch rule); network download itself is verified manually.
- Failure recovery: stop/start Chroma and Redis during `/ready` polling and confirm recovery to 200 (proves no stuck state).
- Markers: a unit test asserting `live` and `slow` are registered and excluded by default config.
- No frontend tests (scaffold only). No spike code is unit tested; its evidence is `docs/spike.md`.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- `docs/spike.md` answers every "Research first" bullet with measured data; every UNVERIFIED item in the research files owned by T01 is turned into `confirmed`/`changed`/`blocked`.
- Exact pins in `uv.lock`, `package-lock.json`, compose image tags; `docs/decisions.md` records the pinned langchain-chroma cosine setting (D22), Redis tag, Node/TS pins, visibility timeout, worker image split and model-download strategy; `docs/limitations.md` records hi_res cost, formula detection limits and PyMuPDF licensing.
- Later tickets can be started by an agent reading only `AGENTS.md`, README and the ticket (verify by checking that every command in AGENTS.md works).
- Blocked items (S5) are listed on the board card with the exact owner action.

## Verification steps
```bash
./start.sh            # first run, in another shell:
docker compose ps    # expect api, worker, redis, chroma, frontend: healthy
curl -s -i localhost:8000/api/v1/health            # 200 {"status":"ok"}
curl -s -i localhost:8000/api/v1/ready             # 200, four checks ok
curl -s -i -H 'X-Correlation-ID: abc' localhost:8000/api/v1/nope   # 404 envelope, correlation_id "abc"
docker compose stop chroma && curl -s -i localhost:8000/api/v1/ready   # 503 degraded, chroma ok:false
docker compose start chroma
cd backend && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run pytest
uv run pytest -m live    # skips without key; with key runs spike-adjacent live checks only
cd ../frontend && npm ci && npm run lint && npx tsc --noEmit && npm run build
python3 examples/download_transformer_paper.py && shasum -a 256 examples/data/attention-is-all-you-need.pdf
cd backend && uv run python spikes/<each script>.py   # reproduces the S1–S8 tables in docs/spike.md
grep -c . docs/mockups/pipeline-original.svg; head -c 120 docs/mockups/pipeline-original.svg
git check-ignore .env examples/data   # both ignored
```
UI check: open `http://localhost:3000`; the scaffold page loads with no console errors.
