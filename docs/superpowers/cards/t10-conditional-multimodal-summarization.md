# Scratchpad: T10 Conditional multimodal summarization

## Card line

- ~~**T10 Conditional multimodal summarization**~~ (asked 2026-11-29) — user: "Implement search-optimized multimodal representation generation using LangChain and ChatOpenAI. Pure text chunks must bypass AI summarization. Chunks containing images, diagrams, tables, mathematical formulas, or mixed content must use the selected summarization prompt version. Persist original chunks, AI inputs, structured outputs, generated searchable text, model identifiers, token usage, latency, costs, and processing status. Handle unreadable or ambiguous content without inventing information. Use bounded concurrency and appropriate retry behavior.". Size: project. Phase: qa. Branch: `feat/t10-conditional-multimodal-summarization`. Scratchpad: `docs/superpowers/scratchpads/t10-conditional-multimodal-summarization.md`. Spec: `docs/superpowers/specs/2026-11-30-t10-summarize-design.md`. Plan: `docs/superpowers/plans/2026-11-30-t10-summarize.md`. Ticket: `docs/tickets/T10-conditional-search-text-generation.md`. Depends on: T09, T05.
  Accept: Text-only chunks make zero model calls and keep their original text; each multimodal chunk gets exactly one structured ChatOpenAI call with the selected prompt version; Each search representation persists AI input without base64, structured output, search text, model ids, token usage, latency, cost or null, and status; failures store no fallback text; Bounded concurrency, transient-only retries and stored warnings are tested, and the run view shows summarize counts and failed chunks from the API

## Card

user: "Implement search-optimized multimodal representation generation using LangChain and ChatOpenAI. Pure text chunks must bypass AI summarization. Chunks containing images, diagrams, tables, mathematical formulas, or mixed content must use the selected summarization prompt version. Persist original chunks, AI inputs, structured outputs, generated searchable text, model identifiers, token usage, latency, costs, and processing status. Handle unreadable or ambiguous content without inventing information. Use bounded concurrency and appropriate retry behavior."
Asked 2026-11-29. Size: project (new table + migration, stage, ai.py, API, UI, E2E, live test). Ticket: docs/tickets/T10-conditional-search-text-generation.md. Spec: docs/superpowers/specs/2026-11-30-t10-summarize-design.md. Plan: docs/superpowers/plans/2026-11-30-t10-summarize.md.
Accept (my call): see backlog card Accept line (3 items: zero calls for text-only / one call per multimodal; persistence without base64 and no fallback; concurrency+retry+warnings tested and run view shows counts).

## Steps

none

## Done

- [x] Size + Accept — (uncommitted, card)
- [x] Spec + plan + drift check — (this commit)
- [x] Isolate worktree — a04e15f
- [x] Task 1 Migration and ORM model — 9facee9
- [x] Task 2 ai.py and structured-output schema — 9facee9
- [x] Task 3 Pure job building (skip rules, messages, cache key) — 8283884
- [x] Task 4 Calling, retry, concurrency, usage and cost — 8283884
- [x] Task 5 Stage, persistence, cache and counts — 114810b
- [x] Task 6 Read API — 3ed0afb
- [x] Task 7 Run view panel and E2E — ab79b26
- [x] Task 8 Live test, docs, env example — 0e65d38
- [x] Final whole-branch review + at most one fix round — a147cfc (rebased)
- [x] QA tests on rebased tip — 7ff2b54 (+ live run 0a9e735)
- [ ] Ship

## Decisions

- my call: Size project — why: new table/migration, stage, ai.py with RAG_FAKE_AI guard, read API, UI, E2E, live test.
- USER CONSTRAINT (binding, overrides the previous line): user pays for OpenAI. All dev/unit/integration/e2e use mocked AI. Live = ONE final verification run, <= 3 summarization calls (1 image, 1 table, 1 formula chunk of the paper), cheapest model config allows, run once, never repeated on retries/QA reruns; a failure is recorded, not retried. Every subagent brief says: no live OpenAI calls. Record real usage, latency, cost in JSON + docs.
- (superseded) User (via coordinator, 2026-11-30): run live tests and a real summarization of the paper multimodal chunks; never print/log/commit the key; copy .env into worktree only for the run, delete after; bounded calls; numbers into a JSON written by the measuring test before docs.
- my call: OPENAI_API_KEY is present in main .env, so AC14 live test runs for real (small: 3 calls); never simulated.

