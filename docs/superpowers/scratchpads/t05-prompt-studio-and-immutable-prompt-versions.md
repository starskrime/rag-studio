# Scratchpad: T05 Prompt Studio and immutable prompt versions

## Card
user: "Implement centralized prompt management for every application-level LLM prompt. Support prompt creation, editing, version history, version comparison, restoration, template variables, preview, validation, and default selection through the UI. Editing a prompt must create a new immutable version. Include prompts for multimodal summarization, answer generation, query rewriting, evaluation, and any other implemented LLM operation. Ensure historical executions retain their original prompt versions." (asked 2026-11-29). Ticket: `docs/tickets/T05-prompt-studio.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Branch
feat/t05-prompt-studio-and-immutable-prompt-versions

## Worktree
.claude/worktrees/t05-prompt-studio-and-immutable-prompt-versions

## Head
20c519cc42413b72927a944b8bb35fa341e4bea8

## Step
6 Build, task 7 of 7 (Playwright + docs) — BLOCKED on Docker disk

## Steps
none

## Done
- Plan tasks 1-6 — 52e9e75..9a6a29e — why: T05 plan (see ledger)
- Task 7 specs + docs written and committed (20c519c) but NOT run

## In flight
none (Task 7 implementer stopped BLOCKED; work committed at 20c519c, unverified)

## Next action
After the owner frees Docker disk: dispatch an implementer to run Task 7's checks (API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration; playwright all incl stack-prompts/-mobile), fix what they find, then move review and dispatch final_review.

## Decisions
- my call: Size project — why: prompt tables + migration 0003, idempotent seeding of 4 purposes, a restricted renderer, preview + token estimate, immutable versions/restore/clone/archive, diff UI, prompt_defaults.

## Open findings
none

## Tests
none

## External state
origin/main = 6871e62. Board paused by the owner from the web board.

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration clearly separated; polished frontend reusing T02–T04 components.
- Worktree runs: compose project = directory name automatically; QA beside the owner's stack with API_PORT=8100 WEB_PORT=3200. Never run docker prune; report a full disk.
- Host shell under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`; integration tests inside the compose worker.
- Seed prompt text for search_text is verbatim in RAG_STUDIO_SPEC.md §3.

## Release
none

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
