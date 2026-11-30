# Scratchpad: T05 Prompt Studio and immutable prompt versions

## Card
user: "Implement centralized prompt management for every application-level LLM prompt. Support prompt creation, editing, version history, version comparison, restoration, template variables, preview, validation, and default selection through the UI. Editing a prompt must create a new immutable version. Include prompts for multimodal summarization, answer generation, query rewriting, evaluation, and any other implemented LLM operation. Ensure historical executions retain their original prompt versions." (asked 2026-11-29). Ticket: `docs/tickets/T05-prompt-studio.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Branch
feat/t05-prompt-studio-and-immutable-prompt-versions

## Worktree
.claude/worktrees/t05-prompt-studio-and-immutable-prompt-versions

## Head
9bd776df42e9d3ca1db51796a19e50529d069d8f

## Step
7 Review done → QA

## Steps
none

## Done
- [x] Task 1 migration 0003 + triggers — 52e9e75
- [x] Task 2 renderer + registry — d8010fd
- [x] Task 3 store + seeding + resolver — 3741f2a
- [x] Task 4 API + preview — 0145332
- [x] Task 5 tree/editor/preview — f6ed61d
- [x] Task 6 history/diff/restore/default — 9a6a29e
- [x] Task 7 stack specs + docs — 20c519c, 9bd776d
- [x] Final whole-branch review + fix round — 7589bff..2402d06
- [x] QA tests on rebased tip — cf27b8a
- [ ] Ship

## In flight
none

## Next action
Rebase, run targeted tests on the rebased tip, ship.

## Decisions
- my call: Size project — why: prompt tables + migration 0003, idempotent seeding of 4 purposes, a restricted renderer, preview + token estimate, immutable versions/restore/clone/archive, diff UI, prompt_defaults.

## Open findings
- Skipped minors 2,3,4,6,8,9,10 (final-fix-report).

## Tests
Lead on cf27b8a (worktree stack, ports 8100/3200): unit 132, integration 128, vitest 48, build ok, playwright 111 passed/0 failed.

## External state
origin/main = 6871e62. Board paused by the owner from the web board.

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration clearly separated; polished frontend reusing T02–T04 components.
- Worktree runs: compose project = directory name automatically; QA beside the owner's stack with API_PORT=8100 WEB_PORT=3200. Never run docker prune; report a full disk.
- Host shell under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`; integration tests inside the compose worker.
- Seed prompt text for search_text is verbatim in RAG_STUDIO_SPEC.md §3.

## Evidence

- Tests: `ruff+pytest; worker pytest -m integration; npm lint/typecheck/test/build; API_PORT=8100 WEB_PORT=3200 ./start.sh + playwright all projects` -> unit 132; integration 128; vitest 48; build ok; playwright 111 passed, 54 skipped, 0 failed on cf27b8a (on cf27b8a)
- Diff: 46 files changed, 4103 insertions(+), 15 deletions(-)
- Commits: cf27b8a test(prompts): cover REPLACE bypass, drop duplicate store/API/migration/config tests; 70a7fe8 refactor(prompts): guard wide New variant, share save/restore handler and URL logic; 556822e fix(prompts): block INSERT OR REPLACE on prompt_versions, correct docs, harden preview and parent checks; 05c5315 test(prompts): fix stale nav spec and stack spec locators found on first run; 79adfb7 test(prompts): stack specs and docs (not yet run: Docker disk full); 7ab963a feat(prompts): history, diff, restore, default, archive, responsive layout; 2ce8459 feat(prompts): Prompt Studio tree, editor and live preview; 2a89720 feat(prompts): prompt, version, preview and default API; +3 more
- Open findings: - Skipped minors 2,3,4,6,8,9,10 (final-fix-report).
- [x] editing saves a new immutable version, old versions never change — triggers reject UPDATE/DELETE and INSERT OR REPLACE (prompt_versions_no_replace), tested
- [x] Prompt Studio at /prompts: create, edit, preview, diff, restore, set default — e2e/stack/prompt-studio.spec.ts green at 1440 and 390
- [x] 4 seeded purposes render with validated variables — seed byte-comparison test for search_text; renderer/registry unit tests

## Retro

- Slowed us: Docker ran out of disk mid-card (per-worktree 8GB worker images and build cache); the card waited Blocked until the owner freed space. The review found INSERT OR REPLACE bypassed the immutability triggers.
- Fix waves: 1
- Open findings at ship: - Skipped minors 2,3,4,6,8,9,10 (final-fix-report).
- Blocked waits: 1
Lesson candidate: Immutability enforced by SQLite triggers must cover INSERT OR REPLACE, which deletes the old row without firing DELETE triggers.

## Release
Prompt Studio: manage every LLM prompt in the UI at /prompts — create, edit, live preview with token estimate, version history, side-by-side diff, restore, clone, archive and per-purpose defaults. Every edit saves a new immutable version (enforced by database triggers). Four purposes are seeded once: multimodal search text (verbatim from the spec), query rewrite, answer and evaluation judge.

## Ledger
# SDD ledger — plan: /Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t05-prompt-studio-and-immutable-prompt-versions/docs/superpowers/plans/2026-11-29-t05-prompt-studio.md
Task 1: complete 52e9e75 (migration 0003 + triggers; unit 88; migrations 15 incl alembic check; named multi-column UQs)
Task 2: complete d8010fd (renderer+registry pure; unit 131; consumer tickets T10/T14/T15/T18 match; extra vars ignored per settled call 3 → docs in Task 7)
Task 3: complete 3741f2a (store/seed/resolver; integration 95; new codes invalid_note, invalid_request; NOTE_MAX_CHARS for Task 4 reuse)
Task 4: complete 0145332 (API + preview; field 'variables' per ticket contract; tiktoken o200k_base baked at /opt/tiktoken, offline proven; 37 API tests)
Task 5: complete f6ed61d (tree/editor/live preview; vitest 46; SplitPane leftSize prop; guard helper in page.tsx for Task 6; Tabs <1280 and Select at 390 → Task 6)
Task 6: complete 9a6a29e (history/diff/restore/default/archive/responsive; vitest 48; at 390 tree Select disabled while dirty + Discard button)
Board paused from web (pause, not pause now): finish T05 through ship, then stop.
Task 7: BLOCKED — specs + docs committed 20c519c but not run; Docker disk full (images 48.5GB, build cache 40.2GB reclaimable). Waits on owner to free Docker disk. Resume: rerun Task 7 checks (start.sh on 8100/3200, integration in worker, playwright all incl stack-prompts), then final review.
Task 7: complete 9bd776d (all green after Docker freed: unit 133, integration 132, vitest 48, playwright 111/0 failed; tiktoken offline proven; fixes were spec-only)
ALL TASKS COMPLETE — head 9bd776d. Board paused again from web: finish T05 through ship, then stop.
Final review (opus): ready with fixes; 6 Important (I1 INSERT OR REPLACE bypasses immutability; doc errors; New variant drops draft; page duplication; redundant tests). Rebased → 3f8a8e3
Fix round: 7589bff efeff66 2402d06 (I1 BEFORE INSERT trigger prompt_versions_no_replace in 0003 — lead read it; docs fixed; New variant disabled while dirty; page dedup; redundant tests removed). Skipped minors listed in final-fix-report.
