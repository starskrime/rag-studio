# Scratchpad: Local embeddings 4: compare OpenAI and local variants and document

## Card
Local embeddings 4: compare OpenAI and local variants and document. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 4 of the local embeddings plan (section 5): compare an OpenAI and a local index variant in a real experiment on the same dataset version and update the docs, as the plan describes; done when the section 5 card 4 checks pass.

## Branch
feat/local-embeddings-4-compare-openai-and-local-variants-and-document

## Worktree
.claude/worktrees/local-embeddings-4-compare-openai-and-local-variants-and-document

## Head
f7133a0

## Step
6 Build

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- [x] Size: small; Accept written (3 items)
- [x] Main green: unit, worker integration, frontend lint/typecheck/vitest/build, Playwright embeddings+nav — f7133a0 (nav spec stale after LE2 + light tokens, fixed)
- [ ] Experiment OpenAI vs hf: variant, results recorded from the run
- [ ] Docs: decisions, limitations, README

## In flight

## Next action
Download BAAI/bge-small-en-v1.5 on :8100, start TEI, build OpenAI and hf: variants, run the one_factor experiment.

## Decisions

## Open findings
none (card-3 host failures confirmed environment-only: worker -m integration 663 passed, 7 skipped)

## Tests
f7133a0: backend unit 566 passed; ruff ok; worker APP_ENV=test -m integration 663 passed 7 skipped; frontend lint/typecheck/vitest 146/build ok; Playwright nav+embeddings-states 3 projects ok; stack embeddings spec 1 passed

## External state

## Notes
- API prefix /api/v1. TEI: TEI_TAG=cpu-arm64-1.10 LOCAL_EMBEDDINGS_MODEL=<org>--<name>/<sha> docker compose --profile local-embeddings up -d embeddings (compose.yaml:146-161).
- Experiment API: POST /experiments with matrix {mode: one_factor, base: Variant, factors: {index_variant_id: [a, b]}} (backend/app/experiments/plan.py:46-91); index variants come from ingestion runs whose config sets the embedding model; hf: prefix routes to TEI (backend/app/ai.py:177, ingestion/index.py:104).

## Release

## Ledger
