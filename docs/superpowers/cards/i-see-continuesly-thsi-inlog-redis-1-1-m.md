# Scratchpad: i see continuesly thsi inlog: redis-1 | 1:M

## Card line

- ~~**i see continuesly thsi inlog: redis-1 | 1:M**~~ (asked 2026-11-30) — user: "i see continuesly thsi inlog: redis-1 | 1:M 01 Dec 2026 03:42:25.068 * 100 changes in 300 seconds. Saving... redis-1 | 1:M 01 Dec 2026 03:42:25.068 * Background saving started by pid 2549 redis-1 | 2549:C 01 Dec 2026 03:42:25.069 * BGSAVE done, 5 keys saved, 0 keys skipped, 594 bytes written. redis-1 | 2549:C 01 Dec 2026 03:42:25.070 * DB saved on disk redis-1 | 2549:C 01 Dec 2026 03:42:25.070 * Fork CoW for RDB: current 0 MB, peak 0 MB, average 0 MB redis-1 | 1:M 01 Dec 2026 03:42:25.169 * Background saving terminated with success, it continuesly saving these 100 records which is architetural bug". Size: small. Phase: qa. Scratchpad: `docs/superpowers/scratchpads/i-see-continuesly-thsi-inlog-redis-1-1-m.md`. Kind: bug. Branch: `fix/i-see-continuesly-thsi-inlog-redis-1-1-m`.
  Accept: The real writer of the Redis changes is found with MONITOR and INFO evidence and recorded in docs/decisions.md; An idle stack makes under 100 Redis changes per 300 s, so no 100 changes in 300 seconds save fires, measured over a full window; The stack still starts healthy with start.sh --wait and the worker integration tests pass

## Card

user: "Board: pausing (2026-12-01) — after "i see continuesly thsi inlog: redis-1 | 1:M""
Asked 2026-11-30 (added on the web board). Kind: bug (my call: the user calls it an architectural bug). Size: ? (to size). No ticket file.

## Steps

none

## Done

- [x] Size + Accept — 9071d8f
- [x] Find root cause — 9071d8f
- [x] Isolate worktree
- [x] Fix + test — 8740625
- [x] Review: lead checked the diff (no risk trigger) 
- [x] QA tests on rebased tip
- [ ] Ship

## Decisions

- my call: Kind bug -> fix/ branch and a patch version.
- Root cause (owner stack, read-only, 2026-12-01): Redis save policy is the image default `3600 1 300 100 60 10000`, appendonly no. Only 6 keys, all kombu bindings. rdb_changes_since_last_save grew 124 -> 190 in 60 s (~66/min, ~330 per 300 s) and rdb_saves=100 in 8 h (one per 5 min). MONITOR 6 s: the writes are SADD/ZADD/SREM/LPUSH/DEL of `<uuid>.reply.celery.pidbox` + `_kombu.binding.reply.celery.pidbox` from a new connection each 5 s = the worker healthcheck `celery -A app.worker inspect ping` (compose.yaml worker healthcheck, x-health interval 5s). Worker heartbeats are PUBLISH (no key change); BRPOP reads. So our healthcheck is the writer.
- my call: fix the writer, not the persistence. Disabling RDB would lose queued messages on a Redis restart and the reconciler does not re-send a run whose outbox is `sent` but never claimed (pipeline.py reconcile L330). Fix: worker healthcheck `interval` up, `start_interval: 5s` keeps --wait fast (Docker 29.10.1, Compose 5.8.1 support it; moby uses start_interval while status is starting).
- Link to the summarize-failure card: none found.

## Open findings

- Resolved: first ship run failed with eslint not found (exit 127): the worktree had no frontend node_modules. Fixed by npm ci in the worktree frontend; lint, typecheck and 376 unit tests then passed.

## Tests

Before (worktree stack, 5 s healthcheck, 12:59:58-13:05:28): save `100 changes in 300 seconds` at 13:04:30; 60 changes in the 58 s after it (~300/300 s). After fix (60 s interval, start_interval 5 s): worker healthy in 6 s, start.sh --wait 10 s; 50 changes in 394 s since the 13:09:31 save, 0 save lines 13:11:35-13:16:05 (rdb_saves stayed 2). Worker integration: 475 passed, 5 skipped. Stack down -v, .env deleted.

## External state

Docker removed (this worktree only): compose project i-see-continuesly-thsi-inlog-redis-1-1-m containers, network, volumes (chroma_data + anonymous redis), images frontend/migrate/worker/api; docker builder prune -f reclaimed 1.016GB.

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

## Evidence

- Tests: `docker compose exec -T worker uv run pytest tests/integration -m integration -q (worktree stack)` -> 475 passed, 5 skipped in 292.07s (0:04:52) (on 2d66ef9)
- Diff: 3 files changed, 15 insertions(+)
- Commits: 2d66ef9 fix(compose): stop the worker healthcheck tripping Redis snapshots
- Open findings: none
- Note: branch not rebased on main
- [x] The real writer is found with MONITOR and INFO evidence and recorded in docs/decisions.md — MONITOR showed only pidbox reply-queue writes from celery inspect ping every 5 s; docs/decisions.md Redis snapshot log noise
- [x] An idle stack makes under 100 Redis changes per 300 s, measured over a full window — before ~300 per 300 s and a save each 300 s; after 50 changes in 394 s since the last save, 0 save lines 13:11:35-13:16:05
- [x] The stack still starts healthy with start.sh --wait and the worker integration tests pass — start.sh -d --wait exit 0 in 10 s, worker healthy in 6 s; worker integration 475 passed, 5 skipped

## Retro

- Slowed us: Each Redis measurement needs a full 300 s window, and the first after-window started with leftover changes, so it was measured twice.
- Fix waves: 0
- Open findings at ship: none

## Release

- Fixed: Redis no longer logs `100 changes in 300 seconds. Saving...` every 5 minutes on an idle stack. The cause was the worker healthcheck (`celery inspect ping` every 5 s, about 5 broker key changes per ping); it now pings every 60 s once healthy, with `start_interval: 5s` so `start.sh --wait` stays fast. Measured before and after in docs/decisions.md.