## Open findings

Final review (opus): fix first. Fix round (1 sonnet) on: I1 test_pipeline_recovery.py:256 stage tuple add summarize; I2 e2e/stack/run-view.spec.ts:25,35,37,51 5 -> 6 stages; I3 summarize-panel.tsx:15-18 refetch on stage status change (status in queryKey); m1 summarize.py:209,216 attempt min 1; m2 search-representations.ts:27 show N of total; m3 summarize.py:66 narrow ValueError to ValidationError/OutputParserException; (d) live test sets pricing for gpt-6-luna to documented list price 0.10/0.50 per 1M (docs/research/backend-libraries.md:123) so estimate_cost stores real cost; spike.md notes price entered by hand, not verified against billing.
Verdicts OK: (a) empty cache_key, (b) source_id copy, (c) sha labels, (e) live <= 3 calls (rerun of file = 3 more: run once), (f) RAG_FAKE_AI compose line, (g) no stage-level retry.
- Live run command (lead, once): python3 examples/download_transformer_paper.py; copy .env into worktree; docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker; exec -T worker sh -c cd /repo/backend and python -m pytest -m live and slow tests/integration/test_summarize_live.py -q -s; JSON at examples/data/spike-results/t10-live.json (git-ignored); model gpt-6-luna; max_retries 0, concurrency 1, 3 calls.

## Tests

Live run (once, 2026-11-30): 3 calls HTTP 200, all completed attempt 1; JSON write failed (missing folder, fixed in 0a9e735); rows recovered from the run DB in the container, no repeat. Numbers in docs/spike.md.
b71d45d (rebased 7ff2b54): root causes: recovery test uses FAKE_STAGES (no summarize) so tuple reverted; settings_status free_bytes 0 = Docker VM disk 100% full (lead ran docker builder prune -f, 10.66GB build cache only, no user data); missing-key test now monkeypatches RAG_FAKE_AI=false. Worker integration then 359 passed, 1 failed (disk). Rerun after prune: worker integration 360 passed, 3 skipped (7ff2b54). QA green.
QA a147cfc: unit 315, ruff, fe lint/typecheck OK; Playwright stack-runs(+mobile) 24 passed, stack-summarize(+mobile)+stack-partition(+mobile) 10 passed; worker integration 357 passed, 3 FAILED: test_pipeline_recovery::test_double_delivery_runs_each_stage_once (order), test_settings_status::test_shape_and_real_numbers (assert 0 > 0), test_summarize_stage::test_missing_key_without_fake_is_a_stage_error (stack had RAG_FAKE_AI=1).
ab79b26: API integration 8 pass; frontend lint/typecheck/build pass; Playwright stack-summarize(+mobile) and stack-partition pass (worktree stack, fake AI). stack-runs NOT rerun yet.
114810b: 9 new integration tests pass (host), unit 315; redis-needing tests (pipeline_recovery/sse) not run on host -> QA in compose. Changes beyond plan: image labels use sha256[:12] not artifact id (cache across runs); JSON(none_as_null=True) on ai_input/ai_output/usage/error. Shared Stub/good/api_error in backend/tests/fakes.py.
8283884: unit 315 passed, ruff clean. Job shape {chunk_id, system, user, files, ai_input, cache_key}; run_jobs(save(job, values)); extra code quota (insufficient_quota, not retried); failed rows have no usage/cost/duration; pre-call failure attempt=0. Task 4 tests use a Stub runnable (refusal/parsing_error).
9facee9: unit 262 passed; integration new + test_migrations 40 passed (host); ruff clean. Deviations: cost is sa.Double (ORM drift); test_migrations trigger test uses migration_head fixture.

## External state

- Docker: lead ran only `docker builder prune -f` (unused build cache, 10.66GB). No images, containers or volumes removed; openrag project and its volumes untouched. Never prune volumes or the openrag project.

