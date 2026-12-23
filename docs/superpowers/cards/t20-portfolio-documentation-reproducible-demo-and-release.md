# Scratchpad: T20 Portfolio documentation, reproducible demo and release

## Card line

- **T20 Portfolio documentation, reproducible demo and release** (asked 2026-11-29) — user: "Create the final professional GitHub README, architecture diagrams, setup instructions, API documentation, technical decisions, screenshots, demonstration workflow, limitations, and reproducible examples. Document actual benchmark and evaluation results obtained from the Transformer paper. Explain architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, configuration snapshots, and evaluation methodology. Verify installation from a clean environment. Prepare the initial release according to the project’s OpenKanban shipping workflow.". Size: project. Phase: build. Spec: `docs/superpowers/specs/2026-12-22-t20-portfolio-docs-release-design.md`. Plan: `docs/superpowers/plans/2026-12-22-t20-portfolio-docs-release.md`. Ticket: `docs/tickets/T20-portfolio-docs-release.md`. Depends on: T19. Scratchpad: `docs/superpowers/scratchpads/t20-portfolio-documentation-reproducible-demo-and-release.md`. Branch: `feat/t20-portfolio-documentation-reproducible-demo-and-release`.
  Accept: README, architecture, API and configuration docs match the code, links and diagrams verified by test or render; Results, screenshots and demo video come from one real run on the Transformer paper, with model ids, counts and hashes; A fresh clone installs and starts healthy using only the README steps, with measured times recorded
  Note (you, 2026-12-22): "Go ahead"
  Note (you, 2026-12-22): "Agpl" (answer to the licence question: release the repository under AGPL-3.0)

## Card

User words (verbatim, they win; asked 2026-11-29): "Create the final professional GitHub README, architecture diagrams, setup instructions, API documentation, technical decisions, screenshots, demonstration workflow, limitations, and reproducible examples. Document actual benchmark and evaluation results obtained from the Transformer paper. Explain architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, configuration snapshots, and evaluation methodology. Verify installation from a clean environment. Prepare the initial release according to the project’s OpenKanban shipping workflow."
Released 2026-12-22 by the user: "Go ahead". Ticket: docs/tickets/T20-portfolio-docs-release.md. Size: project

## Steps

- [x] 1 generated API and configuration reference, docs test (no cost)
- [x] 2 README and architecture diagrams (no cost)
- [x] 3 clean install check (no cost)
- [x] 4 the paid run: results, screenshots, demo video
- [x] 5 limitations, licence if chosen, secret scan, release preparation (no cost)

## Done

- [x] Size (project)
- [x] Spec and plan
- [x] Build
- [x] Review
- [x] Final review and QA
- [ ] Ship

## Decisions

- my call (Lead): paid OpenAI calls only for the real Transformer-paper results and demo, cheapest configured models, one run each — why: the user said "use economic" and approved T20 after being told it needs a few paid calls.
- my call: cut from the ticket, reasons in the spec: readme_results script, committed openapi.json, experiments-howto.md, clean_clone_check.sh, mmdc dependency, claims-audit file, 1.0.0 version strings. LICENSE and THIRD_PARTY_NOTICES wait for the owner.
- my call: five tasks in one card, not split: about 14 text files plus generated media, and the release needs all of them together.
- my call: ship as v0.42.0. `board.py ship` only bumps minor (or patch) from the latest tag; v1.0.0 would need the owner's word and a hand-made tag.
- my call: task 4 uses gpt-6-luna for summaries, answers and judge, one ingestion, 24 cases x 2 answer-prompt versions, ceiling $0.50 for the experiment.
- paid estimate: about 111 chat calls without retries (12 summaries, 48 answers, 48 judge, 3 chat). Known part about $0.014 (T10 live run, README experiment, hand-entered prices). Judge and embedding cost unknown, so the total is unknown.

