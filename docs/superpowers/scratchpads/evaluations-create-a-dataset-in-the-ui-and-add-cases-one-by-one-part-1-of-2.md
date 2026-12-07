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
6e67cd87e58fed8387425d5993c9fdf9af212b7f

## Step
9 Ship

## Steps
none

## Done
- [x] Task 1 create an empty dataset from the UI — a554ffc
- [x] Task 2 dataset view: add cases one at a time, each saved as an immutable version — 6e67cd8

## In flight
none

## Next action
Review (reviewer skill), then Final review, then QA on 8101/3201 (stack is up, keyless).

## Decisions
my call: skipped loading the TDD framework skill — why: context limits
my call: prettier is not a project tool, its output ignored — why: not in package.json scripts
my call: the e2e helper waits for ?case=case-N after Add case — why: router.replace is async, filling before the editor switched typed into the previous case
my call (lead): reuse the split card's branch and worktree — why: task 1 is done there and belongs to this part.

## Open findings
Review (reviewer): none. Checked the empty r0 fallback (rubric matches backend Rubric defaults), parent_version_id null on first save, the new GET /evaluation-datasets/{id}, 404 path.
Final review (final-reviewer): pass, none. Whole branch matches the Prompt; no part 2 work; no guard or test removed; r0 id "" only feeds the empty history list.

## Tests
review: ruff + format pass; unit 529 passed; integration test_dataset_api 16 passed (worker); e2e stack-datasets (3 viewports): 9 passed; frontend lint + typecheck pass
QA (8101/3201, keyless): e2e stack-datasets 9 passed, 3 skipped (manual-dataset at 3 viewports); curl: POST empty dataset -> version null, GET /evaluation-datasets/{id} 200, unknown id 404; stack torn down

## External state
none

## Notes
Two card agents died from context overflow on the original card (the second while starting task 2, the dataset view). Read small.
Reuse the T16 dataset/version/case API (backend/app/api/evaluation_datasets.py create() at L176); immutable versions are enforced by SQLite triggers.

## Release
none

## Ledger
none
