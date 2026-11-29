# Scratchpad: T03 SQLite persistence and knowledge bases

## Card
user: "Implement SQLite persistence, migrations, database models, and knowledge base lifecycle management. Support creating, editing, listing, and deleting knowledge bases through the UI. Establish persistence for documents, original chunks, prompts, versions, configuration snapshots, conversations, pipeline executions, indexes, and evaluation records as required. Implement appropriate transaction handling, referential integrity, and concurrency safeguards." (asked 2026-11-29). Ticket: `docs/tickets/T03-sqlite-knowledge-bases.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project. Spec/plan: to be written.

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
brainstorming (questions opted out): write docs/superpowers/specs/2026-11-29-t03-sqlite-knowledge-bases-design.md.

## Decisions
- my call: Size project — why: DB layer, Alembic, a KB API + screen and a concurrency test.
- Plan D4: per-ticket migrations; T03 creates the DB layer + knowledge_bases only (D19: no knowledge_bases.config column).

## Open findings
none

## Tests
none

## External state
origin/main = 2ef375b pushed.

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration tests clearly separated.
- T01 spike S7: use BEGIN IMMEDIATE for writes (a deferred BEGIN after a read fails at once, ignoring busy_timeout); WAL + busy_timeout 30000 gave 0 locks.
- T02: the frontend has AppShell, nav contract (D6 disabled items), EmptyState/ErrorState/ConfirmDialog, a typed apiFetch with envelope parsing, Playwright (local only, not CI); CI runs vitest.
- Host shell is under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`.

## Release
none

## Ledger
none
