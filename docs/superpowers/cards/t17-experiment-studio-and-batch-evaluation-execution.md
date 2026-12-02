# Scratchpad: T17 Experiment Studio and batch evaluation execution

## Card line

- ~~**T17 Experiment Studio and batch evaluation execution**~~ (asked 2026-11-29) — user: "Implement experiments comparing multiple prompt versions, chunking strategies, models, pipeline configurations, and knowledge base index versions. Allow users to define experiment variants through the UI and execute them against the same document corpus and evaluation dataset version. Support batch execution, progress reporting, cancellation, retries, execution history, and per-question results. Persist complete experiment manifests, resolved configurations, prompt versions, dataset versions, index versions, model identifiers, and evaluation methodology. Prevent mutable settings from affecting historical experiment records.". Size: project. Phase: qa. Branch: `feat/t17-experiment-studio-and-batch-evaluation-execution`. Spec: `docs/superpowers/specs/2026-12-01-t17-experiment-studio-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t17-experiment-studio.md`. Scratchpad: `docs/superpowers/scratchpads/t17-experiment-studio-and-batch-evaluation-execution.md`. Ticket: `docs/tickets/T17-experiment-studio.md`. Depends on: T15, T16.
  Accept: Ingestion matrix dry run and launch plan runs with index_variant_key reuse, run cap and unknown-cost handling, via the API and the Experiments UI; An experiment over a dataset version and its variants runs in the worker with fake AI: V x R x C pending rows, live SSE progress, cancel, retry of failed rows only, budget stop; Manifest and snapshots freeze at create: prompt or config edits afterwards change neither the manifest hash nor the worker input

## Card

- **T17 Experiment Studio and batch evaluation execution** (asked 2026-11-29) — user: "Implement experiments comparing multiple prompt versions, chunking strategies, models, pipeline configurations, and knowledge base index versions. Allow users to define experiment variants through the UI and execute them against the same document corpus and evaluation dataset version. Support batch execution, progress reporting, cancellation, retries, execution history, and per-question results. Persist complete experiment manifests, resolved configurations, prompt versions, dataset versions, index versions, model identifiers, and evaluation methodology. Prevent mutable settings from affecting historical experiment records.". Size: ?. Phase: intake. Ticket: `docs/tickets/T17-experiment-studio.md`. Depends on: T15, T16.
Size: project. Spec: docs/superpowers/specs/2026-12-01-t17-experiment-studio-design.md Plan: docs/superpowers/plans/2026-12-01-t17-experiment-studio.md.

## Steps

none

## Done

- [x] Size, spec and plan
- [x] Task 1 Migration, models, settings, generic event appender — 1461a46
- [x] Task 2 Contract fixes in the owner modules — 2b0f094
- [x] Task 3 Ingestion matrix API — acfa8bb
- [x] Task 4 Experiment plan, create and read routes — 5095c0f
- [x] Task 5 Run, cancel, retry and SSE routes — f8a1f45
- [x] Task 6 Worker task loop — edb8a88
- [x] Task 7 Frontend foundation, list page and ingestion-matrix panel — 25a3cfb
- [x] Task 8 Frontend builder, progress page and results — 4e99a9e
- [x] Task 9 Docs, Playwright stack spec and final verification — fdbb4ad
- [x] Final review (final_review, opus): 0 critical, 1 important, 3 minor, Accept 1-3 met
- [x] Fix round — 146964d (lead checked run.py diff)
- [x] QA on rebased tip — 3db27f9 (unit 510, integration 110 pass 2 skip, vitest 125, lint/typecheck clean)
- [ ] Ship

## Decisions

- my call: Size project (20 ACs, 5 tables, worker task, SSE, 3 screens) — why: new design across API, worker and UI.
- my call: Accept line = 3 items condensed from ticket ACs 1-4, 9-16, 8 — why: card needs 1-3 checkable items.
- my call: spec and plan written by one research-role agent — why: lead reads no code (graphify on).
- Task 2 for decisions.md (Task 9): retrieve(snapshot_id) 409 snapshot_mismatch, check_search_rate moved to chat and evidence routes, PreviewOut.planned counts (tokenizer falls back to embedding ENCODING).
- Spec agent findings: retrieve() builds its own snapshot and rate-limits (30/min), fixed in Task 2. Chunk preview lacks call counts, variant_references lacks experiments count (Task 2). tail_events reused unchanged, two append_event copies merged (Task 1). history_sent column added, question_sent stays plain. GET /experiments/{id}/results added. Stack e2e under stack-experiments/. Unverified: EventSourceResponse keep-alive pings (Task 5).

