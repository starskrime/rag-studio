# Scratchpad: Run history in Pipeline Explorer: revisit past runs with inputs, config, steps, logs and outputs

## Card line

- **Run history in Pipeline Explorer: revisit past runs with inputs, config, steps, logs and outputs** (asked 2026-11-30) — user: "And add another ticket. So in Pipeline Explorer, actually, we should see the previous run, like their output. Like when I am clicking run, I see all the process, like from read to chunk, all this. So that history should save it. So when user can go back to history, click to that run and see what was uploaded, what was the configuration, how was the chunk, like how it sees before, like when I am trying to run pipeline, it's running, and after run complete, I see that steps. I want to keep that steps after also to have ability to go back and try to see that status, run, logs, outputs, everything, configuration.". Size: small. Phase: size. Scratchpad: `docs/superpowers/scratchpads/run-history-in-pipeline-explorer-revisit-past-runs-with-inputs-config-steps-logs-and-outputs.md`. Branch: `feat/run-history-in-pipeline-explorer-revisit-past-runs-with-inputs-config-steps-logs-and-outputs`.
  Accept: The Pipeline Explorer setup page lists the selected KB's past runs newest first (file, version, status, started time) with loading, empty and error states, and each row opens that run's existing view at /pipeline?run=<id> with its uploaded file, config snapshot, stage steps and errors, outputs and chunks (my call); GET /knowledge-bases/{kb_id}/runs pages runs across the KB newest first and 404s an unknown KB, covered by an integration test; a Playwright spec opens a past run from the list and sees its stage timeline

## Card

user: "And add another ticket. So in Pipeline Explorer, actually, we should see the previous run, like their output. Like when I am clicking run, I see all the process, like from read to chunk, all this. So that history should save it. So when user can go back to history, click to that run and see what was uploaded, what was the configuration, how was the chunk, like how it sees before, like when I am trying to run pipeline, it's running, and after run complete, I see that steps. I want to keep that steps after also to have ability to go back and try to see that status, run, logs, outputs, everything, configuration." Asked 2026-11-30. Size: small. Spec: none. Plan: in scratchpad.

## Steps

none

## Done

- [x] Size small, Accept written
- [x] Backend GET /knowledge-bases/{kb_id}/runs + integration test
- [x] Frontend "Past runs" list on /pipeline setup
- [x] Playwright spec (written, runs at QA)
- [ ] Review, final review, QA, ship

## Decisions

- my call: the gap is discovery only (T12 run view /pipeline?run= already shows file, snapshot, stages, errors, chunks). Add a KB-scoped run list endpoint reusing RUN_ROWS/run_out/RunPage, and a Run history list on the /pipeline setup page linking to /pipeline?run=<id>.
- my call: section named "Past runs", component past-runs.tsx — why: explorer.tsx already has a select labelled "Run history"; one accessible name per control.
- my call: the e2e test lives in e2e/stack/run-view.spec.ts and startSecondRun now returns the run_id — why: it reuses that file's upload and wait helpers.

## Open findings

- [pre-existing, not this card] run-setup.spec.ts:28 and run-view.spec.ts:82 expect ?run=<id>$ but the header KB selector (main c714c7a) appends &kb=
- Minor: past runs list refetches only on remount

## Tests

frontend: npm ci, lint (0 errors, 1 old warning in chunk-preview.spec.ts), typecheck, vitest 136 passed, build ok. backend: test_runs_api 17 passed; full suite below.

## External state

none

## Notes

Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Retro

- Slowed us: QA stack-runs needs APP_ENV=test RAG_TEST_STAGES=true RAG_FAKE_AI=1 on every compose up, and main had stack specs broken by the KB auto-select
- Fix waves: 0
- Open findings at ship: none
Lesson candidate: Pass the full test env on every docker compose up in QA, never a partial up

## Evidence

- Tests: `backend: ruff check, ruff format --check, pytest, pytest -m integration; frontend: lint, typecheck, vitest, playwright stack-runs` -> all card tests passed: unit 529, integration 35, vitest 137, Past runs spec desktop and mobile (on 8d00087)
- Diff: 8 files changed, 135 insertions(+), 10 deletions(-)
- Commits: 8d00087 board: QA evidence, release notes and retro; 643bec8 fix(ui): past runs pager only when there is more than one page; 47baf65 board: final review pass; 56a9a04 Reuse RunHistory for the KB run list (review fix); c6d27ac Pipeline setup lists the knowledge base's past runs, each opening its stored run view; 225b1ae feat(runs): list a knowledge base's runs newest first
- Open findings: - [pre-existing, not this card] run-setup.spec.ts:28 and run-view.spec.ts:82 expect ?run=<id>$ but the header KB selector (main c714c7a) appends &kb= - Minor: past runs list refetches only on remount
- [x] The Pipeline Explorer setup page lists the selected KB's past runs — frontend/src/app/pipeline/past-runs.tsx with Skeleton, EmptyState, ErrorState; rows link /pipeline?run=<id>
- [x] GET /knowledge-bases/{kb_id}/runs pages runs and 404s an unknown KB — test_kb_runs_page_newest_first_across_documents passed in the worker
- [x] a Playwright spec opens a past run and sees its stage timeline — run-view.spec.ts 'Past runs on the setup page open a finished run' passed desktop and mobile

## Release

Pipeline Explorer setup now lists the selected knowledge base's past runs newest first (file, version, status, start time). Each row opens the full run view with its snapshot, stages, logs and chunks. New endpoint GET /knowledge-bases/{kb_id}/runs.
