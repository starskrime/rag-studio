# Scratchpad: T06 Configuration Studio and execution snapshots

## Card
user: "Implement comprehensive UI-driven configuration management. Support partitioning, chunking, model selection, multimodal summarization, embedding, retrieval, generation, and evaluation settings. Allow users to select specific prompt versions for applicable stages. Persist immutable configuration versions and execution snapshots. Store resolved settings rather than references to mutable defaults. Record selected prompts, model identifiers, processing parameters, document versions, and other information necessary to reproduce and inspect an execution."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T06-configuration-studio-snapshots.md. Depends on T05 (shipped v0.5.0).
Spec: docs/superpowers/specs/2026-11-29-t06-configuration-studio-design.md
Plan: docs/superpowers/plans/2026-11-29-t06-configuration-studio.md

## Branch
feat/t06-configuration-studio-and-execution-snapshots

## Worktree
.claude/worktrees/t06-configuration-studio-and-execution-snapshots

## Head
none

## Step
6 Build, task 1 of 8

## Steps
none

## Done
- [x] Size: project
- [x] Spec + plan + drift check — a8edece
- [x] Isolate worktree
- [ ] Task 1 migration 0004, models, canonical hasher, settings
- [ ] Task 2 schema, catalog, field meta, pure helpers
- [ ] Task 3 validation, profiles, versions store
- [ ] Task 4 configuration API
- [ ] Task 5 snapshots
- [ ] Task 6 settings status API + Settings sections
- [ ] Task 7 Configuration screen
- [ ] Task 8 Playwright stack spec + docs
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): the ticket is 121 lines and spans backend, migration, API and UI; drafting both docs is reading-heavy, keep it out of lead context.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = migration/immutability triggers, secrets excluded from snapshots, change well over 300 lines.
- Lead: drift check, diff checks, QA tests, ship.

## In flight
none

## Next action
Dispatch implementer for plan Task 1.

## Decisions
- my call: Size project — why: new tables, migration, API, schema, UI screen, snapshot contract for T07+.
- my call: Accept line from ticket objective (see card).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Spec agent my-calls: parent_revision 409 revision_conflict instead of retry-on-UNIQUE; one requires_new_index_variant flag per field; snapshots keep only groups relevant to kind; index_variant_id not FK until T11; archived prompt rejected on select but allowed in create_snapshot for stored versions; /settings/status availability null w/o key; default model ids from env settings; UI renders from flat ui_fields. hnsw opts deferred unless verified on chromadb 1.5.9. No seeded prices.
- T05 pattern to mirror: migration 0003 + immutability triggers, store, API, /prompts UI (see docs/superpowers/cards/t05-*.md and its spec/plan).
- No accepted lessons file in this project.

## Release
none

## Ledger
none
