# Scratchpad: T17 Experiment Studio and batch evaluation execution

## Card
- **T17 Experiment Studio and batch evaluation execution** (asked 2026-11-29) — user: "Implement experiments comparing multiple prompt versions, chunking strategies, models, pipeline configurations, and knowledge base index versions. Allow users to define experiment variants through the UI and execute them against the same document corpus and evaluation dataset version. Support batch execution, progress reporting, cancellation, retries, execution history, and per-question results. Persist complete experiment manifests, resolved configurations, prompt versions, dataset versions, index versions, model identifiers, and evaluation methodology. Prevent mutable settings from affecting historical experiment records.". Size: ?. Phase: intake. Ticket: `docs/tickets/T17-experiment-studio.md`. Depends on: T15, T16.
Size: project. Spec: docs/superpowers/specs/2026-12-01-t17-experiment-studio-design.md Plan: docs/superpowers/plans/2026-12-01-t17-experiment-studio.md.

## Branch
feat/t17-experiment-studio-and-batch-evaluation-execution

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t17-experiment-studio-and-batch-evaluation-execution

## Head
bcae907 (branch base)

## Step
6 Build, task 1 of 9

## Steps
none

## Plan
Tasks 1-9 per plan doc, 1 implementer (sonnet) per task in sequence in the worktree, the lead checks each diff. One final_review (opus) on the whole branch (risk: >300 lines, concurrency, worker). The lead runs targeted tests at QA. One tiny live check at most at the end, by the lead.

## Done
- [x] Size, spec and plan
- [ ] Task 1 Migration, models, settings, generic event appender
- [ ] Task 2 Contract fixes in the owner modules
- [ ] Task 3 Ingestion matrix API
- [ ] Task 4 Experiment plan, create and read routes
- [ ] Task 5 Run, cancel, retry and SSE routes
- [ ] Task 6 Worker task loop
- [ ] Task 7 Frontend foundation, list page and ingestion-matrix panel
- [ ] Task 8 Frontend builder, progress page and results
- [ ] Task 9 Docs, Playwright stack spec and final verification
- [ ] Final review (final_review, opus: over 300 lines, concurrency)
- [ ] QA on rebased tip
- [ ] Ship

## In flight
none

## Next action
Task 1 implementer running.

## Decisions
- my call: Size project (20 ACs, 5 tables, worker task, SSE, 3 screens) — why: new design across API, worker and UI.
- my call: Accept line = 3 items condensed from ticket ACs 1-4, 9-16, 8 — why: card needs 1-3 checkable items.
- my call: spec and plan written by one research-role agent — why: lead reads no code (graphify on).
- Spec agent findings: retrieve() builds its own snapshot and rate-limits (30/min), fixed in Task 2. Chunk preview lacks call counts, variant_references lacks experiments count (Task 2). tail_events reused unchanged, two append_event copies merged (Task 1). history_sent column added, question_sent stays plain. GET /experiments/{id}/results added. Stack e2e under stack-experiments/. Unverified: EventSourceResponse keep-alive pings (Task 5).

## Open findings
none

## Tests
none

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

## Release
none

## Ledger
none