## Notes

- Research facts (T10): invalid JSON -> ainvoke raises pydantic.ValidationError (no usage); refusal -> parsing_error OpenAIRefusalError; langchain-core fakes lack with_structured_output, so FakeChatModel = BaseChatModel overriding bind_tools; provider model at response_metadata[model_name]; max_completion_tokens sent; RAG_FAKE_AI guard already at backend/app/config.py:58 (test_config.py:38), compose + .env.example already carry it (default false, left as is: my call).
- Research could not uv sync backend/.venv on host (Rosetta uv, onnxruntime); verified against scratch venv at lock pins. Implementers: use arm64 uv or run in worker container.
- Open risks from research: E2E needs HTML table -> Table element from T08 (else .docx fixture); failed stage stores no counts on stage row (API returns counts); stage-detail.tsx generic counts crash on null cost (Task 7 fixes).
- Board: user ran /kanban resume 1 (2026-11-30): T10 is the one card, then the board pauses.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.9.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG). Accept items must each be under 200 characters, no double quotes.
- The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs / stack-runs-mobile need APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright now runs with workers: 1 (shared stage-control file). Slow paper tests run in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- Live OpenAI: AGENTS.md says live tests need OPENAI_API_KEY, otherwise skip; without a key the live part is reported Blocked, never simulated; integration tests mock AI.
- T09 facts: chunks table (migration 0007) with classify-writable columns modalities, summarization_required, classification, status, skip_reason; original columns immutable (trigger), no INSERT OR REPLACE; classify flags image/table/formula chunks summarization_required=true, text-only false; StageError cause+fix; StageContext.write ownership-guarded; T05 prompts (search_text purpose seeded verbatim) + resolve_prompt_version; T06 snapshot holds prompt text, model ids, pricing (no seeded prices -> cost unavailable), summarization group (timeout_s 60, max_retries 1, concurrency); AGENTS.md pdf-group line updated in T09.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes (API + worker); UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config; browser specs sharing stack-global test controls run in one Playwright worker.

## Evidence

- Tests: `worktree stack: docker compose exec -T worker uv run pytest tests/integration -m integration; host unit, ruff, frontend lint/typecheck; Playwright stack-runs, stack-summarize, stack-partition (+mobile)` -> integration 360 passed, 3 skipped; unit 315 passed; Playwright 24 + 10 passed; live 3 of 3 completed (on c16bc47)
- Diff: 26 files changed, 2352 insertions(+), 8 deletions(-)
- Commits: c16bc47 docs: T10 image detail wording; 90907fd T10: live run results (3 calls), test creates results folder; ea074d1 T10: fix QA test preconditions (fake-stage list, missing-key test sets its own env); 5ec5b29 T10 review fixes: summarize stage order in tests, attempt, narrower invalid_output, panel refetch, live price; 5f205d6 T10: live summarize test (3 calls), decisions, limitations, spike entry; edee0e7 T10: Summarize panel in the run view, stack-summarize E2E; 280fdab T10: GET /pipeline-runs/{id}/search-representations; 292e315 T10: summarize stage, upsert persistence, cache copies, counts and integration tests; +2 more
- Open findings: Final review (opus): fix first. Fix round (1 sonnet) on: I1 test_pipeline_recovery.py:256 stage tuple add summarize; I2 e2e/stack/run-view.spec.ts:25,35,37,51 5 -> 6 stages; I3 summarize-panel.tsx:15-18 refetch on stage status change (status in queryKey); m1 summarize.py:209,216 attempt min 1; m2 search-representations.ts:27 show N of total; m3 summarize.py:66 narrow ValueError to ValidationError/OutputParserException; (d) live test sets pricing for gpt-6-luna to documented list price 0.10/0.50 per 1M (docs/research/backend-libraries.md:123) so estimate_cost stores real cost; spike.md notes price entered by hand, not verified against billing. Verdicts OK: (a) empty cache_key, (b) source_id copy, (c) sha labels, (e) live <= 3 calls (rerun of file = 3 more: run once), (f) RAG_FAKE_AI compose line, (g) no stage-level retry. - Live run command (lead, once): python3 examples/download_transformer_paper.py; copy .env into worktree; docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker; exec -T worker sh -c cd /repo/backend and python -m pytest -m live and slow tests/integration/test_summarize_live.py -q -s; JSON at examples/data/spike-results/t10-live.json (git-ignored); model gpt-6-luna; max_retries 0, concurrency 1, 3 calls.
- [x] Text-only chunks make zero model calls and keep their original text — test_text_only_stage_makes_zero_calls, test_text_only_zero_calls_under_two_prompt_versions, test_text_only_row_has_no_call_and_original_text pass
- [x] each multimodal chunk gets exactly one structured ChatOpenAI call with the selected prompt version — test_every_modality_combination_makes_exactly_one_call; live run 3 chunks, 3 calls, all completed on gpt-6-luna
- [x] Each search representation persists AI input without base64, structured output, search text, model ids, token usage, latency, cost or null, and status — test_ai_input_has_ids_and_hashes_no_base64, test_completed_row_stores_model_usage_cost_warnings_formulas, test_cost_is_null_without_pricing
- [x] failures store no fallback text — test_persistent_timeout_fails_with_no_search_text, test_failed_chunks_keep_completed_rows_and_retry_calls_only_failed
- [x] Bounded concurrency, transient-only retries and stored warnings are tested, and the run view shows summarize counts and failed chunks from the API — test_in_flight_calls_never_exceed_concurrency, test_refusal_auth_bad_request_make_one_attempt, test_transient_then_success_is_attempt_two; Playwright stack-summarize(+mobile) pass

