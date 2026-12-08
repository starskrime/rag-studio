# Scratchpad: Local embeddings 4: compare OpenAI and local variants and document

## Card
Local embeddings 4: compare OpenAI and local variants and document. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 4 of the local embeddings plan (section 5): compare an OpenAI and a local index variant in a real experiment on the same dataset version and update the docs, as the plan describes; done when the section 5 card 4 checks pass.

## Branch

## Worktree

## Head

## Step
pick

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

## In flight

## Next action
First verify main's full suite (unit on host; integration inside the worker container) after cards 1-3; then grep plan section 5 card 4; size; write Accept; pass the Ready gate.

## Decisions

## Open findings
- From card 3: one host run of the full suite showed 14 failed / 72 errors, believed to be integration tests without Redis/Chroma/APP_ENV=test on the host; never re-run after ship. Confirm in the worker container and fix any real failure in this card.

## Tests

## External state

## Notes

## Release

## Ledger
