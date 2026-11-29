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
2e0b0ac2dac67e4436f23d95efa438830224791b

## Step
7 Review done → QA (full tests on rebased tip, verification)

## Steps

- 1 brainstorming — 2026-11-29T12:49:49 — spec docs/superpowers/specs/2026-11-29-t01-foundation-design.md committed 34baa6d
- 2 builder-check — 2026-11-29T12:50:26 — 3 questions, all minor, settled as my calls in spec 97725ce
- 3 writing-plans — 2026-11-29T12:52:50 — plan committed 5f47d29; drift check vs card words: all card items covered, nothing extra beyond owner's start.sh rule
- 4 using-git-worktrees — 2026-11-29T12:53:00 — worktree .claude/worktrees/t01-foundation-and-technical-spike on feat/t01-foundation-and-technical-spike from 0961569; no code yet, no baseline tests
- 5 subagent-driven-development — 2026-11-29T14:30:34 — 10/10 plan tasks done in 6 review batches, each 1 review + 1 fix round; head ba31bae
- 6 tests — 2026-11-29T14:31:56 — ruff check+format+pytest; npm ci+lint+typecheck+build; compose up+ready+frontend+integration pytest -> unit 17 passed; frontend build ok; ready 200, frontend 200; integration 5 passed on ba31bae
- 7 requesting-code-review — 2026-11-29T14:44:06 — final_review (opus): ready with fixes, 0 Critical / 9 Important / 15 Minor; report .superpowers/sdd/2026-11-29-t01-foundation/final-review-report.md
- 8 receiving-code-review — 2026-11-29T14:44:07 — rebased on main; one fix wave f358bb8..2e0b0ac; scoped check: I1,I2,I4-I8 fixed, I3 partial by ruling (ApiError kept), I9 partial (cold-cache start not measured); 11 minors fixed, 4 skipped with reasons; head 2e0b0ac

## Done
- Plan tasks 1-10 — 0961569..ba31bae — why: T01 plan; see ledger copy below

## In flight
none

## Next action
Dispatch tests role full suite on 2e0b0ac, then verification-before-completion, then ship.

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
Remote origin = https://github.com/starskrime/rag-studio.git (PUBLIC, empty as of 2026-11-29; added from the owner's web-board card). Nothing pushed yet; the first push happens at T01 ship.

## Notes
- No OPENAI_API_KEY known in .env: the live structured-output spike check is opt-in (D11); without a key that part goes to Blocked.
- The owner's standing rules: minimal lead-engineer backend; functions first; good docs; clean .gitignore; unit and integration tests clearly separated.

## Release
none

## Ledger
# SDD ledger — plan: /Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t01-foundation-and-technical-spike/docs/superpowers/plans/2026-11-29-t01-foundation.md
Spec: docs/superpowers/specs/2026-11-29-t01-foundation-design.md (reachable)

## Pre-flight scan
| Pair / task | Shared | Finding |
|---|---|---|
| T1–T2 | backend/app/main.py, Settings, errors | T2 consumes the T1 interfaces exactly as named; ok |
| T1–T3 | .gitignore | T1 extends, T3 adds more lines; sequential, keep existing; ok |
| T2–T3 | /health, /ready, worker | compose healthchecks use T2 routes; ok |
| T3–T4 | compose `frontend` service | T3 defines a service whose build context T4 creates → Ruling below |
| T3–T6 | compose, CI compose-smoke | T6 uses T3 compose; ok |
| T5–T7 | examples/data PDF path | T7 common.paper_path matches the T5 --out default; ok |
| T7–T8/T9 | spikes/common.py | T8/T9 consume cached_partition/measure; ok |
| T10 | AGENTS.md, CLAUDE.md, docs | self-consistent |
| each task | own text | no self-contradictions found in outline |

