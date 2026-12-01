# Scratchpad: T16 Evaluation dataset management

## Card line

- ~~**T16 Evaluation dataset management**~~ (asked 2026-11-29) — user: "Implement creating, importing, editing, versioning, and managing evaluation datasets through the UI. Support questions, expected answers, expected source evidence, categories, difficulty, and unanswerable questions. Create an initial evaluation dataset using the Transformer research paper. Include text, visual, formula, table, cross-section, and unanswerable questions. Support immutable dataset versions for reproducible experiments.". Size: project. Phase: qa. Branch: `feat/t16-evaluation-dataset-management`. Scratchpad: `docs/superpowers/scratchpads/t16-evaluation-dataset-management.md`. Spec: `docs/superpowers/specs/2026-12-01-t16-evaluation-datasets-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t16-evaluation-datasets.md`. Ticket: `docs/tickets/T16-evaluation-datasets.md`. Depends on: T04, T02.
  Accept: Datasets with questions, expected answers, evidence, category, difficulty and answerable flag are created, imported from CSV or JSON, edited and versioned in the /evaluations UI; Saved versions and cases are immutable: SQLite triggers abort UPDATE, DELETE and INSERT OR REPLACE, identical content is a no-op, a stale parent gets 409 and history shows a diff; The bundled Transformer dataset has 20+ cases from the real paper with text, diagram, formula, table, cross-section and unanswerable cases, and verify_dataset.py exits 0 on the PDF

## Card

user: "Board: pausing (2026-12-01) — after "T16 Evaluation dataset management""
user: "Implement creating, importing, editing, versioning, and managing evaluation datasets through the UI. Support questions, expected answers, expected source evidence, categories, difficulty, and unanswerable questions. Create an initial evaluation dataset using the Transformer research paper. Include text, visual, formula, table, cross-section, and unanswerable questions. Support immutable dataset versions for reproducible experiments."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T16-evaluation-datasets.md. Depends on T04, T02.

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
- [x] QA tests on rebased tip — 73166f0
- [ ] Ship

## Decisions

- my call: Size project — why: migration + 3 tables + triggers, 6 routes, CSV/JSON import, two UI screens, seed dataset + verify script.
- my call: Accept = 3 items (CRUD/import/edit/version UI, immutability+no-op+stale+diff, seed 20+ cases verified) — why: covers the verbatim words, each under 200 chars.
- my call: anchors carry page, section, element kind/label, bbox, quote and document sha256, never element/chunk ids — why: ticket + cross-ticket contract (T16 row) win over the scratchpad note that said cite element ids; the quote is what verify_dataset.py checks on the real PDF.
- my call: verbatim visual -> modality diagram (ticket vocabulary).
- Research calls (spec, all my call): limit/offset paging (repo Page[T]) not page/page_size; seed at backend/app/evaluation/transformer-v1.json (images copy only app/); verify_dataset.py in backend/scripts on host; extra POST /evaluation-datasets/{id}/archive (ticket says archive, no route); optional manifest format field (D23); triggers copy 0003/0004 incl BEFORE INSERT for INSERT OR REPLACE; identical hash to any version returns 200 with it; spec §10 combined labels go in category.
- Drift check (lead): plan covers create, import, edit, version, archive (manage), question/answer/evidence/category/difficulty/answerable, seed with text/diagram(visual)/formula/table/cross_section/unanswerable, immutability. Nothing extra beyond ticket. OK.
- Plan: 1 research agent (sonnet) writes spec+plan; 1 sonnet implementer per plan task; 1 opus final review over the branch (risk: >300 lines, DB immutability); one fix round; lead QA on worktree stack.

## Open findings

none open. Fixed in the one fix round (14581a7, 18fcada): parse_json type checks (422), csv.Error -> 422 invalid_csv, include=cases single version_detail, archived seed shows archived list, manifest dirty by content, Import needs a name for CSV. Accepted limits (docs/limitations.md): KB document picker and PDF page preview not covered by e2e; evidence box not drawn when page size unknown; no single-dataset GET so an archived dataset page shows no pill; IntegrityError->stale_parent backstop untested (BEGIN IMMEDIATE makes it unreachable); oversized CSV header cell still 500 (unlikely).

## Tests

- QA on 73166f0 (worktree stack API 8100 WEB 3200): host unit 488 passed, ruff clean, slow verify_dataset 1 passed, verify_dataset.py 24 cases 0 problems; vitest 119 passed, lint 0 errors, typecheck ok; worker integration -k dataset or migrations 63 passed; Playwright stack-datasets trio 7 passed 2 skipped on a fresh DB (after down -v; empty-state seed import ran at 1440), desktop/tablet/mobile 35 passed after nav spec update (73166f0: Evaluations enabled, tooltip check moved to Experiments T17), stack-prompts + mobile 121 passed.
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

## Evidence

