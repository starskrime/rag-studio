# Scratchpad: T18 Evaluation metrics and experiment comparison dashboard

## Card line

- ~~**T18 Evaluation metrics and experiment comparison dashboard**~~ (asked 2026-11-29) — user: "Implement the evaluation metrics required by the specification. Support retrieval quality, answer correctness, faithfulness, citation accuracy, abstention behavior, latency, token consumption, and cost. Build side-by-side experiment comparison, aggregate metrics, per-question drill-down, configuration differences, and failure analysis. Preserve evaluation prompt versions, scoring methodology, and judge model information. Distinguish deterministic metrics from LLM-judged metrics. Never fabricate results or populate dashboards with simulated metrics presented as actual measurements.". Size: project. Phase: qa. Branch: `feat/t18-evaluation-metrics-and-experiment-comparison-dashboard`. Spec: `docs/superpowers/specs/2026-12-01-t18-evaluation-metrics-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t18-evaluation-metrics.md`. Scratchpad: `docs/superpowers/scratchpads/t18-evaluation-metrics-and-experiment-comparison-dashboard.md`. Ticket: `docs/tickets/T18-evaluation-metrics-comparison.md`. Depends on: T17.
  Accept: Deterministic metrics (Recall@K, MRR, citation validity, evidence accuracy, abstention, p50/p95, tokens, cost, failure rate) match a hand-calculated fixture and missing data shows unavailable; A fake-provider judge stores one blinded judgment per succeeded result with prompt version, model and usage, is idempotent, retries failures, and human reviews override it labelled human; The results page has a sortable leaderboard, filters, per-question drilldown with answer, prompt and config diffs, accessible charts with data tables, and CSV, JSON and Markdown exports with hashes

## Card

- **T18 Evaluation metrics and experiment comparison dashboard** (asked 2026-11-29) — user: "Implement the evaluation metrics required by the specification. Support retrieval quality, answer correctness, faithfulness, citation accuracy, abstention behavior, latency, token consumption, and cost. Build side-by-side experiment comparison, aggregate metrics, per-question drill-down, configuration differences, and failure analysis. Preserve evaluation prompt versions, scoring methodology, and judge model information. Distinguish deterministic metrics from LLM-judged metrics. Never fabricate results or populate dashboards with simulated metrics presented as actual measurements.". Size: ?. Phase: intake. Ticket: `docs/tickets/T18-evaluation-metrics-comparison.md`. Depends on: T17.
Size: project. Spec: docs/superpowers/specs/2026-12-01-t18-evaluation-metrics-design.md. Plan: docs/superpowers/plans/2026-12-01-t18-evaluation-metrics.md.

## Steps

none

## Done

- [x] Size, spec and plan
- [x] Task 1 Migration, models, settings and the small owner-module fixes — 0eb5b1d
- [x] Task 2 Pure metric functions and the hand-calculated fixture — 98eae12
- [x] Task 3 Metric persistence, aggregate view, case view and drilldown — ed50d53
- [x] Task 4 Judge, task, reviews and the fake provider — fc8a0c7
- [x] Task 5 Exports, Overview route and the diagnostic baseline — ce98709
- [x] Task 6 Frontend foundation, results page, leaderboard and charts — 102c491
- [x] Task 7 Frontend drilldown, comparison diffs, review, judge actions, Overview card — e1328d5
- [x] Task 8 Documentation, Playwright stack spec and final verification — e53f9da
- [x] Final review (final_review, opus) — Accept 1 met, 2 met with gaps, 3 partly met, 0 Critical, 5 Important
- [x] Fix round (1 implementer, sonnet) — f8bf72a
- [x] QA on rebased tip — f8bf72a
- [ ] Ship

## Decisions

