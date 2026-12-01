# Scratchpad: T12 Pipeline Explorer and original content inspector

## Card
user: "Board: pausing (2026-11-30) — after "T12 Pipeline Explorer and original content inspector""
Asked 2026-11-29. Size: project (my call: 3 backend read routes + Pipeline Explorer, Chunk Inspector, PdfEvidenceViewer, Overview UI). Ticket: docs/tickets/T12-pipeline-explorer-chunk-inspector.md. Depends on T11 (shipped v0.11.0).

## Branch
feat/t12-pipeline-explorer-and-original-content-inspector

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t12-pipeline-explorer-and-original-content-inspector

## Head
42c0b750aa1fcd53674225465ed5ef06e40c8542

## Step
8 Ship

## Steps
none

## Plan
- Spec + plan: 1 research agent (sonnet): verify react-pdf / react-resizable-panels against frontend/package.json pins, existing read routes T07-T11.
- Lead drift-checks against the verbatim words.
- Build: 1 implementer (sonnet) per plan task, TDD, no live OpenAI.
- Review: 1 final_review (opus) whole branch (risk: >300 lines, sanitization/security), one fix round.
- QA: lead on worktree compose stack (worker integration, Playwright one project at a time, screenshots 1440/1024/390).

## Done
- [x] Size + Accept — (uncommitted)
- [x] Spec + plan + drift check — (this commit)
- [x] Isolate worktree — 050d650
- [x] Task 1 Backend read models: run chunk list, bbox_frac, overview — 393e477
- [x] Task 2 Backend GET /chunks/{id} — 428f1ae
- [x] Task 3 Explorer shell, live timeline, run actions, history — f891e93
- [x] Task 4 Stage output list, modality filter, inspectors, summarize panel — 52a943d (+8e5ad3a table-html)
- [x] Task 5 PdfEvidenceViewer and PDF pane — c88fa3b
- [x] Task 6 Chunk Inspector /chunks/[id] — 872d2eb
- [x] Task 7 Overview ingestion screen — cf86319
- [x] Task 8 E2E specs, responsive gate, docs — a9116ff
- [x] Final whole-branch review (opus): ready after fixes
- [x] Fix round (review 1-6, c, V1-V5) — 42c0b75 (rebased)
- [x] QA tests on rebased tip — 42c0b75
- [ ] Ship

## In flight
none

## Next action
board.py ship, then finish by hand (tag, archive, Shipped line, push, cleanup, notify).

## Decisions
- my call (review verdicts): a not an issue; b accept + one limitations line; c fix (backend sends a StageMetric per stage, delete STAGE_ORDER); d fix (return cost/currency); e,g,j accept; f fix text; h,i not issues; k accept as limitation; l fix duplication per finding 6.
- my call: accept spec calls: bbox_frac computed server-side on elements route, null on rotated pages (limitation); /runs/[id] redirects to /pipeline?run= (update stack/run-view spec); PDF pane collapsible under split panes; 9 timeline tiles though SVG draws 6; E2E split fake-AI real-stage vs test-stage projects; fixture tiny.pdf. Drift check: all verbatim items (history, snapshots, image previews, tables, formulas, AI req/resp, LangChain, embedding, skipped vs processed, retry/cancel, artifacts) mapped to tasks; nothing extra beyond ticket.
- my call: Size project; Accept line = 3 items covering Explorer, Chunk Inspector tabs, PDF boxes/Overview/responsive — why: ticket ACs 1-14 group into these three.

