# Scratchpad: T20 Portfolio documentation, reproducible demo and release

## Card
User words (verbatim, they win; asked 2026-11-29): "Create the final professional GitHub README, architecture diagrams, setup instructions, API documentation, technical decisions, screenshots, demonstration workflow, limitations, and reproducible examples. Document actual benchmark and evaluation results obtained from the Transformer paper. Explain architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, configuration snapshots, and evaluation methodology. Verify installation from a clean environment. Prepare the initial release according to the project’s OpenKanban shipping workflow."
Released 2026-12-22 by the user: "Go ahead". Ticket: docs/tickets/T20-portfolio-docs-release.md. Size: project

## Branch
feat/t20-portfolio-documentation-reproducible-demo-and-release

## Worktree
.claude/worktrees/t20-portfolio-documentation-reproducible-demo-and-release

## Head
78c829a (spec and plan)

## Step
5 Build

## Steps
- [ ] 1 generated API and configuration reference, docs test (no cost)
- [ ] 2 README and architecture diagrams (no cost)
- [ ] 3 clean install check (no cost)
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
Task 1 of `docs/superpowers/plans/2026-12-22-t20-portfolio-docs-release.md` (in the worktree): write `backend/tests/unit/test_docs.py` first, then `backend/scripts/export_docs.py`, generating `docs/api.md` and `docs/configuration.md`.

## Decisions
- my call (Lead): paid OpenAI calls only for the real Transformer-paper results and demo, cheapest configured models, one run each — why: the user said "use economic" and approved T20 after being told it needs a few paid calls.
- my call: cut from the ticket, reasons in the spec: readme_results script, committed openapi.json, experiments-howto.md, clean_clone_check.sh, mmdc dependency, claims-audit file, 1.0.0 version strings. LICENSE and THIRD_PARTY_NOTICES wait for the owner.
- my call: five tasks in one card, not split: about 14 text files plus generated media, and the release needs all of them together.
- my call: ship as v0.42.0. `board.py ship` only bumps minor (or patch) from the latest tag; v1.0.0 would need the owner's word and a hand-made tag.
- my call: task 4 uses gpt-6-luna for summaries, answers and judge, one ingestion, 24 cases x 2 answer-prompt versions, ceiling $0.50 for the experiment.
- paid estimate: about 111 chat calls without retries (12 summaries, 48 answers, 48 judge, 3 chat). Known part about $0.014 (T10 live run, README experiment, hand-entered prices). Judge and embedding cost unknown, so the total is unknown.

## Open findings
- Owner must confirm the licence (ticket recommends AGPL-3.0 because of PyMuPDF) before the release.
- Task 4 needs the Lead's go-ahead to copy the main checkout's `.env` into the worktree (never printed).
- `origin` is already a PUBLIC GitHub repo with no licence; ship pushes main and the tag there.
- Licence options (read 2026-12-22 from PyPI metadata of the locked versions, package-lock.json and arXiv; not legal advice):
  - Facts: PyMuPDF 2.2 (direct, worker image) is "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License", the only copyleft direct Python dependency; the others are MIT, BSD-3-Clause or Apache-2.0. Frontend direct dependencies are MIT, ISC, Apache-2.0, BSD-3-Clause, and dompurify (MPL-2.0 or Apache-2.0). The npm lockfile also has 14 transitive LGPL-3.0-or-later packages and one CC-BY-4.0.
  - Paper: arXiv 1706.03762 uses arXiv's non-exclusive distribution licence, which gives us no right to redistribute. It is downloaded on demand; no PDF and no full-page crops in the repo.
  - (a) AGPL-3.0 for the repo: compatible with PyMuPDF, no code change. RECOMMENDED.
  - (b) an Artifex commercial licence: any repo licence, costs money (price not checked).
  - (c) replace PyMuPDF (for example pypdfium2, untried), then MIT or Apache-2.0: a separate card.
  - (d) no licence for now: nobody gets reuse rights, weak for a portfolio.
  - Not checked: installed PyMuPDF metadata (container-only; PyPI metadata used), pymupdf4llm and pymupdf-layout (no licence declared on PyPI), Python transitive packages, model weights, the llama.cpp image.

## Tests
none run in this chunk (documents only)

## External state
none

## Notes
none

## Release
none
