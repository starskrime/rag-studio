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
7 QA

## Steps
none

## Done
- [x] 3 Size: small, Accept written (my call); no gates configured
- [x] 4 Build: a38d13b (dataset-view Run experiment + Experiments tab, builder prefill, stack e2e); lint+typecheck pass
- [x] 5 Review: approve, no findings (diff 108 lines; builder prefill reaches DatasetStep; vitest pass)
- [x] 6 Final review: same diff, nothing to add

## In flight
none

## Next action
QA: APP_ENV=test RAG_FAKE_AI=1 API_PORT=8101 WEB_PORT=3201 ./start.sh -d --wait in the worktree, Playwright dataset-run.spec.ts, then compose down.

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
