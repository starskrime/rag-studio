# Scratchpad: T01 Foundation and technical spike

## Card
User (asked 2026-11-29): "Initialize the repository, Python backend, Next.js frontend, local development environment, Docker Compose, dependency management, CI, linting, and testing. Research official library documentation and validate the critical technical assumptions using the Attention Is All You Need paper. Investigate Unstructured PDF partitioning, mathematical formula detection, visual extraction, title-based chunking, multimodal model input, Qdrant integration, and SQLite concurrency. Create project-level engineering instructions in AGENTS.md and ensure CLAUDE.md references them."
Ticket: `docs/tickets/T01-foundation-technical-spike.md`. Shared rules: `docs/tickets/README.md`. Plan: `docs/implementation-plan.md`. Spec: `RAG_STUDIO_SPEC.md` (V3).
Size: project. Spec/plan paths: to be written in step 4.

## Branch
feat/t01-foundation-and-technical-spike

## Worktree
.claude/worktrees/t01-foundation-and-technical-spike

## Head
none

## Step
6 Build, batch B1 (tasks 1-2) of 6

## Steps

- 1 brainstorming — 2026-11-29T12:49:49 — spec docs/superpowers/specs/2026-11-29-t01-foundation-design.md committed 34baa6d
- 2 builder-check — 2026-11-29T12:50:26 — 3 questions, all minor, settled as my calls in spec 97725ce
- 3 writing-plans — 2026-11-29T12:52:50 — plan committed 5f47d29; drift check vs card words: all card items covered, nothing extra beyond owner's start.sh rule
- 4 using-git-worktrees — 2026-11-29T12:53:00 — worktree .claude/worktrees/t01-foundation-and-technical-spike on feat/t01-foundation-and-technical-spike from 0961569; no code yet, no baseline tests

## Done
none

## In flight
none

## Next action
Invoke superpowers:subagent-driven-development; dispatch implement for plan task 1.

## Decisions
- my call: review batches per plan: B1=1+2, B2=3+6, B3=4+5, B4=7+8, B5=9, B6=10 — why: same-module groups; B5/B6 large, so reviewed alone.
- my call: added origin remote now instead of waiting for the owner's git card — why: local config only; T01 ship pushes when a remote exists.
- my call: Size project — why: the repo skeleton, compose, CI, AGENTS.md and a multi-part spike touch many files and need design.
- my call: vector store ChromaDB (plan D2), accessed via langchain_chroma (D22), not Qdrant as the card words say — why: spec V3 §21 and the owner's later decision.
- my call: everything in Docker Compose; ./start.sh wraps it — why: owner decision 2026-11-29 (plan D7, memory).

## Open findings
none

## Tests
none

## External state
Remote origin = https://github.com/starskrime/rag-studio.git (PUBLIC, empty as of 2026-11-29; added from the owner's web-board card). Nothing pushed yet; the first push happens at T01 ship.

## Notes
- No OPENAI_API_KEY known in .env: the live structured-output spike check is opt-in (D11); without a key that part goes to Blocked.
- The owner's standing rules: minimal lead-engineer backend; functions first; good docs; clean .gitignore; unit and integration tests clearly separated.

## Release
none

## Ledger
none
