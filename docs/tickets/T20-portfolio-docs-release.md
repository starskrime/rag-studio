# T20 — Portfolio documentation, reproducible demo and release

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T19 (verified system, live smoke artifacts)

## Objective
Turn the verified system into a portfolio-grade, honest GitHub project: a README that explains and demonstrates it, diagrams, a complete docs set, real screenshots, a recorded prompt-to-evaluation demo, measured results with config hashes, a license chosen after the PyMuPDF AGPL review, a clean-clone install check, and a `v1.0.0` tag and release. Every claim maps to something implemented and tested; every number comes from a real run.

## Context
- Spec §14 (README contents: purpose, screenshots/demo, quick start, architecture, ingestion/retrieval diagrams, conditional summarization rationale, source lineage, configuration, prompt versioning, experiment workflow, sample paper, evaluation results, trade-offs, limitations, license/attribution; `.env.example`, pins, migrations, volumes, health checks, CI; model download time and OpenAI costs; license review; publish only measured results and completed features), §20 final delivery (recorded prompt-to-evaluation demo, actual screenshots, experiment reproduction steps, configuration schema, SQLite trade-offs), §12.7 (portfolio release), §0 and §15 (no fabricated results, no unimplemented claims, design principles), §1 (single-user, no multi-tenant claims, auth before public deploy), §9 (content is sent to OpenAI), §10 (paper attribution, redistribution check).
- Plan D7 (`start.sh`), D11 (live evidence opt-in), D12 (release without remote is Blocked), D13 (approval gates).

## Scope
- `README.md`, `docs/architecture.md` (three mermaid diagrams), `docs/decisions.md` and `docs/limitations.md` (finalise; T01 created them), `docs/api.md` plus generated `docs/openapi.json`, `docs/configuration.md` (generated from the T06 schema), `docs/sqlite.md` or an `docs/architecture.md` section on SQLite trade-offs, `docs/experiments-howto.md` (reproduction steps), `docs/results.md`.
- Screenshots and demo video captured by Playwright from the running stack with real data; assets under `docs/screenshots/` and `docs/demo/`.
- `LICENSE`, `THIRD_PARTY_NOTICES.md`, paper attribution.
- Clean-clone install verification and measured install/first-run numbers.
- Release preparation: version, changelog entry, annotated tag `v1.0.0`, GitHub release notes, through the project's OpenKanban ship flow.
- Small scripts only: `backend/scripts/export_openapi.py`, `backend/scripts/export_config_doc.py`, `scripts/readme_results.py`, `scripts/clean_clone_check.sh`.

## Out of scope
- New features and bug fixes beyond doc-blocking defects (route to the owning ticket T01–T19; record in limitations if deferred). Test hardening, backup scripts, a11y fixes (T19). Post-MVP backlog items of spec §13: listed as not built, never described as available.
- Creating the owner's GitHub repository or remote (owner action, D12). Choosing a different PDF library: a switch away from PyMuPDF is a new decision for the owner, not part of this ticket.

## Dependencies
T19 (green suites, `docs/test-matrix.md`, `docs/operations.md`, `evaluations/results/live-smoke-*`), T01 (`docs/spike.md` license review, download script, `start.sh`), T06 (config schema), T18 (`docs/evaluation.md`, export format), every earlier ticket's UI for screenshots. Measured results, the demo recording and real screenshots of ingested data need the live smoke output and an `OPENAI_API_KEY`; without them those items go to Blocked: waits on owner to add the key to `.env` (D11), and the README states "results pending" rather than filling placeholders. The GitHub release needs a configured remote; without one that step is Blocked: waits on owner to add a remote (D12).

## Technical implementation guidance

### Libraries & native APIs
- Mermaid fenced blocks (GitHub renders them natively). Validate syntax with `@mermaid-js/mermaid-cli` (`mmdc`): version and invocation are not in the research notes, verify before use.
- FastAPI: `app.openapi()` for the OpenAPI export; Pydantic v2 `Model.model_json_schema()` for the configuration schema document.
- Playwright: `recordVideo: { dir, size }` context option and `page.screenshot({ path, fullPage })`, run from a dedicated project `docs-capture` that is excluded from the default test run.
- License tooling: `uv pip list`/lock metadata and `npx license-checker` (or equivalent) for the notices file; verify the tool and flags before relying on them.

### Constraints
- Docs describe only what exists. Each feature sentence in the README links to a screenshot, a doc section, or a test; a claims audit table in the PR lists each README claim with its evidence.
- No fabricated or rounded-up numbers. Results come from committed real exports and are inserted by `scripts/readme_results.py` (reads the T19/T18 JSON, refuses files whose model ids start with `fake` or whose provider is not OpenAI), not typed by hand. Include config hashes, dataset hash, sample sizes (n and denominators), date, model ids, and limitations next to every table. No "wins", "outperforms" or significance language; state the tested conditions.
- State plainly: single-user local deployment, no authentication (add before any public writable deployment), document content is sent to OpenAI, public/synthetic samples only, PyMuPDF licensing, SQLite single-writer limits, Chroma has no auth on the internal network.
- Do not commit the arXiv PDF unless redistribution rights are confirmed in Research first; otherwise the README points to `examples/download_transformer_paper.py` (T01) with checksum. Never commit `.env`, keys or private documents.

