# Scratchpad: Project name: RAG Studio

## Card line

- **Project name: RAG Studio** (asked 2026-12-06) — user: "project name should be RAG Studio". Size: small. Phase: intake. Scratchpad: `docs/superpowers/scratchpads/project-name-rag-studio.md`. Branch: `feat/project-name-rag-studio`.
  Accept: The browser tab title, the OpenAPI title and the README, CLAUDE.md and AGENTS.md headings say "RAG Studio" (no user-visible "openRag"/"OpenRAG" left); data-bearing identifiers (directory, git remote, compose project and volumes, Python package name, OPENRAG_ROOT) stay unchanged; docs/decisions.md records what was renamed and what was left and why

## Card

user: "project name should be RAG Studio" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Steps

none

## Done

- [x] Size small, Accept written
- [x] Rename user-visible name (layout.tsx, main.py, README/CLAUDE/AGENTS headings, AGENTS.md:5)
- [x] decisions.md entry (Product name: RAG Studio)

## Decisions

- my call: rename only user-visible titles (frontend/src/app/layout.tsx metadata title, backend/app/main.py FastAPI title, README/CLAUDE/AGENTS headings and prose) — why: the shell already says RAG Studio; package name openrag-backend, OPENRAG_ROOT, compose project/volumes (dir-derived) and the directory are internal or data-bearing; renaming them orphans volumes or churns uv.lock for no user-visible gain.

- my call: one Playwright tab-title test, no backend title test — why: OpenAPI title is a literal, checked by curl at QA.

## Open findings

none (final review 2026-12-06: pass, 3/3 Accept met, OpenAPI title proven by curl at QA. review: approve, 0 findings; no openRag/OpenRAG left in frontend/src, e2e, backend/app, tests, compose, start.sh)

## Tests

- red: navigation.spec.ts -g "tab title" Expected "RAG Studio" Received "OpenRAG"
- green: navigation.spec.ts desktop+mobile 23 passed
- npm lint + typecheck exit 0; uvx ruff check/format pass
- QA 2026-12-06 (API 8103/WEB 3203, all healthy): /openapi.json info.title="RAG Studio"; /settings <title>RAG Studio</title>; health 200; stack down

## External state

none

## Notes

openRag hits: AGENTS.md:5,102 CLAUDE.md:1 README.md:1 backend/app/main.py:70 backend/pyproject.toml:2 backend/spikes/common.py:17 compose.spikes.yaml:11 docs/decisions.md:85 docs/spike.md:26 frontend/src/app/layout.tsx:13 ("OpenRAG"). No test asserts the title.
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build; uvx ruff@0.17.6 check backend && uvx ruff@0.17.6 format --check backend` -> vitest 136 passed (22 files); lint 0 errors (1 pre-existing warning in chunk-preview.spec.ts); typecheck ok; next build compiled; ruff all checks passed, 229 files formatted; Playwright navigation.spec 23 passed; backend pytest not run on host (Rosetta uv), title verified live (on c69ba7d)
- Diff: 7 files changed, 15 insertions(+), 5 deletions(-)
- Commits: c69ba7d Name the product RAG Studio in the tab title, OpenAPI title and doc headings
- Open findings: none (final review 2026-12-06: pass, 3/3 Accept met, OpenAPI title proven by curl at QA. review: approve, 0 findings; no openRag/OpenRAG left in frontend/src, e2e, backend/app, tests, compose, start.sh)
- Note: branch not rebased on main
- [x] Tab title, OpenAPI title and README/CLAUDE/AGENTS headings say RAG Studio — Playwright navigation.spec toHaveTitle('RAG Studio') green; QA curl /settings <title>RAG Studio</title> and /openapi.json info.title=RAG Studio; headings in README.md, CLAUDE.md, AGENTS.md:5
- [x] Data-bearing identifiers unchanged — diff is 7 files, titles/headings only; no change to directory, git remote, compose project/volumes, openrag-backend, OPENRAG_ROOT
- [x] decisions.md records what was renamed and left — docs/decisions.md 'Product name: RAG Studio (2026-12-06)'

## Retro

- Slowed us: Nothing slowed the change itself; context compaction mid-QA and host uv under Rosetta (no backend pytest on host) cost a little time.
- Fix waves: 0
- Open findings at ship: none (final review 2026-12-06: pass, 3/3 Accept met, OpenAPI title proven by curl at QA. review: approve, 0 findings; no openRag/OpenRAG left in frontend/src, e2e, backend/app, tests, compose, start.sh)

## Release

The product is now called RAG Studio: browser tab title, OpenAPI title (FastAPI docs) and the README, CLAUDE.md and AGENTS.md headings. Directory, git remote, Docker volumes, compose project and other data-bearing identifiers keep the old name on purpose, so existing data and running stacks are untouched (docs/decisions.md).