- my call: no live OpenAI check for T18 — why: user pays, judge path fully exercised with the fake provider, live judge run documented Blocked (D11) in docs/evaluation.md.
- my call: I5 fixed via SECURITY_BOUNDARIES appended at render (code), not a new seed prompt version — why: applies to every existing version and DB without a migration, prompt text versions stay immutable.
- my call: Size project (17 ACs, 3 tables, judge worker task, 6 routes, results page + Overview card) — why: new design across API, worker and UI.
- my call: Accept line = 3 items condensed from ticket ACs 1-6, 7-10, 11-13/16 — why: card needs 1-3 checkable items.
- my call: spec and plan written by one research-role agent (sonnet) — why: lead reads no code (graphify on), same as T17.
- Drift check: plan adds nothing unasked (no significance, win/loss, judge images, judge SSE, stored exports deferred). Accepted.
- Spec calls: results views extend T17 GET /experiments/{id}/results via view=rows|aggregate|cases. Judge progress polled (SSE closes on terminal). Structural abstention (no selected_sources) deterministic, judged abstention separate. Judgment rows status-moving, trigger freezes succeeded. Recharts 3.10.1 + ui/chart.tsx already present, no new dep. Stack e2e at frontend/e2e/stack-comparison/experiment-comparison.spec.ts.

## Open findings

Final review: all 5 Important and 6 Minors fixed in f8bf72a (lead checked judge.py start guard). Left, in docs/limitations.md: two POSTs before the first claim can still overlap two judge tasks, a hard-killed worker leaves running rows until redelivery, Overview not scoped to KB.
- (Task 6) judge run flow only mock-tested. Sorting client-side. fake_provider banner fixed in Task 7.
- (Task 7) navigation.spec stale since T17 enabled Experiments: Task 8 removed the disabled-item test. Overview Recent experiments renders only once a KB is selected. Review walks getCases page 1 (<=200) ignoring filters. 1440 split pane cramped with 3 variants. Prompt diff reads snapshot prompts.answer.template, not /prompt-versions. Review tab hides filters and judge tiles for blinding.
- (Task 5) untested: judge_include_images=true wording, a diagnostic run completing to a ready variant, leaderboard diagnostic=true. Fake-provider flag = rag_fake_ai or fake* model id. Markdown renderer inline in export().
- (Task 3, minor) drilldown match_basis only on the first candidate covering each anchor (candidate_hits stores no basis) — backend/app/evaluation/reports.py case_drilldown. Fix in fix round if final review agrees.
- (Task 3) fake model never cites: drilldown test inserts a citation by hand. bbox_frac tested only as null. view=cases abstained = all succeeded reps abstained.

## Tests

Task 1 (0eb5b1d): unit 511 pass, ruff clean, worker integration migration/runs/overview 95 pass + fixed test 43 pass. Worktree stack up on 8100/3200.
Task 2 (98eae12): unit 519 pass, ruff clean. Fixture change: Q4 cites valid S1 so not abstained, correct-abstention 0/1 (docs/evaluation.md in Task 8 copies the fixture derivation). aggregate_variant row shape {repetition,status,answerable,total_ms,usage,cost_usd,metrics,judge}, ingestion cost left to Task 3.
Task 3 (ed50d53): unit 519, worker integration -k evaluation_results/experiment/chat/elements/chunks 115 pass 3 skip, ruff clean. reports.py: ensure_metrics, aggregate, cases_grid, case_drilldown, blind_labels, ingestion_cost. chunk_places extracted to api/elements.py. Stack api image is stale (rebuild before curl/e2e).
Task 4 (fc8a0c7): unit 523 pass, ruff clean. Worker integration -k judge/evaluation/experiment/results/summarize 93 pass 1 skip (lead rerun on fc8a0c7). Fixed test_evidence_unavailable (delete was skipped by an or-expression).
Task 5 (ce98709): unit 526 pass, ruff clean, worker integration export/overview/diagnostic/judge/evaluation_results 37 pass. judge_include_images now read in reports.aggregate to set faithfulness limitation (closed Task 4 gap).
Task 6 (102c491): frontend lint 0 errors (2 warnings), typecheck clean, vitest 130 pass, Playwright e2e/ui/experiment-results.spec.ts 12/12 (desktop, tablet, mobile). Screenshots: scratchpad dir results-1440.png, results-390.png (lead viewed 1440, matches tokens).
Task 7 (e1328d5): vitest 133, lint/typecheck clean, unit 526, ruff clean, integration aggregate/export/results 21 pass, Playwright new drilldown/overview/results specs pass 1440/1024/390, UI suite desktop+mobile 101 pass 2 fail (navigation.spec, pre-existing at clean HEAD).
Task 8 (e53f9da): ruff clean, unit 527 pass, worker integration 656 pass 7 skip 0 fail, frontend lint/typecheck ok, vitest 133, UI desktop/tablet/mobile 147 pass 51 skip 0 fail, stack-comparison* 18/18, stack-experiments desktop 3/3 (needs RAG_TEST_STAGES off). Not run: verification curls, section 11 acceptance walk, stack-experiments tablet/mobile. Branch 64 files +5438 -174.
QA on rebased tip f8bf72a (worktree stack 8100/3200, fake AI): unit 529 pass, ruff check+format clean, worker integration -k judge/evaluation/results/export/overview/diagnostic/experiment/prompt 164 pass, lint 0 errors, typecheck 0, vitest 133, Playwright UI results/drilldown/overview/navigation desktop+mobile 49 pass 13 skip, stack-comparison + mobile 18 pass.

