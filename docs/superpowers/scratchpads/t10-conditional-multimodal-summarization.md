# Scratchpad: T10 Conditional multimodal summarization

## Card
user: "Board: pausing (2026-11-30) — after "T10 Conditional multimodal summarization""
Asked 2026-11-29. Size: ? (to size). Ticket: docs/tickets/T10-conditional-search-text-generation.md. Depends on T09 (shipped v0.9.0).

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size

## Steps
none

## Done
- [ ] Size + Accept
- [ ] Spec + plan + drift check
- [ ] Isolate worktree
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Card lead: size the card (step 3), write Accept, then spec + plan.

## Decisions
none

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Board: user ran /kanban resume 1 (2026-11-30): T10 is the one card, then the board pauses.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.9.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG). Accept items must each be under 200 characters, no double quotes.
- The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs / stack-runs-mobile need APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright now runs with workers: 1 (shared stage-control file). Slow paper tests run in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- Live OpenAI: AGENTS.md says live tests need OPENAI_API_KEY, otherwise skip; without a key the live part is reported Blocked, never simulated; integration tests mock AI.
- T09 facts: chunks table (migration 0007) with classify-writable columns modalities, summarization_required, classification, status, skip_reason; original columns immutable (trigger), no INSERT OR REPLACE; classify flags image/table/formula chunks summarization_required=true, text-only false; StageError cause+fix; StageContext.write ownership-guarded; T05 prompts (search_text purpose seeded verbatim) + resolve_prompt_version; T06 snapshot holds prompt text, model ids, pricing (no seeded prices -> cost unavailable), summarization group (timeout_s 60, max_retries 1, concurrency); AGENTS.md pdf-group line updated in T09.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes (API + worker); UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config; browser specs sharing stack-global test controls run in one Playwright worker.

## Release
none

## Ledger
none
