# Scratchpad: we need to have ability to rerun past

## Card line

- **we need to have ability to rerun past** (asked 2026-12-06) — user: "we need to have ability to rerun past runs and ability specify configuration. i see Retry but it retries direcly. but i want to have same experience like first ingestion piline from beginnig, off course doe snot need to upload file again, also we need to emak sure e are not doing dublicate code and logic". Size: small. Phase: build. Scratchpad: `docs/superpowers/scratchpads/we-need-to-have-ability-to-rerun-past.md`. Branch: `feat/we-need-to-have-ability-to-rerun-past`.
  Prompt: Let a user rerun a past run with the same experience as the first ingestion pipeline, from the beginning, so they can specify the configuration, with the run's files already in place and no re-upload, instead of only the direct Retry; reuse the existing run setup and pipeline code with no duplicate code or logic; done when a past run can be rerun through the setup steps with a chosen configuration and starts a new run without uploading the file again.
  Note (you, 2026-12-06): according mmy previouse ticket pipeline explorer should show the the history of previouse runs and abilityt to rerun and other things which may need for this also have button new run which should open current Run Setup page
  Accept: /pipeline opens on the knowledge base's past-runs list with a New run button that opens the current Run Setup wizard; Rerun on a past run (list row and run view) opens that same wizard with its document version, profile, config version, prompt version and overrides pre-filled and starts a new run without an upload; Playwright covers New run and Rerun end to end and the run-URL assertions pass with the &kb= suffix

## Card

user: "we need to have ability to rerun past runs and ability specify configuration. i see Retry but it retries direcly. but i want to have same experience like first ingestion piline from beginnig, off course doe snot need to upload file again, also we need to emak sure e are not doing dublicate code and logic" Asked 2026-12-06. Size: small. Spec: none. Plan: in ## Decisions (small card).

## Prompt

Let a user rerun a past run with the same experience as the first ingestion pipeline, from the beginning, so they can specify the configuration, with the run's files already in place and no re-upload, instead of only the direct Retry; reuse the existing run setup and pipeline code with no duplicate code or logic; done when a past run can be rerun through the setup steps with a chosen configuration and starts a new run without uploading the file again.

## Steps

none

## Done

- Task 1 helpers: 402f665
- Tasks 2-3 page routing, wizard seed, Rerun buttons: cca7379
- Task 4 e2e (run-rerun.spec.ts, &kb= asserts, ?new=1 gotos): 1562cc4
- Task 5 decisions entry: acf65e6
- lint, typecheck green at 1562cc4
- Review fix (spec lands on Files, nextSteps 3): bf56ca6; lint+typecheck green
- Final review: pass, no findings; vitest runs.test.ts 16/16
- run-rerun moved to stack-runs project (needs worker test stages): b6ba9a3
- QA on 8101/3201: stack chain 242 passed, 0 failed; run-rerun 3/3

## Decisions

- Size small: frontend only, no backend change (snapshot canonical already holds config version, prompt pins and overrides).
- Plan: (1) page.tsx routes ?run -> Explorer, ?new/?document -> RunWizard, else run-history landing (PageHeader + New run + PastRuns); PastRuns leaves the wizard. (2) Rerun link = /pipeline?document=&version=&snapshot= in each PastRuns row and in the Explorer header next to Retry. (3) RunWizard reads ?snapshot, fetches getSnapshot once, seeds profile, config, prompt and the partition/chunking/visual_association overrides. (4) e2e: allow &kb= in run-URL asserts, specs that open /pipeline for setup go via ?new=1, new spec for New run + Rerun. (5) docs/decisions.md entry.
- Accept (my call): see backlog card.

## Open findings

- Fixed bf56ca6. Important: frontend/e2e/stack/run-rerun.spec.ts:46-49 expects Rerun to land on "2. Partitioning" and nextSteps(2) to reach Profile, but RunWizard starts at step 0 "1. Files" (useState(0), run-wizard.tsx:64; run-setup.spec uses nextSteps(4) from Files). Test would fail. Fix: expect "1. Files" with the file listed, then nextSteps(3). Starting at Files matches the user's "from beginning".
- No other findings: snapshot canonical keys (config.profile_id/version_id, prompts.search_text.version_id, overrides) match backend/app/snapshots.py:225-235.

## Tests

none

## External state

none

## Notes

