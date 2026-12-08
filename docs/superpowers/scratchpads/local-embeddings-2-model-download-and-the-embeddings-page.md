# Scratchpad: Local embeddings 2: model download and the Embeddings page

## Card
Local embeddings 2: model download and the Embeddings page. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards).
Prompt: Build card 2 of the local embeddings plan (section 5): the model registry, Hugging Face download in the background, and the Embeddings menu page, as the plan describes; done when the section 5 card 2 checks pass.

## Branch

## Worktree

## Head

## Step
spec and plan done; next isolate

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- Spec and plan written (54 lines); drift check: every Accept item maps to a plan task.
- [ ] Task 1 table, migration, validation and API
- [ ] Task 2 download task, token handling, slow integration test
- [ ] Task 3 UI page and nav
- [ ] Task 4 Playwright, docs, compose limit

## In flight

## Next action
Run the spec approval gate, create the worktree, build Task 1 (tests in the worker container).

## Decisions
- Preview POST writes nothing; the row appears on Download (my call).
- Failed state covered by a route-mocked UI spec; the rest by a real-stack spec.
- huggingface-hub 2.5.0 made a direct dependency (already locked transitively): needs the dependency gate.
- hf_models mounted in api (delete, disk check) and worker.

## Open findings
- From card 1: the embeddings TEI service has no memory limit; the plan suggests 2g in this card.

## Tests

## External state

## Notes
- 2026-12-07: first card agent died of context overflow (autocompact thrashing) right after sizing; nothing built yet.

## Release

## Ledger
