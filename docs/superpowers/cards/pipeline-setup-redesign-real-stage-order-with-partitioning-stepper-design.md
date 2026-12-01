# Scratchpad: Pipeline setup redesign: real stage order with partitioning, stepper design

## Card line

- ~~**Pipeline setup redesign: real stage order with partitioning, stepper design**~~ (asked 2026-11-30) — user: "Okay, good. It looks okay now. What I didn't like, in Pipeline Explorer on top side I see like a boxes, file, chunking, profile, and prompts. They're not looking good. The design doesn't look good. So I want you to work on it. Also, I did add a file, click upload, and I'm on chunking step. On the right side I see chunk preview, but it says preview need partition. Okay, what it waits? Why it's not partitioning? I mean, what's the process? If it needs partitioning, he can have a demo of like 1-2 partitions. Also, Pipeline Explorer, the top tabs, it started from chunking, which is not correct. It should it should have files, then partitioning, then chunking, and profile and prompts, and then continue. So the problem is I want to show my knowledge on my own retrieval, RAG retrieval, knowledge-based retrieval, but here the process, when the process starts, the person who knows this pipeline thing, you see, this is just a fake. This guy just created with AI. He doesn't have a clue, which is wrong. I want to work on this and make it proper way. We did discuss initially, so how it should be. So our run setup also should be same.". Size: project. Phase: qa. Branch: `feat/pipeline-setup-redesign-real-stage-order-with-partitioning-stepper-design`. Spec: `docs/superpowers/specs/2026-11-30-pipeline-setup-redesign-design.md`. Plan: `docs/superpowers/plans/2026-11-30-pipeline-setup-redesign.md`. Scratchpad: `docs/superpowers/scratchpads/pipeline-setup-redesign-real-stage-order-with-partitioning-stepper-design.md`.
  Accept: Setup stepper is redesigned and ordered Files, Partitioning, Chunking, Profile and prompts, Review and run; the run view lists the real backend stages in PIPELINE_ORDER; Partitioning runs a real sample partition of 1-2 pages in the worker, the chunk preview uses it, and each step says what it does and what it waits for; Run view shows a loading indicator on the running stage, done, waiting or failed per stage, and announces each stage change
  Note (you, 2026-11-30): And also, after clicking run, it started to show a pipeline execution, but I don't see loading icon or something, which process running, some notification or something like that, which one is done, which one is waiting, so that also we need to work on this.

## Card

user: "Okay, good. It looks okay now. What I didn't like, in Pipeline Explorer on top side I see like a boxes, file, chunking, profile, and prompts. They're not looking good. The design doesn't look good. So I want you to work on it. Also, I did add a file, click upload, and I'm on chunking step. On the right side I see chunk preview, but it says preview need partition. Okay, what it waits? Why it's not partitioning? I mean, what's the process? If it needs partitioning, he can have a demo of like 1-2 partitions. Also, Pipeline Explorer, the top tabs, it started from chunking, which is not correct. It should it should have files, then partitioning, then chunking, and profile and prompts, and then continue. So the problem is I want to show my knowledge on my own retrieval, RAG retrieval, knowledge-based retrieval, but here the process, when the process starts, the person who knows this pipeline thing, you see, this is just a fake. This guy just created with AI. He doesn't have a clue, which is wrong. I want to work on this and make it proper way. We did discuss initially, so how it should be. So our run setup also should be same."
Note (you, 2026-11-30): And also, after clicking run, it started to show a pipeline execution, but I don't see loading icon or something, which process running, some notification or something like that, which one is done, which one is waiting, so that also we need to work on this.
Asked 2026-11-30. Size: ? (to size). No ticket file: the user's words and the note are the spec source. Follow-up of the user's UI restructure (shipped v0.13.0, story docs/superpowers/cards/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration.md).

## Steps

none

## Done