## External state

none (main at v0.19.0)

## Notes

- Spec research: no abstain flag stored, derivable as no selected sources (chat.py:482). Chunk and anchor bboxes both PDF points top-left, no conversion. selected_sources has no text: judge reloads chunks, purged chunk -> evidence_unavailable. Fake chat model needs a judge branch. IngestIn needs extra=forbid for AC14 422 (backend/app/api/runs.py). langchain-openai 1.8.5 structured output pattern as summarize.py:551. Latest migration 0014, T18 adds 0015. Judge timeout/retries from snapshot generation group (verify).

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

## Evidence

- Tests: `cd backend && uv run pytest tests/unit -q && ruff check/format; worker integration -k judge/evaluation/results/export/overview/diagnostic/experiment/prompt; frontend lint, typecheck, vitest; Playwright UI results/drilldown/overview/navigation desktop+mobile and stack-comparison+mobile (worktree stack, fake AI, f8bf72a)` -> unit 529 passed, integration 164 passed, vitest 133 passed, Playwright UI 49 passed 13 skipped, stack-comparison 18 passed (on f8bf72a)
- Diff: 67 files changed, 5529 insertions(+), 178 deletions(-)
- Commits: f8bf72a T18 fix round: judge concurrency, judge polling, batched metric insert, ingestion diff, fenced judge answer; c3e1b28 T18 task 8: docs, stack comparison spec, final verification; b698f2d T18 task 7: drilldown, comparison diffs, review, judge actions, Overview card; f50268e T18 task 6: results page, leaderboard and charts; 943b535 T18 task 5: exports, Overview route and the diagnostic baseline; 46859e6 T18 task 4: judge, task, reviews and the fake provider; a3fd64b T18 task 3: metric persistence, aggregate and case views, drilldown; e6b99e3 T18 task 2: pure metric functions and the hand-calculated fixture; +1 more
- Open findings: Final review: all 5 Important and 6 Minors fixed in f8bf72a (lead checked judge.py start guard). Left, in docs/limitations.md: two POSTs before the first claim can still overlap two judge tasks, a hard-killed worker leaves running rows until redelivery, Overview not scoped to KB. - (Task 6) judge run flow only mock-tested. Sorting client-side. fake_provider banner fixed in Task 7. - (Task 7) navigation.spec stale since T17 enabled Experiments: Task 8 removed the disabled-item test. Overview Recent experiments renders only once a KB is selected. Review walks getCases page 1 (<=200) ignoring filters. 1440 split pane cramped with 3 variants. Prompt diff reads snapshot prompts.answer.template, not /prompt-versions. Review tab hides filters and judge tiles for blinding. - (Task 5) untested: judge_include_images=true wording, a diagnostic run completing to a ready variant, leaderboard diagnostic=true. Fake-provider flag = rag_fake_ai or fake* model id. Markdown renderer inline in export(). - (Task 3, minor) drilldown match_basis only on the first candidate covering each anchor (candidate_hits stores no basis) — backend/app/evaluation/reports.py case_drilldown. Fix in fix round if final review agrees. - (Task 3) fake model never cites: drilldown test inserts a citation by hand. bbox_frac tested only as null. view=cases abstained = all succeeded reps abstained.
- Note: branch not rebased on main
- [x] Deterministic metrics match a hand-calculated fixture and missing data shows unavailable — backend/tests/unit/test_metrics.py hand-calc fixture test and null-with-reason checks pass (unit 529), leaderboard shows unavailable with reason (experiment-results.spec.ts)
- [x] Fake-provider judge stores one blinded idempotent judgment per succeeded result, retries failures, human reviews override — backend/tests/integration/test_judge.py (idempotent, retry, budget stop, concurrent POST, evidence unavailable, review override) pass in 164 integration
- [x] Results page has sortable leaderboard, filters, drilldown with answer, prompt and config diffs, accessible charts with data tables, CSV JSON Markdown exports with hashes — e2e/ui experiment-results and experiment-drilldown specs plus e2e/stack-comparison/experiment-comparison.spec.ts (exports with dataset hash) pass, 49 + 18

