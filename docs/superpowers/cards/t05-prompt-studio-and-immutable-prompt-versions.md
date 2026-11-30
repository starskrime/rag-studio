# Scratchpad: T05 Prompt Studio and immutable prompt versions

## Card line

- ~~**T05 Prompt Studio and immutable prompt versions**~~ (asked 2026-11-29) — user: "Implement centralized prompt management for every application-level LLM prompt. Support prompt creation, editing, version history, version comparison, restoration, template variables, preview, validation, and default selection through the UI. Editing a prompt must create a new immutable version. Include prompts for multimodal summarization, answer generation, query rewriting, evaluation, and any other implemented LLM operation. Ensure historical executions retain their original prompt versions.". Size: project. Phase: qa. Spec: `docs/superpowers/specs/2026-11-29-t05-prompt-studio-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t05-prompt-studio.md`. Branch: feat/t05-prompt-studio-and-immutable-prompt-versions. Scratchpad: `docs/superpowers/scratchpads/t05-prompt-studio-and-immutable-prompt-versions.md`. Ticket: `docs/tickets/T05-prompt-studio.md`. Depends on: T03.
  Accept: editing a prompt saves a new immutable version and old versions never change; Prompt Studio at /prompts lets you create, edit, preview, diff, restore and set the default per purpose; the 4 seeded purposes (search_text verbatim from the spec, query_rewrite, answer, eval_judge) render with validated variables

## Card

user: "Implement centralized prompt management for every application-level LLM prompt. Support prompt creation, editing, version history, version comparison, restoration, template variables, preview, validation, and default selection through the UI. Editing a prompt must create a new immutable version. Include prompts for multimodal summarization, answer generation, query rewriting, evaluation, and any other implemented LLM operation. Ensure historical executions retain their original prompt versions." (asked 2026-11-29). Ticket: `docs/tickets/T05-prompt-studio.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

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
- [x] Ship — v0.5.0, merged and pushed

## Decisions

- my call: Size project — why: prompt tables + migration 0003, idempotent seeding of 4 purposes, a restricted renderer, preview + token estimate, immutable versions/restore/clone/archive, diff UI, prompt_defaults.

## Open findings

- Skipped minors 2,3,4,6,8,9,10 (final-fix-report).

## Tests

Lead on cf27b8a (worktree stack, ports 8100/3200): unit 132, integration 128, vitest 48, build ok, playwright 111 passed/0 failed.

## External state

Shipped v0.5.0; origin/main pushed. board.py ship merged then failed at its CHANGELOG step (no CHANGELOG.md tracked; picked 0.1.0 since no tags) — finished by hand with a CHANGELOG covering 0.1.0..0.5.0.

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
