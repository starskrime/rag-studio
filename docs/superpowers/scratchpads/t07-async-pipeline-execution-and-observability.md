# Scratchpad: T07 Async pipeline execution and observability

## Card
user: "Implement background pipeline execution using the selected architecture. Support stage orchestration, progress reporting, SSE updates, execution history, timestamps, cancellation, bounded retries, checkpointing, failure recovery, and artifact persistence. Implement idempotent execution and stable execution identifiers. Every pipeline run must reference its immutable configuration snapshot."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T07-async-pipeline-observability.md (AC1..AC14). Depends on T04, T06 (both shipped).
Spec: docs/superpowers/specs/2026-11-29-t07-async-pipeline-design.md (to write)
Plan: docs/superpowers/plans/2026-11-29-t07-async-pipeline.md (to write)

## Branch
none (feat/t07-async-pipeline-execution-and-observability at step 5)

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
- [x] Size: project
- [ ] Spec + plan (research agent, sonnet) + lead drift check
- [ ] Isolate worktree
- [ ] Build plan tasks (1 sonnet implementer per task)
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip (stack: worker integration + run e2e)
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): 118-line ticket across Celery worker, migration, outbox/reconciler, SSE API and UI; reading-heavy.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = concurrency (outbox, claims, double delivery, SSE replay), migration, change well over 300 lines.
- Lead: drift check, diff checks, QA tests on the worktree stack, ship.

## In flight
none

## Next action
Dispatch research agent to write spec + plan.

## Decisions
- my call: Size project — why: new tables + migration, Celery worker, outbox/reconciler, SSE, wizard and run view UI.
- my call: Accept line condensed from ticket AC1-AC14 (see card).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops with "half-done ... run scripts/release.sh X". T06 finished by hand: committed CHANGELOG fix, `git tag -a vX.Y.Z`, `board.py archive`, Shipped line, push main + tag. Do the same here unless the user adds release.sh.
- Release notes: no "Version: ..." line inside ## Release bullets — ship copies every line into CHANGELOG.
- Lesson candidates printed by `board.py lessons` (none accepted): INSERT OR REPLACE must be blocked by immutability triggers; worktree compose uses its own project name; concurrency tests must exercise the real processes (API + worker); UI briefs give the exact SVG element to match; spike numbers written to JSON by the measuring script.
- Worktree QA: API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; playwright with same env; `docker compose exec -T worker uv run pytest tests/integration -m integration`; `docker compose down -v` and rm the worktree .env after.

## Release
none

## Ledger
none
