# T01 Foundation and Technical Spike: design

Date 2026-11-29. Ticket: `docs/tickets/T01-foundation-technical-spike.md` (its ACs and pins are the contract; this doc decides structure). Spec V3, plan decisions D2, D7, D9, D11, D18, D22. Autonomous run: every choice below is "my call" and open to owner correction.

## Intent and why
Every later ticket (T02-T20) needs a green toolchain, a one-command stack and measured facts about the risky libraries. The card says "Qdrant"; the vector store is Chroma via `langchain_chroma` (D2, D22). T01 builds a runnable skeleton with no features, then measures the assumptions on the real "Attention Is All You Need" paper so later tickets plan from evidence, not research notes.

## Goals
- `./start.sh` brings up api, worker, redis, chroma, frontend, all healthy, from a clean checkout.
- Lint, format, tests and builds green locally and in CI.
- `docs/spike.md` answers S1-S11 with measured numbers, a command and a verdict each.
- `AGENTS.md` lets a fresh agent start any later ticket; `CLAUDE.md` points to it.

## Non-goals
SQLite/Alembic (T03), design system and Playwright (T02), upload limits (T04), pipeline runner and Celery task bodies (T07), production partition/chunk/summarize/index code (T08-T11), license choice (T20).

## Anti-goals (a failure even if it runs)
- Spike code promoted to `app/`, or any spike number estimated, copied from research or simulated (no key means Blocked, D11).
- Abstractions "for later": factories, managers, base classes, a settings class hierarchy.
- Committing the paper PDF, `.env`, or full-page crops without a redistribution decision.
- A health check that is a constant (tests must prove each check can fail).

## Constraints
Python 3.12 only (`>=3.12,<3.13`); Node 24 LTS, `next@16.4.x`, `typescript@~5.9`; `chromadb` client = server = 1.5.9; no secrets in images, logs or responses; Chroma and Redis not published on the host; `/ready` never calls OpenAI; functions first, classes only for schemas, settings, stateful clients; unit and integration tests in separate folders, each test with a stated purpose. Versions in the research notes are re-verified on PyPI/npm/Docker Hub before pinning; lockfiles are the pin.

