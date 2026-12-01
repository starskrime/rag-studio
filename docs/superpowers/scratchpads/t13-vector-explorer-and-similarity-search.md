# Scratchpad: T13 Vector Explorer and similarity search

## Card
user: "Implement vector database exploration through the UI. Support collection and index inspection, record browsing, metadata filtering, vector identifiers, embedding dimensions, payload inspection, similarity search, similarity scores, and original chunk references. Implement the vector visualization requirements defined in the specification. Clearly distinguish visualization projections from actual high-dimensional similarity calculations."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T13-vector-explorer.md. Depends on T12, T11 (shipped).
Accept (my call): see card line (3 items: explorer list/inspect + 404 isolation; raw search with variant model, metric-labelled distances; PCA label + selection sync + no overflow 1440/1024/390).

## Plan
- Spec + plan: 1 research agent (sonnet) — verifies langchain-chroma/chromadb 1.5.9 get/query APIs, distance semantics, recharts scatter; writes spec + plan. Lead drift-checks vs verbatim words.
- Build: 1 sonnet implementer per plan task (TDD, own tests, fake embeddings, no live OpenAI). UI tasks opened in a real browser at 1440 and 390 on the worktree stack before done.
- Review: 1 opus final_review whole branch vs Accept (risk: >300 lines, isolation/security). At most one fix round, lead checks fixes.
- QA: lead on worktree compose stack (API_PORT=8100 WEB_PORT=3200): unit, worker integration, Playwright vector-search + affected projects (workers 1), screenshots 1440/1024/390.
- Live: at most ONE run, 1-2 query embeddings, cheapest embedding model, by the lead only, output folder first.
- Ship by hand with tag.

## Branch
feat/t13-vector-explorer-and-similarity-search

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t13-vector-explorer-and-similarity-search

## Head
none

## Step
6 Build, task 1 of 6

## Steps
none

## Done
- [x] Size + Accept — (uncommitted, card line)
- [x] Spec + plan + drift check — (this commit)
- [x] Isolate worktree
- [ ] Task 1 Backend list and record routes, where builder
- [ ] Task 2 Backend raw search route
- [ ] Task 3 Backend projection route
- [ ] Task 4 Frontend page: summary, filters, table, inspector
- [ ] Task 5 Search UI, scatter, Playwright vector-search spec
- [ ] Task 6 Docs, ceilings, final gate
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Task 1 implementer.

## Decisions
- my call (research): langchain-chroma 1.2.0 similarity_search_by_vector_with_relevance_scores returns raw distances; test pins it equal to collection.query distances.
- my call (research): UI = Table|Scatter switch over table+inspector split, search a mode of the table; 429 rate_limited via SEARCH_RATE_PER_MINUTE; over-ceiling 422; recharts 3.x pinned (>=2 weeks old) + shadcn chart; document_version_id filter resolves via SQLite to document_id + version int.
- drift check: plan matches verbatim words, nothing added beyond ticket.
- my call: Size project — why: 4 endpoints, new page with table/inspector/scatter, e2e spec.
- my call: Accept = 3 items condensed from ticket criteria 1-11 (criterion 12 is the one live run, Blocked-able).

## Open findings
- UNVERIFIED (characterization tests in Task 1/2): k>count clamp, get(limit,offset) order stability, $and with bool+range filters.

## Tests
none yet

## External state
none

## Notes
- Board: user ran /kanban resume 1 (2026-11-30): T13 is the one card (top of Backlog), then the board pauses.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI state since v0.13.0 (user feedback card): no Documents nav item (KB name opens its documents), KB selector at top left next to the menu, /pipeline is a phased stepper, Configuration profiles are tabbed. New screens must follow that layout (tabs/phases, not long lists). Prior: T11 index variants page, collections per variant (langchain_chroma), embeddings via OpenAIEmbeddings (fake embeddings in tests), tests use their own Chroma database; T12 Pipeline Explorer + Chunk Inspector (ChromaDB tab).
- Similarity search needs a query embedding: tests and dev use fake embeddings; any live query embedding counts as a paid call (see PAID).

## Release
none

## Ledger
none
