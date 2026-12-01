# Scratchpad: T14 Configurable retrieval and original evidence resolution

## Card line

- ~~**T14 Configurable retrieval and original evidence resolution**~~ (asked 2026-11-29) — user: "Implement retrieval based on searchable representations. Support metadata filtering, configurable retrieval parameters, knowledge base isolation, index version selection, and retrieval strategies required by the specification. Resolve retrieved records back to original chunks. Deduplicate evidence, preserve source provenance, and assemble multimodal context within configured limits. Persist retrieval execution details, candidate scores, selected evidence, and effective retrieval configuration.". Size: project. Phase: qa. Branch: `feat/t14-configurable-retrieval-and-original-evidence-resolution`. Spec: `docs/superpowers/specs/2026-12-01-t14-retrieval-evidence-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t14-retrieval-evidence.md`. Scratchpad: `docs/superpowers/scratchpads/t14-configurable-retrieval-and-original-evidence-resolution.md`. Ticket: `docs/tickets/T14-retrieval-evidence-resolution.md`. Depends on: T13.
  Accept: Evidence-mode POST /retrieval/search returns ranked candidates and S1..Sn sources with original chunk text and assets; the run is persisted and served by GET /retrieval-runs/{id}; Search is scoped to KB and variant (other-KB variant 404, poisoned record never selected), embeds with the variant model; threshold, dedupe and token/image budgets keep rank order; Each run stores its effective config snapshot (top_k override, rewrite prompt version); rewrite failure falls back visibly; evidence wrapper is escaped; tests use fake AI only

## Card

user: "Implement retrieval based on searchable representations. Support metadata filtering, configurable retrieval parameters, knowledge base isolation, index version selection, and retrieval strategies required by the specification. Resolve retrieved records back to original chunks. Deduplicate evidence, preserve source provenance, and assemble multimodal context within configured limits. Persist retrieval execution details, candidate scores, selected evidence, and effective retrieval configuration."
Asked 2026-11-29. Size: project (my call: new table, new API mode, retrieval+context modules, 14 ticket ACs). Ticket: docs/tickets/T14-retrieval-evidence-resolution.md. Depends on T13 (shipped v0.14.0).

## Steps

none

## Done

- [x] Size + Accept (project; Accept line on card, my call)
- [x] Spec + plan + drift check (no drift: filters=T13 typed VectorFilters, strategies=spec §4/§16 set)
- [x] Isolate worktree
- [x] Task 1 Foundations — 4d428dc
- [x] Task 2 Pure evidence logic — ddc092e
- [x] Task 3 retrieve() — 1ca879a
- [x] Task 4 API — b3357a9
- [x] Task 5 UI Sources tab — 157287b
- [x] Task 6 Docs and live test — c4cfa34
- [x] Final whole-branch review + one fix round — 3cb9316
- [x] QA tests on rebased tip — 78bc9a8
- [ ] Ship

## Decisions

- my call: size project — new table, API mode, retrieval+context modules, 14 ticket ACs.
- my call (research): no hybrid/rerank/MMR (spec §13 optional; MMR reorders); no chunk_id dedupe (Chroma ids unique per variant); playground stores only completed runs; sources carry page+bbox_pts not bbox_frac; score_threshold/context_token_budget/max_images top-level request fields; UI Sources tab included (Vector Explorer, matched to Partition output card of pipeline-original.svg).
- Facts: FakeChatModel lacked plain ainvoke (Task 1 adds); config field is image_budget; score_threshold description fixed to max distance; live_store moves api/vectors.py -> vector_store.py.

## Open findings