### Data contracts
README outline (in order): title and one-sentence purpose; demo video and 4–6 screenshots; quick start (`cp .env.example .env`, set `OPENAI_API_KEY`, `./start.sh`, URLs, health check); what it does (feature list with evidence links); architecture (diagram 1: spec §2 flow adapted to what shipped); ingestion pipeline (diagram 2: nine stages with conditional summarization branch); retrieval and chat (diagram 3: rewrite, filtered search, original resolution, generation, citation verification); why conditional summarization; source lineage (anchors, snapshots, hashes); configuration and prompt versioning; experiment workflow (steps with UI paths, link to reproduction doc); sample paper and attribution; evaluation results (generated table); costs and timings (measured first-build time, model download time, image sizes, per-run OpenAI cost from the live smoke, or "unavailable"); trade-offs (SQLite, Chroma, single vector per chunk, Celery/Redis); limitations; testing and CI; license and third-party notices.
`docs/api.md`: route table by area, SSE event catalogue (pipeline, chat, experiment events with `id`/replay), error envelope, idempotency headers, 202 semantics, curl examples. `docs/configuration.md`: every config group, field, type, default, unit, range and effect (generated; CI check that regenerating yields no diff).
`docs/results.md`: per run: date, git revision, model ids, dataset version hash, ingestion/retrieval/generation/judge config hashes, per-variant metric tables with denominators, the diagnostic baseline labelled as such if run, and a limitations paragraph (sample size, single paper, hosted-model nondeterminism, judge bias).

### Persistence
Assets: `docs/screenshots/*.png` (capture at 1440×900; at least Overview, Pipeline Explorer, Chunk Inspector, Vector Explorer, Chat with citation open, Prompt Studio diff, experiment results, mobile 390 view), `docs/demo/prompt-to-evaluation.webm` (target under 10 MB; if larger, attach to the release and link) showing: create prompt version B → launch matrix → ready variants → build experiment → run → results comparison → open a citation. Capture scripts live in `frontend/e2e/docs-capture.spec.ts` and are deterministic against the seeded data.

### Configuration options
None added. The README documents `.env.example` keys one by one (purpose, default, required or optional) and where UI-editable settings live.

### Edge cases
Recorded demo must use real ingestion output (no mocks): if no key, mark the demo and results Blocked, do not substitute fake-provider footage. A screenshot with a secret or personal path visible must be re-taken (mask `.env` values, blur absolute home paths). Mermaid diagrams that GitHub fails to render. Docs links broken after file moves. Release notes listing features not in tests. Dirty working tree or untracked large files at tag time. Version strings in `pyproject.toml`, `package.json` and the API `/health` disagree.

