# Scratchpad: T18 Evaluation metrics and experiment comparison dashboard

## Card
- **T18 Evaluation metrics and experiment comparison dashboard** (asked 2026-11-29) — user: "Implement the evaluation metrics required by the specification. Support retrieval quality, answer correctness, faithfulness, citation accuracy, abstention behavior, latency, token consumption, and cost. Build side-by-side experiment comparison, aggregate metrics, per-question drill-down, configuration differences, and failure analysis. Preserve evaluation prompt versions, scoring methodology, and judge model information. Distinguish deterministic metrics from LLM-judged metrics. Never fabricate results or populate dashboards with simulated metrics presented as actual measurements.". Size: ?. Phase: intake. Ticket: `docs/tickets/T18-evaluation-metrics-comparison.md`. Depends on: T17.
Size: project. Spec: docs/superpowers/specs/2026-12-01-t18-evaluation-metrics-design.md (pending). Plan: docs/superpowers/plans/2026-12-01-t18-evaluation-metrics.md (pending).

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan (research agent writing spec + plan)

## Steps
none

## Done
- [ ] Size, spec and plan

## In flight
none

## Next action
Wait for the spec+plan agent, then drift check, link on card, commit, approval spec gate.

## Decisions
- my call: Size project (17 ACs, 3 tables, judge worker task, 6 routes, results page + Overview card) — why: new design across API, worker and UI.
- my call: Accept line = 3 items condensed from ticket ACs 1-6, 7-10, 11-13/16 — why: card needs 1-3 checkable items.
- my call: spec and plan written by one research-role agent (sonnet) — why: lead reads no code (graphify on), same as T17.

## Open findings
none

## Tests
none

## External state
none (main at v0.19.0)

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
- T17 shipped v0.19.0 (Experiments screen, per-question results, frozen manifest). Its story: docs/superpowers/cards/t17-experiment-studio-and-batch-evaluation-execution.md. T18 builds metrics and comparison on those results.

## Release
none

## Ledger
none
