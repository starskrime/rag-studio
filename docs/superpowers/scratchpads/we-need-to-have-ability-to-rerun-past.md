# Scratchpad: we need to have ability to rerun past

## Card
user: "we need to have ability to rerun past runs and ability specify configuration. i see Retry but it retries direcly. but i want to have same experience like first ingestion piline from beginnig, off course doe snot need to upload file again, also we need to emak sure e are not doing dublicate code and logic" Asked 2026-12-06. Size: small. Spec: none. Plan: in ## Decisions (small card).

## Prompt
Let a user rerun a past run with the same experience as the first ingestion pipeline, from the beginning, so they can specify the configuration, with the run's files already in place and no re-upload, instead of only the direct Retry; reuse the existing run setup and pipeline code with no duplicate code or logic; done when a past run can be rerun through the setup steps with a chosen configuration and starts a new run without uploading the file again.

## Branch
feat/we-need-to-have-ability-to-rerun-past

## Worktree
.claude/worktrees/we-need-to-have-ability-to-rerun-past

## Head
none

## Step
6 Build

## Steps
none

## Done
none

## In flight
none

## Next action
Card agent: step 6 Build in the worktree.

## Decisions
- Size small: frontend only, no backend change (snapshot canonical already holds config version, prompt pins and overrides).
- Plan: (1) page.tsx routes ?run -> Explorer, ?new/?document -> RunWizard, else run-history landing (PageHeader + New run + PastRuns); PastRuns leaves the wizard. (2) Rerun link = /pipeline?document=&version=&snapshot= in each PastRuns row and in the Explorer header next to Retry. (3) RunWizard reads ?snapshot, fetches getSnapshot once, seeds profile, config, prompt and the partition/chunking/visual_association overrides. (4) e2e: allow &kb= in run-URL asserts, specs that open /pipeline for setup go via ?new=1, new spec for New run + Rerun. (5) docs/decisions.md entry.
- Accept (my call): see backlog card.

## Open findings
none

## Tests
none

## External state
none

## Notes
The user moved this card to Blocked on the web board, then said in the session (2026-12-06): start the rerun card after run history ships. Run history shipped as v0.26.0 (past runs list on the Pipeline Explorer setup page, each opens /pipeline?run=<id>; GET /knowledge-bases/{kb_id}/runs).
Known red on main (from the run-history card's report): frontend/e2e run-setup.spec.ts:28 and run-view.spec.ts:82 expect the URL to end at ?run=<id> but the header KB selector appends &kb=.

## Release
none

## Ledger
none
