# Scratchpad: Local embeddings 3: index, search and chat with a local model

## Card line

- **Local embeddings 3: index, search and chat with a local model** (asked 2026-12-07) — user: "go ahead. full forward". Size: project. Phase: spec and plan. Scratchpad: `docs/superpowers/scratchpads/local-embeddings-3-index-search-and-chat-with-a-local-model.md`. Spec: `docs/superpowers/specs/2026-12-07-local-embeddings-3-design.md`. Plan: `docs/superpowers/plans/2026-12-07-local-embeddings-3.md`. After: local-embeddings-2-model-download-and-the-embeddings-page. Branch: `feat/local-embeddings-3-index-search-and-chat-with-a-local-model`.
  Prompt: Build card 3 of the local embeddings plan (section 5): set a downloaded model as the running model and use it to index, search and chat in a knowledge base, as the plan describes; done when the section 5 card 3 checks pass and the OpenAI path still works.
  Accept: unit tests cover the hf: seam, catalog merge, prefixes, local_embeddings_unavailable in the embed stage and embed_query, local token counting, the delete in-use refusal and the snapshot (revision, no token); a real TEI QA run ingests the sample paper into a KB with a bge-small variant whose Chroma collection has 384 dimensions, chat cites from it and stopping TEI gives the actionable error; the Embeddings page shows Set as running model with the start command and runtime status (Playwright) and the OpenAI path is unchanged (existing tests green).

## Card

Local embeddings 3: index, search and chat with a local model. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 3 of the local embeddings plan (section 5): set a downloaded model as the running model and use it to index, search and chat in a knowledge base, as the plan describes; done when the section 5 card 3 checks pass and the OpenAI path still works.

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

- [x] Size: project; Accept written; spec and plan written
- [x] Task 1 catalog, seam, prefixes
- [x] Task 2 embed stage and query
- [x] Task 3 API and compose
- [x] Task 4 UI and Playwright
- [x] Task 5 docs
- [x] Review: pass, no findings
- [x] Final review: pass; fix: migration head pin 0016->0017 (3db74ed)
- [x] QA on 8100/3200 with TEI cpu-arm64-1.10 + bge-small: all checks confirmed

## Decisions

- No active-model row: TEI /info is the truth; UI shows the start command (no Docker socket).
- Local token counting via tokenizers (tokenizer.json in model dir); oversize skipped, TEI --auto-truncate false.
- QA model BAAI/bge-small-en-v1.5.
- my call: load_catalog merges ready rows; static_catalog keeps lru_cache — why: rows change at runtime.
- my call: hf: oversize chunks skipped as exceeds_embedding_context; OpenAI oversize still fails — why: OpenAI path unchanged.
- my call: check_search_rate skips the key check only for local raw search — why: no OpenAI call there.
- my call: tokenizers==0.23.3 direct dependency (already locked via chromadb).
- my call: tei_model_id() helper shared by tei_problem, /embeddings/runtime and settings_status (httpx, 5 s).
- my call: Configuration "local" badge checked in QA on the real stack, not route-mocked — why: the config page needs schema, profiles and versions mocks.
- my call: model variants shape {id, knowledge_base_id, knowledge_base, revision}; in-use = status != purged.

## Open findings

- (closed) hf: branch in embedding_model() verified in review. Final review: no Critical/Important.

## Tests

- Task 2 integration: 12 passed. Task 3: unit 566 passed; ruff clean; settings integration 3 passed; compose config ok.
- Task 4: Playwright embeddings-states 12 passed (all projects); lint 0 errors; typecheck ok. Task 5: unit 566 passed, ruff clean.
- QA: unit 566 passed (host). Worker integration `docker compose exec -e APP_ENV=test worker uv run pytest tests/integration -m integration`: 72 passed.
- QA: ingest run 8611a103 completed, 31 embedded/upserted, validate dimension_ok; Chroma collection of variant 2373b585 has count 31, dimension 384.
- QA: chat (real OpenAI chat model) answered "8 heads ... [S2]", citation chunk 642e1d52 (3.2.2 Multi-Head Attention) resolves via GET /chunks.
- QA: ingest snapshot 950fc325 embedding capabilities carry revision 5c38ec7c..., dimensions 384, max_input_tokens 512; no hf_ token, no URL credentials.
- QA: TEI stopped -> POST /retrieval/search 503 local_embeddings_unavailable "Start BAAI/bge-small-en-v1.5@5c38ec7 to use this index: LOCAL_EMBEDDINGS_MODEL=... up -d embeddings"; /embeddings/runtime reachable:false. TEI restarted.