- my call (Lead): release as v0.42.0 through the normal ship, not v1.0.0, unless the owner asks for v1.0.0.
- my call: "matching version strings" means backend/pyproject.toml, frontend/package.json and the OpenAPI version are equal (all 0.1.0 now) — why: the spec cuts bumping them, the git tag is the release version.
- my call: model defaults in configuration.md name the environment variable and its fallback — why: the file must not depend on the machine that generates it.
- my call: `test_errors.py` now adds its throwaway routes per test, not at import — why: they leaked into the shared app's schema and broke the drift test in a full run.
- my call (Lead): one second paid ingestion, stop at about 170 paid calls in all, no third ingestion.
- my call: default output limits raised, summarization and generation 1024 -> 4096 (fdcb694) — why: reasoning tokens count toward the limit and 5 of 12 summaries were truncated.
- my call: rewrite limit raised 256 -> 4096 too — why: reasoning can use up 256 tokens and silently fall back to the original question; not measured.
- my call: terminal-status stop lives in the capture spec, not waitForRun — why: retry callers would see the old failed status.
- my call: README table lists the weak metrics too, not only HEADLINE — why: unfavourable results must be visible.

- my call (Lead): SPDX id AGPL-3.0-only — why: the owner named version 3 terms and no "or later".
- my call: no UI change for the mobile leaderboard or the Overview's "unavailable" metrics — why: neither is broken; the second is by design and is now in docs/limitations.md.

## Open findings

- Final review (2026-12-23, 0a5dded, whole branch against main, 37 files, none deleted): PASS. No Critical or Important finding. Every item in the user's words is covered, nothing unrequested, no guard or test removed. The one fix is R8 below.
- Review (2026-12-22, branch diff once): no Critical or backend finding; docs wording only, one fix round:
  - R1 FIXED c0b4a61: README results table: "0.717949 (21/39)" reads as a wrong ratio; n and denominator not explained there.
  - R2 FIXED c0b4a61: README "Known limitations" and docs/limitations.md:5 say the prompts did not abstain; the README results say all six answers decline in words. Same fact, conflicting wording.
  - R3 FIXED c0b4a61: README Cost: the 5 cut-off calls are among the 123; only their cost is missing.
  - R4 FIXED c0b4a61: THIRD_PARTY_NOTICES.md:39: "not compatible with the AGPL" is an unsupported legal conclusion.
  - R5 FIXED c0b4a61: README:33: the worker image is not large because of layout models (they download into a volume) but because of PyTorch and NVIDIA CUDA libraries (about 4.4 of 8.33 GB measured in site-packages).
  - R6 FIXED c0b4a61: THIRD_PARTY_NOTICES.md Models: PyMuPDF's small layout ONNX files ship inside its wheel in the API and worker images.
  - R7 no fix: run timestamps are 2026-12-23 UTC, docs say 2026-12-22 (local date).
  - R8 FIXED 0a5dded: `-m integration` also selected 5 `live` tests (715 of 1383). tests/integration/conftest.py no longer adds the integration mark to a live test; 710 of 1384 now, `integration and live` selects none, `-m live` still 5. No command changes needed. Guard: tests/unit/test_markers.py, seen failing first.
  - CLOSED in final review: the judge has no output limit, claim correct (backend/app/evaluation/judge.py:293-298 passes none); experiment-results-mobile.png viewed, fine.