- [x] Size + Accept — project, 3 Accept items (my call)
- [x] Spec + plan + drift check
- [x] Isolate worktree — 234a438
- [x] Task 1 Backend sample partition, preview fallback, partition override — bef330c
- [x] Task 2 Stepper redesign, order, stage copy, Review and run — 8ea9e96
- [x] Task 3 Partitioning step with real sample, preview wired — bae8fa6
- [x] Task 4 Run view progress, toasts, stale history fix — 01e9872
- [x] Task 5 Docs — c1f97f4
- [x] Final whole-branch review + at most one fix round — fixes 4c21b10 (rebased; was ca8cf54)
- [x] QA tests on rebased tip — 4eb94a0
- [ ] Ship

## Decisions

- my call (drift check): fifth step Review and run = the user's and then continue; it lists the real PIPELINE_ORDER stages with what each does and the key setting. Partition becomes a run override so the Partitioning step edits real settings. Sample = first 2 pages sliced with pymupdf (installed), partitioned by the existing run_child/enrich in a Celery task, stored as file + partition_samples row keyed by version + partition_inputs hash; amends D16. In-house toasts (no new dependency). Stale Run history fix in scope as part of (e). Nothing else added.
- my call: Size project — why: new backend sample-partition path in the worker, stepper redesign, new Partitioning step, run progress view; several screens + e2e.
- my call: Accept = 3 items (order+design; real sample partition+explanations; run progress+announcements) — why: one per ask group (a,b,d) (c) (e), each <200 chars.

## Open findings

Final review (opus): Accept met, reads like a real RAG pipeline; all 11 findings fixed in 4c21b10 (lead checked). Left, accepted as my call:
- At 390 the stepper scrolls inside its list (current tile centred), no page overflow; tiles 56 px tall (labels wrap).
- Reduced motion shows a static Loader2 glyph on the running tile, not the mockup mark; fast stages batched in one announcement.
- Run view waiting line for partition_not_run (fix item 4) is not browser-checked; counts shown as chips not metric cards.
- KB selector reads Select knowledge base on a run view (pre-existing). One frontend lint warning (unused variable in chunk-preview.spec.ts).

## Tests

- QA on rebased 4c21b10 (worktree stack, --no-deps --workers=1, one project at a time): ruff ok; fe lint (1 warning)/typecheck/vitest/build ok; desktop 27, tablet 14, mobile 13, stack 10, stack-kb 9, stack-mobile 9, stack-documents 9+9, stack-config 10+10, stack-runs 24+24 (test stages); stack-partition 5+5, stack-summarize 1+1, stack-index 1+1, stack-explorer 8x3, stack-vectors 7+6+6 (fake AI); worker integration 475 passed 5 skipped; unit 370 passed, 2 failed in-container (test_errors CORS, spec blockquote: same as v0.13.0, spec file absent in image), test_download_script uncollectable (no examples/). stack-prompts 1 fail + stack-prompts-mobile 1 fail on the long-lived stack (accumulated data); after docker compose down -v of the worktree project: 11 + 10 passed. Lead fix 4eb94a0 (first stepper li no flex-1, even connectors at 1024): stack-runs 24+24, desktop 27 passed; screens qa/pipeline-{1440,1024,390}.png, no overflow.
- Fix ca8cf54: ruff ok; fe lint/typecheck/vitest 87 ok; unit 371 pass, 2 fail (test_download_script no examples/ in image; test_search_text_system_equals_spec_blockquote: spec not in image, pre-existing); partition_sample 12/12; subset 139; Playwright --no-deps stack-runs 24, -mobile 24, stack-partition 5+5, stack-explorer 8. Note: recreate whole stack via start.sh with env, not just worker.
- T4 01e9872: lint/typecheck/vitest 87 ok; stack-runs run-view+pipeline-live 13/13, stack-runs-mobile 24, stack-explorer(+mobile) 8 each, gallery 11; ruff (uvx) clean. Red stack-runs root cause: T1 sample_partition task imported partition before pipeline so the real partition stage overwrote the test stage; fix imports pipeline first (worker.py:72) - reviewer to judge if registration should be fixed at source. Screens scratchpad/t4/.
- T3 bae8fa6: lint (1 warning) typecheck vitest 81 ok; stack-partition(+mobile) 10 passed; stack-runs 2 of 152 fail (run-view.spec.ts:15, pipeline-live.spec.ts:17), also without T3 (T2 had 162 passed): Task 4 owns root cause. Worker-stopped check by hand ok. Screens scratchpad/t3/.
- T2 8ea9e96: lint/typecheck/vitest 81 ok; stack-runs 162 passed, stack-runs-mobile ok, stack-partition(+mobile) 6 passed. Screens scratchpad/t2/ (session scratch dir).
- T1 bef330c: worker integration 470 passed 5 skipped; worker unit 369 passed, 2 failed (test_errors CORS, test_prompt_hash spec path: same 2 failed in-container in v0.13.0, check on main at QA); ruff via uvx clean. Smoke: 4-page PDF hi_res sample 8 s, 2 of 4 pages, 4 elements, preview 200 source sample 2 chunks; TXT 4 s; render_dpi change -> 409 again.

