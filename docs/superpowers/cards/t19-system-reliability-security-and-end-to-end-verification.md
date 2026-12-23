# Scratchpad: T19 System reliability, security and end-to-end verification

## Card line

- **T19 System reliability, security and end-to-end verification** (asked 2026-11-29) — user: "Validate the complete application across all components. Verify configuration immutability, prompt versioning, index isolation, original evidence preservation, cancellation, retries, SQLite concurrency, duplicate handling, document deletion, resource cleanup, storage consistency, and error recovery. Validate prompt injection defenses, input validation, secret handling, upload restrictions, request limits, and appropriate knowledge base isolation. Run complete end-to-end workflows and responsive UI checks. Fix integration issues and verify all project-level acceptance criteria.". Size: project. Phase: build (task 6 of 6: final stack run). Branch: `feat/t19-system-reliability-security-and-end-to-end-verification`. Spec: `docs/superpowers/specs/2026-12-01-t19-reliability-security-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t19-reliability-security.md`. Ticket: `docs/tickets/T19-reliability-security-e2e.md`. Depends on: T18. Scratchpad: `docs/superpowers/scratchpads/t19-system-reliability-security-and-end-to-end-verification.md`.
  Accept: Hardening, one test each: 429 with Retry-After, 413 over the JSON cap, huge pages rejected, unsafe filenames and ids never escape storage, canary key leaks nowhere, injected PDF stays untrusted; docs/test-matrix.md maps every listed property to a collected test, enforced by a unit test, incl. an OpenAPI cross-KB 404 sweep and an experiment worker-kill recovery test; Playwright at 1440, 1024 and 390 over every route: no overflow, serious or critical axe violation or XSS, full fake-AI stack suites pass, unverified items are in docs/limitations.md
  Note (you, 2026-12-22): "Start fresh"

## Card

user: "Validate the complete application across all components. Verify configuration immutability, prompt versioning, index isolation, original evidence preservation, cancellation, retries, SQLite concurrency, duplicate handling, document deletion, resource cleanup, storage consistency, and error recovery. Validate prompt injection defenses, input validation, secret handling, upload restrictions, request limits, and appropriate knowledge base isolation. Run complete end-to-end workflows and responsive UI checks. Fix integration issues and verify all project-level acceptance criteria." Asked 2026-11-29. Size: project. Ticket: `docs/tickets/T19-reliability-security-e2e.md`. Spec: docs/superpowers/specs/2026-12-01-t19-reliability-security-design.md. Plan: docs/superpowers/plans/2026-12-01-t19-reliability-security.md.

## Steps

none

## Done

- [x] Size, spec and plan
- [x] Task 1 Request limits — 07c7d3f
- [x] Task 2 Upload pixel bomb and path safety — 60b17ff
- [x] Task 3 Secret canary, injected-PDF canary, prompt sentinel, fake-AI guard — d6e6aa3
- [x] Task 4 KB isolation sweep and experiment worker-kill recovery — 969c9b9
- [x] Task 5 Frontend sweep (overflow, axe, XSS) — 166a7a9
- [x] Task 6 Matrix, docs and final full run — 18468f0, 8b17721, 536cb65 (base_url), 782684e (stale migration tests), f35e615 (dialog focus, dataset page crash), a31d47d (e2e specs, docs)
- [x] Review, one fix round — 2beb366
- [x] Final review, one fix round — 4e5c6af
- [x] QA on the worktree stack at 4e5c6af
- [ ] Ship

## Decisions

