# Scratchpad: Evaluations: create a dataset in the UI and add cases one by one

## Card
user: "Evaluations has only import dataset but i want to have manual option for user who wants to create from UI and add one by one experiementing and evaulating , experience should be real eval" Asked 2026-12-06. Size: ?. Spec: none. Plan: none.

## Prompt
Besides import dataset, give Evaluations a manual option so a user can create a dataset from the UI and add cases one by one while experimenting and evaluating, and the experience should be a real eval; done when a user can create a dataset in the UI without importing a file, add cases one at a time, and evaluate them for real.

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
T16 (v0.18.0) shipped evaluation datasets: create, import (CSV/JSON), edit, version, compare, archive; immutable versions enforced by SQLite triggers. T17 (v0.19.0) runs experiments over a dataset version and index variants; T18 (v0.20.0) metrics, LLM judge, results. Check what the UI actually offers today before building: the user sees only import.

## Release
none

## Ledger
none