## Open findings
- All review findings fixed in 1f84aeb (rebased 42c0b75); lead checked tabs.tsx data-[state=active] (Radix) and explorer-1024 screenshot.
- Opus review: I1 cost stored (SearchRepresentationRow.cost/currency) but not returned; limitations line wrong. M2 history select keeps item/status. M3 rotated note text. M4 summarize-stage chunk query disabled -> no PDF boxes. M5 TableHtml allows style attr -> FORBID_ATTR style. M6 duplication: router.replace vs useUrlParams (explorer.tsx:100, chunk-inspector.tsx:139), page size 50 hardcoded, two redact functions.
- Lead visual check (screenshots): V1 Important explorer-390 header crushed (breadcrumb k / /, title D.., subtitle re...) - actions must wrap below title <768. V2 chunk tabs cut at 1440 (Embe...) - tab list must scroll/wrap visibly. V3 chunk header Pages · table with empty page for non-PDF -> unavailable. V4 chunk-ai-input-1440: Search Text tab underlined while AI Input content shown - check active indicator. V5 Prepare documents tile icon squashed by 2-line label.
- Task 5: tiny.pdf boxed element + two zoom levels unverified (QA in worker). Rotated note fires on any null bbox_frac. Non-PDF caption cannot scroll iframe to range (D23 limitation -> limitations.md).
- Task 4: summarize inspector Cost row always Cost unavailable (GET /chunks/{id} ai.usage has no cost; T10 stores per-chunk cost? verify). Stage artifact refs shown as text (no id).
- Task 7: frontend lib/overview.ts STAGE_ORDER duplicates backend PIPELINE_ORDER to name positional null slots of stage_metrics (review verdict: return stage name in each slot instead?). / now redirects to /overview; e2e/ui/navigation.spec.ts updated, not run.
- Task 6: chunk-inspector left pane is a stand-in (assets + source element list) until Task 5 PdfEvidenceViewer; snapshot link points to /pipeline?run= (not the snapshot sheet).
- Task 3: /runs/[id] redirect; StageTimeline got optional line prop; stageCount returns unavailable; timeline renders API stage rows (9 real = PIPELINE_ORDER, 6 in test stages). Playwright not yet run.
- Integration tests not run on host (no chroma): test_run_chunk_list_api, test_overview_api, test_chunks_api -> run in worker in QA. (overview lambda tidied in 428f1ae.)
- Task 2: chunk_detail calls read_json(elements_enriched) unconditionally -> 404 partition_not_run if missing (review verdict). variant_id only KB-checked; foreign-run variant gives chroma record_missing. Seed in test_prepare_embed_stages.py changed to uuid5 chunk ids.
- risks from research: hi_res on tiny.pdf may yield no boxed element (Task 5 verifies first); rendered_messages keys and code_revision source unverified (Task 2 reads first); offline toggle vs EventSource timing; Chroma.get on missing id (chromadb 1.5.9).

## Tests
QA at 42c0b75: unit 342 passed; ruff clean; worker integration 432 passed 4 skipped; vitest 76; lint/typecheck clean; playwright stack-explorer 8, -tablet 16, -mobile 24 passed; stack-documents 82 passed 52 skipped; desktop 27 passed.
Task 8 at a9116ff: stack-explorer(+tablet,mobile) 24 passed (48 screenshots frontend/test-results/screenshots); stack-runs 15+15; stack-partition 4+4; stack-summarize 1+1; stack-documents 9+9 (1 skipped); ui nav 35 passed; worker integration -k chunk/overview/elements/prepare_embed 37 passed; unit 342 passed; vitest 76; ruff/lint/typecheck clean.

## External state
- Docker daemon went down mid Task 8 (~21 min before review): owner's openrag-* containers exited (143/137), not touched or restarted by us; volumes intact. Report to user.
- Worktree compose stack up (fake AI, test stages off) for QA.

## Notes
- Chunk detail reasons: no_ready_variant, chunk_not_indexed, variant_purged, variant_failed, chroma_unreachable, record_missing. rendered_messages keys system,user,section_path; code_revision = snapshot.canonical.code.git_revision; logging.redact() public.
- Host uv: use `arch -arm64 ~/.local/bin/uv` (default uv cannot install onnxruntime).
- Board: user ran /kanban resume 1 (2026-11-30): T12 is the one card, then the board pauses.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config; browser specs sharing stack-global test controls run in one Playwright worker; create the output folder before a paid one-shot test; tests set the env switches they depend on.
- Prior: T07 /pipeline is the run wizard and /runs/[id] the live run view; T08 elements list/detail API + GET /artifacts/{id} (raw/enriched JSON, crops), element items are plain dicts (type them in T12); T09 chunks with source elements, offsets, bboxes, asset_refs, association, POST /chunk-preview; T10 summaries per chunk (AI input/output, search text, model, tokens, cost, status) + read API; T11 index variants page, LangChain documents, embeddings, collections. The run view links elements as raw JSON — T12 owns the full inspector, PDF viewer and bounding-box overlay.

## Evidence

