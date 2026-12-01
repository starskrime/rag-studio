# Scratchpad: T13 Vector Explorer and similarity search

## Card line

- ~~**T13 Vector Explorer and similarity search**~~ (asked 2026-11-29) — user: "Implement vector database exploration through the UI. Support collection and index inspection, record browsing, metadata filtering, vector identifiers, embedding dimensions, payload inspection, similarity search, similarity scores, and original chunk references. Implement the vector visualization requirements defined in the specification. Clearly distinguish visualization projections from actual high-dimensional similarity calculations.". Size: project. Phase: qa. Branch: `feat/t13-vector-explorer-and-similarity-search`. Scratchpad: `docs/superpowers/scratchpads/t13-vector-explorer-and-similarity-search.md`. Spec: `docs/superpowers/specs/2026-11-30-t13-vector-explorer-design.md`. Plan: `docs/superpowers/plans/2026-11-30-t13-vector-explorer.md`. Ticket: `docs/tickets/T13-vector-explorer.md`. Depends on: T12, T11.
  Accept: Vector Explorer lists a KB variant's records with typed filters, raw vector, metadata, lineage and chunk link, and a variant of another KB gives 404; Raw search embeds the query with the variant's own model and ranks Chroma distances labelled with the metric, never as similarity; A PCA scatter shows the literal illustrative label, syncs selection with the table, no horizontal overflow at 1440, 1024 and 390 px

## Card

user: "Implement vector database exploration through the UI. Support collection and index inspection, record browsing, metadata filtering, vector identifiers, embedding dimensions, payload inspection, similarity search, similarity scores, and original chunk references. Implement the vector visualization requirements defined in the specification. Clearly distinguish visualization projections from actual high-dimensional similarity calculations."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T13-vector-explorer.md. Depends on T12, T11 (shipped).
Accept (my call): see card line (3 items: explorer list/inspect + 404 isolation; raw search with variant model, metric-labelled distances; PCA label + selection sync + no overflow 1440/1024/390).

## Steps

none

## Done

- [x] Size + Accept — (uncommitted, card line)
- [x] Spec + plan + drift check — (this commit)
- [x] Isolate worktree
- [x] Task 1 Backend list and record routes, where builder — 8b3b5fa
- [x] Task 2 Backend raw search route — c3e225b
- [x] Task 3 Backend projection route — a20f858
- [x] Task 4 Frontend page: summary, filters, table, inspector — a27f666
- [x] Task 5 Search UI, scatter, Playwright vector-search spec — aa8ec42
- [x] Task 6 Docs, ceilings, final gate — 55da8e9
- [x] Final whole-branch review (opus: ship, 4 minor)
- [x] Fix round (4 minor) — 795de37, + test env pin bba391f
- [x] QA tests on rebased tip — cc43fc7
- [ ] Ship

## Decisions

