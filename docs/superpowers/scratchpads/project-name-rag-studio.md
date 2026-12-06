# Scratchpad: Project name: RAG Studio

## Card
user: "project name should be RAG Studio" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Branch
feat/project-name-rag-studio

## Worktree
.claude/worktrees/project-name-rag-studio

## Head
b8cb58d

## Step
8 Final review (done), next 9 QA

## Steps
none

## Done
- [x] Size small, Accept written
- [x] Rename user-visible name (layout.tsx, main.py, README/CLAUDE/AGENTS headings, AGENTS.md:5)
- [x] decisions.md entry (Product name: RAG Studio)

## In flight
none

## Next action
QA: rebase on main, worktree stack on 8103/3203, curl openapi title + tab title, then down.

## Decisions
- my call: rename only user-visible titles (frontend/src/app/layout.tsx metadata title, backend/app/main.py FastAPI title, README/CLAUDE/AGENTS headings and prose) — why: the shell already says RAG Studio; package name openrag-backend, OPENRAG_ROOT, compose project/volumes (dir-derived) and the directory are internal or data-bearing; renaming them orphans volumes or churns uv.lock for no user-visible gain.

- my call: one Playwright tab-title test, no backend title test — why: OpenAPI title is a literal, checked by curl at QA.

## Open findings
none (final review 2026-12-06: pass, 3/3 Accept met, OpenAPI title proven by curl at QA. review: approve, 0 findings; no openRag/OpenRAG left in frontend/src, e2e, backend/app, tests, compose, start.sh)

## Tests
- red: navigation.spec.ts -g "tab title" Expected "RAG Studio" Received "OpenRAG"
- green: navigation.spec.ts desktop+mobile 23 passed
- npm lint + typecheck exit 0; uvx ruff check/format pass

## External state
none

## Notes
openRag hits: AGENTS.md:5,102 CLAUDE.md:1 README.md:1 backend/app/main.py:70 backend/pyproject.toml:2 backend/spikes/common.py:17 compose.spikes.yaml:11 docs/decisions.md:85 docs/spike.md:26 frontend/src/app/layout.tsx:13 ("OpenRAG"). No test asserts the title.
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Release
none

## Ledger
none
