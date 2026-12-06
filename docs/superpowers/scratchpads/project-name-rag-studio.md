# Scratchpad: Project name: RAG Studio

## Card
user: "project name should be RAG Studio" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size (done), next 5 Isolate

## Steps
none

## Done
- [x] Size small, Accept written
- [ ] Rename user-visible name
- [ ] decisions.md entry

## In flight
none

## Next action
Create worktree .claude/worktrees/project-name-rag-studio on feat/project-name-rag-studio.

## Decisions
- my call: rename only user-visible titles (frontend/src/app/layout.tsx metadata title, backend/app/main.py FastAPI title, README/CLAUDE/AGENTS headings and prose) — why: the shell already says RAG Studio; package name openrag-backend, OPENRAG_ROOT, compose project/volumes (dir-derived) and the directory are internal or data-bearing; renaming them orphans volumes or churns uv.lock for no user-visible gain.

## Open findings
none

## Tests
none

## External state
none

## Notes
openRag hits: AGENTS.md:5,102 CLAUDE.md:1 README.md:1 backend/app/main.py:70 backend/pyproject.toml:2 backend/spikes/common.py:17 compose.spikes.yaml:11 docs/decisions.md:85 docs/spike.md:26 frontend/src/app/layout.tsx:13 ("OpenRAG"). No test asserts the title.
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Release
none

## Ledger
none
