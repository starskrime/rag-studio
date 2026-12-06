# AGENTS.md: engineering instructions

## 1. Purpose and doc map

RAG Studio is a local-first multimodal RAG app and an engineering portfolio: upload PDFs, run an inspectable ingestion pipeline (partition, chunk, summarize, embed, index), chat with citations. Everything runs in Docker Compose. Read in this order:

1. `RAG_STUDIO_SPEC.md`: the authoritative spec.
2. `docs/tickets/README.md`: rules shared by every ticket, then your ticket file in `docs/tickets/`.
3. `docs/implementation-plan.md`: boundaries, decisions (D1..), the "Cross-ticket contracts" table (it wins over a ticket's text).
4. `docs/research/`: library notes. They can be stale: re-check any API against the pinned version's official docs.
5. `docs/spike.md` (measured facts), `docs/decisions.md` (why), `docs/limitations.md` (known limits).

## 2. Commands

```bash
./start.sh                                   # copies .env.example to .env if missing, builds and starts the whole stack
docker compose up -d --build --wait          # same, detached and waiting for healthy (scripts, CI)
docker compose down                          # stop (add -v to drop volumes)
cd backend && uv sync --frozen               # install from uv.lock (on an Apple-silicon Mac use an arm64 uv: a Rosetta x86_64 uv cannot install onnxruntime)
cd backend && uv run ruff check . && uv run ruff format --check .
cd backend && uv run pytest                  # unit only (default addopts exclude live, slow, integration)
cd backend && uv run pytest -m integration   # needs redis + chroma (compose, or CI service containers)
docker compose exec worker uv run pytest tests/integration -m integration   # same, inside the worker (the image has no examples/, so name the folder)
cd backend && uv run pytest -m live          # needs OPENAI_API_KEY, otherwise skips
cd frontend && npm ci && npm run lint && npm run typecheck && npm run build
python3 examples/download_transformer_paper.py   # the sample paper into examples/data/ (sha256-checked, git-ignored)
```

Spikes run inside the worker image with the repo mounted:

```bash
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker
docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec worker sh -c 'cd /repo/backend/spikes && python s03_chunkers.py'
```

## 3. Backend rules

- Act as a pragmatic Principal Python Engineer. Smallest reliable implementation; functions first. Classes only for Pydantic schemas, ORM models and stateful clients.
- No factories, builders, managers, generic repositories, provider registries, abstract bases with one implementation, or wrappers that exist only to add a layer. Use library features directly.
- Comments only for non-obvious decisions. Meaningful type hints. Module boundaries follow spec section 8.
- Clean-code showcase (binding): no method sprawl (a helper used once stays inline); no duplication (grep `def ` before writing a helper and reuse it); no patching (fix root causes, no try/except band-aids, flags, sleeps or special cases to make something pass); delete what is unused.
- CPU-heavy work (partitioning) runs in the Celery worker, never on the API event loop. Handle sync/async boundaries explicitly (`asyncio.to_thread` for blocking calls).
- SQLite writes open with `BEGIN IMMEDIATE`; no DB transaction is held across a model or network call. No lists in Chroma metadata.
- The `pdf` dependency group (the `unstructured[pdf,docx]` extras, unstructured-inference, hi_res models) is container-only: only the worker image installs it. Base `unstructured` and `langchain-text-splitters` are main dependencies (chunk preview parity, `docs/decisions.md`). Host commands need the default groups only.
- Secrets stay server-side, are never logged, and are excluded from configuration snapshots.
- Verify every library API against the pinned version before use. Do not invent APIs.

- Inspect the repo before changing it. Work in vertical slices (API, worker, UI together) and run the tests at each milestone; keep a short checklist of what is done.
- Deliver working functionality, not mock screens or TODO-only code. Do not trade backend correctness for visual polish, and do not disguise AI authorship.
- Code must be easy to explain in a technical interview: every important decision should be justifiable. Simplicity must not cost correctness, maintainability, security or reliability; add reliability where it is needed, without overengineering.

## 4. Frontend rules

- The design source is Material Design 3, light scheme (white surfaces, blue tonal accents from a blue seed), tokenised in `frontend/src/app/globals.css` (spec section 19). New UI uses the primitives in `src/components/ui/` and the tokens: no hard-coded hex colour and no arbitrary radius (`src/lib/tokens.test.ts` guards this). Reuse the shell components.
- Real backend data only: no static mockups. Cover loading (skeleton), empty (with next action), processing (real counts), success, and error (actionable, with correlation ID and retry).
- Keep navigation and component hierarchy consistent across screens. Verify the visual result against the spec and mockup during review.
- Responsive: 1280+ split panes, 768-1279 collapsed sidebar with drawer or tabs, below 768 stacked, no horizontal page overflow.
- Accessible: keyboard navigation, visible focus, WCAG AA contrast, reduced motion, status announcements.
- A ticket that delivers a screen adds `src/app/<route>/page.tsx` and flips `enabled` in `src/lib/nav.ts`; nothing else in the shell changes.
- `API_URL` is baked into the build (Next `rewrites()` is evaluated at `next build`): pass it as a build arg.

## 5. Architectural invariants

1. All application-level LLM prompts are manageable through the UI.
2. Every prompt modification creates an immutable version.
3. Every runtime pipeline configuration is manageable through the UI.
4. Every pipeline execution retains an immutable configuration snapshot.
5. Historical executions remain inspectable after configuration changes.
6. Original source documents and chunks are preserved.
7. Text-only chunks never require an AI summarization call.
8. Multimodal chunks receive AI-generated search-optimized representations.
9. Vector retrieval operates on searchable representations.
10. Answer generation uses original multimodal evidence.
11. Citations resolve to original source content.
12. Historical index versions remain isolated and available for experiments.
13. Evaluation comparisons use controlled document and dataset versions.
14. All displayed processing results and metrics originate from actual execution.
15. Secrets remain server-side and are excluded from configuration snapshots.
16. No ticket introduces unnecessary backend complexity.

## 6. Testing rules

- `backend/tests/unit/`: no network, temp files only. `backend/tests/integration/`: real Redis and Chroma, file-backed SQLite, mocked AI.
- Every test has a one-line docstring saying what it protects. No test volume for its own sake.
- Markers: `live` (real OpenAI, needs a key), `slow` (hi_res models), `integration`. The default run excludes all three.
- Frontend: Playwright specs in `frontend/e2e/` (from T02); Vitest only for non-trivial client logic.
- Results of spikes and live runs come from actual runs. Without a key, the live part is reported Blocked, never simulated.

- Worktree QA runs next to the owner's stack: `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (and the same env for Playwright; the UI projects serve on :3100, so keep `WEB_PORT` off 3100 when running them).

## 7. Definition of done

All acceptance criteria met without placeholders; relevant tests pass; ruff check and format pass; frontend lint and typecheck pass; errors and validation handled; data persisted; UI uses real backend data; no secrets committed; docs updated (section 9); existing behaviour still works; code reviewed; verification evidence recorded; remaining limitations written down.

## 8. Never

- Commit secrets, a `.env`, private documents, the arXiv PDF or other PDFs (except small fixtures under `backend/tests/fixtures/`), or full-page crops of the paper.
- Write fabricated, estimated or copied-from-research numbers as results.
- Run `graphify claude install` or `graphify install --project` (they write into the project), or index docs/images/PDFs with graphify without the owner's OK.
- Promote spike code into `backend/app/`, or claim capabilities that are not implemented.
- Put API keys in images, logs, responses or snapshots.
- Pass `-p openrag` or set `COMPOSE_PROJECT_NAME=openrag` in a worktree: compose runs there are isolated by default (project name = directory), and that would hit the owner's volumes.

## 9. Where things are recorded

- `docs/decisions.md`: consequential decisions and why (pins, trade-offs, results that changed a plan).
- `docs/limitations.md`: known limits and unverified behaviour, stated plainly.
- `docs/spike.md`: measured results with command and verdict (`confirmed`, `changed`, `blocked`).