## Retro

- Slowed us: QA found 3 worker-integration reds the host run could not show (redis-only test, ambient RAG_FAKE_AI, Docker disk full); the one live run lost its JSON to a missing folder and was recovered from its DB.
- Fix waves: 1
- Open findings at ship: Final review (opus): fix first. Fix round (1 sonnet) on: I1 test_pipeline_recovery.py:256 stage tuple add summarize; I2 e2e/stack/run-view.spec.ts:25,35,37,51 5 -> 6 stages; I3 summarize-panel.tsx:15-18 refetch on stage status change (status in queryKey); m1 summarize.py:209,216 attempt min 1; m2 search-representations.ts:27 show N of total; m3 summarize.py:66 narrow ValueError to ValidationError/OutputParserException; (d) live test sets pricing for gpt-6-luna to documented list price 0.10/0.50 per 1M (docs/research/backend-libraries.md:123) so estimate_cost stores real cost; spike.md notes price entered by hand, not verified against billing. Verdicts OK: (a) empty cache_key, (b) source_id copy, (c) sha labels, (e) live <= 3 calls (rerun of file = 3 more: run once), (f) RAG_FAKE_AI compose line, (g) no stage-level retry. - Live run command (lead, once): python3 examples/download_transformer_paper.py; copy .env into worktree; docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build worker; exec -T worker sh -c cd /repo/backend and python -m pytest -m live and slow tests/integration/test_summarize_live.py -q -s; JSON at examples/data/spike-results/t10-live.json (git-ignored); model gpt-6-luna; max_retries 0, concurrency 1, 3 calls.
Lesson candidate: A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated.
Lesson candidate: Tests that depend on an env switch set it themselves (monkeypatch), never inherit the stack env.

## Release

- Summarize stage: text-only chunks skip the model and keep their original text as search text; image, table, formula and mixed chunks get one structured ChatOpenAI call with the selected search_text prompt version.
- New search_representations table stores AI input (artifact ids and hashes, never base64), parsed output, search text, formula transcriptions, warnings, model and provider model, token usage, latency, cost (null without pricing), status and errors; failed chunks keep no fallback text.
- Bounded concurrency, per-chunk retries for transient errors only, a content cache that skips identical calls, and retry of only failed chunks.
- GET /pipeline-runs/{id}/search-representations and a run view panel with skipped, AI-processed, failed and cache-hit counts, token totals, cost and the failed-chunk list.
- One live run on the paper (3 calls, gpt-6-luna): all completed, 0.0014 USD at the documented list price; details in docs/spike.md.
