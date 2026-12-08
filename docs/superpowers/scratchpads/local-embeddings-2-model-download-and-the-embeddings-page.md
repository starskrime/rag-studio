# Scratchpad: Local embeddings 2: model download and the Embeddings page

## Card
Local embeddings 2: model download and the Embeddings page. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards).
Prompt: Build card 2 of the local embeddings plan (section 5): the model registry, Hugging Face download in the background, and the Embeddings menu page, as the plan describes; done when the section 5 card 2 checks pass.

## Branch
feat/local-embeddings-2-model-download-and-the-embeddings-page

## Worktree
.claude/worktrees/local-embeddings-2-model-download-and-the-embeddings-page

## Head
62a9388

## Step
build (Task 3)

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro
- 1 brainstorming — 2026-12-07T21:13:53
- 2 builder-check — 2026-12-07T21:13:53
- 3 writing-plans — 2026-12-07T21:13:53
- 4 using-git-worktrees — 2026-12-07T21:13:53
- 5 subagent-driven-development — 2026-12-07T21:13:53

## Done
- Spec and plan written (54 lines); drift check: every Accept item maps to a plan task.
- [x] Task 1 table, migration, validation and API (db471de; 548 unit pass)
- [x] Task 2 download task, token handling, slow integration test (62a9388; 551 unit pass; slow MiniLM-L3 pass vs temp Chroma)
- [ ] Task 3 UI page and nav
- [ ] Task 4 Playwright, docs, compose limit

## In flight

## Next action
Build Task 3 (api.ts, src/app/embeddings/page.tsx, nav enabled, 2 s poll, all states).

## Decisions
- my call: uv.lock kept at revision 3 (container uv wrote 5) — why: smallest lock diff, `uv lock --check` passes.
- Preview POST writes nothing; the row appears on Download (my call).
- Failed state covered by a route-mocked UI spec; the rest by a real-stack spec.
- huggingface-hub 2.5.0 made a direct dependency (already locked transitively): needs the dependency gate.
- hf_models mounted in api (delete, disk check) and worker.

## Open findings
- From card 1: the embeddings TEI service has no memory limit; the plan suggests 2g in this card.

## Tests
- unit 551 pass; slow tests/integration/test_local_model_download.py 1 pass (docker, temp chroma on network le2net)

## External state

## Notes
- 2026-12-07: second card agent died of context overflow at the start of Task 3 (while looking at frontend patterns); Tasks 1-2 are committed on the branch.
- 2026-12-07: first card agent died of context overflow (autocompact thrashing) right after sizing; nothing built yet.

## Release

## Ledger