## External state

- Host integration run: 14 failed/72 errors from env (no redis, variant_not_ready), same as main; worker container run is the evidence.

## Notes

- Summarize stage hit output_truncated at max_output_tokens 1024 on the QA run (reasoning tokens); pre-existing, already in docs/limitations.md; QA used 4096 in its profile.
- test_embed_live in the worker fails only because the image has no examples/data (environmental).

## Evidence

- Tests: `cd backend && uv run pytest; docker compose exec -e APP_ENV=test worker uv run pytest tests/integration -m integration; npx playwright test embeddings-states` -> unit 566 passed; worker integration 72 passed; Playwright embeddings-states 12 passed; ruff, lint, typecheck clean (on 3db74ed)
- Diff: 35 files changed, 739 insertions(+), 47 deletions(-)
- Commits: 3db74ed test: migration head is 0017; 211a179 Task 5: catalog id uses the short sha; 1987d9d Task 5: decisions and limitations for local index, search and chat; 28d24e3 Task 4: UI and Playwright for the running local model; 24dee1e feat(local-embeddings): runtime route, model_in_use guard, variants per model, TEI compose flags (Task 3); 862d69b feat(embeddings): local embed stage and query (Task 2); 5fa4177 Local embeddings 3, task 1: catalog merges ready local models, TEI seam, prompt prefixes
- Open findings: - (closed) hf: branch in embedding_model() verified in review. Final review: no Critical/Important.
- Note: branch not rebased on main
- [x] unit tests: hf: seam, catalog merge, prefixes, local_embeddings_unavailable in embed stage and embed_query, local token counting, delete in-use refusal, snapshot revision no token — backend unit suite 566 passed incl. the new tests (Tasks 1-3)
- [x] real TEI QA ingests the sample paper into a KB with a bge-small variant whose Chroma collection has 384 dimensions — run 8611a103 completed 31 embedded; variant 2373b585 collection count 31, dimension 384
- [x] chat cites from it — conversation fb1f224e answered '8 heads [S2]', citation chunk 642e1d52 (3.2.2) resolves
- [x] stopping TEI gives the actionable error — POST /retrieval/search 503 local_embeddings_unavailable 'Start BAAI/bge-small-en-v1.5@5c38ec7 to use this index: <start command>'
- [x] Embeddings page shows Set as running model with start command and runtime status (Playwright) — e2e embeddings-states 12 passed across projects
- [x] OpenAI path unchanged (existing tests green) — unit 566 and worker integration 72 passed; openai_not_configured still OpenAI-only

## Retro

- Slowed us: Worker integration tests needed APP_ENV=test inside the container and the host run fails on env; QA also hit the pre-existing summarize output_truncated at 1024 tokens.
- Fix waves: 0
- Open findings at ship: - (closed) hf: branch in embedding_model() verified in review. Final review: no Critical/Important.
Lesson candidate: Run integration tests in the worker container with -e APP_ENV=test; the host run lacks redis and is not evidence.

## Release

- Shipped: a ready local model (hf:) is in the catalog; the embed stage, search and chat use it through TEI; /embeddings/runtime and settings_status report the running model; the Embeddings page has "Set as running model" (start command, copy, runtime polling) and lists variants per model; delete refuses with 409 model_in_use; Configuration shows a "local" badge.
- Version: assigned by board.py ship.
- Limits (docs/limitations.md): one TEI model runs at a time and an index built with another model is gated, not re-embedded; oversize chunks are skipped as exceeds_embedding_context; the app shows the start command because it has no Docker socket.
