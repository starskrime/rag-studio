# Scratchpad: i see continuesly thsi inlog: redis-1 | 1:M

## Card
user: "Board: pausing (2026-12-01) — after "i see continuesly thsi inlog: redis-1 | 1:M""
Asked 2026-11-30 (added on the web board). Kind: bug (my call: the user calls it an architectural bug). Size: ? (to size). No ticket file.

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
- [ ] Find root cause
- [ ] Isolate worktree
- [ ] Fix + test
- [ ] Review (if a risk trigger applies) + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Card lead: find out what writes ~100 Redis keys every 300 s in the owner's idle stack (read-only inspection), then size.

## Decisions
- my call: Kind bug -> fix/ branch and a patch version.

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Board: user ran /kanban resume 1 (2026-12-01): this card only, then the board pauses.
- What the log shows: Redis RDB snapshot rule "100 changes in 300 seconds" fires repeatedly; each BGSAVE writes 5 keys (594 bytes). So something changes Redis keys >=100 times per 300 s on an idle stack (candidates: Celery broker polling/heartbeats/unacked keys, the API lifespan reconcile loop (15 s), worker heartbeats, kombu bindings). Find the real writer before changing anything (systematic-debugging, root cause, no patching). Possible outcomes: a real bug (a loop writing Redis needlessly) -> fix the writer; or expected broker traffic + default RDB save policy -> change the Redis persistence config deliberately (e.g. broker data does not need RDB snapshots) and document why. Either way, record the evidence (redis-cli MONITOR / INFO commandstats sample) in docs.
- Inspecting the owner's running openrag stack: READ-ONLY only (docker compose logs, redis-cli INFO/MONITOR for a few seconds); never restart, stop or change it. Reproduce on this worktree's own compose stack.
- A second card from the same paste is in Backlog ("worker-1 | {time: ...}": a summarize stage failure traceback). It is a different issue — do not fix it here; note any link you find.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.

## Release
none

## Ledger
none
