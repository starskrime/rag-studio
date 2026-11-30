# Scratchpad: T11 LangChain documents, embeddings and versioned vector indexes

## Card line

- ~~**T11 LangChain documents, embeddings and versioned vector indexes**~~ (asked 2026-11-29) — user: "Implement LangChain Document creation and OpenAI embedding generation. Use original text for text-only chunks and search-optimized representations for multimodal chunks. Always preserve references to original chunks. Implement Qdrant indexing, stable identifiers, metadata filters, index isolation, index versioning, and index lifecycle management. Ensure reprocessing a knowledge base with a new configuration does not overwrite indexes required by previous experiments.". Size: project. Phase: qa. Branch: `feat/t11-langchain-documents-embeddings-and-versioned-vector-indexes`. Spec: `docs/superpowers/specs/2026-11-30-t11-index-variants-design.md`. Plan: `docs/superpowers/plans/2026-11-30-t11-index-variants.md`. Scratchpad: `docs/superpowers/scratchpads/t11-langchain-documents-embeddings-and-versioned-vector-indexes.md`. Ticket: `docs/tickets/T11-embeddings-versioned-chroma-indexes.md`. Depends on: T10. Vector store: ChromaDB per spec §21 (plan D2), not Qdrant.
  Accept: an uploaded PDF with fake AI ends in a validated ready Chroma variant (cosine, ids = chunk ids, scalar metadata, page_content per rule); a second upload or new config adds a new variant by carry-forward with zero re-embedding and older variants stay unchanged; variant list, detail, chat select and purge work in API and UI with estimated token labels, and reconciliation and delete cleanup are tested

## Card

user: "Board: pausing (2026-11-30) — after "T11 LangChain documents, embeddings and versioned vector indexes""
Asked 2026-11-29. Size: project. Spec: docs/superpowers/specs/2026-11-30-t11-index-variants-design.md. Plan: docs/superpowers/plans/2026-11-30-t11-index-variants.md. Ticket: docs/tickets/T11-embeddings-versioned-chroma-indexes.md. Depends on T10 (shipped v0.10.0).

## Steps

none

## Done

- [x] Size + Accept — 0defd49
- [x] Spec + plan + drift check — cc80abb
- [x] Isolate worktree
- [x] Task 1 Migration, ORM models, embedding_model — 64ace80
- [x] Task 2 prepare_documents and embed stages — 72aa8b4
- [x] Task 3 index and validate single-run variant — 063936d
- [x] Task 4 Carry-forward, variant_busy, auto-select, diagnostic — 755c043
- [x] Task 5 Lifecycle: purge, reconciliation, delete cleanup — 234502f
- [x] Task 6 API routes, error handler, snapshot check — 81cd949
- [x] Task 7 UI variant list, detail, select, purge, E2E — 51798cf
- [x] Task 8 Docs, live test, whole-suite verification — 7817257
- [x] Final whole-branch review (opus: fix first, I1 I2 + minors)
- [x] Fix round — 0446e0e + lead cleanup (keyset line, limitations purge race); rebased on main
- [x] QA tests on rebased tip — 26b183a (integration 415 passed; Playwright stack-index 1, stack-index-mobile 2, stack 59, stack-summarize 1, desktop 27, tablet 14, mobile 13; AC13 chroma restart 2==2; live run once)
- [ ] Ship

## Decisions

- drift check (lead): plan covers card words (Documents, embeddings, original vs search text, chunk refs, stable ids, where filters, isolation, versioning, lifecycle, no overwrite); nothing extra beyond ticket.
- my call (spec): CacheBackedEmbeddings dropped for ticket fallback StoredVectors embedder serving vectors from index_records (no second vector copy); embedding_model() returns plain embedder; contract row amended.
- my call (spec): add_documents does not batch (langchain-chroma 1.2.0) so index splits under get_max_batch_size()=5461; counts/config via raw client; space mismatch on reopen silently kept so read-back compared.
- my call (spec): reconciliation + cleanup drain run on API 15s pass + worker_ready; validate failure final for variant; FAKE_STAGES covers prepare/index/validate; batch_size cap 2048; retrieval snapshot 404 on unknown index_variant_id.
- my call: Size project (ticket has 18 ACs, migration, 4 stages, APIs, UI). Accept = 3 items on the card summarizing ACs 1-18.
- my call: card says Qdrant; ticket + plan D2/D22 say ChromaDB via langchain_chroma; Chroma wins (user owner decision 2026-11-29 recorded in D22).

## Open findings

- QA red: full worker integration 414 passed 1 failed: test_same_key_runs_serialize_on_variant_busy... validate NotFoundError collection idx_... does not exist; passes 3/3 alone. Root cause (lead): the running API 15s pass reconcile_collections (main.py:38) sees test collections (test SQLite is a temp file) as orphans and deletes them. Fixed bc4e71b (chroma_database setting, integration_tests db); whole worker integration 415 passed 4 skipped.
- all review findings fixed in 0446e0e (I1 I2 M1-M5 d AC6). Remaining known limit: purge racing retry (in limitations.md). AC13 proof by curl restart in QA.