### Research first
- PyMuPDF licensing: re-read the current licence page and T01's `docs/spike.md`. Options: (a) release the repository under AGPL-3.0, compatible with PyMuPDF's AGPL option; (b) obtain an Artifex commercial licence; (c) replace PyMuPDF with a permissively licensed renderer (`pypdfium2` was named in research and is UNVERIFIED). Recommend (a) unless the owner decides otherwise, record the decision and reasoning in `docs/decisions.md`, and put the choice at the OpenKanban review gate for the owner to confirm before tagging. Check every other direct dependency licence for compatibility (research lists Apache-2.0 for unstructured, ChromaDB, Playwright; MIT for the frontend libraries; verify the rest).
- Redistribution rights of arXiv 1706.03762 (read arXiv's license for that paper); decide whether to commit the PDF (default: do not).
- Read the installed OpenKanban instructions for the ship flow and evidence commands; do not invent commands. Find how a tag and release are produced and what the approval gate requires.
- Measure first-build time, model download time and image sizes on a stated reference machine (research: image size and first-run download are unmeasured), and record the machine in the README.
- Verify the `mmdc` and license-checker tool versions and invocations; verify GitHub's mermaid rendering of each diagram by pushing to a branch if a remote exists, otherwise via `mmdc`.

### Security & reliability
Secret scan of the tree and git history before tagging (`git log -p | grep` for key patterns and a dedicated scanner if available; verify the tool). `.gitignore` covers `.env`, `backups/`, local DBs, `evaluations/results` only from real runs. Screenshots and video reviewed for secrets. Release notes contain no keys or private paths. Clean-clone script runs in a temporary directory and never touches the working repo's volumes.

## Acceptance criteria
1. Given the README, then it contains every section in the outline in order, and a link checker (a small Python test over relative links and anchors) reports zero broken links across README and `docs/`.
2. Given each of the 3 mermaid diagrams, then `mmdc` renders it without error and its nodes match the shipped components and stage names (nine ingestion stages, `search_text` conditional branch, citation verification).
3. Given the quick start on a machine with Docker and an OpenAI key, when `cp .env.example .env`, key set and `./start.sh` are run in a fresh clone, then all five services are healthy, `GET /api/v1/ready` returns 200 and the UI opens, within the measured time recorded in the README.
4. Given the clean-clone script, when it clones the repository (local path or remote) into a temp directory, builds with no cache, starts the stack, runs the smoke checks and tears it down with `down -v`, then it exits 0 and prints elapsed time, image sizes and first model-download time that appear in the README with the machine description.
5. Given the Playwright capture project, when run against the seeded stack, then each listed screenshot exists with the expected size, shows real data, and contains no secret or absolute home path; the demo `.webm` plays and shows the full prompt-to-evaluation path including an opened citation.
6. Given `docs/results.md` and the README table, then each number equals the value in the committed live-smoke JSON (checked by a test that re-parses and compares), carries n, denominators, config hashes and dataset hash, and no sentence claims superiority or significance. Without live artifacts, the section states results are pending and the item is Blocked.
7. Given `docs/api.md` and `docs/openapi.json`, then regenerating the OpenAPI file produces no diff, and every route in spec §7 and §20 appears.
8. Given `docs/configuration.md`, then regenerating it from the schema produces no diff in CI and every config group of spec §16 is documented with defaults and ranges.
9. Given the SQLite section, then it documents WAL, single-writer limits, busy timeout and bounded retries, local-volume-only, backup procedure (link to T19 operations doc) and why Postgres was not used for the MVP.
10. Given `docs/limitations.md`, then it lists: no authentication, single user, content sent to OpenAI, AGPL implication, hi_res formula and visual detection limits as observed in the spike, one paper in the dataset, judge limitations, diagnostic baseline caveat, items deferred from T19 (with reasons), and spec §13 items as not built.
11. Given the claims audit table, then every README feature claim links to a screen, test or doc, and the audit contains no unevidenced claim.
12. Given `LICENSE` and `THIRD_PARTY_NOTICES.md`, then the licence matches the recorded decision, notices list direct runtime dependencies (Python and npm) with their licences, and the paper is attributed (title, authors, arXiv id and version).
13. Given a secret scan of the working tree and history, then it finds no key, `.env` or private file.
14. Given versions in `pyproject.toml`, `package.json` and `/health`, then all equal `1.0.0` at release, CI is green on the release commit, and `git status` is clean.
15. Given a configured remote and owner approval, when the OpenKanban ship flow runs, then annotated tag `v1.0.0` exists on the verified commit and the GitHub release contains notes (features, measured results link, known limitations, install instructions) and optionally the demo file. Without a remote this step is Blocked: waits on owner to add a remote (D12); the local verified commit and a ready release-notes file remain.

## Testing requirements
- Docs tests (Python, `backend/tests/unit/test_docs.py`): relative link and anchor checker; OpenAPI and configuration docs regenerate identically (protects drift); README results match the committed result JSON and reject fake-provider files; version strings agree.
- Clean-clone script as the integration check (needs Docker; not in default CI, run on release candidate and attach output).
- Playwright `docs-capture` project: asserts each page rendered real data before capturing (guards against screenshots of empty or error states).
- No new product tests.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Evidence attached: clean-clone script output, `mmdc` render log, link-checker output, secret-scan output, claims audit table, screenshot list, demo file path and size.
- Licence decision recorded in `docs/decisions.md` and confirmed by the owner at the review gate.
- No placeholder text, TODO or "coming soon" in README or docs; unimplemented capabilities appear only under "Not built".
- Release done, or the release step explicitly Blocked on the remote (D12) with everything else complete.

## Verification steps
```bash
cd backend
uv run python scripts/export_openapi.py > ../docs/openapi.json && git diff --exit-code ../docs/openapi.json
uv run python scripts/export_config_doc.py > ../docs/configuration.md && git diff --exit-code ../docs/configuration.md
uv run pytest tests/unit/test_docs.py -q
cd .. && for f in README.md docs/architecture.md; do npx @mermaid-js/mermaid-cli -i "$f" -o /tmp/render-$(basename "$f").md || echo "FAIL $f"; done
./scripts/clean_clone_check.sh                           # clones to a temp dir, builds, starts, probes /ready, tears down; prints timings
python scripts/readme_results.py --check evaluations/results/live-smoke-<date>/experiment.json
cd frontend && npx playwright test --project=docs-capture && ls -la ../docs/screenshots ../docs/demo
git log -p | grep -nE "sk-[A-Za-z0-9]{20,}|OPENAI_API_KEY=.+" ; echo "exit=$? (expect 1)"
git status --short; git tag -n1 v1.0.0                   # after the ship flow
```
UI/manual: open the README on GitHub (or a markdown previewer with mermaid) and confirm the three diagrams render, images load, the video plays, every link resolves, and the results table matches `docs/results.md`; run the quick start exactly as written from a fresh clone and reach the Overview page.
