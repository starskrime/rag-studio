# T01 Foundation and Technical Spike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A runnable skeleton (`./start.sh` brings up api, worker, redis, chroma, frontend, all healthy) with green lint/test/CI, plus measured answers S1-S11 on the real "Attention Is All You Need" paper in `docs/spike.md`.

**Architecture:** One Python package (`backend/app`) run as two Compose targets (`api` slim, `worker` with PDF system libs); one lockfile. Skeleton first, then spike scripts run inside the worker image so measurements describe what ships. Spike code lives in `backend/spikes/` and is never imported by `app/`.

**Tech Stack:** Python 3.12, uv, FastAPI, Celery 5.7 + Redis, chromadb 1.5.9 + langchain-chroma, Unstructured 0.27.38, PyMuPDF, Ruff, pytest; Next.js 16.4 / TS 5.9 / Tailwind 4 on Node 24; Docker Compose; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-29-t01-foundation-design.md` (incl. "Builder check: settled calls"); contract `docs/tickets/T01-foundation-technical-spike.md` (AC 1-15); `docs/tickets/README.md`; `docs/implementation-plan.md` (D2, D7, D9, D11, D22); `docs/research/*.md` (versions to re-verify, never to copy as results).

## Global Constraints

- Python `>=3.12,<3.13` everywhere (`.python-version`, `requires-python`, Docker base, CI). Node 24 LTS, `next@16.4.x`, `typescript@~5.9`. `chromadb` client = server = `1.5.9`; `celery[redis]==5.7.0`; `unstructured[pdf]==0.27.38`.
- Re-verify every version on PyPI/npm/Docker Hub before pinning; lockfiles (`uv.lock`, `package-lock.json`) and compose image tags are the pin.
- Vector store is Chroma via `langchain_chroma` (D2, D22), not Qdrant.
- Functions first; classes only for schemas, settings, stateful clients (plus one exception class `ApiError`). No factories, managers, base classes, settings hierarchies, speculative abstractions. Comments only for non-obvious decisions.
- Chroma and Redis are NOT published on the host; only `api:8000` and `frontend:3000` are. `/ready` never calls OpenAI. No secrets in images, logs, responses or git.
- Never commit `.env`, any `*.pdf`, `examples/data/`, or the arXiv PDF (download script + checksum only).
- Tests: unit in `backend/tests/unit/`, integration in `backend/tests/integration/`; each test carries a one-line docstring stating what it protects. Default `addopts = -m "not live and not slow and not integration"`, strict markers.
- Spike numbers come only from actual runs, with the machine stated. No estimates, no values copied from research, no stubbed results. Without `OPENAI_API_KEY`, S5 is `Blocked` (D11) with the exact rerun command.
- Never run `graphify claude install` or `graphify install --project`. Do not commit within this planning step; implementers commit per task.
- Env var names: `APP_ENV`, `OPENAI_API_KEY`, `OPENAI_CHAT_MODEL`, `OPENAI_EMBEDDING_MODEL` (default `text-embedding-3-small`), `STORAGE_ROOT=/data/storage`, `REDIS_URL=redis://redis:6379/0`, `CHROMA_HOST=chroma`, `CHROMA_PORT=8000`, `CORS_ORIGINS=http://localhost:3000`, `LOG_LEVEL=INFO`, `HF_HOME=/hf_cache`, `API_URL=http://api:8000`, `RAG_TEST_STAGES`, `RAG_FAKE_AI`.

## Review Focus

Inputs the spec implies but no ticket test lists; each is pinned by a test in the owning task.

1. Malformed JSON body, unknown route, wrong method (404/405/400) must use the error envelope, not Starlette's default `{"detail":...}` (Task 1).
2. An unhandled exception returns a 500 envelope with the correlation id and no traceback or secret in the body (Task 1).
3. A hostile `X-Correlation-ID` (very long, or containing newlines/control characters) is replaced by a fresh UUID instead of being echoed into headers and logs (Task 1).
4. `/ready` with an unreachable (not just wrong-named) Chroma or Redis must answer within a bounded time, not hang the request (Task 2).
5. Test-only switches (`RAG_FAKE_AI`, `RAG_TEST_STAGES`) with `APP_ENV` other than `test` make settings refuse to load (Task 1). Also: truncated or empty download of the paper is never kept (Task 5).

---

## File Structure

```
AGENTS.md CLAUDE.md README.md start.sh compose.yaml .env.example .gitignore .dockerignore .python-version
.github/workflows/ci.yml
backend/pyproject.toml uv.lock Dockerfile
backend/app/{main,config,worker,logging,errors}.py   backend/app/api/health.py
backend/spikes/{common,s01_partition,s02_formulas,s03_chunkers,s04_coords,s05_structured_vision,s06_chroma,s07_sqlite_wal,s08_celery}.py
backend/tests/conftest.py   backend/tests/unit/{test_errors,test_config,test_markers,test_download_script}.py
backend/tests/integration/{conftest,test_ready,test_celery_ping}.py
frontend/ (create-next-app output + Dockerfile)
examples/{download_transformer_paper.py,transformer-paper.sha256,extract_spec_svg.py}
docs/{spike.md,decisions.md,limitations.md,mockups/pipeline-original.svg,spike-assets/}
```
Spike scripts: run with `docker compose run --rm -v "$PWD/examples:/app/examples" -v "$PWD/docs/spike-assets:/app/docs/spike-assets" worker python -m spikes.sNN_name` (builder may add a compose override instead; my call: `run -v` first, override only if it proves awkward — why: no extra file for a throwaway tool).

---

### Task 1: Backend core (settings, logging, error envelope, test markers)

**Files:**
- Create: `.python-version`, `.gitignore` (extend existing, keep its lines), `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/{config,logging,errors,main}.py`, `backend/tests/conftest.py`, `backend/tests/unit/{test_errors,test_config,test_markers}.py`
- Dependencies: base (fastapi, uvicorn, pydantic, pydantic-settings, python-multipart, celery[redis], redis, chromadb, langchain-chroma, langchain-openai, langchain-core, tiktoken); group `pdf` (unstructured[pdf], pymupdf, langchain-text-splitters); group `dev` (pytest, ruff, httpx). Ruff rules default plus `I`, `B`, `UP`.

**Interfaces:**
- Produces: `config.Settings(BaseSettings)` with the env fields above, `openai_api_key: SecretStr`; `config.get_settings() -> Settings` (cached); `Settings` raises `ValueError` when `RAG_FAKE_AI`/`RAG_TEST_STAGES` set and `APP_ENV != "test"`.
- Produces: `logging.configure_logging(level: str) -> None` (JSON formatter plus filter redacting `sk-[A-Za-z0-9_-]+`), `logging.correlation_id_var: ContextVar[str]`.
- Produces: `errors.ApiError(code: str, message: str, status_code: int = 400, details: object | None = None)`, `errors.error_body(code, message, correlation_id, details=None) -> dict`, `errors.install_error_handling(app: FastAPI) -> None` (middleware + handlers for `ApiError`, `HTTPException`, `RequestValidationError`, `Exception`).
- Produces: `main.app: FastAPI` (CORS from settings, handlers installed, startup log of config summary without key).

- [ ] **Step 1: Write failing tests** (each with a purpose docstring)
  - `test_errors.py::test_unknown_route_uses_envelope_and_echoes_correlation_id`: GET `/api/v1/nope` with `X-Correlation-ID: abc` -> 404, body `{"error":{"code":"not_found",...,"correlation_id":"abc","details":None}}`, response header `X-Correlation-ID == "abc"`.
  - `test_validation_error_details_list`: POST to a test route with a pydantic body missing `name` -> 422, `code == "validation_error"`, `details == [{"path":"body.name","message":<str>,"code":"missing"}]` (contract T02 parses).
  - `test_malformed_json_and_wrong_method_use_envelope` (Review Focus 1): bad JSON -> 422 or 400 envelope; DELETE on GET route -> 405 envelope.
  - `test_unhandled_exception_is_500_envelope_without_traceback` (RF 2): route raising `RuntimeError("secret-sk-abc")`; use `TestClient(raise_server_exceptions=False)`; assert `code == "internal_error"`, message generic, body text lacks `RuntimeError` and `sk-abc`.
  - `test_hostile_correlation_id_is_replaced` (RF 3): 300-char id and id with `\n` -> response header is a valid UUID4 differing from input; absent header -> UUID4 generated.
  - `test_config.py::test_secret_not_in_repr_or_startup_log` (AC7): `OPENAI_API_KEY=sk-test-123`; `"sk-test-123" not in repr(settings)`, not in `caplog.text` after the startup summary function, and not in a `/ready`-style body; the redaction filter turns a log line containing `sk-test-123` into `[REDACTED]`.
  - `test_config.py::test_test_switches_refused_outside_test_env` (RF 5): `RAG_FAKE_AI=1, APP_ENV=development` raises `ValidationError`; with `APP_ENV=test` loads.
  - `test_markers.py::test_live_and_slow_registered_and_deselected_by_default`: read `pyproject.toml` via `tomllib`; assert `live`, `slow`, `integration` in `markers` and `addopts` contains `not live and not slow and not integration`. Plus `test_live_key_presence` marked `live` that `pytest.skip("OPENAI_API_KEY not set; live checks need the owner's key")` when absent.
  - Tests use the app from `main` plus a tiny throwaway router added inside the test module, never in `app/`.
- [ ] **Step 2:** Run `cd backend && uv run pytest tests/unit -v`. Expected: FAIL (modules missing).
- [ ] **Step 3:** Implement `config.py`, `logging.py`, `errors.py`, `main.py` per Interfaces. Approach: middleware is a plain `@app.middleware("http")` function; accept a client id only if it matches `^[A-Za-z0-9._-]{1,64}$`; settings validation via `model_validator(mode="after")`. Write `pyproject.toml` with `[tool.pytest.ini_options]` (`testpaths=["tests"]`, strict markers, markers for `live`/`slow`/`integration`, the addopts above). Resolve and lock with `uv lock` after re-verifying pins; `tests/conftest.py` holds only shared fixtures (none beyond settings cache clear).
- [ ] **Step 4:** Run `uv run ruff check . && uv run ruff format --check . && uv run pytest`. Expected: PASS; `uv run pytest -m live` shows 1 skipped with the reason.
- [ ] **Step 5: Commit** `feat(backend): settings, logging, error envelope, markers`

**Review batch:** B1 (with Task 2). Live: no.

---

### Task 2: Health, ready, Celery app and integration tests

**Files:**
- Create: `backend/app/api/health.py`, `backend/app/worker.py`, `backend/tests/integration/{conftest,test_ready,test_celery_ping}.py`, `backend/tests/unit/test_ready_shape.py` (optional, only if shape logic is non-trivial)
- Modify: `backend/app/main.py` (include router under `/api/v1`)

**Interfaces:**
- Consumes: `Settings`, `get_settings`, `ApiError`/envelope (Task 1).
- Produces: `worker.celery_app = Celery("app", broker=REDIS_URL, backend=None)` with `broker_connection_retry_on_startup=True`, `worker_prefetch_multiplier=1`, `task_acks_late=True`, `task_reject_on_worker_lost=True`, `broker_transport_options={"visibility_timeout": 14400}` (4h, my call per spec); task `ping() -> "pong"` named `app.ping`.
- Produces: `health.Check(BaseModel){ok: bool, detail: str | None}`, `health.ReadyResponse{status: Literal["ok","degraded"], checks: dict[str, Check]}`; sync functions `check_redis(url: str) -> Check`, `check_chroma(host: str, port: int) -> Check` (`chromadb.HttpClient(...).heartbeat()`), `check_storage(root: str) -> Check` (create dir, write and remove temp file), `check_worker() -> Check` (`celery_app.control.ping(timeout=1.0)` non-empty); routes `GET /api/v1/health` -> `{"status":"ok"}`, `GET /api/v1/ready` (checks run via `asyncio.to_thread`, each wrapped so one exception never hides another; 503 when any fails, same body shape; no caching).
- Integration `conftest.py` marks every test in the folder `integration` (`pytest_collection_modifyitems`) and builds URLs from `REDIS_URL`, `CHROMA_HOST`, `CHROMA_PORT` (localhost defaults).

- [ ] **Step 1: Write failing tests**
  - `test_ready.py::test_all_checks_ok_with_real_services` (AC4): 200, four checks `ok:true`.
  - `test_ready.py::test_wrong_chroma_host_gives_503_and_others_still_report` (AC5, proves checks are not constant): override settings with unreachable `CHROMA_HOST`; 503, `status=="degraded"`, `checks.chroma.ok is False` with non-empty `detail`, redis/storage still `ok:true`.
  - `test_ready.py::test_unreachable_dependencies_answer_in_bounded_time` (RF 4): closed-port Chroma and Redis URLs; elapsed `< 10s`, still 503 envelope-shaped body.
  - `test_ready.py::test_health_needs_no_dependencies`: `/health` 200 with broken Redis/Chroma settings.
  - `test_celery_ping.py::test_worker_replies_to_ping_and_ping_task_returns_pong`: `celery_app.control.ping(timeout=2.0)` non-empty; `ping.delay()` is not used (no backend), so assert `app.ping` is registered and `inspect().ping()` replies. Purpose: wiring T07 builds on.
- [ ] **Step 2:** Start Redis and Chroma locally (`docker run -d -p 6379:6379 redis:<tag>`, `docker run -d -p 8001:8000 chromadb/chroma:1.5.9`) and a worker (`uv run celery -A app.worker worker --loglevel=warning &`). Run `uv run pytest -m integration -v`. Expected: FAIL (routes missing).
- [ ] **Step 3:** Implement `health.py` and `worker.py`; include router in `main.py`. Redis/Chroma clients use short socket/connect timeouts (`socket_connect_timeout=1`, Chroma `settings` timeout or wrapper timeout) so RF 4 holds.
- [ ] **Step 4:** Run `uv run pytest -m integration -v` then `uv run pytest`. Expected: all PASS; default run still excludes integration.
- [ ] **Step 5: Commit** `feat(backend): health, ready, celery app`

**Review batch:** B1. Live: no.

---

### Task 3: Docker image, Compose stack, start.sh, env

**Files:**
- Create: `backend/Dockerfile`, `compose.yaml`, `start.sh` (chmod +x), `.env.example`, `.dockerignore`, `README.md` (stub: purpose, `./start.sh`, doc links)
- Modify: `.gitignore` (add `.env`, `*.pdf`, `examples/data/`, `data/`, `node_modules`, `.venv`, `__pycache__`, `.ruff_cache`, `.pytest_cache`, `.next`; keep existing entries)

**Interfaces:**
- Produces: compose services/ports per spec table (redis, chroma:1.5.9, api, worker, frontend); volumes `app_data` (`/data`), `chroma_data`, `hf_cache` (`HF_HOME=/hf_cache`); healthchecks interval 5s, retries 12, start_period set; `depends_on: condition: service_healthy` (api, worker -> redis, chroma; frontend -> api). api healthcheck hits `/api/v1/health` (not `/ready`); worker `celery -A app.worker inspect ping -d celery@$HOSTNAME`; Chroma probe command decided by S6 (initially python/bash `/dev/tcp` GET `/api/v2/heartbeat`; revisit in Task 9). `APP_ENV`, `RAG_TEST_STAGES`, `RAG_FAKE_AI` passed as `${VAR:-default}`.
- Produces: Dockerfile targets `api` (no `pdf` group) and `worker` (adds `poppler-utils tesseract-ocr libmagic1 libgl1 libglib2.0-0`, syncs `--group pdf`); uv copied `--from=ghcr.io/astral-sh/uv:<pinned>`, `UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy`, `uv sync --frozen --no-install-project` layer then `uv sync --locked`.
- `start.sh` behaviour exactly as spec: strict mode, `cd` to script dir, missing `docker`/`docker compose` names the tool and exits 1, copies `.env.example` to `.env` with a warning about empty `OPENAI_API_KEY`, `exec docker compose up --build "$@"`.

- [ ] **Step 1: Write the failing check** (shell, no pytest): `PATH=/usr/bin:/bin ./start.sh; echo $?` must print a message naming `docker` and exit 1 (AC2); `docker compose config -q` must pass; `git check-ignore .env examples/data x.pdf` lists all three.
- [ ] **Step 2:** Run them. Expected: FAIL (files missing).
- [ ] **Step 3:** Write the files above. Pick the Redis tag after checking Docker Hub and the uv image pin; record both for `docs/decisions.md` (Task 10). Frontend service is declared but its Dockerfile arrives in Task 4: until then run `docker compose up --build redis chroma api worker`.
- [ ] **Step 4:** Verify: `rm -f .env && docker compose up --build -d --wait redis chroma api worker`; `docker compose ps` shows four healthy; `curl -fsS localhost:8000/api/v1/ready` returns 200 four ok; `docker compose stop chroma` -> `/ready` 503 with `chroma.ok:false`; `docker compose start chroma` -> 200 again; same for redis (stop/start recovery evidence, AC5 and spec). `docker compose exec worker uv run pytest -m integration` passes using service names. `docker compose port chroma 8000` prints nothing (not published).
- [ ] **Step 5: Commit** `feat(infra): docker image, compose stack, start.sh`

**Review batch:** B2 (with Task 6). Live: no.

---

### Task 4: Frontend scaffold, image, and S10

**Files:**
- Create: `frontend/` via `create-next-app` (App Router, TypeScript, Tailwind 4, ESLint, npm), `frontend/Dockerfile` (standalone output, Node 24), `frontend/.dockerignore` only if the root one is insufficient
- Modify: `frontend/package.json` (pin `next@16.4.x`, `typescript@~5.9`, add `@tanstack/react-query`), `frontend/next.config.ts` (`output: "standalone"`)

**Interfaces:** Produces `npm run lint`, `npx tsc --noEmit`, `npm run build` green; image serves `/` on 3000 with a node `fetch` healthcheck; compose `frontend` service becomes buildable.

- [ ] **Step 1:** Failing gate: `cd frontend && npm ci && npm run lint && npx tsc --noEmit && npm run build` (fails: no frontend).
- [ ] **Step 2:** Scaffold; fix pins; keep the default page (T02 replaces it). No extra pages or tests.
- [ ] **Step 3:** Run the gate. Expected: PASS. Then `./start.sh` and `docker compose ps`: all five healthy (AC1). Open `http://localhost:3000`: no console errors.
- [ ] **Step 4 (S10, host and compose):** record in `docs/spike.md` S10: Node/Next/TS/Tailwind versions that built, lint/build outcome, whether the standalone image runs, and whether a `rewrites()` destination using `API_URL` is fixed at build time (test: build with `API_URL=http://a`, run with `API_URL=http://b`, observe where `/api/...` proxies). Real output only.
- [ ] **Step 5: Commit** `feat(frontend): next scaffold and image`

**Review batch:** B3 (with Task 5). Live: no.

---

### Task 5: Paper download script, checksum, SVG extraction (S11)

**Files:**
- Create: `examples/download_transformer_paper.py`, `examples/transformer-paper.sha256`, `examples/extract_spec_svg.py`, `docs/mockups/pipeline-original.svg`, `backend/tests/unit/test_download_script.py`

**Interfaces:**
- Produces (stdlib only): `download_transformer_paper.main(argv: list[str] | None = None) -> int` with `--out PATH`, `--url URL` (test hook, accepts `file://`); exit 0 ok, 1 checksum mismatch (file deleted), 2 network error; existing file with correct checksum is not re-downloaded; prints title, authors, source URLs, sha256; checksum read from `examples/transformer-paper.sha256` (path overridable via `--checksum-file`).
- `extract_spec_svg.py`: reads `RAG_STUDIO_SPEC.md`, writes the single ```svg fenced block under §19 byte-for-byte to `docs/mockups/pipeline-original.svg`.

- [ ] **Step 1: Write failing tests** (load the script with `importlib` from `examples/`)
  - `test_mismatch_deletes_file_and_exits_1`: `file://` source, wrong checksum -> returns 1, target absent.
  - `test_matching_checksum_keeps_file_and_second_run_skips_download` (exit 0, source removed between runs, still 0).
  - `test_empty_or_truncated_download_never_kept` (RF 5): zero-byte source -> exit 1, file absent.
  - `test_unreachable_url_exits_2`: `file:///nonexistent`.
- [ ] **Step 2:** Run `uv run pytest tests/unit/test_download_script.py`. Expected: FAIL.
- [ ] **Step 3:** Implement. Read the arXiv listing and choose the explicit `v<N>` URL (S11); download to a temp name and rename only after the checksum matches.
- [ ] **Step 4:** Run the tests (PASS). Manually: `python3 examples/download_transformer_paper.py` then `shasum -a 256 examples/data/attention-is-all-you-need.pdf` equals the stored value; write the real sha into `transformer-paper.sha256` on first run. Alter the checksum -> exit 1 and file gone (AC10). Run `extract_spec_svg.py`; `head -c 120` and open in a browser; `cmp` its text against the spec block (AC13). Record S11 (version, sha256, redistribution position: PDF not committed; arXiv license read from the listing) in `docs/spike.md`.
- [ ] **Step 5: Commit** `feat(examples): paper download script, checksum, mockup svg`

**Review batch:** B3. Live: no (network to arxiv.org only).

---

### Task 6: CI workflow

**Files:** Create `.github/workflows/ci.yml`.

**Interfaces:** Produces jobs `backend`, `frontend`, `compose-smoke` on `pull_request` and push to `main`; concurrency cancels superseded runs; every action pinned by commit SHA (look up current SHAs); no secrets; no live tests.
- `backend`: setup-uv, `uv sync --frozen`; services `redis` and `chromadb/chroma:1.5.9` (same tags as compose); `ruff check`, `ruff format --check`, `uv run pytest`; start `uv run celery -A app.worker worker --loglevel=warning &` then wait for ping; `uv run pytest -m integration` with `REDIS_URL`/`CHROMA_*` pointing at the service containers.
- `frontend`: Node 24, `npm ci`, lint, `tsc --noEmit`, build.
- `compose-smoke`: `cp .env.example .env`, `docker compose up -d --build --wait`, `curl -fsS localhost:8000/api/v1/ready`, `docker compose ps`, `docker compose logs` on failure, `down -v` always. GHA cache for image build optional (my call: skip unless build exceeds ~10 min).

- [ ] **Step 1:** Failing check: `actionlint .github/workflows/ci.yml` (install via brew if absent) or YAML parse; fails with no file.
- [ ] **Step 2:** Write the workflow. Step 3: `actionlint` passes; `grep -E 'uses: .*@[^0-9a-f]'` finds no unpinned action (each `uses:` has a 40-hex SHA).
- [ ] **Step 4:** Reproduce each job's commands locally in order and confirm they pass. A real PR run is evidence if a remote exists; otherwise state "not run on GitHub" in the evidence.
- [ ] **Step 5: Commit** `ci: backend, frontend, compose smoke`

**Review batch:** B2. Live: no.

---

### Task 7: Spike harness and S1, S2, S4 (partition, formulas, coordinates)

**Files:** Create `backend/spikes/{common,s01_partition,s02_formulas,s04_coords}.py`, `docs/spike-assets/` (crops), `docs/spike.md` (S1, S2, S4 sections).

**Interfaces:**
- Produces `common.paper_path() -> Path` (`examples/data/attention-is-all-you-need.pdf`, exits with a message if missing), `common.measure() -> contextmanager` yielding wall seconds and peak RSS (`resource.getrusage`; note macOS bytes vs Linux KiB), `common.machine_line() -> dict` (CPU, RAM, Docker VM size), `common.write_result(sid: str, data: dict) -> None` (prints one JSON block, saves `examples/data/spike-results/<sid>.json`), `common.cached_partition() -> list[Element]` (partition JSON cache in `examples/data/`, built by S1).
- Not unit tested (spec); evidence is spike.md.

- [ ] **Step 1:** Ensure the paper is present (Task 5) and the worker image is built (Task 3).
- [ ] **Step 2: S1** `s01_partition.py` runs `partition_pdf(strategy="hi_res", infer_table_structure=True, extract_image_block_types=["Image","Table"], extract_image_block_to_payload=False, extract_image_block_output_dir=..., languages=["eng"])` inside the worker image. Measure and record: wall time and peak RSS (cold run including model download and a warm run); element counts by category; model download size, time, and the HF repo(s) actually fetched (inspect `/hf_cache`); whether `import cv2` works with only the installed `libgl1`; `PDF_RENDER_DPI` effect (run at two values; counts and time). Caches the partition JSON for S2-S4.
- [ ] **Step 3: S2** `s02_formulas.py`: try `extract_image_block_types=["Image","Table","Formula"]` (accepted or rejected, with the error text); list which of the paper's equations (attention formula, both positional-encoding formulas, FFN formula, multi-head formulas) arrive as `Formula`, as `NarrativeText`, or are missed (ground truth: author reads the PDF pages and lists them in spike.md); implement and run a deterministic heuristic (math-symbol density, short line plus `(n)` equation number, layout gap) and record TP/FP/FN counts with the note that n is small.
- [ ] **Step 4: S4** `s04_coords.py`: confirm `coordinates.system` is `PixelSpace` with `layout_width/layout_height`; convert with `x_pt = x_px * page_width_pt / layout_width` (same for y); crop via `pymupdf.Page.get_pixmap(clip=Rect, dpi=...)`; save crops of Figure 1, Figure 2 and one equation to `docs/spike-assets/` (small PNGs; if redistribution is unconfirmed, add that folder's PNGs to `.gitignore` and describe them); generate a synthetic rotated-page and non-zero-CropBox PDF with PyMuPDF, record whether `rotation_matrix`/`derotation_matrix` is needed; confirm top-left origin on the unrotated page by test, not by recollection. Look at the crops (Read the PNGs) to verify they show the intended content.
- [ ] **Step 5:** Paste each script's real output into `docs/spike.md` as: command, machine, summary, verdict (`confirmed|changed|blocked`). Verify: every number in the section appears in a saved result JSON. Commit `spike: S1 S2 S4 partition, formulas, coordinates`.

**Review batch:** B4 (with Task 8). Live: no (slow: hi_res models; needs network for model download).

---

### Task 8: S3 chunker comparison

**Files:** Create `backend/spikes/s03_chunkers.py`; extend `docs/spike.md` (S3).

**Interfaces:** Consumes `common.cached_partition()`. Produces in the script a ~30-line `chunk_by_element_count(elements, n: int, overlap: int) -> list[list[Element]]` (tables/images atomic, overlap counted in elements), shaped for T09 to adopt (not imported by `app/`).

- [ ] **Step 1:** Run each strategy on the S1 partition and record, per strategy, chunk count, min/median/max size (chars and tokens), whether tables stay atomic, whether `orig_elements` are recoverable with coordinates, and whether any visual-only element is dropped: (a) `chunk_by_title(max_characters=4000, new_after_n_chars=3000, overlap=0, combine_text_under_n_chars=?, multipage_sections=True)` with the spec §3 params (verify the param mapping of "4000/3000/0/True/True" against the pinned docs and write the exact kwargs used); (b) `chunk_elements` basic; (c) Unstructured token mode (`max_tokens`, `new_after_n_tokens`, `tokenizer="cl100k_base"` and `"o200k_base"`): determine the unit of `overlap` by reading the installed source and by a test with a known overlap value, and write both; (d) `RecursiveCharacterTextSplitter` by characters and `from_tiktoken_encoder`, checking `add_start_index` accuracy by slicing the source text at each reported index; (e) `chunk_by_element_count`.
- [ ] **Step 2:** Write a table in spike.md (strategy x metrics) and a conclusion column: native API vs needs explicit code, with real numbers and the command. Verify each metric appears in the saved JSON (`write_result("s03", ...)`).
- [ ] **Step 3: Commit** `spike: S3 chunker comparison`

**Review batch:** B4. Live: no (slow).

---

### Task 9: S6 Chroma, S7 SQLite WAL, S8 Celery

**Files:** Create `backend/spikes/{s06_chroma,s07_sqlite_wal,s08_celery}.py`; extend `docs/spike.md`; possibly modify the Chroma healthcheck in `compose.yaml`.

**Interfaces:** Spike scripts only; they run in the worker image against compose services. The only product change allowed is the Chroma healthcheck (per S6) and the `visibility_timeout` note.

- [ ] **Step 1: S6** Against compose `chroma` with `chromadb.HttpClient` and fixed-seed random vectors (no OpenAI): `create_collection(name, configuration={"hnsw":{"space":"cosine"}}, embedding_function=None)` and read back `collection.configuration`; `upsert`; `query(include=["documents","metadatas","distances"])`; verify distance = 1 - cosine similarity by hand calculation (print both); metadata types (arrays, `None`, empty arrays accepted or rejected); `$and` filters; `get_max_batch_size()`; dimension-mismatch error text; `docker compose restart chroma` then data still present; `docker manifest inspect chromadb/chroma:1.5.9`; whether `curl` exists in the image (`docker compose exec chroma sh -c 'command -v curl'`) and the heartbeat probe that works, then fix the compose healthcheck to it. D22 via `langchain_chroma.Chroma(client=..., collection_name=..., embedding_function=...)`: how cosine is set in the pinned version (`collection_configuration` or `collection_metadata`) and the readback proving it; `add_documents(ids=)` re-upsert; score meaning of `similarity_search_with_score`; `get(include=["embeddings", ...])`; and whether `CacheBackedEmbeddings` stops `add_documents` from re-embedding (count calls with a counting `Embeddings` subclass; if it re-embeds, record the ~10-line fallback).
- [ ] **Step 2: S7** Two OS processes (API-like, worker-like) writing one WAL file: `busy_timeout` 5000 and 30000, short vs long transactions, N writers (2, 4, 8); record counts of `database is locked`, throughput, on the compose volume and, as a host leg, on a macOS bind mount (state which leg ran where). Recommend `timeout`/`busy_timeout`, retry bounds, and worker write concurrency for T03.
- [ ] **Step 3: S8** Confirm the locked `redis` py version works with Celery 5.7 and the resolved kombu (import, ping, round trip); kill the worker child mid-task (`SIGKILL` the pool process of a long task) with `acks_late` + `reject_on_worker_lost` and confirm the task is redelivered and completes once; record the Redis tag chosen and its Docker Hub verification.
- [ ] **Step 4:** Record all three in `docs/spike.md` (command, real output summary, machine, verdict). Re-run `docker compose up --wait` after any healthcheck change. Commit `spike: S6 S7 S8 chroma, sqlite wal, celery`.

**Review batch:** B5. Live: no (no OpenAI key; needs the compose stack).

---

### Task 10: S5 live check, S9, and the project docs

**Files:** Create `backend/spikes/s05_structured_vision.py`, `AGENTS.md`, `docs/decisions.md`, `docs/limitations.md`; modify `CLAUDE.md`, `docs/spike.md`, `README.md`, `.env.example` (model ids).

**Interfaces:** Produces `AGENTS.md` per spec outline sections 1-9; `CLAUDE.md` keeps its existing graphify section and gains `@AGENTS.md`.

- [ ] **Step 1: S5 script (Live: needs OPENAI_API_KEY).** Pick the chat model from OpenAI's current models docs (vision + structured outputs), record the id and source URL; set `OPENAI_CHAT_MODEL` in `.env.example`. One call: `ChatOpenAI(model=..., timeout=..., max_retries=...).with_structured_output(Schema, method="json_schema", include_raw=True, strict=True)` with a `HumanMessage` of a text block plus an `image_url` data-URI block (Figure 2 crop from Task 7). Record: model exists and accepts image + structured output; whether `temperature` is accepted; `raw.usage_metadata` fields; optional-field behaviour under `strict=True`; refusal handling (`ModelRefusalError` or `parsing_error`); `tiktoken.encoding_for_model(<id>)` result or the `KeyError` and `get_encoding("o200k_base")` fallback. The script reads the key only from env and never prints it.
- [ ] **Step 2:** Run `docker compose run --rm -e OPENAI_API_KEY worker python -m spikes.s05_structured_vision` only if the key is present. If absent, write in spike.md S5: `Blocked: waits on owner to add OPENAI_API_KEY to .env`, with that exact command as the rerun line, no numbers; list it on the board card. Never simulate.
- [ ] **Step 3: S9** in spike.md: PyMuPDF AGPL-3.0 / commercial dual licence, section 13 network clause, implication for repo licence, `pypdfium2` named as fallback (unresearched), no licence chosen. Cite the licence source URLs actually read.
- [ ] **Step 4:** Write `docs/decisions.md` (D22 cosine setting from S6, Redis tag, Node/TS pins, `visibility_timeout` 4h, api/worker image split, model-download strategy and `hf_cache`, `-m "not integration"` default, env-driven model ids, spike results that changed a plan) and `docs/limitations.md` (hi_res cost from S1, formula detection limits from S2, PyMuPDF licensing). Turn every T01-owned UNVERIFIED item in `docs/research/*.md` into confirmed/changed/blocked in spike.md (list them by id).
- [ ] **Step 5:** Write `AGENTS.md` (outline in spec: purpose and doc map; working commands; backend rules; frontend rules; the 16 invariants verbatim from `docs/tickets/README.md`; testing rules; definition of done; never-list including secrets, fabricated results, committing PDFs/`.env`, `graphify claude install`; where decisions and limitations go) and add `@AGENTS.md` to `CLAUDE.md` without removing graphify content. Run every command listed in AGENTS.md once and fix any that fail.
- [ ] **Step 6:** Final gate: run the ticket's "Verification steps" block end to end and attach the output; run `git check-ignore .env examples/data`; `grep -rn "sk-" . --include=* -I` finds no real key. Commit `docs: spike results, decisions, limitations, AGENTS.md`.

**Review batch:** B6. Live: S5 needs OPENAI_API_KEY (Blocked otherwise).

---

## Review batches

- **B1:** Tasks 1, 2 (backend app: config, errors, health, Celery; tests share fixtures).
- **B2:** Tasks 3, 6 (Docker/Compose/start.sh and CI; CI mirrors compose tags).
- **B3:** Tasks 4, 5 (frontend scaffold and paper/SVG scripts; both small and independent of the backend).
- **B4:** Tasks 7, 8 (partition and chunker spikes sharing `common.py` and the cached partition).
- **B5:** Task 9 (S6-S8 against the live stack; standalone, large).
- **B6:** Task 10 (S5, S9, docs; standalone, depends on all results).

## Self-review notes

- Spec coverage: AC1-3 T3/T4; AC4-7 T1/T2/T3; AC8 T1; AC9 T4; AC10 T5; AC11-12 T7-T10; AC13 T5; AC14 T10; AC15 T6. S1-S4 T7/T8, S5 T10, S6-S8 T9, S9 T10, S10 T4, S11 T5.
- Not planned as an automated task: stop/start recovery of chroma and redis (manual evidence in Task 3 step 4, per spec). PR-run evidence for CI depends on a remote existing. The spec says "~30-line element-count function" is spike-local, so it is not promoted to `app/`.