- Tests: `cd backend && uv run pytest -q (342 passed) && ruff check/format; worker: uv run pytest tests/integration -m integration (432 passed, 4 skipped); frontend lint, typecheck, vitest (76 passed); playwright stack-explorer/-tablet/-mobile, stack-documents, desktop --workers=1` -> 432 passed, 4 skipped in 277.63s; playwright stack-explorer-mobile 24 passed (on 42c0b75)
- Diff: 65 files changed, 3010 insertions(+), 322 deletions(-)
- Commits: 42c0b75 fix(t12): review fixes; 54a0e1c test(t12): explorer and live e2e specs, responsive gate, docs; fix explorer crash, PDF box offset, timeline overflow; 1a8c10e feat(t12): PdfEvidenceViewer with bbox overlays, PDF pane in explorer and chunk inspector; 712aee6 feat(t12): stage output list, modality filter, element/chunk/summarize inspectors; 0eb9fac feat(t12): overview ingestion screen and nav flip; bbc215d feat(t12): chunk inspector with eight tabs; 2ec1228 feat(t12): TableHtml sanitized table renderer; 9b5eff5 feat(t12): pipeline explorer shell, live timeline, run history and actions; +2 more
- Open findings: - All review findings fixed in 1f84aeb (rebased 42c0b75); lead checked tabs.tsx data-[state=active] (Radix) and explorer-1024 screenshot. - Opus review: I1 cost stored (SearchRepresentationRow.cost/currency) but not returned; limitations line wrong. M2 history select keeps item/status. M3 rotated note text. M4 summarize-stage chunk query disabled -> no PDF boxes. M5 TableHtml allows style attr -> FORBID_ATTR style. M6 duplication: router.replace vs useUrlParams (explorer.tsx:100, chunk-inspector.tsx:139), page size 50 hardcoded, two redact functions. - Lead visual check (screenshots): V1 Important explorer-390 header crushed (breadcrumb k / /, title D.., subtitle re...) - actions must wrap below title <768. V2 chunk tabs cut at 1440 (Embe...) - tab list must scroll/wrap visibly. V3 chunk header Pages · table with empty page for non-PDF -> unavailable. V4 chunk-ai-input-1440: Search Text tab underlined while AI Input content shown - check active indicator. V5 Prepare documents tile icon squashed by 2-line label. - Task 5: tiny.pdf boxed element + two zoom levels unverified (QA in worker). Rotated note fires on any null bbox_frac. Non-PDF caption cannot scroll iframe to range (D23 limitation -> limitations.md). - Task 4: summarize inspector Cost row always Cost unavailable (GET /chunks/{id} ai.usage has no cost; T10 stores per-chunk cost? verify). Stage artifact refs shown as text (no id). - Task 7: frontend lib/overview.ts STAGE_ORDER duplicates backend PIPELINE_ORDER to name positional null slots of stage_metrics (review verdict: return stage name in each slot instead?). / now redirects to /overview; e2e/ui/navigation.spec.ts updated, not run. - Task 6: chunk-inspector left pane is a stand-in (assets + source element list) until Task 5 PdfEvidenceViewer; snapshot link points to /pipeline?run= (not the snapshot sheet). - Task 3: /runs/[id] redirect; StageTimeline got optional line prop; stageCount returns unavailable; timeline renders API stage rows (9 real = PIPELINE_ORDER, 6 in test stages). Playwright not yet run. - Integration tests not run on host (no chroma): test_run_chunk_list_api, test_overview_api, test_chunks_api -> run in worker in QA. (overview lambda tidied in 428f1ae.) - Task 2: chunk_detail calls read_json(elements_enriched) unconditionally -> 404 partition_not_run if missing (review verdict). variant_id only KB-checked; foreign-run variant gives chroma record_missing. Seed in test_prepare_embed_stages.py changed to uuid5 chunk ids. - risks from research: hi_res on tiny.pdf may yield no boxed element (Task 5 verifies first); rendered_messages keys and code_revision source unverified (Task 2 reads first); offline toggle vs EventSource timing; Chroma.get on missing id (chromadb 1.5.9).
- Note: branch not rebased on main
- [x] /pipeline real counts, 9-stage timeline, live SSE reconnect, modality filter, retry, cancel, history, URL state — e2e stack-explorer/pipeline-stage-drilldown.spec.ts 8 passed at 42c0b75; test_run_chunk_list_api; screenshots explorer-*.png
- [x] /chunks/<id> eight tabs from GET /chunks/{id} incl. skipped reason and Chroma-down 200 — drilldown spec switches all 8 tabs + reload; unit test_chunk_detail; integration test_chunks_api (404/422, cross-KB 404, chroma down)
- [x] PDF boxes on the right page, Overview real counts and p50/p95, no overflow at 1440/1024/390 — spec pdf boxes at two zoom levels on tiny.pdf; test_overview_metrics + test_overview_api; scrollWidth<=clientWidth in stack-explorer, -tablet, -mobile (24 passed)

