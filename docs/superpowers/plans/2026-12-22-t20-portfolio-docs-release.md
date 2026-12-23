# T20 portfolio docs, reproducible demo and release: plan

Spec: docs/superpowers/specs/2026-12-22-t20-portfolio-docs-release-design.md. Branch: feat/t20-portfolio-documentation-reproducible-demo-and-release. One agent per task, in order. Only task 4 makes paid calls.

## Task 1: generated API and configuration reference, docs test (no cost)
- `backend/scripts/export_docs.py`: writes `docs/api.md` (method, path, summary, request and response model per route, from `api.openapi()`) and `docs/configuration.md` (group, field, default, range, description, from the `pipeline_config` models).
- `backend/tests/unit/test_docs.py`, written first: regenerating both files gives no diff; every relative link and anchor in `README.md` and `docs/*.md` resolves.
- Checks: `uv run pytest tests/unit/test_docs.py -q`, ruff check and format. Fix the broken links the test finds.

## Task 2: README and architecture diagrams (no cost)
- `docs/architecture.md`: the system, ingestion and retrieval/chat diagrams. Take stage and service names from the code and `compose.yaml`, not from the ticket. Add why SQLite (WAL, single writer, busy timeout, local volume only).
- `README.md`: rewritten in the order of the spec table, keeping the measured numbers it has. No results, screenshot or video section yet, and no placeholder for one.
- `docs/decisions.md`: add only trade-offs the README names that are missing there.
- Checks: task 1's test; each diagram renders with a one-off `npx @mermaid-js/mermaid-cli` (nothing installed in the project).

## Task 3: clean install (no cost)
- `git clone` the branch into a new scratchpad directory, `docker compose build --no-cache`, then the README's quick start with API_PORT=8100 WEB_PORT=3200. No key: `.env` comes from `.env.example`.
- Record build time, start time, image sizes, health of the six services, `/api/v1/ready`, and that the UI opens. Put them in the README with the machine and Docker version. Say that base images were already pulled if they were.
- Tear down only that clone's project with `down -v`. A README step that fails is fixed in the README or at its cause, then run again.

## Task 4: the paid run: results, screenshots and demo (PAID, once)
- Needs the Lead's go-ahead to use the owner's key: `.env` is copied from the main checkout into the worktree without being printed.
- `frontend/e2e/docs-capture.spec.ts` and a `docs-capture` project in `playwright.config.ts`, reusing `e2e/stack/` helpers. Rehearse the whole spec with `APP_ENV=test RAG_FAKE_AI=1` until it passes, then discard those images and the data.
- Real run per the spec: verify the dataset with `verify_dataset.py`, enter pricing by hand from the provider's price page (record URL and date), set `cost_ceiling_usd` 0.50 and `max_llm_calls` 120, then ingest, new prompt version, experiment, judge, a few chat questions, open a citation. Stop and report if a limit is hit; do not raise it.
- Outputs: `docs/results/transformer-v1.json` (app export), `docs/results.md`, `docs/screenshots/` (1440x900 and one 390 wide), `docs/demo/prompt-to-evaluation.webm`. `test_docs.py` also checks that each number in `docs/results.md` equals the export.
- Look at every image: real data, no key, no home path, no full page of the paper. Add the results, screenshots and demo sections to the README, with the actual call count and cost.

### Paid-call estimate for task 4

| Calls | Count | Cost | Basis |
|---|---|---|---|
| Summaries, `gpt-6-luna` | 12 | about $0.006 | T10 live run: 3 calls cost $0.0014 |
| Answers, `gpt-6-luna` | 24 cases x 2 = 48, plus about 3 in chat | about $0.008 at top_k 3 | README experiment: $0.00065 for 4 answers; the default top_k 8 sends more evidence and costs more, amount not measured |
| Judge, `gpt-6-luna` | 48, one per answer | unknown | no judge cost is recorded in the repo |
| Embeddings, `text-embedding-3-small` | one ingestion and the questions | unknown, small | not recorded |

About 111 chat-model calls, retries not counted. Known part about $0.014; the total is unknown because of the judge. Both bases use hand-entered prices ($0.10 and $0.50 per 1M tokens) that were not checked against billing. The $0.50 ceiling covers the experiment, not the 12 summaries.

## Task 5: limitations and release preparation (no cost)
- `docs/limitations.md`, `docs/evaluation.md`, `docs/experiments.md`: remove what is no longer true ("Live run: Blocked"), add what the run showed, no authentication, content sent to OpenAI, one paper in the dataset, the PyMuPDF licence.
- Licence: only if the owner has chosen, add `LICENSE`, the notices for direct dependencies, and the README line. Otherwise the README says that no licence is granted yet.
- Secret scan of the tree and the history; report counts and paths, never a value.
- Full unit suite, ruff, frontend lint, typecheck and build. Then review, final review, QA and `board.py ship`.
