# Scratchpad: T16 Evaluation dataset management

## Card
user: "Board: pausing (2026-12-01) — after "T16 Evaluation dataset management""
user: "Implement creating, importing, editing, versioning, and managing evaluation datasets through the UI. Support questions, expected answers, expected source evidence, categories, difficulty, and unanswerable questions. Create an initial evaluation dataset using the Transformer research paper. Include text, visual, formula, table, cross-section, and unanswerable questions. Support immutable dataset versions for reproducible experiments."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T16-evaluation-datasets.md. Depends on T04, T02.

## Branch
feat/t16-evaluation-dataset-management

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t16-evaluation-dataset-management

## Head
dd3443e (build done)

## Step
7 Review -> QA

## Steps
none

## Done
- [x] Size + Accept — (card edit)
- [x] Spec + plan + drift check — (this commit)
- [x] Isolate worktree — 8f4e140
- [x] Task 1 Migration, models, triggers, settings — c1256b5
- [x] Task 2 Pure dataset functions — 293ed8a
- [x] Task 3 Save, import and routes — 05541e3
- [x] Task 4 Seed dataset and verify_dataset.py — 7814389
- [x] Task 5 Frontend: list and import — 2f79440
- [x] Task 6 Frontend: dataset page, editor, history and diff — bed2fb9
- [x] Task 7 E2E and docs — dd3443e
- [x] Final whole-branch review + at most one fix round — 14581a7, 18fcada
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
QA: full worktree stack (start.sh API_PORT=8100 WEB_PORT=3200), Playwright stack-datasets trio + desktop/tablet/mobile + stack-prompts, workers 1. Task 7 brief must also add the real-seed API test, record unanswerable search terms in docs, and fix the CSV double validation (parse_csv returns typed cases).

## Decisions
- my call: Size project — why: migration + 3 tables + triggers, 6 routes, CSV/JSON import, two UI screens, seed dataset + verify script.
- my call: Accept = 3 items (CRUD/import/edit/version UI, immutability+no-op+stale+diff, seed 20+ cases verified) — why: covers the verbatim words, each under 200 chars.
- my call: anchors carry page, section, element kind/label, bbox, quote and document sha256, never element/chunk ids — why: ticket + cross-ticket contract (T16 row) win over the scratchpad note that said cite element ids; the quote is what verify_dataset.py checks on the real PDF.
- my call: verbatim visual -> modality diagram (ticket vocabulary).
- Research calls (spec, all my call): limit/offset paging (repo Page[T]) not page/page_size; seed at backend/app/evaluation/transformer-v1.json (images copy only app/); verify_dataset.py in backend/scripts on host; extra POST /evaluation-datasets/{id}/archive (ticket says archive, no route); optional manifest format field (D23); triggers copy 0003/0004 incl BEFORE INSERT for INSERT OR REPLACE; identical hash to any version returns 200 with it; spec §10 combined labels go in category.
- Drift check (lead): plan covers create, import, edit, version, archive (manage), question/answer/evidence/category/difficulty/answerable, seed with text/diagram(visual)/formula/table/cross_section/unanswerable, immutability. Nothing extra beyond ticket. OK.
- Plan: 1 research agent (sonnet) writes spec+plan; 1 sonnet implementer per plan task; 1 opus final review over the branch (risk: >300 lines, DB immutability); one fix round; lead QA on worktree stack.

## Open findings
Final review (opus): Accept 1-3 met; 11 seed answers spot-checked vs page text, all match. No Critical. Fix round done (14581a7 by implementer; lead 18fcada: name required only for CSV since JSON may carry its name, comment fixed: archive is one way). Were:
- I1 datasets.py:376-379 parse_json: source_manifest/rubric/name/description not type-checked -> 500; validate, 422 invalid_import.
- I2 datasets.py:384 CSV field > 131072 chars -> csv.Error 500; 422 invalid_csv.
- M1 evaluation_datasets.py:357-362 include=cases calls version_detail 3x per version.
- M2 page.tsx:87 + evaluation_datasets.py:239 seed button after archived seed -> 409 dataset_archived forever.
- M3 dataset-view.tsx:90 dirty compares manifest length only.
- M4 import-form.tsx:139 Import enabled with empty new-dataset name -> 422 name_required.
Older notes:
- Task 2: parse_csv calls validate_cases and the route validates again (CSV validated twice) - review whether acceptable. Own Issue model (prompts Issue is prompt-specific). extra_cells issue code not in spec. Task 3 kept the double CSV validation (route revalidates only when parse_csv found no issues); root fix = parse_csv returns typed cases (~8 test lines). Task 5: added VersionOut.answerable_count and Created.created bool (API), FileDropZone accept/multiple/hint props; pills reuse StatusBadge colours; table text 12px not 9px (my call: readability); lead saw import dialog at 1440: Import button half below dialog fold (dialog scrolls?) - check in QA. Task 6: KB-dependent anchor doc select / PDF preview untested (no KB on worktree stack), evidence box not drawn (page size unknown, says so), no single-dataset GET so archived page shows no pill, seed dataset on worktree DB now r4; lead viewed 1440 cases + history diff screenshots: OK. Task 7: CSV double validation root-fixed (parse_csv returns typed cases, validates once vs existing manifest); real-seed API test added; e2e stack-datasets trio 6 passed 3 skipped (empty-state seed test only runs on empty stack); stack-prompts 21 passed (diff extraction); desktop/tablet/mobile UI projects not run (need standalone build on :3100) - run in QA. IntegrityError->stale_parent backstop untested (BEGIN IMMEDIATE makes it unreachable).