## Tests

26b183a: host unit 330 passed, ruff clean, eslint+typecheck clean; worker integration (bc4e71b, code same) 415 passed 4 skipped; Playwright as in Done; stack settings spec fixed (alert vanishes while retry pending) 59/59 x2.

## External state

LIVE OPENAI: 1 run, 2 embedding requests, text-embedding-3-small, 154 tokens total (77 estimated = 77 provider), cost about 0.000003 USD at 0.02 USD/1M. Result examples/data/spike-results/t11-live.json in worktree (git-ignored). Worktree .env restored (no key); worker recreated without key. QA KB qa-t11-ac13 in worktree stack.

## Notes

- Live command (lead runs ONCE at QA, after copying .env into worktree and recreating worker with key): docker compose exec -T -e RAG_FAKE_AI=false worker uv run pytest tests/integration/test_embed_live.py -m live -q -s ; writes examples/data/spike-results/t11-live.json (folder made before call).
- Task 7 (51798cf): frontend/src/lib/index-variants.ts, src/app/documents/index-variants/page.tsx + variant-detail.tsx, confirm-dialog children/confirmDisabled, documents page link, Playwright projects stack-index + stack-index-mobile (2/2 pass, needs APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off). Stack left running with that env.
- Task 6 (81cd949): app/api/index_variants.py 4 sync routes; errors.py httpx.TransportError -> 503 vector_store_unavailable; snapshots.py 404 index_variant_not_found; conftest add_variant fixture. Full worker integration 409 passed, 3 skipped, 2 failed (see findings).
- Task 5 (234502f): vector_store.py variant_references, purge_variant, reconcile_collections, queue_document_cleanup, drain_cleanup; documents.py delete queues cleanup in-txn; worker_ready reconcile (logs failure, no raise: review verdict); main.py 15s pass reconcile+drain. Worker integration 158 passed. Image bakes tests/: rebuild before running.
- Task 4 (755c043): carry-forward in index_stage, base_variant_id, dimension check via peek(1); AC17 test with 2 real threads. Measured carry-forward 300+1 records index stage 0.48s in worker. Worker integration -k index|variant|pipeline|runs|prepare_embed: 101 passed.
- Task 3 (063936d): index/validate stages, StoredVectors, chroma_store; measured configuration hnsw.space==cosine read-back, ids=str(chunk_id), fresh client same count, 2nd variant (64 vs 32 dims) leaves first unchanged; retry after index failure 0 embed calls. Quadratic fix done. test_pipeline_recovery derives stages from FAKE_STAGES. Worker integration index_stages 10 + prepare_embed 9 pass.
- Task 2 (72aa8b4): app/ingestion/index.py build_document, embedding_spec, prepare_documents_stage, embed_stage; app/vector_store.py chroma_client; fake_stages fakes prepare/index/validate; reuse hash via embedding_spec (fake-embedding under RAG_FAKE_AI). Unit 322; tests/integration/test_prepare_embed_stages.py 9 host-runnable. Full host integration run times out (needs redis): run integration in worktree worker.
- Task 1 (64ace80): migration 0009_index_variants, ORM IndexVariant/IndexVariantDocument/IndexRecord/KbChatSelection/VectorCleanupTask, ai.py FakeEmbeddings + embedding_model(model, dimensions, *, batch_size, timeout_s, max_retries). test_index_tables.py runs on host (no docker). Unit 317.
- Research facts: OpenAIEmbeddings returns no usage (live test makes 1 extra raw call for provider token count); tiktoken encode needs disallowed_special=(); unreachable Chroma raises ValueError at construction, httpx.ConnectError after. backend/.venv was empty on host (x86 Mac?) — use arm64 uv per AGENTS.md or run tests in worker container.
- Board: user ran /kanban resume 1 (2026-11-30): T11 is the one card, then the board pauses.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- Prior facts: T09 chunks table (0007; classify-writable columns); T10 summarization stores search text per chunk (text-only chunks keep original text, multimodal get AI search text), RAG_FAKE_AI fake AI (refused unless APP_ENV=test); T06 snapshot holds embedding model ids, vector_index group incl. hnsw space/ef_construction/max_neighbors/ef_search (verified chromadb 1.5.9), index_variant_key (requires_new_index_variant per field), index_variant_id recorded but not FK until T11; snapshots preview for retrieval accepts index_variant_id. Chroma via langchain_chroma (project rule); no lists in Chroma metadata.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config; browser specs sharing stack-global test controls run in one Playwright worker; create the output folder before a paid one-shot test; tests set the env switches they depend on.

## Evidence

