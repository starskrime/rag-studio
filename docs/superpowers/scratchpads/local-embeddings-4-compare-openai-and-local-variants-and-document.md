# Scratchpad: Local embeddings 4: compare OpenAI and local variants and document

## Card
Local embeddings 4: compare OpenAI and local variants and document. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 4 of the local embeddings plan (section 5): compare an OpenAI and a local index variant in a real experiment on the same dataset version and update the docs, as the plan describes; done when the section 5 card 4 checks pass.

## Branch
feat/local-embeddings-4-compare-openai-and-local-variants-and-document

## Worktree
.claude/worktrees/local-embeddings-4-compare-openai-and-local-variants-and-document

## Head

## Step
5 Isolate

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- [x] Size: small; Accept written (3 items)
- [ ] Main green: unit, worker integration, frontend lint/typecheck/vitest/build, Playwright embeddings+nav
- [ ] Experiment OpenAI vs hf: variant, results recorded from the run
- [ ] Docs: decisions, limitations, README

## In flight

## Next action
Create the worktree, start the QA stack on 8100/3200, run the main-green suite.

## Decisions

## Open findings
- From card 3: one host run of the full suite showed 14 failed / 72 errors, believed to be integration tests without Redis/Chroma/APP_ENV=test on the host; never re-run after ship. Confirm in the worker container and fix any real failure in this card.

## Tests

## External state

## Notes
- Experiment API: POST /experiments with matrix {mode: one_factor, base: Variant, factors: {index_variant_id: [a, b]}} (backend/app/experiments/plan.py:46-91); index variants come from ingestion runs whose config sets the embedding model; hf: prefix routes to TEI (backend/app/ai.py:177, ingestion/index.py:104).

## Release

## Ledger
