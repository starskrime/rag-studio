# Scratchpad: Local embeddings 1: TEI spike on this stack

## Card
Local embeddings 1: TEI spike on this stack. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards).
Prompt: Build card 1 of the local embeddings plan (docs/superpowers/plans/local-embeddings-plan.md section 5): add the TEI embeddings service under a Compose profile and prove it on this Mac; done when the section 5 card 1 checks pass and the measured results are in docs/spike.md.

## Branch
feat/local-embeddings-1-tei-spike-on-this-stack

## Worktree
.claude/worktrees/local-embeddings-1-tei-spike-on-this-stack

## Head

## Step
review

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- size (Accept written, e57118e)
- facts: TEI 1.10 --help flags, auto-truncate default true (changed), single-arch tags, snapshot_download 2.5.0 has dry_run
- build (d37c3b6): compose embeddings service + hf_models, s14_tei.py, spike.md S14 (2.4 docs/s, peak 664 MiB, cosine 0.9999999999998), decisions, plan corrections

## In flight

## Next action
Review git diff main... with openkanban:reviewer.

## Decisions

## Open findings

## Tests

## External state
Worktree compose project local-embeddings-1-tei-spike-on-this-stack: embeddings container up, volume hf_models (model ~439 MB). Tear down with `docker compose --profile local-embeddings down -v` after QA.

## Notes

## Release

## Ledger