## Retro

- Slowed us: UI tasks 3-7 passed lint, typecheck and vitest but three real bugs (explorer crash, 63 px box offset, mobile overflow) surfaced only in the Task 8 browser run; the Docker daemon also restarted once mid-run.
- Fix waves: 1
- Open findings at ship: - All review findings fixed in 1f84aeb (rebased 42c0b75); lead checked tabs.tsx data-[state=active] (Radix) and explorer-1024 screenshot. - Opus review: I1 cost stored (SearchRepresentationRow.cost/currency) but not returned; limitations line wrong. M2 history select keeps item/status. M3 rotated note text. M4 summarize-stage chunk query disabled -> no PDF boxes. M5 TableHtml allows style attr -> FORBID_ATTR style. M6 duplication: router.replace vs useUrlParams (explorer.tsx:100, chunk-inspector.tsx:139), page size 50 hardcoded, two redact functions. - Lead visual check (screenshots): V1 Important explorer-390 header crushed (breadcrumb k / /, title D.., subtitle re...) - actions must wrap below title <768. V2 chunk tabs cut at 1440 (Embe...) - tab list must scroll/wrap visibly. V3 chunk header Pages · table with empty page for non-PDF -> unavailable. V4 chunk-ai-input-1440: Search Text tab underlined while AI Input content shown - check active indicator. V5 Prepare documents tile icon squashed by 2-line label. - Task 5: tiny.pdf boxed element + two zoom levels unverified (QA in worker). Rotated note fires on any null bbox_frac. Non-PDF caption cannot scroll iframe to range (D23 limitation -> limitations.md). - Task 4: summarize inspector Cost row always Cost unavailable (GET /chunks/{id} ai.usage has no cost; T10 stores per-chunk cost? verify). Stage artifact refs shown as text (no id). - Task 7: frontend lib/overview.ts STAGE_ORDER duplicates backend PIPELINE_ORDER to name positional null slots of stage_metrics (review verdict: return stage name in each slot instead?). / now redirects to /overview; e2e/ui/navigation.spec.ts updated, not run. - Task 6: chunk-inspector left pane is a stand-in (assets + source element list) until Task 5 PdfEvidenceViewer; snapshot link points to /pipeline?run= (not the snapshot sheet). - Task 3: /runs/[id] redirect; StageTimeline got optional line prop; stageCount returns unavailable; timeline renders API stage rows (9 real = PIPELINE_ORDER, 6 in test stages). Playwright not yet run. - Integration tests not run on host (no chroma): test_run_chunk_list_api, test_overview_api, test_chunks_api -> run in worker in QA. (overview lambda tidied in 428f1ae.) - Task 2: chunk_detail calls read_json(elements_enriched) unconditionally -> 404 partition_not_run if missing (review verdict). variant_id only KB-checked; foreign-run variant gives chroma record_missing. Seed in test_prepare_embed_stages.py changed to uuid5 chunk ids. - risks from research: hi_res on tiny.pdf may yield no boxed element (Task 5 verifies first); rendered_messages keys and code_revision source unverified (Task 2 reads first); offline toggle vs EventSource timing; Chroma.get on missing id (chromadb 1.5.9).
Lesson candidate: A UI task is not done until its screen has been opened on the worktree stack in a browser at one desktop and one mobile width.

## Release
- Pipeline Explorer at /pipeline?run=: real metric cards, clickable stage timeline with live SSE updates and a Reconnecting indicator, run history, snapshot sheet, Retry and confirmed Cancel; selections (stage, modality, item, pdf) live in the URL. /runs/{id} redirects here.
- Stage outputs: element and chunk lists with modality filters, element inspector (category, page, box fractions, table HTML sanitized, image crops, formula uncertainty), summarize panel with skipped (text-only) vs AI processed vs failed, side-by-side original vs generated text, usage and cost, per-chunk retry.
- Chunk Inspector at /chunks/{id} with eight tabs (Original, Search Text, AI Input, AI Output, LangChain Document, Embedding, ChromaDB Payload, Provenance); Chroma outages degrade only the payload tab.
- Shared PdfEvidenceViewer with page-fraction bounding-box overlays; non-PDF sources show the original document view.
- Overview screen with ingestion counts, runs by status, recent runs and failures, per-stage p50/p95.
- New read APIs: GET /chunks/{id}, GET /pipeline-runs/{id}/chunks, GET /overview/ingestion; elements carry bbox_frac.

## Ledger
none
