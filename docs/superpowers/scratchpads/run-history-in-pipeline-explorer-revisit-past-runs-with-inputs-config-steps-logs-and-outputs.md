# Scratchpad: Run history in Pipeline Explorer: revisit past runs with inputs, config, steps, logs and outputs

## Card
user: "And add another ticket. So in Pipeline Explorer, actually, we should see the previous run, like their output. Like when I am clicking run, I see all the process, like from read to chunk, all this. So that history should save it. So when user can go back to history, click to that run and see what was uploaded, what was the configuration, how was the chunk, like how it sees before, like when I am trying to run pipeline, it's running, and after run complete, I see that steps. I want to keep that steps after also to have ability to go back and try to see that status, run, logs, outputs, everything, configuration." Asked 2026-11-30. Size: small. Spec: none. Plan: in scratchpad.

## Branch
feat/run-history-in-pipeline-explorer-revisit-past-runs-with-inputs-config-steps-logs-and-outputs

## Worktree
.claude/worktrees/run-history-in-pipeline-explorer-revisit-past-runs-with-inputs-config-steps-logs-and-outputs

## Head
none

## Step
5 Build

## Steps
none

## Done
- [x] Size small, Accept written
- [ ] Backend GET /knowledge-bases/{kb_id}/runs + integration test
- [ ] Frontend run-history list on /pipeline setup
- [ ] Playwright spec
- [ ] Review, final review, QA, ship

## In flight
none

## Next action
Build: failing integration test for GET /knowledge-bases/{kb_id}/runs.

## Decisions
- my call: the gap is discovery only (T12 run view /pipeline?run= already shows file, snapshot, stages, errors, chunks). Add a KB-scoped run list endpoint reusing RUN_ROWS/run_out/RunPage, and a Run history list on the /pipeline setup page linking to /pipeline?run=<id>.

## Plan
1. backend/app/api/runs.py: list_kb_runs = list_runs with Document.knowledge_base_id filter + get_kb_or_404.
2. tests/integration/test_runs_api.py: page + 404 + openapi map.
3. frontend/src/lib/runs.ts listKbRuns; run-history.tsx on RunWizard with skeleton/empty/error, Pager.
4. frontend/e2e spec: open a past run, see timeline.

## Open findings
none

## Tests
none

## External state
none

## Notes
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Release
none

## Ledger
none