## Open findings

- (documented) two loops started together can fail a follow-up with parent_failed, Retry failed clears it.
- (documented) a failed matrix run keeps its idempotency key: relaunching the pair returns the old run as reuse_in_progress.
- (documented) budget_stopped is final, max_llm_calls is the frozen experiment total.
- (accepted) running pill uses StatusBadge blue Running, not the SVG green Processing. Stack cancel test is timing-based (3/3).
- (not run) live OpenAI experiment run: needs a paid ingestion of the paper.

## Tests

Task 1 (1461a46): unit 491 pass, worktree worker integration 566 pass 7 skip, ruff clean. Worktree compose stack (8100/3200) left running.
Task 2 (2b0f094): unit 491 pass, targeted integration 86 pass 2 skip (worker needs -e APP_ENV=test for chat tests). Frontend lint/typecheck not run: worktree has no node_modules (npm ci needed at task 7).
Task 3 (acfa8bb): unit 495 pass, worker integration matrix/snapshot/launch/preview 46 pass, ruff clean.
Task 4 (5095c0f): unit 503 pass, 12 new integration pass in worker, ruff clean.
Task 5 (f8a1f45): unit 510 pass, experiment create/run/SSE integration 19 pass + test_pipeline_sse, ruff clean. FastAPI 0.165.0 EventSourceResponse pings every 15 s idle (source read).
Task 6 (edb8a88): unit 510 pass, worker integration -k experiment/retrieval/chat/raw_search 109 pass 2 skip (APP_ENV=test), queue e2e through real Redis + spawned Celery worker with fake AI passes. Code was docker compose cp'd into the worktree worker, images not rebuilt.
Task 7 (25a3cfb): frontend lint, typecheck, vitest 121 pass, Playwright UI experiments-list 15 runs pass (route mocks).
Task 8 (4e99a9e): lint, typecheck, vitest 125 pass, e2e/ui experiments 51 pass at 1440/1024/390 (mocks). Screenshots in session scratchpad t8/.
Task 9 (fdbb4ad), worktree stack APP_ENV=test RAG_FAKE_AI=1: ruff clean, unit 510 pass, integration 612 pass 7 skip, lint 0 errors, typecheck clean, vitest 125, UI experiments 54 pass, stack-experiments x3 9 pass, duplicate-row query empty. No live OpenAI run.
Fix round (146964d): unit 510, integration -k experiment 47 pass (rebuilt images), UI experiments 57 pass, typecheck clean.

## External state

none (main at v0.18.0)

## Notes

- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI layout since v0.13.0-v0.15.0: no Documents nav item (KB name opens its documents), KB selector at top left, /pipeline is a five-step stepper (Files, Partitioning, Chunking, Profile and prompts, Review and run), Configuration profiles are tabbed, run view shows per-stage running/done/waiting. New UI follows tabs/phases, not long lists.
- Accept items: no semicolons inside an item (the board splits Accept on semicolons; T14 got counted as 8).
- PDF: examples/data/attention-is-all-you-need.pdf (git-ignored), sha256 bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697, 15 pages, arXiv:1706.03762v7 (2 Aug 2023). pymupdf 2.2 search_for returns list[Rect], case-insensitive. Deps: none to add (pymupdf, python-multipart, npm diff 9.0.0 present).
- Host uv: /usr/local/bin/uv is x86_64 (Rosetta, shell uname x86_64), fails on onnxruntime. ~/.local/bin/uv is arm64: use arch -arm64 ~/.local/bin/uv with an arm64 python (research found arm64 CPython 3.12 in uv cache).
- Prior: T05 eval_judge prompt purpose seeded; T08/T09 element and chunk ids/pages to reference as expected evidence; T15 chat (v0.17.0) uses react-markdown/remark/katex; the owner's stack once failed to ingest the paper (before the v0.15.2 summarize fix).
- Board: user ran /kanban resume (2026-12-01), no card count: runs until the backlog is empty or paused.
- T16 shipped v0.18.0: evaluation datasets (immutable versions, Transformer seed of 24 cases) are what T17 runs against. 2 paper integration tests fail pre-existing (spike JSONs missing).