- Review, leaderboard at 1440 px: it SCROLLS, not clipped (wrapper overflow-x-auto, scrollWidth 1627, clientWidth 1126, scrollLeft reaches 501; no page overflow).
- Task 5, licence: LICENSE (AGPL-3.0 text), THIRD_PARTY_NOTICES.md, README section, decisions.md entry, SPDX id in both manifests. Not legal advice. The worker image pulls 15 proprietary NVIDIA packages (torch -> cuda-toolkit); the repo ships none of them. PyMuPDF Layout has its own licence terms: see THIRD_PARTY_NOTICES.md.
- Task 5, secret scan: no real key in 695 tree files, 2942 history blobs on all refs and all commit messages. Two hits, both test dummies: backend/tests/integration/test_experiment_create_api.py and backend/tests/unit/test_embedding_connections.py. Limits: own regex scanner (gitleaks and trufflehog not installed), .env not read, git-ignored files not scanned.
- Task 5, screenshots (all 8 viewed, none changed): overview.png shows the experiment metrics as "unavailable" (headline only for one-variant experiments); vector-explorer.png has uneven stat card heights; experiment-results.png cuts the leaderboard's last columns at 1440 px (not checked whether the table scrolls).
- Paid in task 4: 123 chat calls (12 of them the failed first ingestion), recorded cost $0.068286. Not recorded: usage of 5 truncated calls, embedding call count, client auto-retries.
- Results v1/v2: judge correctness 0.854/0.875, faithfulness 1.0/1.0 (24/24), recall@8 0.968 both, evidence accuracy 0.718/0.737, structural abstention 0 of 3 both, judge abstention 0 of 3 / 1 of 3, p95 latency 20368/3985 ms. No superiority claim.
- Structural abstention misses answers that decline in words (in docs/limitations.md).
- Chat answers can show formulas as raw LaTeX (in README limitations). Not changed.
- The mobile screenshot does not show the leaderboard: capture position only, not clipped. At 390x844 it starts at y=905 and scrolling shows it; no horizontal page overflow.
- The low default summary limit is fixed in fdcb694.
- /prompts at 1440x900: the page scrolls into blank space (scrollHeight 1084). Not changed.
- Docker disk: 12.3 GB free of 58.4 GB after task 3 (25.3 GB before it, 15.2 GB after the build). Another no-cache build needs about 10 GB.
- Documents table at 1440 px: the Ingestion column is cut off when the detail pane is open. Not changed.
- Five operations have no usable response schema in the code; `docs/api.md` shows "untyped" (2 file downloads, retrieval search, dataset import, experiment export). Not changed: outside task 1.
- `origin` is already a PUBLIC GitHub repo with no licence; ship pushes main and the tag there.
- Licence options (read 2026-12-22 from PyPI metadata of the locked versions, package-lock.json and arXiv; not legal advice):
  - Facts: PyMuPDF 2.2 (direct, main dependency: api and worker images) is "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License", the only copyleft direct Python dependency; the others are MIT, BSD-3-Clause or Apache-2.0. Frontend direct dependencies are MIT, ISC, Apache-2.0, BSD-3-Clause, and dompurify (MPL-2.0 or Apache-2.0). The npm lockfile also has 14 transitive LGPL-3.0-or-later packages and one CC-BY-4.0.
  - Paper: arXiv 1706.03762 uses arXiv's non-exclusive distribution licence, which gives us no right to redistribute. It is downloaded on demand; no PDF and no full-page crops in the repo.
  - (a) AGPL-3.0 for the repo: compatible with PyMuPDF, no code change. RECOMMENDED.
  - (b) an Artifex commercial licence: any repo licence, costs money (price not checked).
  - (c) replace PyMuPDF (for example pypdfium2, untried), then MIT or Apache-2.0: a separate card.
  - (d) no licence for now: nobody gets reuse rights, weak for a portfolio.
  - Not checked: installed PyMuPDF metadata (PyPI metadata used), pymupdf4llm and pymupdf-layout (no licence declared on PyPI), Python transitive packages, model weights, the llama.cpp image.

## Tests

