# Scratchpad: T10 Conditional multimodal summarization

## Card
user: "Implement search-optimized multimodal representation generation using LangChain and ChatOpenAI. Pure text chunks must bypass AI summarization. Chunks containing images, diagrams, tables, mathematical formulas, or mixed content must use the selected summarization prompt version. Persist original chunks, AI inputs, structured outputs, generated searchable text, model identifiers, token usage, latency, costs, and processing status. Handle unreadable or ambiguous content without inventing information. Use bounded concurrency and appropriate retry behavior."
Asked 2026-11-29. Size: project (new table + migration, stage, ai.py, API, UI, E2E, live test). Ticket: docs/tickets/T10-conditional-search-text-generation.md. Spec: docs/superpowers/specs/2026-11-30-t10-summarize-design.md. Plan: docs/superpowers/plans/2026-11-30-t10-summarize.md.
Accept (my call): see backlog card Accept line (3 items: zero calls for text-only / one call per multimodal; persistence without base64 and no fallback; concurrency+retry+warnings tested and run view shows counts).

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
- [x] Size + Accept — (uncommitted, card)
- [ ] Spec + plan + drift check
- [ ] Isolate worktree
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Research agent writes spec + plan; lead drift-checks, links, commits, approval spec.

## Decisions
- my call: Size project — why: new table/migration, stage, ai.py with RAG_FAKE_AI guard, read API, UI, E2E, live test.
- my call: OPENAI_API_KEY is present in main .env, so AC14 live test runs for real (small: 3 calls); never simulated.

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
