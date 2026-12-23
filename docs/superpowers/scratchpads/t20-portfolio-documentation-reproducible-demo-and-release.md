# Scratchpad: T20 Portfolio documentation, reproducible demo and release

## Card
User words (verbatim, they win; asked 2026-11-29): "Create the final professional GitHub README, architecture diagrams, setup instructions, API documentation, technical decisions, screenshots, demonstration workflow, limitations, and reproducible examples. Document actual benchmark and evaluation results obtained from the Transformer paper. Explain architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, configuration snapshots, and evaluation methodology. Verify installation from a clean environment. Prepare the initial release according to the project’s OpenKanban shipping workflow."
Released 2026-12-22 by the user: "Go ahead". Ticket: docs/tickets/T20-portfolio-docs-release.md. Size: project

## Branch
feat/t20-portfolio-documentation-reproducible-demo-and-release

## Worktree
.claude/worktrees/t20-portfolio-documentation-reproducible-demo-and-release

## Head
a64932f (task 3: measured install timings in the README)

## Step
5 Build

## Steps
- [x] 1 generated API and configuration reference, docs test (no cost)
- [x] 2 README and architecture diagrams (no cost)
- [x] 3 clean install check (no cost)
- [ ] 4 the one paid run: results, screenshots, demo video
- [ ] 5 limitations, licence if chosen, secret scan, release preparation (no cost)

## Done
- [x] Size (project)
- [x] Spec and plan
- [ ] Build
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Task 4 of `docs/superpowers/plans/2026-12-22-t20-portfolio-docs-release.md` (in the worktree): the one paid run. First get the Lead's go-ahead to copy `.env` (Open findings). Where the results go in `README.md`:
- Screenshots and demo video: after the intro paragraphs, before `## Quick start`.
- Transformer paper results: a new section after `## How it works`, before `## Trade-offs`. The small embedding comparison stays under Embedding models.
The system diagram is in both `README.md` and `docs/architecture.md`: change both together.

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

## Open findings
- Docker disk: 12.3 GB free of 58.4 GB after task 3 (25.3 GB before it, 15.2 GB after the build). Another no-cache build needs about 10 GB.
- Documents table at 1440 px: the Ingestion column is cut off when the detail pane is open. Not changed.
- Five operations have no usable response schema in the code; `docs/api.md` shows "untyped" (2 file downloads, retrieval search, dataset import, experiment export). Not changed: outside task 1.
- Owner must confirm the licence (ticket recommends AGPL-3.0 because of PyMuPDF) before the release.
- Task 4 needs the Lead's go-ahead to copy the main checkout's `.env` into the worktree (never printed).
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
Task 3 (a64932f): clean clone of a07eb86, no key, own project and ports 8417/3417, exit 0. No-cache build 141 s, first start to healthy 20 s, unchanged restart 19 s, after a backend change 23 s (base images and package cache were warm). Images: worker 8.33 GB, api and migrate 1.35 GB each, frontend 215 MB. Six services healthy, /ready 200 all ok, UI opened with Playwright, knowledge base created, sample paper loaded, no console errors. Torn down, other projects' Docker objects unchanged. No quick start defect found. Backend unit suite 662 passed, test_docs 16 passed, ruff clean. Not run: quick start steps 3 and 4 (need a key), integration, live, slow, frontend suites.
Task 2 (a07eb86): backend unit suite 662 passed before two last README wording edits, test_docs 16 passed after them; ruff check and format clean; Mermaid blocks rendered with mermaid-cli and the three required diagrams viewed. Not run: integration, live, slow, frontend; no stack started, so the quick start steps were checked against the code only.
Task 1 (4a5febf): backend unit suite 662 passed; ruff check and format clean. Drift test also passes with other OPENAI_* model values and fails on an edited api.md. No broken links found in the existing docs. Not run: integration, live, slow, frontend.

## External state
none

## Notes
none

## Release
none