- my call: Size project — why: 20 ticket ACs, new middleware, cross-route sweeps, Playwright axe/overflow sweep; gap audit (research, sonnet) found gaps in request limits, secret canary, injection e2e, pixel bomb, traversal on file/export routes, OpenAPI KB sweep, axe, experiment kill.
- my call: Accept = 3 items scoped to the user's verbatim list — why: verbatim words win over the ticket.
- my call: out of scope, written to docs/limitations.md: backup/restore scripts and docs/operations.md, live smoke (AC19), Redis/Chroma compose-restart slow tests beyond what exists, lint ban on Math.random — why: not in the user's words; the live smoke is paid and T20 owns real benchmark results.
- Drift check (spec/plan vs verbatim words): adds nothing unasked; drops ticket-only items (backup/restore, live smoke, AC1 §20/§11/§21 enumeration) — recorded in limitations. Accepted.
- my call: accept planner's bends: ASGI middleware replaces check_search_rate (search cap 30 -> 20/min expensive), new stack-sweep Playwright projects, @axe-core/playwright 4.14.1 devDependency (dependency gate run).
- Planner guess: experiments have no reconciler (reconcile_forever main.py:44-56 pipelines only); kill test in Task 4 decides; fix inside Accept 2.
- my call: NO live OpenAI calls (fake AI only) — why: user pays, same as T18.
- my call: Accept items condensed to the board's 200-character limit (gate refused the long line), no criterion dropped. Full wording still binds: "Accept: Hardening with a regression test each: a general rate limiter answers 429 with Retry-After and JSON bodies over the cap get 413, uploads with huge page dimensions are rejected, NUL-byte and HTML filenames and traversal ids on file and export routes never escape storage, a canary API key appears in no log, snapshot, API body, export or artifact, and an injected-PDF canary stays inside the untrusted-content region; docs/test-matrix.md maps every property the user listed to a collected test enforced by a unit test, including an OpenAPI-generated cross-KB 404 sweep and an experiment worker-kill recovery test; A Playwright sweep at 1440, 1024 and 390 over every route asserts no horizontal overflow, zero serious or critical axe violations and no XSS execution, the full fake-AI stack suites pass, and unverified items are written in docs/limitations.md"
- Rebased onto main b5b2deb. my call: chat retry, partition-samples, embedding model/download/connection/connection-test POSTs are `expensive` — why: they start paid, model or worker work. Defect fixed: chat retry (a paid call) was in the `write` class.
- my call: POST /chunk-preview stays `write` — why: in memory, the UI repeats it on each edit.

## Open findings

