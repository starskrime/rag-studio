# Scratchpad: T01 Foundation and technical spike

## Card line

- ~~**T01 Foundation and technical spike**~~ (asked 2026-11-29) — user: "Initialize the repository, Python backend, Next.js frontend, local development environment, Docker Compose, dependency management, CI, linting, and testing. Research official library documentation and validate the critical technical assumptions using the Attention Is All You Need paper. Investigate Unstructured PDF partitioning, mathematical formula detection, visual extraction, title-based chunking, multimodal model input, Qdrant integration, and SQLite concurrency. Create project-level engineering instructions in AGENTS.md and ensure CLAUDE.md references them.". Size: project. Phase: qa. Branch: feat/t01-foundation-and-technical-spike. Spec: `docs/superpowers/specs/2026-11-29-t01-foundation-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t01-foundation.md`. Scratchpad: `docs/superpowers/scratchpads/t01-foundation-and-technical-spike.md`. Ticket: `docs/tickets/T01-foundation-technical-spike.md`. Depends on: none. Vector store: ChromaDB per spec §21 (plan D2), not Qdrant.

## Card

User (asked 2026-11-29): "Initialize the repository, Python backend, Next.js frontend, local development environment, Docker Compose, dependency management, CI, linting, and testing. Research official library documentation and validate the critical technical assumptions using the Attention Is All You Need paper. Investigate Unstructured PDF partitioning, mathematical formula detection, visual extraction, title-based chunking, multimodal model input, Qdrant integration, and SQLite concurrency. Create project-level engineering instructions in AGENTS.md and ensure CLAUDE.md references them."
Ticket: `docs/tickets/T01-foundation-technical-spike.md`. Shared rules: `docs/tickets/README.md`. Plan: `docs/implementation-plan.md`. Spec: `RAG_STUDIO_SPEC.md` (V3).
Size: project. Spec/plan paths: to be written in step 4.

## Steps

- 1 brainstorming — 2026-11-29T12:49:49 — spec docs/superpowers/specs/2026-11-29-t01-foundation-design.md committed 34baa6d
- 2 builder-check — 2026-11-29T12:50:26 — 3 questions, all minor, settled as my calls in spec 97725ce
- 3 writing-plans — 2026-11-29T12:52:50 — plan committed 5f47d29; drift check vs card words: all card items covered, nothing extra beyond owner's start.sh rule
- 4 using-git-worktrees — 2026-11-29T12:53:00 — worktree .claude/worktrees/t01-foundation-and-technical-spike on feat/t01-foundation-and-technical-spike from 0961569; no code yet, no baseline tests
- 5 subagent-driven-development — 2026-11-29T14:30:34 — 10/10 plan tasks done in 6 review batches, each 1 review + 1 fix round; head ba31bae
- 6 tests — 2026-11-29T14:31:56 — ruff check+format+pytest; npm ci+lint+typecheck+build; compose up+ready+frontend+integration pytest -> unit 17 passed; frontend build ok; ready 200, frontend 200; integration 5 passed on ba31bae
- 7 requesting-code-review — 2026-11-29T14:44:06 — final_review (opus): ready with fixes, 0 Critical / 9 Important / 15 Minor; report .superpowers/sdd/2026-11-29-t01-foundation/final-review-report.md
- 8 receiving-code-review — 2026-11-29T14:44:07 — rebased on main; one fix wave f358bb8..2e0b0ac; scoped check: I1,I2,I4-I8 fixed, I3 partial by ruling (ApiError kept), I9 partial (cold-cache start not measured); 11 minors fixed, 4 skipped with reasons; head 2e0b0ac
- 9 tests — 2026-11-29T14:45:17 — ruff+pytest, frontend lint/typecheck/build, start.sh+ready+integration -> 19 unit passed; frontend ok; ready 200 frontend 200; integration 5 passed on 2e0b0ac
- 10 tests — 2026-11-29T14:46:55 — ruff+pytest, frontend lint/typecheck/build, start.sh+ready+integration -> unit 19 passed; frontend ok; ready 200 frontend 200; integration 5 passed on e7ca2b4
- 11 verification-before-completion — 2026-11-29T14:47:06 — e7ca2b4: main is ancestor; clean tree; 0 tracked pdf/.env; 0 sk- keys; tests step 10 green on e7ca2b4 (19 unit, frontend build, ready 200, 5 integration); ACs per final review met except AC15 (CI not yet run on GitHub — first push at ship) and S5 Blocked on OPENAI_API_KEY
- 12 finishing-a-development-branch — 2026-11-29T14:48:02 — merge locally: ff-only main -> e7ca2b4, pushed origin/main