Ruling: T3 verifies with `docker compose up -d redis chroma api worker` (the frontend service is defined but built in T4); the full ./start.sh run is verified in T4 — a frontend context does not exist until T4 — cost if wrong: one rerun.
Task 1: implemented e164c1e (DONE_WITH_CONCERNS; review in batch B1 with Task 2)
Ruling: keep tool.uv.required-environments so the Intel-Mac host resolves older onnxruntime/torch/unstructured while Linux (Docker, CI) gets the newest — spikes run in the worker image, so results reflect the Linux pins — cost if wrong: one lockfile edit.
Task 2: implemented 44b16bf (DONE_WITH_CONCERNS)
Batch B1 review: 0 Critical, 2 Important (500 log id, 500 CORS) + 5 Minor → fix round 1: 49aa39a, 889be19. Not acted on: /ready detail str(exc) (Minor; local single-user tool) — parked.
Task 1: complete (commits 0961569..889be19, review fixed)
Task 2: complete (commits 0961569..889be19, review fixed)
B1 tests rerun (haiku): unit 13 passed, integration 5 passed, ruff clean on 889be19
Task 3: implemented 0d1a211 (DONE_WITH_CONCERNS: worker runs as root; uv run re-syncs at runtime → raise in B2 review; worker image 8.28GB, api 719MB)
Task 4: implemented 0e67d05 (DONE; full 5-service stack healthy; S10 rewrites fixed at build → API_URL build arg; frontend/AGENTS.md from create-next-app kept → Task 10 to reconcile with root AGENTS.md)
Task 5: implemented fb29ec5 (DONE_WITH_CONCERNS: pinned v7 per brief; sha256 bdfaa68d…df697)
Batch B3 review: 0 Critical, 3 Important (API_URL build arg, experimental flags, nonstandard tailwind loader) + minors → fix round 1: 9f0944a (clean-state build + ./start.sh 5 healthy). Task 10 note: gitignore /frontend/AGENTS.md (next dev regenerates it).
Task 4: complete (commits 0d1a211..9f0944a, review fixed)
Task 5: complete (commits 0e67d05..fb29ec5, review clean)
Task 6: implemented beb495c (DONE_WITH_CONCERNS: ruff format fails on tests/unit/test_download_script.py → B2 fix round)
Batch B2 review: 0 Critical, 3 Important (backend .dockerignore, ruff format red, compose-smoke disk) → fix round 1: de7385e (local compose-smoke 5 healthy)
Task 3: complete (commits 889be19..de7385e, review fixed)
Task 6: complete (commits fb29ec5..de7385e, review fixed)
Ruling: B2/B3 fix-round tests re-run by tests role folded into the end-of-build full run (implementers ran covering checks; B1 rerun showed parity) — cost if wrong: a red found one step later.
Task 7: implemented f2ff47d (DONE_WITH_CONCERNS: S2 heuristic tuned on n=7; spike compose override backend/spikes/compose.spikes.yaml; crops git-ignored)
Task 7: clean-code pass 6d7b12f (rerun cold/warm; numbers refreshed)
Task 8: implemented d3aa605 (DONE_WITH_CONCERNS: oversized-table split path not exercised; sizes are my choices, stated)
Batch B4 review: 0 Critical, 5 Important (untraceable numbers, missing s03.json, duplicated hi_res call, single-use helper, wrong names in doc) → fix round 1: 379a8a1
Task 7: complete (commits de7385e..379a8a1, review fixed)
Task 8: complete (commits f2ff47d..379a8a1, review fixed)
Open finding for T08 + docs/limitations (Task 10): one unreproduced cold hi_res run gave 186 elements/86.9 s vs 264/~38 s in 4 others — possible nondeterminism; token-mode table returned as TableChunk once (uninvestigated).
Task 9: implemented 7825a7e (DONE_WITH_CONCERNS: langchain-classic not in pyproject/lock; S7 host leg = bind mount; s08 needs PYTHONPATH)
Batch B5 review: 0 Critical, 2 Important (langchain-classic unlocked; clean-code dup) + traceability → fix round 1: acbd66d
Task 9: complete (commits 379a8a1..acbd66d, review fixed)
Open finding for T11: Chroma 1.5.9 leaks list-valued metadata keys across collections after delete_collection (reproduced 4x) → no list metadata (scalars only).
Task 10: implemented a47825f, 760e90c (DONE_WITH_CONCERNS: S5 Blocked no key; default model gpt-6.2-astra; ruff BLE001/PLW1510 from an env-level config on s06 files; worker pytest needs path)
Batch B6 review: 0 Critical, 2 Important (ruff defaults red in CI; limitations missing root user) → fix round 1: ba31bae
Task 10: complete (commits acbd66d..ba31bae, review fixed)
ALL TASKS COMPLETE — head ba31bae