## Approaches considered
- A. Spike first on the host, skeleton after. Fast to write, but results come from a host Python, not the worker image, so the `libgl1`, model-download and RSS answers (S1) would not describe what ships. Rejected.
- B. Skeleton first, spike runs inside the worker image via compose. Slower start, but S1, S6, S7, S8 measure the real deployment (shared volume, internal network, Chroma container). Spike scripts live in the backend package tree so they reuse the pinned lockfile.
- C. Two tickets' worth of work in parallel (skeleton and spike on separate branches). Merge cost and lockfile conflicts for no gain on a solo board.
- **my call: B** (skeleton, then spike) because the whole stack is Docker (D7) and the findings are only trustworthy where the code will run. Host-only items (S9 license, S10 frontend, S11 paper, S7's macOS bind-mount leg) are noted as such.

## Decided parts

### Repo tree (created files only; no empty dirs)
```
AGENTS.md  CLAUDE.md  README.md(stub: purpose, ./start.sh, link to docs)  start.sh
compose.yaml  .env.example  .gitignore  .dockerignore  .python-version
.github/workflows/ci.yml
backend/
  pyproject.toml  uv.lock  Dockerfile
  app/main.py config.py worker.py logging.py errors.py
  app/api/health.py            # /health, /ready, router wiring
  spikes/ s01_partition.py s02_formulas.py s03_chunkers.py s04_coords.py
          s05_structured_vision.py s06_chroma.py s07_sqlite_wal.py s08_celery.py
          common.py (paper path, timing/RSS helper, results writer)
  tests/unit/ test_errors.py test_config.py test_markers.py test_download_script.py
  tests/integration/ conftest.py test_ready.py test_celery_ping.py
  tests/conftest.py            # live/slow skip logic
frontend/                      # create-next-app output (App Router, TS, Tailwind 4), Dockerfile, no extra pages
examples/ download_transformer_paper.py  transformer-paper.sha256
docs/ spike.md decisions.md limitations.md mockups/pipeline-original.svg spike-assets/
```
`app/logging.py` and `app/errors.py` are two small modules (JSON formatter + redaction filter; envelope handlers + correlation middleware). `app/api/` holds one router file until T03+ add more. Spike scripts are not imported by `app/`.

### Dependencies (my call)
`pyproject.toml` has base deps (fastapi, uvicorn, pydantic, pydantic-settings, celery[redis], redis, chromadb, langchain-chroma, langchain-openai, langchain-core, tiktoken) and a `pdf` group (`unstructured[pdf]`, `pymupdf`, `langchain-text-splitters`) plus `dev` (pytest, ruff, httpx). The `api` image syncs without `pdf`; the `worker` image syncs with it. Why: keeps the api image slim as the ticket requires, one lockfile. Spike scripts run in the worker image, so the group is on for them.

### Compose services and startup order
Named volumes: `app_data` (`/data`, api+worker), `chroma_data` (`/data` in chroma), `hf_cache` (worker, `HF_HOME=/hf_cache`). One default network; only `api:8000` and `frontend:3000` publish host ports.

| service | image / target | healthcheck (interval 5s, retries 12, start_period set) | depends_on (service_healthy) |
|---|---|---|---|
| redis | `redis:<tag verified on Docker Hub>` | `redis-cli ping` | none |
| chroma | `chromadb/chroma:1.5.9` | probe `GET /api/v2/heartbeat` with python or bash `/dev/tcp` if no curl (S6 decides) | none |
| api | Dockerfile target `api` | python urllib GET `/api/v1/health` | redis, chroma |
| worker | target `worker` | `celery -A app.worker inspect ping -d celery@$HOSTNAME` | redis, chroma |
| frontend | `frontend/Dockerfile` (standalone) | node `fetch` to `/` | api |

Order: redis and chroma, then api and worker in parallel, then frontend. Healthchecks never trigger model downloads (hi_res runs only in spike scripts and later tasks). The api healthcheck hits `/health` (liveness), not `/ready`, so a stopped chroma does not restart-loop the api. `APP_ENV`, `RAG_TEST_STAGES`, `RAG_FAKE_AI` pass to api and worker as `${VAR:-default}`. `.env` is read by compose; `OPENAI_API_KEY` empty by default.

### start.sh
`set -euo pipefail`; `cd` to the script dir; check `docker` and `docker compose version`, else print which tool is missing and exit 1; if `.env` is missing copy `.env.example` and warn that `OPENAI_API_KEY` is empty (live AI disabled, stack still starts); `exec docker compose up --build "$@"`. Nothing else (no health polling; `docker compose up --wait` is the documented variant for scripts and CI).

### Backend behaviour
Contracts exactly as ticket (health, ready body and 503, error envelope, 422 `details` list, `X-Correlation-ID`). Settings in one `pydantic-settings` class with `SecretStr` for the key; startup logs a config summary that omits the key; log filter redacts `sk-` patterns. `ready` runs the four checks independently (redis ping, `chromadb.HttpClient.heartbeat()`, temp write in `STORAGE_ROOT`, `celery.control.ping(timeout=1.0)`), each wrapped so one failure never hides another. Checks run via `asyncio.to_thread`. Celery config per ticket; `visibility_timeout` 4h (my call: above any single run; T07 tunes; recorded in decisions.md).

### CI (`.github/workflows/ci.yml`, actions pinned by SHA, no secrets, no live tests)
1. `backend`: setup-uv, `uv sync --frozen`, `ruff check`, `ruff format --check`, `pytest` (unit only plus integration with `redis` and chroma as service containers).
2. `frontend`: Node 24, `npm ci`, `npm run lint`, `npx tsc --noEmit`, `npm run build`.
3. `compose-smoke`: copy `.env.example` to `.env`, `docker compose up -d --build --wait`, `curl -fsS localhost:8000/api/v1/ready`, `docker compose ps`, dump logs on failure, `down -v`.
Triggers: pull_request and push to main. Concurrency group cancels superseded runs. Slow image build cached with the GHA cache (my call, optional if it complicates).

### Spike structure (`backend/spikes/`, findings in `docs/spike.md`)
Run: `docker compose run --rm worker python -m spikes.sNN_xxx` (compose mounts `backend/spikes`, `examples/data` and `docs/spike-assets` into worker via a `docker-compose.spike` override only if needed; otherwise bind-mount in the run command). Each script prints one JSON result block and a machine line (CPU, RAM, Docker Desktop VM size); the builder pastes real output into `docs/spike.md` as: command, summary, verdict (`confirmed|changed|blocked`). Common helper only for timing/peak RSS (`resource.getrusage`) and paper path.

| id | measures on the real paper | marker |
|---|---|---|
| S1 | hi_res partition: wall time, peak RSS, element counts by category, model download size/time and HF repo, `import cv2` in worker image, `PDF_RENDER_DPI` effect | slow |
| S2 | `Formula` accepted by `extract_image_block_types`; which paper equations land as Formula / NarrativeText / missed; heuristic precision and recall as counts (n small, say so) | slow |
| S3 | five chunkers on the S1 partition: counts, min/median/max, tables atomic, `orig_elements` and coordinates, dropped visuals; token-mode overlap unit from source plus test; `add_start_index` accuracy; ~30-line element-count function | slow |
| S4 | `PixelSpace` check, px-to-pt conversion, crops of Fig 1, Fig 2, one equation saved under `docs/spike-assets/`; synthetic rotated and CropBox PDF; derotation need | slow |
| S5 | one `ChatOpenAI` structured-output call with text plus image block: model id, image + `json_schema strict`, `temperature`, `usage_metadata`, optional fields, refusal handling, `tiktoken` fallback | live |
| S6 | Chroma over HTTP and via `langchain_chroma` (everything in the ticket list), restart persistence, manifest, curl in image | integration-style, no key |
| S7 | two-process WAL contention at busy_timeout 5000/30000, short vs long transactions, on compose volume; macOS bind-mount leg run on host | no key |
| S8 | `redis` py x Celery 5.7 x kombu; kill worker child, confirm redelivery; Redis tag | no key |
| S9 | PyMuPDF AGPL and section 13 note, `pypdfium2` fallback named, no license chosen | doc only |
| S10 | frontend build/lint, standalone image runs, `rewrites()` build-time check | host + compose |
| S11 | arXiv version, sha256, redistribution position | doc only |

`live` = S5 only (needs `OPENAI_API_KEY`). `slow` = S1-S4 (hi_res models). Without a key S5 is recorded as "Blocked: waits on owner to add `OPENAI_API_KEY` to `.env`", with the exact command to rerun; no stubbed numbers, and the board card lists it. `pytest -m live` in T01 collects only a tiny key-presence test that skips with a reason; S5 itself is a script, not a pytest test. S1-S4 share one cached partition JSON under the gitignored `examples/data/` so S2-S4 do not re-run hi_res. Spike evidence is not unit tested.

### Test layout and purposes
- `tests/unit/` (no network, temp files only): `test_errors.py` protects the envelope and 422 `details` shape every client parses; `test_config.py` protects invariant 15 (key absent from repr and logs); `test_markers.py` proves `live`/`slow` are registered and deselected by default; `test_download_script.py` protects delete-on-mismatch with a `file://` URL.
- `tests/integration/` (real Redis and Chroma, compose or CI services): `test_ready.py` proves checks are real (wrong Chroma host gives 503, others still report); `test_celery_ping.py` proves broker/worker wiring T07 depends on. Stop/start recovery of chroma and redis is a manual verification step recorded in the ticket evidence, not a CI test.
- `pyproject` pytest config: `addopts = -m "not live and not slow"`, `testpaths = tests`, strict markers.

### AGENTS.md outline
1 Project purpose and doc map (spec, plan, tickets README, research, decisions, limitations). 2 Commands that work (start, stack down, backend lint/format/test, frontend checks, spike run, download paper). 3 Backend rules (spec working instructions plus tickets README: functions first, no factories/managers, comments only for non-obvious decisions, sync/async boundaries, CPU work in worker). 4 Frontend rules. 5 The 16 invariants. 6 Testing rules (unit vs integration, purpose per test, markers, Playwright later). 7 Definition of done. 8 Never: secrets, fabricated results, committing PDFs/`.env`, `graphify claude install`. 9 Where to record decisions and limitations. Every command in it is run once to prove it works. `CLAUDE.md` keeps its graphify section and adds `@AGENTS.md`.

### Other deliverables (as ticket)
`.gitignore` adds `.env`, `*.pdf`, `examples/data/`, `data/`, `node_modules`, `.venv`, `__pycache__`, `.ruff_cache`, `.pytest_cache`, `.next`, `.DS_Store` (keeps existing entries). `.dockerignore` excludes the same plus `.git`. `pipeline-original.svg` is extracted by a one-off script from spec §19's decoded block, not retyped. `docs/decisions.md` and `limitations.md` start with the T01 entries named in the ticket's DoD.

## Left to the builder
Exact Redis tag and `uv` image pin; Chroma healthcheck command (depends on S6); whether a spike compose override is needed or `docker compose run -v` suffices; the heuristic in S2; the wording of the `ready` detail strings; ruff rule set (default plus `I`, `B`, `UP`); GHA SHAs; build cache choices; whether `/ready` caches nothing (it must not).

## Acceptance checks
The ticket's AC 1-15 apply verbatim. Mapping: AC1-2 start.sh and compose; AC3-7 backend contracts plus `test_errors`, `test_config`, `test_ready`; AC8 test layout and markers; AC9 frontend; AC10 download script; AC11-12 spike.md and assets; AC13 svg; AC14 AGENTS.md/CLAUDE.md; AC15 CI. Run the ticket's "Verification steps" block as the final gate and attach output as evidence.

## Builder check: settled calls

- my call: `backend/tests/integration/conftest.py` marks every test there `integration`. The default `addopts` is `-m "not live and not slow and not integration"`, so plain `uv run pytest` runs unit tests only and needs no stack (AC8). Integration tests run with `uv run pytest -m integration`. Why: it keeps the owner's unit/integration split explicit and never hides a failure behind an auto-skip.
- my call: integration tests read hosts from env (`REDIS_URL`, `CHROMA_HOST`, `CHROMA_PORT`, defaulting to localhost). In compose, `docker compose exec worker uv run pytest -m integration` uses the service names from `.env`. Why: one test suite, no per-environment code.
- my call: the CI `backend` job starts a Celery worker in the background (`uv run celery -A app.worker worker --loglevel=warning &`) before `pytest -m integration`, with redis and chroma as service containers. So `test_celery_ping.py` and the all-ok `test_ready.py` run for real in CI. Why: it tests the real ping, not a mock, and needs no compose in CI.
- my call: model IDs come from env vars `OPENAI_CHAT_MODEL` and `OPENAI_EMBEDDING_MODEL` in `.env.example`. The spike S5 picks the chat model from OpenAI's current models docs (vision + structured outputs) and records the ID and source URL in docs/spike.md. `text-embedding-3-small` is the embedding default (spec §1). Why: T06 later moves these into UI config; until then env is the simplest honest source.
