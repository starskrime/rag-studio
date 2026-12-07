# Scratchpad: Evaluations: create a dataset in the UI and add cases one by one

## Card
user: "Evaluations has only import dataset but i want to have manual option for user who wants to create from UI and add one by one experiementing and evaulating , experience should be real eval" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Prompt
Besides import dataset, give Evaluations a manual option so a user can create a dataset from the UI and add cases one by one while experimenting and evaluating, and the experience should be a real eval; done when a user can create a dataset in the UI without importing a file, add cases one at a time, and evaluate them for real.

## Branch
feat/evaluations-create-a-dataset-in-the-ui-and-add-cases-one-by-one

## Worktree
.claude/worktrees/evaluations-create-a-dataset-in-the-ui-and-add-cases-one-by-one

## Head
ab5bdc3c95c88bb7500f9d2fd64e1293fa0d5897

## Step
6 Build, task 2 (dataset view: add cases one by one)

## Steps
- [ ] 1 New dataset dialog on /evaluations
- [ ] 2 Dataset view handles zero versions (first revision)
- [ ] 3 Run evaluation link + experiments/new prefill
- [ ] 4 Playwright spec + docs

## Done
- [x] Size small, Accept written — 94509bc
- [x] Task 1 create an empty dataset from the UI — a554ffc
- [ ] Task 2 dataset view: add cases one at a time, each saved as an immutable version (e2e spec started, uncommitted work saved in the wip commit)
- [ ] Task 3 run a real experiment on the saved version from the dataset page and show results

## In flight
none: two card agents died from context overflow (Autocompact thrashing): the first right after sizing, the second while starting task 2 (the dataset view). Tip is the wip(kanban) commit holding frontend/e2e/stack-datasets/manual-dataset.spec.ts.

## Next action
On resume: git reset --soft HEAD~1 on the branch (wip tip), then task 2 in a fresh agent with small reads.

## Decisions
- Size small (my call): backend already supports POST /evaluation-datasets with no cases (version None) and POST /{id}/versions with parent_version_id null; experiment runner + metrics reused unchanged. Gaps are frontend only: (a) "New dataset" dialog on /evaluations, (b) dataset view handles zero versions (empty draft, add case, save first revision), (c) "Run evaluation" link from dataset view to /experiments/new?dataset=&version= prefill (page has no prefill today, already wrapped in Suspense).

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
