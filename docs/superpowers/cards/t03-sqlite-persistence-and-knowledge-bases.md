# Scratchpad: T03 SQLite persistence and knowledge bases

## Card line

- ~~**T03 SQLite persistence and knowledge bases**~~ (asked 2026-11-29) — user: "Implement SQLite persistence, migrations, database models, and knowledge base lifecycle management. Support creating, editing, listing, and deleting knowledge bases through the UI. Establish persistence for documents, original chunks, prompts, versions, configuration snapshots, conversations, pipeline executions, indexes, and evaluation records as required. Implement appropriate transaction handling, referential integrity, and concurrency safeguards.". Size: project. Phase: qa. Spec: `docs/superpowers/specs/2026-11-29-t03-sqlite-knowledge-bases-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t03-sqlite-knowledge-bases.md`. Branch: feat/t03-sqlite-persistence-and-knowledge-bases. Scratchpad: `docs/superpowers/scratchpads/t03-sqlite-persistence-and-knowledge-bases.md`. Ticket: `docs/tickets/T03-sqlite-knowledge-bases.md`. Depends on: T01, T02.

## Card

user: "Implement SQLite persistence, migrations, database models, and knowledge base lifecycle management. Support creating, editing, listing, and deleting knowledge bases through the UI. Establish persistence for documents, original chunks, prompts, versions, configuration snapshots, conversations, pipeline executions, indexes, and evaluation records as required. Implement appropriate transaction handling, referential integrity, and concurrency safeguards." (asked 2026-11-29). Ticket: `docs/tickets/T03-sqlite-knowledge-bases.md`. Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project. Spec/plan: to be written.

## Steps

none

## Done

- Plan tasks 1-5 — 9fbb7bf..60b4739 — why: T03 plan (see ledger)

## Decisions

- my call: implementers commit per task (plan line 'do not commit' was for the planner).
- my call: DB_WRITE_RETRIES default 5 (ticket) over spike's 3; recorded in decisions.md.
- my call: Size project — why: DB layer, Alembic, a KB API + screen and a concurrency test.
- Plan D4: per-ticket migrations; T03 creates the DB layer + knowledge_bases only (D19: no knowledge_bases.config column).

## Open findings

- Worst-case write latency 5 retries x 30s busy_timeout (documented; owner tuning call).
- e2e gaps: EmptyState conditional, pending-disabled, Cancel, 1024 resize (T19).

## Tests

Lead on 9368d05: unit 30, integration 29 (worker), vitest 24, build ok, playwright 72 passed/0 failed.

## External state

origin/main = 2ef375b pushed.

## Notes

- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration tests clearly separated.
- T01 spike S7: use BEGIN IMMEDIATE for writes (a deferred BEGIN after a read fails at once, ignoring busy_timeout); WAL + busy_timeout 30000 gave 0 locks.
- T02: the frontend has AppShell, nav contract (D6 disabled items), EmptyState/ErrorState/ConfirmDialog, a typed apiFetch with envelope parsing, Playwright (local only, not CI); CI runs vitest.
- Host shell is under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`.

## Evidence

- Tests: `ruff+pytest; compose worker pytest -m integration; npm lint/typecheck/test/build; ./start.sh + playwright all projects` -> unit 30 passed; integration 29 passed; vitest 24; build ok; playwright 72 passed, 51 skipped, 0 failed on 9368d05 (on 9368d05)
- Diff: 51 files changed, 2518 insertions(+), 27 deletions(-)
- Commits: 9368d05 fix(ui): resolve the selected KB by id and show not-found inline under the header; b463e9f docs: explicit ondelete rule and FKs; corrected transaction, probe and timestamp decisions; adb4a34 fix(db): pysqlite out of transaction control, read-only /ready probe, UTC column type, shared conflict handling; 9f27383 test(e2e): knowledge bases on the real stack, plus data model docs; 911b2d1 feat(ui): knowledge bases screen, header selector and useSelectedKb; c850142 test(db): cross-process concurrency and killed-writer recovery tests; 3d6caed feat(api): knowledge base CRUD API with case-insensitive unique names; 74b11eb feat(t03): SQLite DB layer, Alembic baseline, /ready sqlite check, compose migrate
- Open findings: - Worst-case write latency 5 retries x 30s busy_timeout (documented; owner tuning call). - e2e gaps: EmptyState conditional, pending-disabled, Cancel, 1024 resize (T19).
- [x] KB CRUD through the UI — e2e/stack/knowledge-bases.spec.ts green at 1440 and 390
- [x] migrate runs before api — ./start.sh; /ready sqlite ok at head revision
- [x] concurrency safeguards — uvicorn 150 POSTs + worker-path 150 write_with_retry rows, all committed
- [x] referential integrity — docs/architecture.md explicit ondelete for every FK

## Retro

- Slowed us: The whole-branch review found the cross-process test used two copies of a test script instead of the real API + worker; one fix round replaced it with uvicorn + the worker init path.
- Fix waves: 0
- Open findings at ship: - Worst-case write latency 5 retries x 30s busy_timeout (documented; owner tuning call). - e2e gaps: EmptyState conditional, pending-disabled, Cancel, 1024 resize (T19).
Lesson candidate: A concurrency test must exercise the real processes it claims to cover (the API server and the worker path), not two copies of a test script.

## Release

v0.3.0, 2026-11-29, commits 9fbb7bf..9368d05 (fast-forward onto main), pushed to origin/main.