## Evidence

- Tests: `cd backend && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck && npx vitest run; worker: pytest tests/integration -m integration -k experiment or matrix or retrieval or chat` -> 510 passed (unit), ruff clean, lint 0 errors, typecheck clean, vitest 125 passed, integration 110 passed 2 skipped (on 3db27f9)
- Diff: 72 files changed, 6852 insertions(+), 78 deletions(-)
- Commits: 3db27f9 T17 review fixes: end an experiment once under duplicate loops, budget_stopped not retryable, attempt-guarded row write, frozen idempotency_key and created_at; 3977f6d T17 task 9: experiments docs, stack Playwright spec, Resume only for cancelled; 1cae65d T17 task 8: experiment builder, progress page, results and manifest tabs; budget inputs on the ingestion matrix; 1214698 T17 task 7: experiments list page and ingestion-matrix panel; 0b05148 T17 task 6: experiment worker loop, budget, cancel, retries; queued run re-sends the task; 68c88d3 T17 task 5: run, cancel, retry and SSE routes, idempotency lookup before validation; 59200f7 T17 task 4: experiment plan, create, list, detail and results routes; 92e7710 T17 task 3: ingestion matrix dry run and launch; +2 more
- Open findings: - Fixed in 146964d: duplicate loops made safe (finish_experiment returns while rows running or terminal, useRef guard on Run/Retry/Resume), budget_stopped out of RETRYABLE (409), attempt guard, _FROZEN adds idempotency_key and created_at. Residual (in limitations.md): two loops started together can fail a follow-up with parent_failed, Retry failed clears it. - (minor, Task 9 limitations.md) a failed matrix run keeps its idempotency key: relaunching the pair returns the old run, reported reuse_in_progress (backend/app/experiments/matrix.py). - Task 4: Idempotency-Key replay re-validates first (purged variant gives 422 instead of the existing experiment) — fixed in Task 5 (key looked up first, manifest stores request body, different body same key 409). - Task 5 queued re-send: fixed in Task 6. - Task 6 (Task 9 limitations.md): a retried budget_stopped experiment stops again at once (budget counts all finished rows, max_llm_calls is frozen) — my call: frozen ceiling is the experiment total, document it. Final row write is guarded read-then-set in BEGIN IMMEDIATE, not on_conflict_do_update (same effect). No unit test_experiment_history (covered by integration). - Task 7 follow-ups done in Task 8 (ceiling and max calls inputs, SVG check at 1440/390). - Task 8: running pill uses StatusBadge blue Running, not SVG green Processing (same as pipeline page, accepted). Resume unfinished button shows for cancelled and budget_stopped — budget_stopped would stop at once, fixed in Task 9. - Task 9: stack cancel test is timing-based (slow-marker questions, passed 3/3). Fake fail-once marker keyed by prompt text. - my call: no live OpenAI experiment run — why: a live run needs a real-embedded ready index (ingestion with paid summaries and embeddings), more than the one tiny check budget; the loop is covered with fake AI and live behaviour sits in the T14/T15 functions. Recorded as not run (D11). Manifest currency from judge snapshot only. - (minor, accepted) experiments replace-guard is id-only: an INSERT OR REPLACE clashing only on idempotency_key would delete silently. App never uses INSERT OR REPLACE.
- Note: branch not rebased on main
- [x] Ingestion matrix dry run and launch plan runs with index_variant_key reuse, run cap and unknown-cost handling, via the API and the Experiments UI — test_dry_run_plans_four_and_creates_none, test_launch_reuses_ready_and_is_idempotent, test_matrix_too_large_enqueues_nothing, test_cost_unknown_needs_ack, stack-experiments Playwright 9 passed
- [x] An experiment over a dataset version and its variants runs in the worker with fake AI: V x R x C pending rows, live SSE progress, cancel, retry of failed rows only, budget stop — test_run_creates_all_pending_rows, test_full_run_two_variants_two_reps, test_replay_resume_and_end, test_cancel_mid_run_then_retry, test_retry_failed_only, test_budget_stop_leaves_pending, test_experiment_queue (real Redis and Celery)
- [x] Manifest and snapshots freeze at create: prompt or config edits afterwards change neither the manifest hash nor the worker input — test_prompt_edit_after_create, test_worker_input_ignores_current_settings, test_new_dataset_version_does_not_change_experiment, migration frozen-column triggers