## Retro

- Slowed us: The previous card lead and its Task 4 implementer were killed mid-work, and the final review found 5 Important issues (judge concurrency, judge polling, SQLite param limit, ingestion diff, unfenced judge answer) that took one fix round.
- Fix waves: 1
- Open findings at ship: Final review: all 5 Important and 6 Minors fixed in f8bf72a (lead checked judge.py start guard). Left, in docs/limitations.md: two POSTs before the first claim can still overlap two judge tasks, a hard-killed worker leaves running rows until redelivery, Overview not scoped to KB. - (Task 6) judge run flow only mock-tested. Sorting client-side. fake_provider banner fixed in Task 7. - (Task 7) navigation.spec stale since T17 enabled Experiments: Task 8 removed the disabled-item test. Overview Recent experiments renders only once a KB is selected. Review walks getCases page 1 (<=200) ignoring filters. 1440 split pane cramped with 3 variants. Prompt diff reads snapshot prompts.answer.template, not /prompt-versions. Review tab hides filters and judge tiles for blinding. - (Task 5) untested: judge_include_images=true wording, a diagnostic run completing to a ready variant, leaderboard diagnostic=true. Fake-provider flag = rag_fake_ai or fake* model id. Markdown renderer inline in export(). - (Task 3, minor) drilldown match_basis only on the first candidate covering each anchor (candidate_hits stores no basis) — backend/app/evaluation/reports.py case_drilldown. Fix in fix round if final review agrees. - (Task 3) fake model never cites: drilldown test inserts a citation by hand. bbox_frac tested only as null. view=cases abstained = all succeeded reps abstained.
Lesson candidate: A bulk SQLite insert of computed rows uses executemany, never one multi-row VALUES statement, so it stays under the 32766 parameter limit.

## Release

Experiment results and comparison (/experiments/{id}/results): metrics computed from stored results, side by side per variant.
- Deterministic metrics persisted per result: Recall@K, MRR, citation validity, evidence accuracy (bbox overlap), structural abstention, p50/p95 latency, tokens, query, judge and ingestion cost, failure rate. Checked against a hand-calculated fixture. Missing data is null with a reason, never zero.
- LLM judge (faithfulness, correctness, judged abstention): one blinded judgment per succeeded result, idempotent, failed rows retried, budget stop, prompt version, model, usage and cost stored, candidate answer fenced as data. Human reviews override it and are labelled human.
- Results page: sortable leaderboard with deterministic, judge and human badges and config hash chips, filters in the URL, accessible charts with data tables, per-question drilldown with answer, prompt and config diffs (ingestion, retrieval, generation), blinded review tab, judge progress, fake-provider banner.
- CSV, JSON and Markdown exports (aggregate or cases) with dataset, config and prompt hashes, CSV injection guard. Overview shows recent experiments. Diagnostic raw-text baseline route.
- Live judge run not done (paid, documented Blocked). New migration 0015. No new dependencies. Docs: docs/evaluation.md.