## External state

Docker removed: worktree compose project volumes (app_data, chroma_data, hf_cache of pipeline-setup-redesign-... project) via docker compose down -v from the worktree; nothing of openrag touched. Live OpenAI calls: 0.

## Notes

- T1 deviations: sample file at artifacts/{kb}/{doc}/{version}/samples/{hash}/elements.json (existing deletion cleans it); POST takes optional config_version_id; broker down -> 503 + row failed. partition_pdf has no page-range arg (pymupdf slice used). 409 partition_required message text changed: Task 3 checks. Worktree stack up on 8100/3200 with a smoke KB.
- Board: user moved this card to the top and ran /kanban resume 1 (2026-11-30): this card only, then the board pauses.
- The user's asks (cover all, add nothing): (a) the stepper boxes at the top of /pipeline look bad: real design work, matching the mockup and tokens; (b) the step order is wrong: it must follow the real ingestion pipeline order Files -> Partitioning -> Chunking -> Profile and prompts -> and continue (the stages that follow in the backend: summarization, embedding, indexing as the user saw them in the run); (c) on the chunking step the chunk preview says it needs a partition with no explanation: partitioning must actually run (or a small real sample of 1-2 partitions) so the preview works, and the UI must say what is happening; (d) the flow must read as a real RAG ingestion pipeline to an expert, not a fake; the run setup must be the same; (e) the note: after Run, the execution view needs a loading indicator, which stage is running, done, waiting, and a notification per change.
- Real backend stage order (T07 PIPELINE_ORDER): partition, chunk, classify, summarize, prepare_documents, embed, index, validate (check in code). Partition is CPU-heavy (hi_res ~30-40 s on the paper, ~2.2 GB peak); preview partition of a sample must run in the worker, never the API event loop.
- Known bug from v0.13.0: on a run's page the Run history dropdown keeps saying running after the run completes (pre-existing) — fix it here only if it is part of (e) the run progress view; otherwise leave it.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI state since v0.13.0 (user feedback card): no Documents nav item (KB name opens its documents), KB selector at top left next to the menu, /pipeline is a phased stepper, Configuration profiles are tabbed. New screens must follow that layout (tabs/phases, not long lists). Prior: T11 index variants page, collections per variant (langchain_chroma), embeddings via OpenAIEmbeddings (fake embeddings in tests), tests use their own Chroma database; T12 Pipeline Explorer + Chunk Inspector (ChromaDB tab).

## Retro