Final review (opus): Accept 1-3 pass. Fixed in 3cb9316 (lead checked diff + 1440 screenshot):
- Important context.py:68-71 wrap_evidence html.escapes all text/table HTML (not verbatim, tokens counted unescaped -> sent text may exceed budget). Fix: escape only <evidence / </evidence case-insensitive; count tokens on sent text.
- Minor vector-explorer.tsx:77,:185 tab state from URL + evidence presence (Sources content with Table highlighted). Fix: set view=sources on evidence success, view = urlView ?? table, fallback table w/o evidence.
- Minor search.py:366-395 snapshot written before rate check / missing-key 503. Fix: check first.
- Minor bbox_pts vs ticket bbox_frac: already recorded in decisions.md (my call, no change).
- Left (minor): check_search_rate now runs before KB/variant resolution in search_evidence, so unknown-KB requests spend rate quota.
- AC14 live: my call no live run (needs paid ingestion of the paper), Blocked per D11, 0 paid calls.

## Tests

Rebased tip 78bc9a8: unit 393 passed, ruff clean; worker integration 499 passed 6 skipped; frontend lint 0 errors, typecheck, build, vitest 88; Playwright stack-vectors/-tablet/-mobile workers 1: 19 passed 2 skipped.

## External state

Worktree compose stack up (project t14-configurable-retrieval-and-original-evidence-resolution, API 8100, WEB 3200, now APP_ENV=test RAG_FAKE_AI=1, seeded KB t14-ui-check); worktree .env copied from .env.example (no key).

## Notes

- Board: user ran /kanban resume 1 (2026-12-01): T14 is the one card, then the board pauses.
- PAID: the user paid for that failing call. Reproduce with a recorded/fake response (unit/integration with a stubbed transport returning the same kind of body), never by calling OpenAI again. At most one live verification call at the very end, only if nothing else can prove the fix, run once.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI layout since v0.13.0-v0.15.0: no Documents nav item (KB name opens its documents), KB selector at top left, /pipeline is a five-step stepper (Files, Partitioning, Chunking, Profile and prompts, Review and run), Configuration profiles are tabbed, run view shows per-stage running/done/waiting. New UI follows tabs/phases, not long lists.
- Prior: T06 retrieval config group + snapshot (retrieval snapshot needs index_variant_id); T09 chunks with source elements/asset refs/association; T10 summaries (search text for multimodal chunks; a truncated/filtered model reply fails only that chunk since v0.15.2); T11 index variants, one Chroma collection each (langchain_chroma), select variant for chat; T13 Vector Explorer + raw similarity search (Chroma distances labelled with the metric), in-memory 429 rate limit per API process, tests use their own Chroma database. Retrieval queries need query embeddings: fake embeddings in all tests; any live query embedding is a paid call (see PAID). LLM query rewriting (if in scope) is a paid chat call — fake AI in tests.

- Host uv: `arch -arm64 ~/.local/bin/uv` (shell is Rosetta); worktree venv synced with --python-preference managed --python 3.12.

## Evidence

