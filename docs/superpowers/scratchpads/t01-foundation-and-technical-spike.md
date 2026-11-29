# Scratchpad: T01 Foundation and technical spike

## Card
User (asked 2026-11-29): "Initialize the repository, Python backend, Next.js frontend, local development environment, Docker Compose, dependency management, CI, linting, and testing. Research official library documentation and validate the critical technical assumptions using the Attention Is All You Need paper. Investigate Unstructured PDF partitioning, mathematical formula detection, visual extraction, title-based chunking, multimodal model input, Qdrant integration, and SQLite concurrency. Create project-level engineering instructions in AGENTS.md and ensure CLAUDE.md references them."
Ticket: `docs/tickets/T01-foundation-technical-spike.md`. Shared rules: `docs/tickets/README.md`. Plan: `docs/implementation-plan.md`. Spec: `RAG_STUDIO_SPEC.md` (V3).
Size: project. Spec/plan paths: to be written in step 4.

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size → 4 Spec and plan

## Steps

- 1 brainstorming — 2026-11-29T12:49:49 — spec docs/superpowers/specs/2026-11-29-t01-foundation-design.md committed 34baa6d
- 2 builder-check — 2026-11-29T12:50:26 — 3 questions, all minor, settled as my calls in spec 97725ce

## Done
none

## In flight
none

## Next action
Invoke superpowers:brainstorming and write docs/superpowers/specs/2026-11-29-t01-foundation-design.md from the ticket file.

## Decisions
- my call: Size project — why: the repo skeleton, compose, CI, AGENTS.md and a multi-part spike touch many files and need design.
- my call: vector store ChromaDB (plan D2), accessed via langchain_chroma (D22), not Qdrant as the card words say — why: spec V3 §21 and the owner's later decision.
- my call: everything in Docker Compose; ./start.sh wraps it — why: owner decision 2026-11-29 (plan D7, memory).

## Open findings
none

## Tests
none

## External state
No git remote. Nothing pushed.

## Notes
- No OPENAI_API_KEY known in .env: the live structured-output spike check is opt-in (D11); without a key that part goes to Blocked.
- The owner's standing rules: minimal lead-engineer backend; functions first; good docs; clean .gitignore; unit and integration tests clearly separated.

## Release
none

## Ledger
none
