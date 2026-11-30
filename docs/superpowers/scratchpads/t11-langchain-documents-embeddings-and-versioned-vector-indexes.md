# Scratchpad: T11 LangChain documents, embeddings and versioned vector indexes

## Card
user: "Board: pausing (2026-11-30) — after "T11 LangChain documents, embeddings and versioned vector indexes""
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T11-embeddings-versioned-chroma-indexes.md. Depends on T10 (shipped v0.10.0).

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
- [x] Size + Accept — (pending commit)
- [ ] Spec + plan + drift check
- [ ] Isolate worktree
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Dispatch research agent (sonnet) to write spec + plan from ticket T11; then drift check.

## Decisions
- my call: Size project (ticket has 18 ACs, migration, 4 stages, APIs, UI). Accept = 3 items on the card summarizing ACs 1-18.
- my call: card says Qdrant; ticket + plan D2/D22 say ChromaDB via langchain_chroma; Chroma wins (user owner decision 2026-11-29 recorded in D22).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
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