Ship preparation (567423e, one docs paragraph through export_docs.py): test_docs.py 20 passed, ruff check and format clean. The full suite runs in ship.
Final review and QA (0a5dded), no paid calls, empty key, fake AI, own project t20-final-fake (8420/3420), now removed:
- Host: unit 668 passed; ruff check and format clean; lint and typecheck exit 0; Vitest 148 passed.
- Integration, whole suite: 707 passed, 3 skipped, 0 failed. Skips: the sample paper is not in the image (2), the embeddings router serves no model (1).
- Playwright --workers=1, desktop and mobile: stack-partition 10, stack-summarize 2, stack-index 2 passed.
- How: the worker container ran the paid stack's worker image, because a second build did not fit the disk. App code, migrations and uv.lock are identical to HEAD; pyproject.toml, tests/integration/conftest.py and tests/unit/test_markers.py were copied in from HEAD.
- Not run: live, slow, comparison/sweep tablet and mobile; no frontend build in this step. The clean install (a07eb86) was not repeated: since then start.sh, compose, Dockerfiles, uv.lock and .env.example are unchanged, manifests gained only the licence field.
Review (c0b4a61), fake AI, own project t20-review-fake (8300/3300), now removed:
- Host: unit 667 passed; ruff check and format clean; lint and typecheck exit 0; Vitest 148 passed.
- Integration, whole suite once: 707 passed, 7 skipped, 1 FAILED (test_embed_live, FileNotFoundError before any API call: my dummy key defeated its no-key skip). That file with an empty key: 1 skipped. The whole suite was not rerun.
- Playwright --workers=1: experiments (3 projects) 12 passed; config, explorer, comparison, sweep 112 passed; stack-runs + mobile 56 passed, 1 FAILED (run-embedding-model.spec.ts, 507 disk_full: Docker VM had 2.4 GB free, the app keeps 5 GB). After freeing 7.5 GB of my own build cache (9.9 GB free), that spec alone, with an empty key: 1 passed. For that rerun the worker used the paid stack's worker image (same app code and packages, only pyproject.toml licence metadata differs).
- Not run: stack-partition, stack-summarize, stack-index, comparison/sweep tablet and mobile.
Task 5 (4e1e642): backend unit 667 passed, ruff check and format clean, frontend lint and typecheck exit 0, Vitest 148 passed, frontend build exit 0; one limitations.md line added after that, test_docs rerun, 20 passed. Not run: integration, live, slow, Playwright.
Task 4 (b701864): backend unit suite 667 passed (test_docs included); integration on throwaway Redis and Chroma, only test_config_api, test_config_store, test_experiment_create_api, test_ingestion_matrix_api: 50 passed; ruff check and format clean; frontend lint and typecheck exit 0. Staged diff scanned: no key, personal path or PDF. All 8 screenshots and 12 demo frames viewed. Not run: the other integration tests, live, slow, Vitest, the UI Playwright projects.
Task 4, partial (4166bc3): capture spec passed 3 rehearsals with fake AI (3 tests each), tsc and eslint clean, ruff check and format clean. Backend unit: 662 passed, 3 FAILED, all in test_docs.py because the real results do not exist yet. Real run: failed at summarize; no experiment, judge, chat, screenshots or demo.
Task 3 (a64932f): clean clone of a07eb86, no key, own project and ports 8417/3417, exit 0. No-cache build 141 s, first start to healthy 20 s, unchanged restart 19 s, after a backend change 23 s (base images and package cache were warm). Images: worker 8.33 GB, api and migrate 1.35 GB each, frontend 215 MB. Six services healthy, /ready 200 all ok, UI opened with Playwright, knowledge base created, sample paper loaded, no console errors. Torn down, other projects' Docker objects unchanged. No quick start defect found. Backend unit suite 662 passed, test_docs 16 passed, ruff clean. Not run: quick start steps 3 and 4 (need a key), integration, live, slow, frontend suites.
Task 2 (a07eb86): backend unit suite 662 passed before two last README wording edits, test_docs 16 passed after them; ruff check and format clean; Mermaid blocks rendered with mermaid-cli and the three required diagrams viewed. Not run: integration, live, slow, frontend; no stack started, so the quick start steps were checked against the code only.
Task 1 (4a5febf): backend unit suite 662 passed; ruff check and format clean. Drift test also passes with other OPENAI_* model values and fails on an edited api.md. No broken links found in the existing docs. Not run: integration, live, slow, frontend.

## External state

Paid stack stopped with `docker compose down` (volumes kept), port 3100 freed. Nothing of this card runs.

## Notes

none

## Evidence

