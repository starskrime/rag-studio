# Scratchpad: T11 LangChain documents, embeddings and versioned vector indexes

## Card
user: "Board: pausing (2026-11-30) — after "T11 LangChain documents, embeddings and versioned vector indexes""
Asked 2026-11-29. Size: project. Spec: docs/superpowers/specs/2026-11-30-t11-index-variants-design.md. Plan: docs/superpowers/plans/2026-11-30-t11-index-variants.md. Ticket: docs/tickets/T11-embeddings-versioned-chroma-indexes.md. Depends on T10 (shipped v0.10.0).

## Branch
feat/t11-langchain-documents-embeddings-and-versioned-vector-indexes

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t11-langchain-documents-embeddings-and-versioned-vector-indexes

## Head
none

## Step
6 Build, task 1 of 8

## Steps
none

## Done
- [x] Size + Accept — 0defd49
- [x] Spec + plan + drift check — cc80abb
- [x] Isolate worktree
- [ ] Task 1 Migration, ORM models, embedding_model
- [ ] Task 2 prepare_documents and embed stages
- [ ] Task 3 index and validate single-run variant
- [ ] Task 4 Carry-forward, variant_busy, auto-select, diagnostic
- [ ] Task 5 Lifecycle: purge, reconciliation, delete cleanup
- [ ] Task 6 API routes, error handler, snapshot check
- [ ] Task 7 UI variant list, detail, select, purge, E2E
- [ ] Task 8 Docs, live test, whole-suite verification
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Isolate: worktree .claude/worktrees/<slug> on feat/<slug>, then Task 1 implementer.

## Decisions
- drift check (lead): plan covers card words (Documents, embeddings, original vs search text, chunk refs, stable ids, where filters, isolation, versioning, lifecycle, no overwrite); nothing extra beyond ticket.
- my call (spec): CacheBackedEmbeddings dropped for ticket fallback StoredVectors embedder serving vectors from index_records (no second vector copy); embedding_model() returns plain embedder; contract row amended.
- my call (spec): add_documents does not batch (langchain-chroma 1.2.0) so index splits under get_max_batch_size()=5461; counts/config via raw client; space mismatch on reopen silently kept so read-back compared.
- my call (spec): reconciliation + cleanup drain run on API 15s pass + worker_ready; validate failure final for variant; FAKE_STAGES covers prepare/index/validate; batch_size cap 2048; retrieval snapshot 404 on unknown index_variant_id.
- my call: Size project (ticket has 18 ACs, migration, 4 stages, APIs, UI). Accept = 3 items on the card summarizing ACs 1-18.
- my call: card says Qdrant; ticket + plan D2/D22 say ChromaDB via langchain_chroma; Chroma wins (user owner decision 2026-11-29 recorded in D22).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Research facts: OpenAIEmbeddings returns no usage (live test makes 1 extra raw call for provider token count); tiktoken encode needs disallowed_special=(); unreachable Chroma raises ValueError at construction, httpx.ConnectError after. backend/.venv was empty on host (x86 Mac?) — use arm64 uv per AGENTS.md or run tests in worker container.
- Board: user ran /kanban resume 1 (2026-11-30): T11 is the one card, then the board pauses.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- Prior facts: T09 chunks table (0007; classify-writable columns); T10 summarization stores search text per chunk (text-only chunks keep original text, multimodal get AI search text), RAG_FAKE_AI fake AI (refused unless APP_ENV=test); T06 snapshot holds embedding model ids, vector_index group incl. hnsw space/ef_construction/max_neighbors/ef_search (verified chromadb 1.5.9), index_variant_key (requires_new_index_variant per field), index_variant_id recorded but not FK until T11; snapshots preview for retrieval accepts index_variant_id. Chroma via langchain_chroma (project rule); no lists in Chroma metadata.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config; browser specs sharing stack-global test controls run in one Playwright worker; create the output folder before a paid one-shot test; tests set the env switches they depend on.

## Release
none

## Ledger
none