- Tests: `cd backend && uv run pytest -q && ruff check/format; worker: pytest tests/integration -m integration; frontend lint, typecheck, build, vitest; playwright stack-vectors(+tablet,+mobile) workers 1` -> unit 393 passed; integration 499 passed, 6 skipped; vitest 88 passed; playwright 19 passed, 2 skipped (on 78bc9a8)
- Diff: 27 files changed, 1780 insertions(+), 84 deletions(-)
- Commits: 78bc9a8 fix(retrieval): T14 review fixes; 3c56820 feat(ui): T14 task 5 resolve evidence sources tab; f944dca docs(retrieval): T14 decisions, limitations, live test; 817e872 feat(retrieval): T14 task 4 API; 55fc11f feat(retrieval): T14 task 3 retrieve; 2fe557a feat(retrieval): T14 task 2 evidence logic; 986b0aa feat(retrieval): T14 task 1 foundations
- Open findings: Final review (opus): Accept 1-3 pass. Fixed in 3cb9316 (lead checked diff + 1440 screenshot): - Important context.py:68-71 wrap_evidence html.escapes all text/table HTML (not verbatim, tokens counted unescaped -> sent text may exceed budget). Fix: escape only <evidence / </evidence case-insensitive; count tokens on sent text. - Minor vector-explorer.tsx:77,:185 tab state from URL + evidence presence (Sources content with Table highlighted). Fix: set view=sources on evidence success, view = urlView ?? table, fallback table w/o evidence. - Minor search.py:366-395 snapshot written before rate check / missing-key 503. Fix: check first. - Minor bbox_pts vs ticket bbox_frac: already recorded in decisions.md (my call, no change). - Left (minor): check_search_rate now runs before KB/variant resolution in search_evidence, so unknown-KB requests spend rate quota. - AC14 live: my call no live run (needs paid ingestion of the paper), Blocked per D11, 0 paid calls.
- Note: branch not rebased on main
- [x] Evidence-mode search returns ranked candidates and S1..Sn sources with original text and assets — test_retrieval_evidence.py + test_retrieval_evidence_api.py green in worker; api/retrieval.py:96-112
- [x] Run persisted and served by GET /retrieval-runs/{id} — search.py run write + api/retrieval.py:187-210; API tests incl. 404 unknown; curl :8100 zero uuid -> 404
- [x] Scoped to KB and variant, other-KB variant 404, poisoned record never selected — search.py:87 mandatory $and, :296-309 scope_mismatch re-check; isolation integration tests green
- [x] Embeds with the variant model — search.py:164,181 variant model/dims, 409 on mismatch; integration test after global config change
- [x] Threshold, dedupe and token/image budgets keep rank order — context.py select_evidence unit tests (test_evidence_select.py) green; opus review pass
- [x] Effective config snapshot with top_k override and rewrite prompt version — create_snapshot kind retrieval, overrides.retrieval top_k; snapshot reuse test green
- [x] Rewrite failure falls back visibly; evidence wrapper escaped — failed_fallback test green; test_evidence_wrapper.py injection string gives one wrapper per source (3cb9316)
- [x] Tests use fake AI only — all runs with RAG_FAKE_AI / fake embeddings, 0 live OpenAI calls; live test only collected

## Retro

- Slowed us: Accept items written with inner semicolons were counted as 8 items by the ship gate; one fix round (evidence wrapper over-escaping, tab state, snapshot before rate check).
- Fix waves: 1
- Open findings at ship: Final review (opus): Accept 1-3 pass. Fixed in 3cb9316 (lead checked diff + 1440 screenshot): - Important context.py:68-71 wrap_evidence html.escapes all text/table HTML (not verbatim, tokens counted unescaped -> sent text may exceed budget). Fix: escape only <evidence / </evidence case-insensitive; count tokens on sent text. - Minor vector-explorer.tsx:77,:185 tab state from URL + evidence presence (Sources content with Table highlighted). Fix: set view=sources on evidence success, view = urlView ?? table, fallback table w/o evidence. - Minor search.py:366-395 snapshot written before rate check / missing-key 503. Fix: check first. - Minor bbox_pts vs ticket bbox_frac: already recorded in decisions.md (my call, no change). - Left (minor): check_search_rate now runs before KB/variant resolution in search_evidence, so unknown-KB requests spend rate quota. - AC14 live: my call no live run (needs paid ingestion of the paper), Blocked per D11, 0 paid calls.
Lesson candidate: Write each Accept item without semicolons inside it, since the board splits Accept items on semicolons.

## Release

- Evidence mode for POST /retrieval/search: variant-scoped search with mandatory KB and variant filters, typed metadata filters, optional history-based query rewrite with a recorded prompt version and visible fallback.
- Retrieved records resolve to original chunks (text, table HTML, assets); distance threshold, content-hash dedupe, shared-asset reuse and rank-preserving token and image budgets; sources S1..Sn.
- Every run is persisted in retrieval_runs with candidates, distances, selected evidence, budgets, latencies and a retrieval snapshot; GET /retrieval-runs/{id}.
- build_evidence_content for T15: escaped <evidence> wrappers and image blocks.
- Vector Explorer: Resolve evidence toggle and a Sources tab with a link to the run JSON.
- Live check (AC14) not run: needs a paid ingestion of the paper; Blocked per D11.