- Tests: `backend unit + ruff + integration (-m integration, empty key, fake AI); frontend lint, typecheck, vitest; Playwright stack-partition/-summarize/-index with mobile, --workers=1` -> 0a5dded: unit 668 passed; integration 707 passed, 3 skipped, 0 failed; Vitest 148 passed; Playwright 14 passed; ruff, lint, typecheck clean. Integration and Playwright used the paid stack's worker image (same app code) with HEAD's test files copied in (on 0a5dded)
- Diff: 37 files changed, 4029 insertions(+), 66 deletions(-)
- Commits: 0a5dded test: the documented integration run no longer selects paid live tests (T20); c0b4a61 docs: review fixes for image size, abstention, cost and notices wording (T20); 4e1e642 docs: AGPL-3.0-only licence, third-party notices, current limitations (T20 task 5); b701864 docs: real Transformer paper results, screenshots and demo (T20 task 4); dc09242 docs: results page states the failed first ingestion; fdcb694 fix: default output limits leave room for reasoning tokens; 4166bc3 wip(kanban): T20 task 4 capture spec and results renderer, paid run stopped at summarize; a64932f docs: measured clean install timings in the README; +3 more
- Open findings: - Final review (2026-12-23, 0a5dded, whole branch against main, 37 files, none deleted): PASS. No Critical or Important finding. Every item in the user's words is covered, nothing unrequested, no guard or test removed. The one fix is R8 below. - Review (2026-12-22, branch diff once): no Critical or backend finding; docs wording only, one fix round: - R1 FIXED c0b4a61: README results table: "0.717949 (21/39)" reads as a wrong ratio; n and denominator not explained there. - R2 FIXED c0b4a61: README "Known limitations" and docs/limitations.md:5 say the prompts did not abstain; the README results say all six answers decline in words. Same fact, conflicting wording. - R3 FIXED c0b4a61: README Cost: the 5 cut-off calls are among the 123; only their cost is missing. - R4 FIXED c0b4a61: THIRD_PARTY_NOTICES.md:39: "not compatible with the AGPL" is an unsupported legal conclusion. - R5 FIXED c0b4a61: README:33: the worker image is not large because of layout models (they download into a volume) but because of PyTorch and NVIDIA CUDA libraries (about 4.4 of 8.33 GB measured in site-packages). - R6 FIXED c0b4a61: THIRD_PARTY_NOTICES.md Models: PyMuPDF's small layout ONNX files ship inside its wheel in the API and worker images. - R7 no fix: run timestamps are 2026-12-23 UTC, docs say 2026-12-22 (local date). - R8 FIXED 0a5dded: `-m integration` also selected 5 `live` tests (715 of 1383). tests/integration/conftest.py no longer adds the integration mark to a live test; 710 of 1384 now, `integration and live` selects none, `-m live` still 5. No command changes needed. Guard: tests/unit/test_markers.py, seen failing first. - CLOSED in final review: the judge has no output limit, claim correct (backend/app/evaluation/judge.py:293-298 passes none); experiment-results-mobile.png viewed, fine. - Review, leaderboard at 1440 px: it SCROLLS, not clipped (wrapper overflow-x-auto, scrollWidth 1627, clientWidth 1126, scrollLeft reaches 501; no page overflow). - Task 5, licence: LICENSE (AGPL-3.0 text), THIRD_PARTY_NOTICES.md, README section, decisions.md entry, SPDX id in both manifests. Not legal advice. The worker image pulls 15 proprietary NVIDIA packages (torch -> cuda-toolkit); the repo ships none of them. PyMuPDF Layout has its own licence terms: see THIRD_PARTY_NOTICES.md. - Task 5, secret scan: no real key in 695 tree files, 2942 history blobs on all refs and all commit messages. Two hits, both test dummies: backend/tests/integration/test_experiment_create_api.py and backend/tests/unit/test_embedding_connections.py. Limits: own regex scanner (gitleaks and trufflehog not installed), .env not read, git-ignored files not scanned. - Task 5, screenshots (all 8 viewed, none changed): overview.png shows the experiment metrics as "unavailable" (headline only for one-variant experiments); vector-explorer.png has uneven stat card heights; experiment-results.png cuts the leaderboard's last columns at 1440 px (not checked whether the table scrolls). - Paid in task 4: 123 chat calls (12 of them the failed first ingestion), recorded cost $0.068286. Not recorded: usage of 5 truncated calls, embedding call count, client auto-retries. - Results v1/v2: judge correctness 0.854/0.875, faithfulness 1.0/1.0 (24/24), recall@8 0.968 both, evidence accuracy 0.718/0.737, structural abstention 0 of 3 both, judge abstention 0 of 3 / 1 of 3, p95 latency 20368/3985 ms. No superiority claim. - Structural abstention misses answers that decline in words (in docs/limitations.md). - Chat answers can show formulas as raw LaTeX (in README limitations). Not changed. - The mobile screenshot does not show the leaderboard: capture position only, not clipped. At 390x844 it starts at y=905 and scrolling shows it; no horizontal page overflow. - The low default summary limit is fixed in fdcb694. - /prompts at 1440x900: the page scrolls into blank space (scrollHeight 1084). Not changed. - Docker disk: 12.3 GB free of 58.4 GB after task 3 (25.3 GB before it, 15.2 GB after the build). Another no-cache build needs about 10 GB. - Documents table at 1440 px: the Ingestion column is cut off when the detail pane is open. Not changed. - Five operations have no usable response schema in the code; `docs/api.md` shows "untyped" (2 file downloads, retrieval search, dataset import, experiment export). Not changed: outside task 1. - `origin` is already a PUBLIC GitHub repo with no licence; ship pushes main and the tag there. - Licence options (read 2026-12-22 from PyPI metadata of the locked versions, package-lock.json and arXiv; not legal advice): - Facts: PyMuPDF 2.2 (direct, main dependency: api and worker images) is "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License", the only copyleft direct Python dependency; the others are MIT, BSD-3-Clause or Apache-2.0. Frontend direct dependencies are MIT, ISC, Apache-2.0, BSD-3-Clause, and dompurify (MPL-2.0 or Apache-2.0). The npm lockfile also has 14 transitive LGPL-3.0-or-later packages and one CC-BY-4.0. - Paper: arXiv 1706.03762 uses arXiv's non-exclusive distribution licence, which gives us no right to redistribute. It is downloaded on demand; no PDF and no full-page crops in the repo. - (a) AGPL-3.0 for the repo: compatible with PyMuPDF, no code change. RECOMMENDED. - (b) an Artifex commercial licence: any repo licence, costs money (price not checked). - (c) replace PyMuPDF (for example pypdfium2, untried), then MIT or Apache-2.0: a separate card. - (d) no licence for now: nobody gets reuse rights, weak for a portfolio. - Not checked: installed PyMuPDF metadata (PyPI metadata used), pymupdf4llm and pymupdf-layout (no licence declared on PyPI), Python transitive packages, model weights, the llama.cpp image.
- Note: branch not rebased on main
- [x] README, architecture, API and configuration docs match the code, links and diagrams verified by test or render — tests/unit/test_docs.py passes in the unit run (API and configuration drift, links, results numbers); diagrams rendered with mermaid-cli and viewed in task 2; final review read the docs against the code
- [x] Results, screenshots and demo video come from one real run on the Transformer paper, with model ids, counts and hashes — docs/results.md: run of 2026-12-23T05:32Z at dc09242, paper sha256 bdfaa68d, 24 cases x 2 prompts, 48/48 judged, model ids, config and prompt hashes; the failed first ingestion is stated; all 8 screenshots and 12 demo frames viewed
- [x] A fresh clone installs and starts healthy using only the README steps, with measured times recorded — task 3, clone of a07eb86, no key, empty volumes: build 141 s, start to six healthy services 20 s, exit 0; times in README. Not repeated at 0a5dded: install files unchanged since except licence fields

