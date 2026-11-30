# Scratchpad: T05 Prompt Studio and immutable prompt versions

## Card
user: "Implement centralized prompt management for every application-level LLM prompt. Support prompt creation, editing, version history, version comparison, restoration, template variables, preview, validation, and default selection through the UI. Editing a prompt must create a new immutable version. Include prompts for multimodal summarization, answer generation, query rewriting, evaluation, and any other implemented LLM operation. Ensure historical executions retain their original prompt versions." (asked 2026-11-29). Ticket: `docs/tickets/T05-prompt-studio.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
none

## In flight
none

## Next action
brainstorming (questions opted out): write docs/superpowers/specs/2026-11-29-t05-prompt-studio-design.md.

## Decisions
- my call: Size project — why: prompt tables + migration 0003, idempotent seeding of 4 purposes, a restricted renderer, preview + token estimate, immutable versions/restore/clone/archive, diff UI, prompt_defaults.

## Open findings
none

## Tests
none

## External state
origin/main = 6871e62.

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration clearly separated; polished frontend reusing T02–T04 components.
- Worktree runs: compose project = directory name automatically; QA beside the owner's stack with API_PORT=8100 WEB_PORT=3200. Never run docker prune; report a full disk.
- Host shell under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`; integration tests inside the compose worker.
- Seed prompt text for search_text is verbatim in RAG_STUDIO_SPEC.md §3.

## Release
none

## Ledger
none
