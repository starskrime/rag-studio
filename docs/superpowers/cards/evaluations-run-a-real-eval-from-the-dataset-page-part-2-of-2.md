# Scratchpad: Evaluations: run a real eval from the dataset page (part 2 of 2)

## Card line

- **Evaluations: run a real eval from the dataset page (part 2 of 2)** (asked 2026-12-06) — user: "experiementing and evaulating , experience should be real eval". Size: small. Phase: qa. Branch: `feat/evaluations-run-a-real-eval-from-the-dataset-page-part-2-of-2`. After: evaluations-create-a-dataset-in-the-ui-and-add-cases-one-by-one-part-1-of-2. Scratchpad: `docs/superpowers/scratchpads/evaluations-run-a-real-eval-from-the-dataset-page-part-2-of-2.md`.
  Prompt: From a dataset built in the UI, let the user run a real evaluation of the saved version against a real index variant with the existing experiment runner and metrics, and see its results, so they can experiment and evaluate as they add cases; done when the dataset page starts a real experiment on its saved version and shows the results.
  Accept: the dataset page "Run experiment" opens the existing experiment builder prefilled with the viewed saved version; the dataset page Experiments tab lists that version's experiments, each linking to its results page; a stack e2e (fake AI, real runner and index variant) launches from the dataset page and sees the results.
  Note (you, 2026-12-06): split it into two cards

## Card

user: "experiementing and evaulating , experience should be real eval" Asked 2026-12-06. Size: small. Spec: none. Plan: none.
Split (user: "split it into two cards") from "Evaluations: create a dataset in the UI and add cases one by one"; original words: "Evaluations has only import dataset but i want to have manual option for user who wants to create from UI and add one by one experiementing and evaulating , experience should be real eval".

## Prompt

From a dataset built in the UI, let the user run a real evaluation of the saved version against a real index variant with the existing experiment runner and metrics, and see its results, so they can experiment and evaluate as they add cases; done when the dataset page starts a real experiment on its saved version and shows the results.

## Steps

none

## Done

- [x] 3 Size: small, Accept written (my call); no gates configured
- [x] 4 Build: a38d13b (dataset-view Run experiment + Experiments tab, builder prefill, stack e2e); lint+typecheck pass
- [x] 5 Review: approve, no findings (diff 108 lines; builder prefill reaches DatasetStep; vitest pass)
- [x] 6 Final review: same diff, nothing to add
- [x] 7 QA: stack-experiments 4 passed on the fake-AI compose stack; stack down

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

## Evidence

- Tests: `cd frontend && API_PORT=8101 WEB_PORT=3201 npx playwright test --project=stack-experiments (stack: APP_ENV=test RAG_FAKE_AI=1 ./start.sh -d --wait); npm run lint && npm run typecheck && npm test` -> stack-experiments 4 passed (37.3s); lint 0 errors, typecheck ok, vitest pass (on 29acc28)
- Diff: 4 files changed, 91 insertions(+), 5 deletions(-)
- Commits: 29acc28 feat(evaluations): run an experiment from the dataset page
- Open findings: none
- [x] Dataset page Run experiment opens the builder prefilled with the viewed saved version — dataset-run.spec.ts asserts the Dataset combobox holds the dataset and the created experiment's dataset_version_id equals the viewed version
- [x] Experiments tab lists that version's experiments, each linking to its results page — dataset-run.spec.ts opens the Experiments tab, checks href /experiments/{id}, clicks through to the results heading
- [x] Stack e2e (fake AI, real runner and index variant) launches from the dataset page — dataset-run.spec.ts passed on the real compose stack with RAG_FAKE_AI=1, run polled to completed with result rows

## Retro

- Slowed us: Two card agents died from context overflow; reading small and logging long output kept this one alive
- Fix waves: 0
- Open findings at ship: none
Lesson candidate: Card agents log long command output to a file and read only its tail

## Release

The dataset page now has a Run experiment button that opens the experiment builder on the saved version being viewed, and an Experiments tab that lists that version's experiments with links to their results.
