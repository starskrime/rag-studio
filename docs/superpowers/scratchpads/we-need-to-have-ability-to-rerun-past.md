# Scratchpad: we need to have ability to rerun past

## Card
user: "we need to have ability to rerun past runs and ability specify configuration. i see Retry but it retries direcly. but i want to have same experience like first ingestion piline from beginnig, off course doe snot need to upload file again, also we need to emak sure e are not doing dublicate code and logic" Asked 2026-12-06. Size: ?. Spec: none. Plan: none.

## Prompt
Let a user rerun a past run with the same experience as the first ingestion pipeline, from the beginning, so they can specify the configuration, with the run's files already in place and no re-upload, instead of only the direct Retry; reuse the existing run setup and pipeline code with no duplicate code or logic; done when a past run can be rerun through the setup steps with a chosen configuration and starts a new run without uploading the file again.

## Branch
none

## Worktree
none

## Head
none

## Step
2 Pick

## Steps
none

## Done
none

## In flight
none

## Next action
Card agent: step 3 Size.

## Decisions
none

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
