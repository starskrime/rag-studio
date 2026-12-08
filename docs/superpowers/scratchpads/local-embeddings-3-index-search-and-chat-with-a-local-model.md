# Scratchpad: Local embeddings 3: index, search and chat with a local model

## Card
Local embeddings 3: index, search and chat with a local model. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 3 of the local embeddings plan (section 5): set a downloaded model as the running model and use it to index, search and chat in a knowledge base, as the plan describes; done when the section 5 card 3 checks pass and the OpenAI path still works.

## Branch

## Worktree

## Head

## Step
spec and plan

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- [x] Size: project; Accept written; spec and plan written
- [ ] Task 1 catalog, seam, prefixes
- [ ] Task 2 embed stage and query
- [ ] Task 3 API and compose
- [ ] Task 4 UI and Playwright
- [ ] Task 5 docs

## In flight

## Next action
Pass Ready gate, commit, create worktree, build Task 1.

## Decisions
- No active-model row: TEI /info is the truth; UI shows the start command (no Docker socket).
- Local token counting via tokenizers (tokenizer.json in model dir); oversize skipped, TEI --auto-truncate false.
- QA model BAAI/bge-small-en-v1.5.

## Open findings
- Plan guess to verify first: the hf: branch in embedding_model() (card 1 retro).

## Tests

## External state

## Notes

## Release

## Ledger