## Retro

- Slowed us: Docker disk space: each test stack rebuilt an 8 GB worker image, which filled the VM and forced workarounds; the first paid ingestion also failed on a 1024-token summary limit that reasoning tokens used up
- Fix waves: 0
- Open findings at ship: - Final review (2026-12-23, 0a5dded, whole branch against main, 37 files, none deleted): PASS. No Critical or Important finding. Every item in the user's words is covered, nothing unrequested, no guard or test removed. The one fix is R8 below. - Review (2026-12-22, branch diff once): no Critical or backend finding; docs wording only, one fix round: - R1 FIXED c0b4a61: README results table: "0.717949 (21/39)" reads as a wrong ratio; n and denominator not explained there. - R2 FIXED c0b4a61: README "Known limitations" and docs/limitations.md:5 say the prompts did not abstain; the README results say all six answers decline in words. Same fact, conflicting wording. - R3 FIXED c0b4a61: README Cost: the 5 cut-off calls are among the 123; only their cost is missing. - R4 FIXED c0b4a61: THIRD_PARTY_NOTICES.md:39: "not compatible with the AGPL" is an unsupported legal conclusion. - R5 FIXED c0b4a61: README:33: the worker image is not large because of layout models (they download into a volume) but because of PyTorch and NVIDIA CUDA libraries (about 4.4 of 8.33 GB measured in site-packages). - R6 FIXED c0b4a61: THIRD_PARTY_NOTICES.md Models: PyMuPDF's small layout ONNX files ship inside its wheel in the API and worker images. - R7 no fix: run timestamps are 2026-12-23 UTC, docs say 2026-12-22 (local date). - R8 FIXED 0a5dded: `-m integration` also selected 5 `live` tests (715 of 1383). tests/integration/conftest.py no longer adds the integration mark to a live test; 710 of 1384 now, `integration and live` selects none, `-m live` still 5. No command changes needed. Guard: tests/unit/test_markers.py, seen failing first. - CLOSED in final review: the judge has no output limit, claim correct (backend/app/evaluation/judge.py:293-298 passes none); experiment-results-mobile.png viewed, fine. - Review, leaderboard at 1440 px: it SCROLLS, not clipped (wrapper overflow-x-auto, scrollWidth 1627, clientWidth 1126, scrollLeft reaches 501; no page overflow). - Task 5, licence: LICENSE (AGPL-3.0 text), THIRD_PARTY_NOTICES.md, README section, decisions.md entry, SPDX id in both manifests. Not legal advice. The worker image pulls 15 proprietary NVIDIA packages (torch -> cuda-toolkit); the repo ships none of them. PyMuPDF Layout has its own licence terms: see THIRD_PARTY_NOTICES.md. - Task 5, secret scan: no real key in 695 tree files, 2942 history blobs on all refs and all commit messages. Two hits, both test dummies: backend/tests/integration/test_experiment_create_api.py and backend/tests/unit/test_embedding_connections.py. Limits: own regex scanner (gitleaks and trufflehog not installed), .env not read, git-ignored files not scanned. - Task 5, screenshots (all 8 viewed, none changed): overview.png shows the experiment metrics as "unavailable" (headline only for one-variant experiments); vector-explorer.png has uneven stat card heights; experiment-results.png cuts the leaderboard's last columns at 1440 px (not checked whether the table scrolls). - Paid in task 4: 123 chat calls (12 of them the failed first ingestion), recorded cost $0.068286. Not recorded: usage of 5 truncated calls, embedding call count, client auto-retries. - Results v1/v2: judge correctness 0.854/0.875, faithfulness 1.0/1.0 (24/24), recall@8 0.968 both, evidence accuracy 0.718/0.737, structural abstention 0 of 3 both, judge abstention 0 of 3 / 1 of 3, p95 latency 20368/3985 ms. No superiority claim. - Structural abstention misses answers that decline in words (in docs/limitations.md). - Chat answers can show formulas as raw LaTeX (in README limitations). Not changed. - The mobile screenshot does not show the leaderboard: capture position only, not clipped. At 390x844 it starts at y=905 and scrolling shows it; no horizontal page overflow. - The low default summary limit is fixed in fdcb694. - /prompts at 1440x900: the page scrolls into blank space (scrollHeight 1084). Not changed. - Docker disk: 12.3 GB free of 58.4 GB after task 3 (25.3 GB before it, 15.2 GB after the build). Another no-cache build needs about 10 GB. - Documents table at 1440 px: the Ingestion column is cut off when the detail pane is open. Not changed. - Five operations have no usable response schema in the code; `docs/api.md` shows "untyped" (2 file downloads, retrieval search, dataset import, experiment export). Not changed: outside task 1. - `origin` is already a PUBLIC GitHub repo with no licence; ship pushes main and the tag there. - Licence options (read 2026-12-22 from PyPI metadata of the locked versions, package-lock.json and arXiv; not legal advice): - Facts: PyMuPDF 2.2 (direct, main dependency: api and worker images) is "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License", the only copyleft direct Python dependency; the others are MIT, BSD-3-Clause or Apache-2.0. Frontend direct dependencies are MIT, ISC, Apache-2.0, BSD-3-Clause, and dompurify (MPL-2.0 or Apache-2.0). The npm lockfile also has 14 transitive LGPL-3.0-or-later packages and one CC-BY-4.0. - Paper: arXiv 1706.03762 uses arXiv's non-exclusive distribution licence, which gives us no right to redistribute. It is downloaded on demand; no PDF and no full-page crops in the repo. - (a) AGPL-3.0 for the repo: compatible with PyMuPDF, no code change. RECOMMENDED. - (b) an Artifex commercial licence: any repo licence, costs money (price not checked). - (c) replace PyMuPDF (for example pypdfium2, untried), then MIT or Apache-2.0: a separate card. - (d) no licence for now: nobody gets reuse rights, weak for a portfolio. - Not checked: installed PyMuPDF metadata (PyPI metadata used), pymupdf4llm and pymupdf-layout (no licence declared on PyPI), Python transitive packages, model weights, the llama.cpp image.
- Blocked waits: 1
Lesson candidate: Before starting a second compose stack, check free Docker space and reuse the existing worker image by tag when the app code is identical
Lesson candidate: A marker that a documented test command selects must exclude paid live tests, and a collect-only test should guard it