- my call (fix): q pre-fills, never auto-runs (spec); Clear search only with results/pending/error. Root cause of 2 integration failures: tests inherited container RAG_FAKE_AI; variant fixture pins it off.
- my call: NO live OpenAI run — why: AC12 needs the paper indexed with real embeddings in the worktree stack (summaries + many embeddings), far over the handful-of-calls budget; test_vectors_live.py written (one search call, writes examples/data/spike-results/t13-live.json first) but not run. AC12 Blocked (D11). 0 live calls.
- my call (T6): scatter focus ring only on :focus-visible; selected row scrolls into view on switching back to table.
- my call (T5): recharts 3.10.1 exact; shadcn chart import fixed to @/lib/utils; search disabled only on API 503 openai_not_configured; copy guard allows only the Similarity search heading.
- my call (T4): modality badge uses bg-raised (no token for #202b3a); search/scatter switch deferred to T5 so no placeholder; nav.test Documents assertion replaced (stale since restructure).
- my call (T2/T3): ApiError gets optional headers (Retry-After on 429); rate limit per API process (shortcut comment); query embedded with model+dims from the variant ingestion snapshot (embedding_spec); projection truncated via limit+1.
- my call (T1): missing collection -> 404 collection_not_found (no silent create); ip semantics says unit length, not normalized.
- my call (research): langchain-chroma 1.2.0 similarity_search_by_vector_with_relevance_scores returns raw distances; test pins it equal to collection.query distances.
- my call (research): UI = Table|Scatter switch over table+inspector split, search a mode of the table; 429 rate_limited via SEARCH_RATE_PER_MINUTE; over-ceiling 422; recharts 3.x pinned (>=2 weeks old) + shadcn chart; document_version_id filter resolves via SQLite to document_id + version int.
- drift check: plan matches verbatim words, nothing added beyond ticket.
- my call: Size project — why: 4 endpoints, new page with table/inspector/scatter, e2e spec.
- my call: Accept = 3 items condensed from ticket criteria 1-11 (criterion 12 is the one live run, Blocked-able).

## Open findings

none (4 review minors fixed in 795de37)

## Tests

QA on rebased tip cc43fc7 (worktree stack, fake AI): backend unit 375 pass; worker integration 460 pass 5 skip; Playwright desktop 27, tablet 14, mobile 13 pass (nav spec updated for enabled Vector Explorer); stack-vectors 7, -tablet 13 (1 skip), -mobile 19 (2 skip) pass; vitest 81; lint+typecheck clean. Logs in session scratchpad t13/qa-*.log, pw*-*.log.
bba391f (pre-rebase): worker integration -k raw_search/vectors/projection/index_variants/chunks_api 45 pass 1 skip; ruff clean.
T6 55da8e9: backend pytest 375 pass, ruff clean; frontend lint/typecheck/vitest 81/build pass; Playwright stack-vectors 7/7. Compose web service is named frontend.
T5 aa8ec42: frontend lint/typecheck/vitest 81/build pass; Playwright stack-vectors desktop 7/7, tablet 6/6, mobile 6/6 (chroma stop/start desktop only). Overflow 0 at 1440/1024/390. Stack must be up with APP_ENV=test RAG_FAKE_AI=1 (rebuild of web alone reverted env).
T2/T3 a20f858: unit 375 pass; worker integration -k vectors/raw_search/projection/index_variants 34 pass.
T1 8b3b5fa: unit 356 pass; worker integration -k vectors/index_variants/chunks_api 30 pass. Worktree stack (redis, chroma, worker) running; code synced into worker via docker compose cp (no bind mount). Host uv: arch -arm64 ~/.local/.bin/uv.

## External state

none

## Notes

- Seeding for UI checks: stack with RAG_TEST_STAGES off + fake AI; scratchpad/t13/seed.mjs (session scratchpad dir) creates KB + uploads HTML; shot.mjs takes screenshots. Lead viewed inspect-1440.png: matches SVG panels/rows/badges.
- Board: user ran /kanban resume 1 (2026-11-30): T13 is the one card (top of Backlog), then the board pauses.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI state since v0.13.0 (user feedback card): no Documents nav item (KB name opens its documents), KB selector at top left next to the menu, /pipeline is a phased stepper, Configuration profiles are tabbed. New screens must follow that layout (tabs/phases, not long lists). Prior: T11 index variants page, collections per variant (langchain_chroma), embeddings via OpenAIEmbeddings (fake embeddings in tests), tests use their own Chroma database; T12 Pipeline Explorer + Chunk Inspector (ChromaDB tab).
- Similarity search needs a query embedding: tests and dev use fake embeddings; any live query embedding counts as a paid call (see PAID).

## Evidence

- Tests: `cd backend && uv run pytest -q -p no:warnings (unit); docker compose exec -T worker uv run pytest tests/integration -m integration -q; npx playwright test --project=stack-vectors[-tablet|-mobile] --workers=1` -> unit 375 passed; integration 460 passed, 5 skipped; stack-vectors 7, tablet 13, mobile 19 passed (on cc43fc7)
- Diff: 37 files changed, 2815 insertions(+), 17 deletions(-)
- Commits: cc43fc7 T13: navigation e2e treats Vector Explorer as enabled; bba391f T13: raw search integration tests pin RAG_FAKE_AI off instead of inheriting the container's; 795de37 T13 review fixes: count search quota after resolve, gate Clear search, query distance in inspector, prune chart.tsx; 957c77d T13: docs, live AC12 test, scatter focus ring and row scroll fixes; 6b6f2d5 T13: similarity search UI, PCA scatter, vector-search Playwright spec; c0c220b T13: Vector Explorer page with summary, filters, records table and record inspector; d76dd12 T13: illustrative PCA projection route, registered before the record route; 6d3e474 T13: raw similarity search route with raw Chroma distances, variant-own query embedding and rate limit; +1 more
- Open findings: none (4 review minors fixed in 795de37)
- Note: branch not rebased on main
- [x] Vector Explorer lists records with typed filters, raw vector, metadata, lineage, chunk link; other-KB variant 404 — test_vectors_api.py list/filter/record/404 tests pass in worker integration; e2e vector-search opens record and follows chunk link
- [x] Raw search embeds with the variant own model, ranks Chroma distances labelled with the metric — test_raw_search_api.py global-config-change spy + distances equal collection.query; e2e asserts Distance (cosine, lower is closer) and ascending order; vitest copy guard
- [x] PCA scatter literal label, selection synced, no overflow at 1440/1024/390 — test_projection.py label + determinism; stack-vectors trio asserts label, point-row sync and scrollWidth <= innerWidth at 1440, 1024, 390

## Retro

- Slowed us: Two integration tests passed or failed depending on the worker container's RAG_FAKE_AI, and the nav e2e still listed Vector Explorer as disabled; both surfaced only in QA.
- Fix waves: 1
- Open findings at ship: none (4 review minors fixed in 795de37)
Lesson candidate: Tests that depend on an env switch set it themselves (monkeypatch), never inherit the stack env.

## Release

- Vector Explorer page (/vectors): pick a KB index variant, see its Chroma collection, record count, dimensions, metric, model and configuration, browse records with modality, document, page and representation filters.
- Record inspector: vector id, raw vector values and norm, text, metadata payload, lineage (snapshot, run, prompt version, chunk strategy) and a link to the original chunk.
- Raw similarity search (POST /retrieval/search, mode raw): the query is embedded with the variant's own model and results are ranked by raw Chroma distance, labelled Distance (metric, lower is closer).
- Illustrative 2D PCA projection with a literal label saying its distances do not equal retrieval distances; points and table rows share the selection, search hits are highlighted.
- Cross-KB isolation: every vector read is filtered by KB and variant; another KB's variant is 404, a purged one 410; in-memory search rate limit (429).
- Not run: the live AC12 check with a real key (needs the paper indexed with real embeddings); recorded as Blocked.
