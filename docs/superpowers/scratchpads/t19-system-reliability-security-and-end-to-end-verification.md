# Scratchpad: T19 System reliability, security and end-to-end verification

## Card
user: "Validate the complete application across all components. Verify configuration immutability, prompt versioning, index isolation, original evidence preservation, cancellation, retries, SQLite concurrency, duplicate handling, document deletion, resource cleanup, storage consistency, and error recovery. Validate prompt injection defenses, input validation, secret handling, upload restrictions, request limits, and appropriate knowledge base isolation. Run complete end-to-end workflows and responsive UI checks. Fix integration issues and verify all project-level acceptance criteria." Asked 2026-11-29. Size: project. Ticket: `docs/tickets/T19-reliability-security-e2e.md`. Spec: docs/superpowers/specs/2026-12-01-t19-reliability-security-design.md. Plan: docs/superpowers/plans/2026-12-01-t19-reliability-security.md.

## Branch
none

## Worktree
none

## Head
none

## Step
5 Isolate

## Steps
none

## Done
- [x] Size, spec and plan
- [ ] Task 1 Request limits
- [ ] Task 2 Upload pixel bomb and path safety
- [ ] Task 3 Secret canary, injected-PDF canary, prompt sentinel, fake-AI guard
- [ ] Task 4 KB isolation sweep and experiment worker-kill recovery
- [ ] Task 5 Frontend sweep (overflow, axe, XSS)
- [ ] Task 6 Matrix, docs and final full run
- [ ] Final review
- [ ] Ship

## In flight
none

## Next action
Create worktree on feat/<slug>, then dispatch Task 1 implementer.

## Decisions
- my call: Size project — why: 20 ticket ACs, new middleware, cross-route sweeps, Playwright axe/overflow sweep; gap audit (research, sonnet) found gaps in request limits, secret canary, injection e2e, pixel bomb, traversal on file/export routes, OpenAPI KB sweep, axe, experiment kill.
- my call: Accept = 3 items scoped to the user's verbatim list — why: verbatim words win over the ticket.
- my call: out of scope, written to docs/limitations.md: backup/restore scripts and docs/operations.md, live smoke (AC19), Redis/Chroma compose-restart slow tests beyond what exists, lint ban on Math.random — why: not in the user's words; the live smoke is paid and T20 owns real benchmark results.
- Drift check (spec/plan vs verbatim words): adds nothing unasked; drops ticket-only items (backup/restore, live smoke, AC1 §20/§11/§21 enumeration) — recorded in limitations. Accepted.
- my call: accept planner's bends: ASGI middleware replaces check_search_rate (search cap 30 -> 20/min expensive), new stack-sweep Playwright projects, @axe-core/playwright 4.14.1 devDependency (dependency gate run).
- Planner guess: experiments have no reconciler (reconcile_forever main.py:44-56 pipelines only); kill test in Task 4 decides; fix inside Accept 2.
- my call: NO live OpenAI calls (fake AI only) — why: user pays, same as T18.

## Open findings
none

## Tests
none

## External state
none

## Notes
- Gap audit: /private/tmp/claude-501/-Users-bakirtalibov-Desktop-projects-for-github-ai-openRag/90c1359d-863f-4758-b535-d183de3eff6b/scratchpad/t19-gap-audit.md. FastAPI 0.165.0, Starlette 1.10.0 pinned. Only limiter: check_search_rate (retrieval/search.py); only body cap: CappedRequest (documents.py). Fake AI switch refused outside APP_ENV=test (config.py:78). @axe-core/playwright not installed. Real SIGKILL tests exist in test_pipeline_recovery.py.
- Ticket T19 has 20 ACs; much is beyond the user's words (backup/restore scripts, live smoke). Verbatim words win.
- Existing: errors.py has 429/Retry-After envelopes; documents.py:341 and artifacts.py:40 set nosniff; no scripts/ dir; no docs/test-matrix.md; playwright projects desktop/tablet/mobile already exist (1440/1024/390).
- .env has an OPENAI_API_KEY line (value not read).

## Release
none

## Ledger
none