## Release

v0.42.0, the initial public release of RAG Studio.

**What it does**
- Upload PDFs and other documents and run an inspectable pipeline: partition, chunk, summarize only the chunks with tables or images, embed, index.
- Chat with citations. Search runs on searchable text; the answer model gets the original text, tables and images.
- Every prompt edit is a new version, and every run keeps its configuration snapshot.
- Compare prompts and settings with evaluation datasets, experiments and an LLM judge.

**New in this release**
- New README with architecture diagrams, setup, trade-offs and evaluation method; generated API and configuration references, checked by a test.
- Results, screenshots and a demo video from one real run on "Attention Is All You Need".
- Default output limits for summaries, answers and question rewriting are now 4096 tokens. With 1024, 5 summary calls of the first real run were cut off and it failed.
- Licence: AGPL-3.0-only, with third-party notices.
- `pytest -m integration` no longer selects tests that call OpenAI.

**Measured results:** [docs/results.md](docs/results.md). One paper, 24 questions, two answer prompts: judge correctness 0.854 and 0.875, faithfulness 1.0 for both, recall@8 0.968 for both. Neither prompt is shown to be better.

**Known limitations:** [docs/limitations.md](docs/limitations.md)
- The structural check counted no abstention on the 3 unanswerable questions, for either prompt.
- No login: run it on your own machine only. Document content is sent to OpenAI.
- Vector search only, no keyword search or reranking.
- Recorded cost leaves out calls cut off at their output limit.

**Install:** clone the repository, run `./start.sh`, then follow the quick start in [README.md](README.md). Needs Docker. Summaries, answers and judging need an OpenAI API key. The worker image is 8.33 GB.