- Slowed us: Stage modules registered themselves on import, so the new sample task's import order let the real partition stage replace the test stage and two stack-runs specs went red; a long-lived QA stack also failed prompt specs on leftover data.
- Fix waves: 1
- Open findings at ship: Final review (opus): Accept met, reads like a real RAG pipeline; all 11 findings fixed in 4c21b10 (lead checked). Left, accepted as my call: - At 390 the stepper scrolls inside its list (current tile centred), no page overflow; tiles 56 px tall (labels wrap). - Reduced motion shows a static Loader2 glyph on the running tile, not the mockup mark; fast stages batched in one announcement. - Run view waiting line for partition_not_run (fix item 4) is not browser-checked; counts shown as chips not metric cards. - KB selector reads Select knowledge base on a run view (pre-existing). One frontend lint warning (unused variable in chunk-preview.spec.ts).
Lesson candidate: Stage or plugin registration must not depend on import order; a new entry point that imports one stage module must not change which stage runs.
Lesson candidate: Run the full Playwright QA on a fresh worktree stack (docker compose down -v from the worktree first), never on one the build agents probed.

## Evidence

- Tests: `Playwright 26 projects one at a time --workers=1 on the worktree stack; worker pytest integration + unit; ruff; npm lint/typecheck/vitest/build` -> Playwright all green; integration 475 passed, 5 skipped; unit 370 passed (on 4eb94a0)
- Diff: 52 files changed, 1352 insertions(+), 186 deletions(-)
- Commits: 4eb94a0 fix(pipeline): stepper connectors spread evenly, the first step takes no flex space; 4c21b10 fix(pipeline): review fixes for the setup redesign; 034acae docs: pipeline setup redesign in decisions, limitations and spec; dac74af feat(pipeline): run view shows a spinner on the running stage, Waiting tiles, progress line and stage toasts; 2bb8fb8 feat(pipeline): Partitioning step runs a real sample partition and the chunk preview waits on it; d395c9a feat(pipeline): five-step setup stepper drawn like the mockup tiles, Review and run step; 19131f7 feat(partition): sample partition of the first pages in the worker
- Open findings: Final review (opus): Accept met, reads like a real RAG pipeline; all 11 findings fixed in 4c21b10 (lead checked). Left, accepted as my call: - At 390 the stepper scrolls inside its list (current tile centred), no page overflow; tiles 56 px tall (labels wrap). - Reduced motion shows a static Loader2 glyph on the running tile, not the mockup mark; fast stages batched in one announcement. - Run view waiting line for partition_not_run (fix item 4) is not browser-checked; counts shown as chips not metric cards. - KB selector reads Select knowledge base on a run view (pre-existing). One frontend lint warning (unused variable in chunk-preview.spec.ts).
- Note: branch not rebased on main
- [x] Setup stepper redesigned and ordered Files, Partitioning, Chunking, Profile and prompts, Review and run — run-wizard.tsx STEPS; stepper.tsx shared mockup tiles; run-setup.spec order test; qa/pipeline-1024.png
- [x] Run view lists the real backend stages in PIPELINE_ORDER — lib/stages.ts PIPELINE_ORDER equals pipeline.py:39-49; review-step lists them; explorer timeline 9 tiles in order; opus review met
- [x] Partitioning runs a real 1-2 page sample in the worker, preview uses it, steps say what and wait for — partition.py sample_partition Celery task; chunk_preview sample fallback; chunk-preview.spec 3-page PDF pages 1-2 of 3; smoke 4-page PDF 8 s
- [x] Run view spinner on running stage, done/waiting/failed per stage, announces each change — stage-timeline.tsx animate-spin, status Waiting, use-stage-notices toasts + announcer; run-view.spec 3 new tests; t4 screenshots

## Release

Pipeline setup follows the real ingestion order and shows real work.
- Run setup has five steps drawn like the mockup tiles: Files, Partitioning, Chunking, Profile and prompts, Review and run; each says what the stage does and what it waits for.
- Partitioning runs a real sample partition of the first 2 pages in the worker (pymupdf slice, same partition code as a run); the chunk preview uses it and says it is a sample of pages 1-2 of N.
- Review and run lists the real backend stages in PIPELINE_ORDER with their key settings.
- Run view: spinner on the running stage, Waiting, done with time, failed; progress line; a toast and a screen-reader announcement on each stage change; Run history no longer stays at running.
- Backend: POST/GET /partition-samples, partition_samples table (migration 0010), partition as a run override; stage modules register with setdefault so test stages win in any import order.
