# Scratchpad: Evaluations: run a real eval from the dataset page (part 2 of 2)

## Card
user: "experiementing and evaulating , experience should be real eval" Asked 2026-12-06. Size: small. Spec: none. Plan: none.
Split (user: "split it into two cards") from "Evaluations: create a dataset in the UI and add cases one by one"; original words: "Evaluations has only import dataset but i want to have manual option for user who wants to create from UI and add one by one experiementing and evaulating , experience should be real eval".

## Prompt
From a dataset built in the UI, let the user run a real evaluation of the saved version against a real index variant with the existing experiment runner and metrics, and see its results, so they can experiment and evaluate as they add cases; done when the dataset page starts a real experiment on its saved version and shows the results.

## Branch
feat/evaluations-run-a-real-eval-from-the-dataset-page-part-2-of-2

## Worktree
.claude/worktrees/evaluations-run-a-real-eval-from-the-dataset-page-part-2-of-2

## Head
none

## Step
4 Build

## Steps
none

## Done
- [x] 3 Size: small, Accept written (my call); no gates configured

## In flight
none: the first card agent died from context overflow mid-build (after starting the implementer role). Its uncommitted edits (experiments-table.tsx, experiments/new/page.tsx, e2e dataset-run.spec.ts) are in a wip(kanban) tip commit: git reset --soft HEAD~1 first, then review them before continuing.

## Next action
Build: builder prefill from ?dataset&version; dataset page Run experiment + Experiments tab (ExperimentsTable datasetVersionId prop); stack e2e.

## Decisions
- Frontend only: reuse T17 builder (prefill via query) and ExperimentsTable (filter by version); no backend change, no second eval path.

## Open findings
none

## Tests
none

## External state
none

## Notes
Part 1 shipped as v0.31.0: create an empty dataset from the Evaluations page and add cases one at a time, each saved as an immutable version. Reuse the T17 experiment runner (experiments over a dataset version and index variants) and T18 metrics/results pages; no second eval path. Two card agents died from context overflow on the original card: read small.
The ship step failed on part 1 until the card line had a `Branch:` field: make sure `board.py move` writes it (scratchpad ## Branch holds the bare branch name).

## Release
none

## Ledger
none
