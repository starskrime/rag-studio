# Scratchpad: T20 Portfolio documentation, reproducible demo and release

## Card
User words (verbatim, they win; asked 2026-11-29): "Create the final professional GitHub README, architecture diagrams, setup instructions, API documentation, technical decisions, screenshots, demonstration workflow, limitations, and reproducible examples. Document actual benchmark and evaluation results obtained from the Transformer paper. Explain architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, configuration snapshots, and evaluation methodology. Verify installation from a clean environment. Prepare the initial release according to the project’s OpenKanban shipping workflow."
Released 2026-12-22 by the user: "Go ahead". Ticket: docs/tickets/T20-portfolio-docs-release.md. Size: project

## Branch
feat/t20-portfolio-documentation-reproducible-demo-and-release

## Worktree
.claude/worktrees/t20-portfolio-documentation-reproducible-demo-and-release

## Head
c0b4a61 (review fixes, docs only; not rebased: main differs only in board files, and a rebase would orphan dc09242, the measured-run revision named in the docs)

## Step
7 Final review and QA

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
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Final review + QA: invoke openkanban:final-reviewer once on main...branch, then QA each Accept item. The review fix round is used. Read the first lines of Open findings. No paid calls. Do not run `npm run build` while port 3100 is served from this worktree.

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
- Review (2026-12-22, branch diff once): no Critical or backend finding; docs wording only, one fix round:
  - R1 FIXED c0b4a61: README results table: "0.717949 (21/39)" reads as a wrong ratio; n and denominator not explained there.
  - R2 FIXED c0b4a61: README "Known limitations" and docs/limitations.md:5 say the prompts did not abstain; the README results say all six answers decline in words. Same fact, conflicting wording.
  - R3 FIXED c0b4a61: README Cost: the 5 cut-off calls are among the 123; only their cost is missing.
  - R4 FIXED c0b4a61: THIRD_PARTY_NOTICES.md:39: "not compatible with the AGPL" is an unsupported legal conclusion.
  - R5 FIXED c0b4a61: README:33: the worker image is not large because of layout models (they download into a volume) but because of PyTorch and NVIDIA CUDA libraries (about 4.4 of 8.33 GB measured in site-packages).
  - R6 FIXED c0b4a61: THIRD_PARTY_NOTICES.md Models: PyMuPDF's small layout ONNX files ship inside its wheel in the API and worker images.
  - R7 no fix: run timestamps are 2026-12-23 UTC, docs say 2026-12-22 (local date).
  - R8 OPEN, minor, not from this branch: `tests/integration/conftest.py:47` marks everything `integration`, so the documented `pytest -m integration` also selects 5 `live` tests. With a real key test_embed_live can make paid calls. Possible fix: `-m "integration and not live"` in the README and AGENTS.md:22-23.
  - Not checked in review: the docs claim that the judge has no output limit; experiment-results-mobile.png not viewed.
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
T20 stack is left up from the worktree (API 8100, web 3200), with the real run's data in its volumes.

## Notes
none

## Release
none