## Retro

- Slowed us: Implementers left uncommitted work while waiting on background monitors (task 2), and the worker image bakes tests so each test change needs a rebuild.
- Fix waves: 1
- Open findings at ship: - Fixed in 146964d: duplicate loops made safe (finish_experiment returns while rows running or terminal, useRef guard on Run/Retry/Resume), budget_stopped out of RETRYABLE (409), attempt guard, _FROZEN adds idempotency_key and created_at. Residual (in limitations.md): two loops started together can fail a follow-up with parent_failed, Retry failed clears it. - (minor, Task 9 limitations.md) a failed matrix run keeps its idempotency key: relaunching the pair returns the old run, reported reuse_in_progress (backend/app/experiments/matrix.py). - Task 4: Idempotency-Key replay re-validates first (purged variant gives 422 instead of the existing experiment) — fixed in Task 5 (key looked up first, manifest stores request body, different body same key 409). - Task 5 queued re-send: fixed in Task 6. - Task 6 (Task 9 limitations.md): a retried budget_stopped experiment stops again at once (budget counts all finished rows, max_llm_calls is frozen) — my call: frozen ceiling is the experiment total, document it. Final row write is guarded read-then-set in BEGIN IMMEDIATE, not on_conflict_do_update (same effect). No unit test_experiment_history (covered by integration). - Task 7 follow-ups done in Task 8 (ceiling and max calls inputs, SVG check at 1440/390). - Task 8: running pill uses StatusBadge blue Running, not SVG green Processing (same as pipeline page, accepted). Resume unfinished button shows for cancelled and budget_stopped — budget_stopped would stop at once, fixed in Task 9. - Task 9: stack cancel test is timing-based (slow-marker questions, passed 3/3). Fake fail-once marker keyed by prompt text. - my call: no live OpenAI experiment run — why: a live run needs a real-embedded ready index (ingestion with paid summaries and embeddings), more than the one tiny check budget; the loop is covered with fake AI and live behaviour sits in the T14/T15 functions. Recorded as not run (D11). Manifest currency from judge snapshot only. - (minor, accepted) experiments replace-guard is id-only: an INSERT OR REPLACE clashing only on idempotency_key would delete silently. App never uses INSERT OR REPLACE.

## Release

Experiments (/experiments): controlled comparisons of prompt versions, chunking configs, models and index variants against one evaluation dataset version.
- Ingestion variants tab: preview and launch a bounded matrix of search-text prompts x chunk configs with planned runs, reuse of identical index variants by index_variant_key, run cap, budget and cost shown as unavailable when unknown.
- Experiment builder (Dataset, Variants, Settings, Plan): explicit, one-factor or Cartesian variants, validation of source manifest, readiness and prompt purpose, plan with planned results, LLM calls and cost before Create, idempotent create.
- Each experiment freezes a manifest (resolved configs, prompt, dataset and index versions, model ids, methodology) and snapshots: later edits never change history.
- Batch execution in one Celery task: V x R x C result rows, fresh context per case, follow-up history, live SSE progress with replay, cancel, retry of failed rows only, budget stop, per-question results and manifest tabs.
- Live run not done: needs a paid ingestion of the paper. New migration 0014 (experiments, experiment_variants, evaluation_runs, evaluation_results, experiment_events). No new dependencies. Docs: docs/experiments.md.