- Tests: `host: uv run pytest -q, ruff check, ruff format --check, pytest -m slow -k verify_dataset, verify_dataset.py; worker: pytest tests/integration -m integration (full once, then -k dataset or migrations); vitest, lint, typecheck; playwright stack-datasets(-tablet,-mobile), desktop, tablet, mobile, stack-prompts(-mobile) --workers=1` -> unit 488 passed; integration 63 passed (full run 528 passed, chat errors env-only and passed with APP_ENV=test, 2 pre-existing paper tests need absent spike results); vitest 119 passed; verify_dataset 24 cases 0 problems; playwright 7+35+121 passed (on 73166f0) (on 73166f0)
- Diff: 45 files changed, 6227 insertions(+), 86 deletions(-)
- Commits: 73166f0 T16: navigation e2e treats Evaluations as enabled; 5097bc7 T16: name required only for CSV imports, archive comment; 21314da T16: validate import top-level types, csv field limit, review nits; 4a27f85 T16: dataset e2e, docs, single CSV validation, real-seed API test; 181731f T16: dataset page, case editor, history and diff; d4e4e0c T16: evaluations list and import UI; 26f78fb T16: Transformer seed dataset (24 cases) and verify_dataset.py; 15720b8 T16: dataset save, import and routes; +2 more
- Open findings: none open. Fixed in the one fix round (14581a7, 18fcada): parse_json type checks (422), csv.Error -> 422 invalid_csv, include=cases single version_detail, archived seed shows archived list, manifest dirty by content, Import needs a name for CSV. Accepted limits (docs/limitations.md): KB document picker and PDF page preview not covered by e2e; evidence box not drawn when page size unknown; no single-dataset GET so an archived dataset page shows no pill; IntegrityError->stale_parent backstop untested (BEGIN IMMEDIATE makes it unreachable); oversized CSV header cell still 500 (unlikely).
- Note: branch not rebased on main
- [x] Datasets with questions, expected answers, evidence, category, difficulty and answerable flag are created, imported from CSV or JSON, edited and versioned in the /evaluations UI — test_dataset_api.py create/import CSV and JSON/versions, evaluation-datasets.spec.ts seed import, bad CSV error table then fixed import, edit and save as r2 at 1440, 1024 and 390
- [x] Saved versions and cases are immutable: SQLite triggers abort UPDATE, DELETE and INSERT OR REPLACE, identical content is a no-op, a stale parent gets 409 and history shows a diff — test_dataset_migration.py 8 immutability probes, test_dataset_api.py identical 200 and stale_parent 409 and v1 rows unchanged, e2e diff shows + and - markers and r1 read only
- [x] The bundled Transformer dataset has 20+ cases from the real paper with text, diagram, formula, table, cross-section and unanswerable cases, and verify_dataset.py exits 0 on the PDF — 24 cases (text 5, diagram 4, formula 5, table 4, cross_section 3, unanswerable 3), test_dataset_seed.py coverage, verify_dataset.py 0 problems on arXiv 1706.03762v7 sha bdfaa68d, opus review checked 11 answers against page text

## Retro

- Slowed us: The UI e2e navigation spec still pinned Evaluations as disabled (T16) and only failed in QA, since per-task runs did not include the desktop, tablet and mobile projects.
- Fix waves: 1
- Open findings at ship: none open. Fixed in the one fix round (14581a7, 18fcada): parse_json type checks (422), csv.Error -> 422 invalid_csv, include=cases single version_detail, archived seed shows archived list, manifest dirty by content, Import needs a name for CSV. Accepted limits (docs/limitations.md): KB document picker and PDF page preview not covered by e2e; evidence box not drawn when page size unknown; no single-dataset GET so an archived dataset page shows no pill; IntegrityError->stale_parent backstop untested (BEGIN IMMEDIATE makes it unreachable); oversized CSV header cell still 500 (unlikely).
Lesson candidate: A screen ticket that flips enabled in nav.ts also updates e2e/ui/navigation.spec.ts in the same task.

## Release

Evaluations (/evaluations): versioned evaluation datasets managed through the UI.
- Create, import (CSV or JSON, dry run with a per-row error table, nothing saved until valid), edit and archive datasets; cases carry question, expected answer, answer criteria, evidence anchors (document sha256, page, section, figure/table/equation label, bbox, verbatim quote), category, difficulty, modality and an answerable flag, plus follow-up links.
- Every save is a new immutable version: SQLite triggers abort UPDATE, DELETE and INSERT OR REPLACE on versions and cases, identical content returns the existing version, a stale parent gets 409, and History compares any two revisions with +/- markers.
- Bundled Transformer dataset (24 hand-written cases from arXiv 1706.03762v7: text, diagram, formula, table, cross-section, unanswerable), checked against the PDF by backend/scripts/verify_dataset.py.
- New migration 0013 (evaluation_datasets, dataset_versions, evaluation_cases). No new dependencies. Docs: docs/evaluation-datasets.md.