- Final review (main...2beb366): 0 Critical, 0 Important, 3 Minor, all fixed in 4e5c6af:
  - `compose.yaml:7-9` does not pass MAX_JSON_BODY_BYTES (Lead's call: pass it, only list the older settings in limitations.md).
  - `docs/experiments.md:87` names `check_search_rate()`, which this branch removed.
  - `docs/limitations.md:274` says the axe sweep covers every route; `/` (redirect) and `/dev/components` (404 by default) are excluded.
- Review (one pass, a31d47d): 2 Important, same root, both fixed test first in 2beb366 (4 unit + 1 integration red, then green):
  - `app/limits.py` body cap: it only applies when Content-Type starts with `application/json`. Another, missing or multipart content type on a JSON route skips it and FastAPI still reads the whole body into memory. Fix: decide by route, not by header.
  - `POST /evaluation-datasets/import`: the multipart body is spooled whole to disk before the 2 MiB file check. Fix: reuse `CappedRoute`.
- Review, minor: compose now passes MAX_JSON_BODY_BYTES (4e5c6af); 21 older settings it does not pass are listed in docs/limitations.md.
- Closed before the review: base_url credentials (536cb65); the limiter bucket and pixel check limits are in docs/limitations.md.
- For the reviewer: rows saved before 536cb65 are not re-validated (docs/limitations.md, Embedding connections).
- Unit tests must run in a shell without the stack's env: with RAG_FAKE_AI=1 and the raised limits exported, 7 fail; clean shell 638 pass.

## Tests

Closing run on a fresh worktree stack, fixes included up to a31d47d. Start env: API_PORT=8100 WEB_PORT=3200 RATE_LIMIT_READ/WRITE/EXPENSIVE_PER_MIN=6000/1200/600 APP_ENV=test.
- Host (a31d47d, clean shell): ruff check and format clean (251 files); `uv run pytest -q` 638 passed; eslint and typecheck clean; vitest 148 passed (at f35e615).
- Integration, whole suite once: `docker compose exec -T worker uv run pytest tests/integration -m integration -q -rs`: 2 failed, 704 passed, 8 skipped. The 2 were stale migration tests: fixed, their two files 20 passed. The whole suite was not rerun. Of the 8 skips, test_embedding_connection was then run with a downloaded model: 1 passed. The other 7 were NOT run: 5 live tests (need a real key), 2 need the sample paper. Secret canaries 3 passed.
- Playwright, `npx playwright test --project=<p> --no-deps --workers=1`. Config A (RAG_FAKE_AI=1), at f35e615 or later: stack-datasets x3 3 passed 1 skipped each; stack-sweep x3 62 each; desktop 67 passed 7 skipped, tablet 53/21, mobile 51/23; stack-kb 9, stack-mobile 9; documents x2 9 passed 1 skipped each; prompts 11, mobile 10 passed 1 skipped; config x2 10 each; summarize x2 and index x2 1 each; explorer x3 8 each; vectors 7, tablet and mobile 6 passed 1 skipped each; chat x3 7 each; experiments x3 4 each; comparison x3 6 each; partition x2 5 each.
- Config B (RAG_FAKE_AI empty, RAG_TEST_STAGES=true, no key), first run: stack 11 passed 1 failed; stack-runs 28 passed 1 failed; stack-runs-mobile 19 passed 1 failed 8 not run. All 3 failures were test defects. After the fix: the 3 model specs 3 passed, run-view desktop 11 passed, stack-runs-mobile whole 28 passed. stack and stack-runs were not rerun whole.
- Skips are per-width specs, `documents.spec.ts:198` (needs E2E_NETWORK=1) and `manual-dataset.spec.ts:40` (datasets exist).
- By hand: traversal ids 404; 3 MB JSON 413; encrypted PDF, 14400x14400 pt PDF and A2 422, A3 accepted; read limit 5 gives 429 with Retry-After, health stays 200; a fake key in api and worker had 0 hits in the compose logs and in 17 GET bodies.
Earlier, per task:
After rebase and extension (8b17721): ruff check/format clean (251 files); unit 632 passed; eslint clean; typecheck ok; vitest 148 passed. On the host without Docker (temporary local Chroma): test_kb_isolation_sweep 25 passed; with fakeredis also test_connection_key_stays_in_its_own_table 1 passed. The other two canary tests not rerun after the rebase.
Task 6 (18468f0, numbers from before the rebase as 65bc085): ruff check/format clean (240 files); unit 563 passed; npm lint 0 errors 1 pre-existing warning; typecheck ok; vitest 135 passed.
Task 1 (07c7d3f): unit 554 passed; integration -k request_limits/documents_api/raw_search/chat_flow/retrieval_evidence 82 passed.
Task 2 (60b17ff): unit 558 passed; integration -k path_safety/documents_api/upload_atomicity 43 passed. Defect fixed: sanitize_filename kept < >.
Task 3 (d6e6aa3): worker -k secret_canary/prompt_injection/prompt_sentinel/test_judge/test_chat_flow 35 passed; compose guard 3 passed; no defect. Planted log.info(key) verified the in-process canary fails.
Task 4 (969c9b9): worker -k kb_isolation_sweep/experiment_worker_kill/experiment_* 43 passed; unit 562 passed. Defect confirmed+fixed: no experiment reconciler (stuck running until 15000 s visibility timeout) -> reconcile_experiments() in experiments/run.py, called from reconcile_forever. Sweep: 96 ops classified, no leak; experiments classified no_kb (scope via manifest).
Task 5 (166a7a9): stack-sweep 55, -tablet 110, -mobile 165 passed (cumulative via deps); vitest 135 passed; typecheck clean; lint 0 errors. Axe defects fixed: label-content-name-mismatch (kb-selector), aria-prohibited-attr (skeletons role=status, 7 files), aria-valid-attr-value (vector tabs), scrollable-region-focusable (stepper tabIndex).

- Review closing runs on 2beb366, no key, no paid calls:
  - host, no stack env: ruff check and format clean; `uv run pytest -q` 642 passed.
  - config A, worker: `uv run pytest tests/integration -m integration -q` 707 passed, 8 skipped (5 live without key, 2 sample paper, 1 embeddings router).
  - config B: `npx playwright test --project=stack --no-deps --workers=1` 12 passed; `--project=stack-runs` 29 passed. Both whole.
  - Not rerun after 2beb366: stack-runs-mobile and the other UI projects (frontend unchanged by the fix).

- QA on 4e5c6af (no key, no paid calls):
  - Host, no stack env: ruff check and format clean (251 files); `uv run pytest -q` 646 passed; eslint and typecheck clean; vitest 148 passed.
  - curl, JSON cap 2000 and read limit 40: 3 MB body to POST /knowledge-bases 413 for application/json, text/plain, application/octet-stream, multipart/form-data, no Content-Type and chunked; 5 KB JSON 413; read over the limit 429 with retry-after 1; health while limited 200.
  - curl, limits restored: the same six 3 MB cases 413; 5 KB JSON 422 (validator, not the cap); encoded and raw `../` on documents, artifacts and experiment export 404; `%00` id 422; 14400x14400 pt PDF 422 page_too_large; A4 PDF 202.
  - Not rerun at 4e5c6af: integration (last whole run 2beb366, no app code changed since) and Playwright (UI projects at f35e615 or later, stack and stack-runs at 2beb366).
  - Never run: 5 live OpenAI tests, 2 sample-paper tests, the E2E_NETWORK=1 upload spec.

## External state

Worktree stack left up. The closing run installed Playwright's chromium-headless-shell 1255 in the user-level cache (~/Library/Caches/ms-playwright). start.sh made the git-ignored worktree .env.
Not pushed. Task 5 implementer ran `docker builder prune -af` on the Docker VM after ENOSPC (build cache only; no images, volumes or data). ~40GB reclaimable images untouched. Task 6 implementer ran `docker builder prune -af` again and `docker compose down -v --rmi local` in the worktree only. Docker was reset since (about 54 GB free, no images or volumes). Backup branch `backup/t19-pre-rebase` (65bc085, before the rebase onto b5b2deb): delete after the ship.

## Notes

- Gap audit: /private/tmp/claude-501/-Users-bakirtalibov-Desktop-projects-for-github-ai-openRag/90c1359d-863f-4758-b535-d183de3eff6b/scratchpad/t19-gap-audit.md. FastAPI 0.165.0, Starlette 1.10.0 pinned. Only limiter: check_search_rate (retrieval/search.py); only body cap: CappedRequest (documents.py). Fake AI switch refused outside APP_ENV=test (config.py:78). @axe-core/playwright not installed. Real SIGKILL tests exist in test_pipeline_recovery.py.
- Ticket T19 has 20 ACs; much is beyond the user's words (backup/restore scripts, live smoke). Verbatim words win.
- Existing: errors.py has 429/Retry-After envelopes; documents.py:341 and artifacts.py:40 set nosniff; no scripts/ dir; no docs/test-matrix.md; playwright projects desktop/tablet/mobile already exist (1440/1024/390).
- .env has an OPENAI_API_KEY line (value not read).

## Evidence

- Tests: `cd backend && uv run pytest -q (4e5c6af); integration suite in worker, stack and stack-runs Playwright (2beb366); other UI projects (f35e615 or later)` -> unit 646 passed; integration 707 passed, 8 skipped; stack 12 and stack-runs 29 passed; ruff, eslint, typecheck clean; vitest 148 passed (on 4e5c6af)
- Diff: 74 files changed, 1917 insertions(+), 171 deletions(-)
- Commits: 4e5c6af fix(t19): compose passes MAX_JSON_BODY_BYTES; docs name the settings it does not pass; 2beb366 T19 review: cap request bodies by route, not by Content-Type; a31d47d test(e2e): model specs fetch their own model, run view matches the visible attempt; f35e615 fix(frontend): return focus from state-opened dialogs, wait for dataset versions before rendering; 782684e test: migration tests read the head revision from the shared fixture; 536cb65 fix(embeddings): refuse credentials, query strings and fragments in a connection base_url; 8b17721 T19: cover the routes, dialogs and connection keys main added; chat retry is an expensive route; 18468f0 T19: test matrix enforced by a unit test; limitations for the T19 section; +5 more
- Open findings: - Final review (main...2beb366): 0 Critical, 0 Important, 3 Minor, all fixed in 4e5c6af: - `compose.yaml:7-9` does not pass MAX_JSON_BODY_BYTES (Lead's call: pass it, only list the older settings in limitations.md). - `docs/experiments.md:87` names `check_search_rate()`, which this branch removed. - `docs/limitations.md:274` says the axe sweep covers every route; `/` (redirect) and `/dev/components` (404 by default) are excluded. - Review (one pass, a31d47d): 2 Important, same root, both fixed test first in 2beb366 (4 unit + 1 integration red, then green): - `app/limits.py` body cap: it only applies when Content-Type starts with `application/json`. Another, missing or multipart content type on a JSON route skips it and FastAPI still reads the whole body into memory. Fix: decide by route, not by header. - `POST /evaluation-datasets/import`: the multipart body is spooled whole to disk before the 2 MiB file check. Fix: reuse `CappedRoute`. - Review, minor: compose now passes MAX_JSON_BODY_BYTES (4e5c6af); 21 older settings it does not pass are listed in docs/limitations.md. - Closed before the review: base_url credentials (536cb65); the limiter bucket and pixel check limits are in docs/limitations.md. - For the reviewer: rows saved before 536cb65 are not re-validated (docs/limitations.md, Embedding connections). - Unit tests must run in a shell without the stack's env: with RAG_FAKE_AI=1 and the raised limits exported, 7 fail; clean shell 638 pass.
- Note: branch not rebased on main
- [x] Hardening, one test each: 429 with Retry-After, 413 over the JSON cap, huge pages rejected, unsafe filenames and ids never escape storage, canary key leaks nowhere, injected PDF stays untrusted — tests in the unit and integration suites; live curl on 4e5c6af: 429 with retry-after 1, 413 for six body kinds, 422 page_too_large, traversal ids 404
- [x] docs/test-matrix.md maps every listed property to a collected test, enforced by a unit test, incl. an OpenAPI cross-KB 404 sweep and an experiment worker-kill recovery test — test_test_matrix.py passes in the 646 unit tests (4e5c6af); the sweep and the worker-kill test pass in the integration run (2beb366)
- [x] Playwright at 1440, 1024 and 390 over every route: no overflow, serious or critical axe violation or XSS, full fake-AI stack suites pass, unverified items are in docs/limitations.md — stack-sweep 62 passed at each width (f35e615 or later), stack 12, stack-runs 29 (2beb366), stack-runs-mobile 28; / (redirect) and /dev/components are outside the axe sweep and listed in docs/limitations.md with the live, sample-paper and network tests never run

## Retro

- Slowed us: Docker ran out of disk and the stack needed two env configs, so whole suites ran several times and could not all run on one commit.
- Fix waves: 2
- Open findings at ship: - Final review (main...2beb366): 0 Critical, 0 Important, 3 Minor, all fixed in 4e5c6af: - `compose.yaml:7-9` does not pass MAX_JSON_BODY_BYTES (Lead's call: pass it, only list the older settings in limitations.md). - `docs/experiments.md:87` names `check_search_rate()`, which this branch removed. - `docs/limitations.md:274` says the axe sweep covers every route; `/` (redirect) and `/dev/components` (404 by default) are excluded. - Review (one pass, a31d47d): 2 Important, same root, both fixed test first in 2beb366 (4 unit + 1 integration red, then green): - `app/limits.py` body cap: it only applies when Content-Type starts with `application/json`. Another, missing or multipart content type on a JSON route skips it and FastAPI still reads the whole body into memory. Fix: decide by route, not by header. - `POST /evaluation-datasets/import`: the multipart body is spooled whole to disk before the 2 MiB file check. Fix: reuse `CappedRoute`. - Review, minor: compose now passes MAX_JSON_BODY_BYTES (4e5c6af); 21 older settings it does not pass are listed in docs/limitations.md. - Closed before the review: base_url credentials (536cb65); the limiter bucket and pixel check limits are in docs/limitations.md. - For the reviewer: rows saved before 536cb65 are not re-validated (docs/limitations.md, Embedding connections). - Unit tests must run in a shell without the stack's env: with RAG_FAKE_AI=1 and the raised limits exported, 7 fail; clean shell 638 pass.
- Blocked waits: 1
Lesson candidate: Decide a body-size or rate guard by route, never by a request header such as Content-Type: a client that omits it skips the guard.
Lesson candidate: When a card adds a setting, check that compose.yaml passes it to the containers, with a test that compares its default to Settings.

## Release

Reliability, security and end-to-end verification of the whole app.
- Request limits: per-client read, write and expensive limits answer 429 with Retry-After; bodies over the JSON cap get 413 whatever the content type. New settings, passed by compose: RATE_LIMIT_READ_PER_MIN, RATE_LIMIT_WRITE_PER_MIN, RATE_LIMIT_EXPENSIVE_PER_MIN, MAX_JSON_BODY_BYTES. Search now falls under the expensive limit.
- Uploads: PDFs with huge pages are rejected; filenames lose angle brackets. Embedding base URLs with credentials are refused; rows saved earlier are not re-validated.
- Recovery: an experiment whose worker was killed is now reconciled instead of staying running.
- UI fixes found by the sweep: axe violations, dialog focus, a dataset page crash.
- Tests: secret and injected-PDF canaries, cross-KB 404 sweep from OpenAPI, Playwright sweep at 1440, 1024 and 390. docs/test-matrix.md maps each property to a test and a unit test enforces it.
- Not run: live OpenAI tests, sample-paper tests, the network upload spec (docs/limitations.md). Backup/restore is out of scope.