## Done

- Plan tasks 1-10 — 0961569..ba31bae — why: T01 plan; see ledger copy below

## Decisions

- my call: review batches per plan: B1=1+2, B2=3+6, B3=4+5, B4=7+8, B5=9, B6=10 — why: same-module groups; B5/B6 large, so reviewed alone.
- my call: I2 reversed the lock-fork ruling (host is Apple silicon under Rosetta, not Intel) — why: the root fix beats a workaround.
- my call: added origin remote now instead of waiting for the owner's git card — why: local config only; T01 ship pushes when a remote exists.
- my call: Size project — why: the repo skeleton, compose, CI, AGENTS.md and a multi-part spike touch many files and need design.
- my call: vector store ChromaDB (plan D2), accessed via langchain_chroma (D22), not Qdrant as the card words say — why: spec V3 §21 and the owner's later decision.
- my call: everything in Docker Compose; ./start.sh wraps it — why: owner decision 2026-11-29 (plan D7, memory).

## Open findings

- For T08: one unreproduced cold hi_res run gave 186 elements vs 264 (docs/limitations.md).
- For T11: Chroma 1.5.9 leaks list-valued metadata across collections after delete_collection → scalars only.
- S5 live check Blocked: needs OPENAI_API_KEY in .env (rerun command in docs/spike.md).

## Tests

none

## External state

Pushed: origin/main = e7ca2b4 (https://github.com/starskrime/rag-studio, PUBLIC). CI will run on GitHub for the first time on this push.

## Notes

- No OPENAI_API_KEY known in .env: the live structured-output spike check is opt-in (D11); without a key that part goes to Blocked.
- The owner's standing rules: minimal lead-engineer backend; functions first; good docs; clean .gitignore; unit and integration tests clearly separated.

## Evidence

- Tests: `ruff+pytest, frontend lint/typecheck/build, start.sh+ready+integration` -> 19 passed (unit); frontend build exit 0; ready 200, frontend 200; 5 passed (integration) on e7ca2b4 (on e7ca2b4)
- Diff: 58 files changed, 13947 insertions(+)
- Commits: e7ca2b4 docs: AGENTS.md working rules, decisions, start-up times, refreshed S2 and S4 numbers; 48c7e38 spike: S4 table crop, tidy comments and shared helpers, re-run S2 and S4; ea9e125 build: pin celery and unstructured, collapse the Rosetta lock fork; 43c7a99 backend: one JSON redacting log path for api, worker and uvicorn; CORS outside ServerErrorMiddleware; drop unused code; 39a0fde spike: B6 fixes - specific exceptions, check=False, real null parsing_error, limitations; c07b790 docs: AGENTS.md integration command inside the worker; 6c30557 docs: spike results, decisions, limitations, AGENTS.md; 664c39f spike: B5 fixes - lock langchain-classic, traceable S6-S8 results, s06 cleanup; +15 more
- Open findings: - For T08: one unreproduced cold hi_res run gave 186 elements vs 264 (docs/limitations.md). - For T11: Chroma 1.5.9 leaks list-valued metadata across collections after delete_collection → scalars only. - S5 live check Blocked: needs OPENAI_API_KEY in .env (rerun command in docs/spike.md).
- [x] AC: one-command stack (./start.sh) — 5 services healthy, /ready 200 on e7ca2b4
- [x] AC: unit/integration split with markers — default pytest 19 unit; -m integration 5 in worker
- [x] AC: spike on the real paper — docs/spike.md S1-S4, S6-S11 from JSON outputs; S5 Blocked (no key)
- [x] AC: AGENTS.md + CLAUDE.md reference — CLAUDE.md contains @AGENTS.md

## Retro

- Slowed us: Main moved twice from board checkpoint commits after rebases, forcing a re-rebase and a third full test run; spike numbers needed a traceability fix round.
- Fix waves: 0
- Open findings at ship: - For T08: one unreproduced cold hi_res run gave 186 elements vs 264 (docs/limitations.md). - For T11: Chroma 1.5.9 leaks list-valued metadata across collections after delete_collection → scalars only. - S5 live check Blocked: needs OPENAI_API_KEY in .env (rerun command in docs/spike.md).
Lesson candidate: Every spike or benchmark number must be written to a JSON by the script that measured it before it goes into docs.

## Release

v0.1.0, 2026-11-29, commits 0961569..e7ca2b4 (fast-forward onto main), pushed to origin/main (first push).