## Tests
- Full integration (worker, dd3443e): 528 passed, 5 skipped; 26 errors in test_chat_flow/test_conversations_api = env only (need -e APP_ENV=test; rerun with it + dataset tests on 18fcada: 52 passed); 2 failed pre-existing test_chunk_paper/test_partition_paper need examples/data/spike-results/t08,t09-paper.json which exist nowhere (not T16).
worktree baseline: arch -arm64 ~/.local/bin/uv run pytest -q -p no:warnings -> 414 passed (8f4e140). Venv synced with --python ~/.local/share/uv/python/cpython-3.12.13-macos-aarch64-none/bin/python3.12. PDF copied to worktree examples/data/.

## External state
none

## Notes
- Seed: 24 cases, 67 anchors; text 5, diagram 4, formula 5, table 4, cross_section 3, none 3 (tf-010 GPT-5, tf-023 licence, tf-024 electricity; searched terms listed in Task 4 report: GPT/OpenAI/LLM, licen/Apache/BSD/GPL/open source/copyright, energy/kWh/watt/carbon/CO2/electric/emission/joule/power consumption, MIT only in words, permission only p1 notice). Follow-ups tf-004,011,014,019,020,021. verify_dataset.py exit=0, 24 cases 0 problems. Paper quirks: 6.1 says 41.0 vs table 41.8 (tf-008); 5.4 announces three regularizations, describes two (tf-022); tf-019 FLOPs arithmetic labelled. Table/figure anchors box captions.
- Tests after task 4: unit 484 passed; worker integration -k dataset or migrations 62 passed (7814389). Worktree api up on :8100, frontend npm ci done.
- Board: user ran /kanban resume 2 (2026-12-01): T15 shipped (v0.17.0), T16 is the second and last card, then the board pauses.
- PAID: the user paid for that failing call. Reproduce with a recorded/fake response (unit/integration with a stubbed transport returning the same kind of body), never by calling OpenAI again. At most one live verification call at the very end, only if nothing else can prove the fix, run once.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI layout since v0.13.0-v0.15.0: no Documents nav item (KB name opens its documents), KB selector at top left, /pipeline is a five-step stepper (Files, Partitioning, Chunking, Profile and prompts, Review and run), Configuration profiles are tabbed, run view shows per-stage running/done/waiting. New UI follows tabs/phases, not long lists.
- Accept items: no semicolons inside an item (the board splits Accept on semicolons; T14 got counted as 8).
- The initial dataset on the Transformer paper: questions, expected answers and expected source evidence must come from the paper itself (read the real pages/elements from the partition output, cite real element ids/pages), never invented facts; generating questions with a paid LLM is not needed — write them by hand from the paper text. Unanswerable questions must be genuinely unanswerable from the paper. Never commit the PDF or full-page crops.
- Worktree stack: .env copied from .env.example (no key) in worktree; worker up via `API_PORT=8100 WEB_PORT=3200 docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml up -d --build --wait worker` (project t16-evaluation-dataset-management). Integration: `docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec -T worker sh -c 'cd /repo/backend && uv run pytest tests/integration -m integration -q -k X'` (UV_PROJECT_ENVIRONMENT=/opt/venv, UV_NO_SYNC=1 so it uses live code). Common brief: scratchpad dir brief-common.md (session temp).
- PDF: examples/data/attention-is-all-you-need.pdf (git-ignored), sha256 bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697, 15 pages, arXiv:1706.03762v7 (2 Aug 2023). pymupdf 2.2 search_for returns list[Rect], case-insensitive. Deps: none to add (pymupdf, python-multipart, npm diff 9.0.0 present).
- Host uv: /usr/local/bin/uv is x86_64 (Rosetta, shell uname x86_64), fails on onnxruntime. ~/.local/bin/uv is arm64: use arch -arm64 ~/.local/bin/uv with an arm64 python (research found arm64 CPython 3.12 in uv cache).
- Prior: T05 eval_judge prompt purpose seeded; T08/T09 element and chunk ids/pages to reference as expected evidence; T15 chat (v0.17.0) uses react-markdown/remark/katex; the owner's stack once failed to ingest the paper (before the v0.15.2 summarize fix).

## Release
none

## Ledger
none