QA 2026-12-06: first stack-runs pass had run-setup:19 and run-view:15 red because a leftover chunk.sleeping test-stage marker kept a worker task asleep (environment, not this branch). After clearing /data/storage/test-stages and restarting the worker both passed (242 passed, 0 failed).
The user moved this card to Blocked on the web board, then said in the session (2026-12-06): start the rerun card after run history ships. Run history shipped as v0.26.0 (past runs list on the Pipeline Explorer setup page, each opens /pipeline?run=<id>; GET /knowledge-bases/{kb_id}/runs).
Known red on main (from the run-history card's report): frontend/e2e run-setup.spec.ts:28 and run-view.spec.ts:82 expect the URL to end at ?run=<id> but the header KB selector appends &kb=.

## Evidence

- Tests: `cd frontend && npm run lint && npm run typecheck && npx vitest run src/lib/runs.test.ts && API_PORT=8101 WEB_PORT=3201 npx playwright test --project=stack-runs` -> b6ba9a3: lint+typecheck green; vitest 16/16; Playwright stack chain 242 passed, 0 failed (run-rerun 3/3) (on b6ba9a3)
- Diff: 14 files changed, 188 insertions(+), 36 deletions(-)
- Commits: b6ba9a3 test(e2e): run run-rerun in the stack-runs projects (needs worker test stages); bf56ca6 test(e2e): rerun lands on Files like a first run; acf65e6 rerun: record the one-wizard rerun decision; 1562cc4 rerun: e2e for New run and Rerun, run-URL asserts allow &kb=; cca7379 rerun: /pipeline lands on run history; New run and Rerun open the run wizard; 402f665 rerun: href and snapshot prefill helpers
- Open findings: - Fixed bf56ca6. Important: frontend/e2e/stack/run-rerun.spec.ts:46-49 expects Rerun to land on "2. Partitioning" and nextSteps(2) to reach Profile, but RunWizard starts at step 0 "1. Files" (useState(0), run-wizard.tsx:64; run-setup.spec uses nextSteps(4) from Files). Test would fail. Fix: expect "1. Files" with the file listed, then nextSteps(3). Starting at Files matches the user's "from beginning". - No other findings: snapshot canonical keys (config.profile_id/version_id, prompts.search_text.version_id, overrides) match backend/app/snapshots.py:225-235.
- Note: branch not rebased on main
- [x] /pipeline lands on past runs with New run opening Run Setup — run-rerun.spec.ts 'pipeline lands on past runs and New run opens the wizard' passed (heading Pipeline runs, New run -> ?new=1, 1. Files)
- [x] Rerun from row and run view pre-fills the wizard and starts a new run without upload — run-rerun.spec.ts both Rerun tests passed: URL carries version+snapshot, Configuration version matches snapshot, new run id with same document_version_id, documents total unchanged; prefillFromSnapshot covered in runs.test.ts 16/16
- [x] Playwright covers New run and Rerun, run-URL asserts pass with &kb= — run-rerun 3/3 plus run-setup.spec.ts and run-view.spec.ts passed in the stack-runs chain at b6ba9a3 (242 passed)

## Retro

- Slowed us: QA lost time to Playwright project dependencies (a filtered stack-runs run still executes all 296 tests) and to a leftover test-stage sleep marker that left new runs pending
- Fix waves: 1
- Open findings at ship: - Fixed bf56ca6. Important: frontend/e2e/stack/run-rerun.spec.ts:46-49 expects Rerun to land on "2. Partitioning" and nextSteps(2) to reach Profile, but RunWizard starts at step 0 "1. Files" (useState(0), run-wizard.tsx:64; run-setup.spec uses nextSteps(4) from Files). Test would fail. Fix: expect "1. Files" with the file listed, then nextSteps(3). Starting at Files matches the user's "from beginning". - No other findings: snapshot canonical keys (config.profile_id/version_id, prompts.search_text.version_id, overrides) match backend/app/snapshots.py:225-235.
- Blocked waits: 1
Lesson candidate: Run a single stack spec with --no-deps after clearing /data/storage/test-stages and restarting the worker

## Release

Frontend only. /pipeline now lands on the knowledge base's past-runs list with a New run button (opens Run Setup). Rerun on a past run (list row or run view) opens the same Run Setup wizard from step 1, pre-filled from the run's snapshot (document version, profile, config version, prompt version, overrides), and starts a new run without re-upload. Retry is unchanged.
