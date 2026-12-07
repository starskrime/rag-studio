# Scratchpad: Evaluations: create a dataset in the UI and add cases one by one (part 1 of 2)

## Card
user: "i want to have manual option for user who wants to create from UI and add one by one" Asked 2026-12-06. Size: small. Spec: none. Plan: in Done below.
Split (user: "split it into two cards") from "Evaluations: create a dataset in the UI and add cases one by one"; original words: "Evaluations has only import dataset but i want to have manual option for user who wants to create from UI and add one by one experiementing and evaulating , experience should be real eval". Part 2 (real eval from the dataset page) is its own card and waits on this one.

## Prompt
Give Evaluations a manual option next to import: a user creates a dataset from the UI without a file and adds cases one at a time, each saved as an immutable version; done when a dataset made in the UI from empty holds cases added one by one.

## Branch
feat/evaluations-create-a-dataset-in-the-ui-and-add-cases-one-by-one (reused from the split card)

## Worktree
.claude/worktrees/evaluations-create-a-dataset-in-the-ui-and-add-cases-one-by-one (reused)

## Head
ab5bdc3c95c88bb7500f9d2fd64e1293fa0d5897

## Step
6 Build, task 2 of 2

## Steps
none

## Done
- [x] Task 1 create an empty dataset from the UI — a554ffc
- [ ] Task 2 dataset view: add cases one at a time, each saved as an immutable version (unfinished e2e spec frontend/e2e/stack-datasets/manual-dataset.spec.ts is in the wip(kanban) tip)

## In flight
none. Tip is a wip(kanban) commit: git reset --soft HEAD~1 first.

## Next action
git reset --soft HEAD~1 in the worktree, write the Accept line on the card, then task 2.

## Decisions
my call (lead): reuse the split card's branch and worktree — why: task 1 is done there and belongs to this part.

## Open findings
none

## Tests
none on this card yet

## External state
none

## Notes
Two card agents died from context overflow on the original card (the second while starting task 2, the dataset view). Read small.
Reuse the T16 dataset/version/case API (backend/app/api/evaluation_datasets.py create() at L176); immutable versions are enforced by SQLite triggers.

## Release
none

## Ledger
none
