# Scratchpad: worker-1 | {time: 2026-12-01 03:15:13,748, level: INFO, logger:

## Card
The user's words are the card line on backlog.md (a pasted worker log, too long and quote-heavy to copy here): an httpx INFO line "POST https://api.openai.com/v1/chat/completions 200 OK", then ERROR from app.ingestion.pipeline "stage failed run_id=69437808-e60a-4e52-9d73-b6a42fb3f2a6 stage=summarize attempt=2 correlation_id=3f1fcc0d-ca7f-4d4d-bd41-52955d6c4c72", with a traceback through pipeline.py run_stage -> summarize -> langchain_core ainvoke/agenerate -> langchain_openai _agenerate -> response.parse() -> openai/_legacy_response.py parse (the paste is cut off there).
Asked 2026-11-30 (added on the web board). Kind: bug (my call: a real run failed). Size: ? (to size). No ticket file.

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
Card lead: read the failed run's stored error and the worker log on the owner's stack (read-only), find the exception the cut-off traceback ends in, then size.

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
- What we know: OpenAI answered 200 OK, then parsing the response failed inside openai's parse step (structured output). Candidates to confirm with evidence, not guess: a refusal or truncated output (finish_reason length -> LengthFinishReasonError / ContentFilterFinishReasonError), the response not matching the Pydantic schema, a model/feature mismatch for structured output, or an SDK version issue. attempt=2 means the stage was already retried once. The full traceback and the stored error are in the owner's stack: docker compose logs worker (from the main checkout) and the run's stage row (run 69437808-e60a-4e52-9d73-b6a42fb3f2a6) in the owner's SQLite — READ-ONLY; never stop, restart or change the owner's openrag stack or its data.
- PAID: the user paid for that failing call. Reproduce with a recorded/fake response (unit/integration with a stubbed transport returning the same kind of body), never by calling OpenAI again. At most one live verification call at the very end, only if nothing else can prove the fix, run once.
- Expected behaviour (T10): a chunk whose AI output cannot be used must be stored as failed with a clear cause and fix (StageError text), no invented text, and only that chunk retried on run retry — check whether the stage failed as a whole instead of per chunk, and whether the error message shown to the user names the cause.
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