- Tests: `cd backend && uv run pytest -q (unit) + docker compose exec -T worker uv run pytest tests/integration -m integration + Playwright stack-index, stack-index-mobile, stack, desktop, tablet, mobile` -> unit 330 passed; integration 415 passed, 4 skipped; Playwright all passed (on 26b183a)
- Diff: 41 files changed, 3948 insertions(+), 20 deletions(-)
- Commits: 26b183a docs(t11): record the one live embedding run; 288a806 test(e2e): settings api-restart spec waits for the readiness list, not a vanished alert; 504f905 fix(test): isolate integration tests in their own Chroma database; 7336f59 refactor(index): one-line keyset start; document purge/retry race; a91d5d3 fix(index): refuse to revive purged variants, recheck purge status in its write, keyset paging, UI reused count and KB mismatch; e44dc87 docs(t11): decisions, limitations, spike; live embed test; fix stale nav spec and two test timing/env assumptions; 9e806cf feat(ui): index variants screen with chat selection and guarded purge; cd34bc9 feat(api): index variant routes, vector store outage handler, retrieval snapshot check; +5 more
- Open findings: - QA red: full worker integration 414 passed 1 failed: test_same_key_runs_serialize_on_variant_busy... validate NotFoundError collection idx_... does not exist; passes 3/3 alone. Root cause (lead): the running API 15s pass reconcile_collections (main.py:38) sees test collections (test SQLite is a temp file) as orphans and deletes them. Fixed bc4e71b (chroma_database setting, integration_tests db); whole worker integration 415 passed 4 skipped. - all review findings fixed in 0446e0e (I1 I2 M1-M5 d AC6). Remaining known limit: purge racing retry (in limitations.md). AC13 proof by curl restart in QA.
- Note: branch not rebased on main
- [x] uploaded PDF with fake AI ends in a validated ready Chroma variant — QA upload of the Transformer paper PDF with fake AI -> ready variant in 40 s, 36 records, chroma_count 36, cosine, 1536 dims, validation report all ok, tokens_estimated 6086 estimated true; tiny.html variant chroma_count == record_count after chroma restart; test_index_stages ids == str(chunk_id); test_index_documents scalar metadata and page_content rule
- [x] second upload or new config adds a carry-forward variant with zero re-embedding, older variants unchanged — test_index_carry_forward (AC16 zero embed and chat calls, A count unchanged, auto selection moves, user stays; AC17 two real threads variant_busy); test_index_stages other dimensions in separate collection leaves first unchanged
- [x] variant list, detail, chat select and purge in API and UI with estimated tokens; reconciliation and delete cleanup tested — test_index_variants_api (404/409/422/200), Playwright stack-index + mobile (estimated label, select, purge gate, 1440/1024/390), test_vector_lifecycle (orphan reconcile, worker_ready, cleanup with Chroma down then up)

## Retro

- Slowed us: A full worker integration run went red from a shared-Chroma collision: the running API reconcile pass deleted test collections; fixed by a separate Chroma database for tests.
- Fix waves: 1
- Open findings at ship: - QA red: full worker integration 414 passed 1 failed: test_same_key_runs_serialize_on_variant_busy... validate NotFoundError collection idx_... does not exist; passes 3/3 alone. Root cause (lead): the running API 15s pass reconcile_collections (main.py:38) sees test collections (test SQLite is a temp file) as orphans and deletes them. Fixed bc4e71b (chroma_database setting, integration_tests db); whole worker integration 415 passed 4 skipped. - all review findings fixed in 0446e0e (I1 I2 M1-M5 d AC6). Remaining known limit: purge racing retry (in limitations.md). AC13 proof by curl restart in QA.
Lesson candidate: Integration tests sharing a service with the running stack use their own namespace there, so background reconcilers never see test data as orphans.

## Release

- LangChain Document per chunk: original text for text-only chunks, AI search text for multimodal chunks, scalar metadata with chunk, document, page and artifact references; deterministic ids (chunk id).
- Embed stage: batched, bounded-concurrency OpenAI embeddings (fake under RAG_FAKE_AI), vectors stored once in index_records, reuse by input hash, tiktoken token counts labelled estimated.
- Index and validate stages: one Chroma collection per immutable index variant (cosine read back), validation of counts, dimensions, ids, parents and KB metadata before atomic publish; a published collection is never mutated.
- Index versioning: carry-forward of earlier documents with zero re-embedding, variant_busy serialization per KB and key, auto chat selection that never moves a user choice, diagnostic variants never selectable.
- Lifecycle: purge with acknowledgement and typed collection name, orphan reconciliation on worker start and the API pass, vector cleanup tasks on document delete that survive a Chroma outage.
- API and UI: list and detail of index variants, chat-variant selection, purge, 503 vector_store_unavailable; Index variants page under Documents.
- Integration tests use their own Chroma database (CHROMA_DATABASE) so the API reconcile pass never deletes their collections.
- Commits 8e63058..26b183a.
