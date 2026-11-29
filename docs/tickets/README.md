# Tickets — shared rules

Every ticket in this folder is one OpenKanban card on [`backlog.md`](../../backlog.md). Each card's line links its ticket file. This page applies to **every** ticket. An implementing agent reads, in this order:

1. [`RAG_STUDIO_SPEC.md`](../../RAG_STUDIO_SPEC.md): the authoritative specification (V3).
2. `AGENTS.md`: engineering guidelines. T01 creates it; until then, use the rules below.
3. This page, then its own ticket file, then [`docs/implementation-plan.md`](../implementation-plan.md) for boundaries, dependencies and the "Cross-ticket contracts" table. A shared table, function, route, config path or env switch is used under the name and owner listed there; if a ticket's text disagrees with that table, the table wins and the ticket is corrected.
4. The research notes in [`docs/research/`](../research/). Re-verify any library API you touch against the pinned version's official docs before coding; the notes may be stale.

The ticket order on the board is the dependency order. A ticket never builds what a later ticket owns (see "Scope boundaries" in the plan).

## Global backend engineering rules

- Act like an experienced, pragmatic Principal Python Engineer.
- Prefer the smallest reliable implementation.
- Prefer functions over unnecessary classes. Use classes where they genuinely help: schemas, ORM models, stateful clients.
- Use Pythonic code and native library capabilities.
- Avoid unnecessary design patterns.
- Avoid generic repositories, provider registries, factories, builders and manager classes without demonstrated need.
- Do not wrap libraries merely to create architectural layers.
- Do not create speculative abstractions.
- Avoid excessive comments and boilerplate. Add comments only to explain non-obvious engineering decisions.
- Keep module boundaries practical (spec §8 layout).
- Use meaningful type hints.
- Implement reliability where necessary without overengineering.
- Make every important implementation decision understandable during a technical interview.
- **Clean-code showcase (owner, binding):** no method sprawl (a helper used once stays inline), no duplicated logic (search for and reuse an existing function before writing one), no patches or workarounds (fix root causes; no band-aid try/except, flags or special cases). Reviews treat these as Important findings.
- Simplicity must not compromise correctness, maintainability, security or reliability.

## Global frontend engineering rules

- Follow the visual direction of the supplied SVG (`docs/mockups/pipeline-original.svg`) and the spec §19 tokens: dark theme, palette, typography, spacing.
- Keep navigation and component hierarchy consistent. Reuse the T02 shell components.
- Use actual backend data. Functional interactions, never static mockups.
- Support loading (skeleton), empty (with next action), processing (real counts), success and error (actionable, with correlation ID and retry) states.
- Responsive layouts: ≥1280 split panes, 768–1279 collapsed sidebar plus drawer or tabs, <768 stacked. No horizontal page overflow.
- Accessible keyboard navigation, visible focus, readable contrast (WCAG AA), reduced motion, screen-reader status announcements.
- Verify the visual implementation against the spec during review.

## Non-negotiable architectural invariants

1. All application-level LLM prompts are manageable through the UI.
2. Every prompt modification creates an immutable version.
3. Every runtime pipeline configuration is manageable through the UI.
4. Every pipeline execution retains an immutable configuration snapshot.
5. Historical executions remain inspectable after configuration changes.
6. Original source documents and chunks are preserved.
7. Text-only chunks never require an AI summarization call.
8. Multimodal chunks receive AI-generated search-optimized representations.
9. Vector retrieval operates on searchable representations.
10. Answer generation uses original multimodal evidence.
11. Citations resolve to original source content.
12. Historical index versions remain isolated and available for experiments.
13. Evaluation comparisons use controlled document and dataset versions.
14. All displayed processing results and metrics originate from actual execution.
15. Secrets remain server-side and are excluded from configuration snapshots.
16. No ticket introduces unnecessary backend complexity.

## Testing rules

- Backend: `backend/tests/unit/` (no I/O beyond temp files, no network) and `backend/tests/integration/` (file-backed SQLite, Chroma, Redis, mocked AI). Opt-in markers: `live` (real OpenAI, needs `OPENAI_API_KEY`) and `slow` (hi_res models). The default run excludes both.
- Every test has a stated purpose: what it protects and why it's needed. No test volume for its own sake, and no per-function suites unless the logic warrants it.
- Frontend: Playwright E2E specs under `frontend/e2e/`. Vitest only for non-trivial client logic.
- Live results are never simulated. Without a key, the live part of a ticket is reported as Blocked (plan decision D11).

## Definition of done (all tickets)

- All acceptance criteria are satisfied.
- Functionality is implemented without placeholders.
- Relevant tests pass. Ruff lint and format pass. The frontend type-check and lint pass.
- Error handling and validation are implemented.
- Required data is persisted correctly.
- Relevant UI functionality uses actual backend data.
- No secrets or credentials are committed.
- Documentation is updated (`docs/decisions.md` for consequential decisions, `docs/limitations.md` for known limits, the README section if user-facing).
- Existing functionality continues working.
- The implementation has passed code review (OpenKanban final review).
- Verification evidence is recorded using the OpenKanban workflow (`board.py evidence`).
- Remaining limitations and assumptions are documented.

## Ticket file structure

Title · Objective · Context (with spec refs) · Scope · Out of scope · Dependencies · Technical implementation guidance (libraries, constraints, data contracts, persistence, config options, edge cases, research to do first, security and reliability) · Acceptance criteria (Given/When/Then; success, failure, validation, persistence, UI, integration) · Testing requirements · Definition of done (this page plus ticket specifics) · Verification steps (commands, requests, UI checks).
