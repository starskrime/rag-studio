# Scratchpad: White and blue UI; knowledge base selector above Overview

## Card line

- **White and blue UI; knowledge base selector above Overview** (asked 2026-12-06) — user: "update ui with white and shades of blue. and move knowladge base selection drop down under the log in menu before Overview menu.". Size: small. Phase: intake. Scratchpad: `docs/superpowers/scratchpads/white-and-blue-ui-knowledge-base-selector-above-overview.md`. Branch: `feat/white-and-blue-ui-knowledge-base-selector-above-overview`.
  Prompt: Update the whole UI to a white and shades of blue color scheme, and move the knowledge base selection dropdown in the menu so it sits under the log in menu, before the Overview menu item; done when every screen shows white surfaces with blue shades and the knowledge base dropdown appears directly above Overview in the menu.
  Accept: every screen uses white surfaces with blue M3 light tokens at WCAG AA; the KB selector sits in the sidebar below the RAG Studio brand and directly above Overview, reachable in the collapsed rail and the mobile drawer, and is gone from the top bar; AGENTS.md section 4 and docs/decisions.md say light white-and-blue M3

## Card

user: "update ui with white and shades of blue. and move knowladge base selection drop down under the log in menu before Overview menu." Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Prompt

Update the whole UI to a white and shades of blue color scheme, and move the knowledge base selection dropdown in the menu so it sits under the log in menu, before the Overview menu item; done when every screen shows white surfaces with blue shades and the knowledge base dropdown appears directly above Overview in the menu.

Accept: every screen uses white surfaces with blue M3 light tokens at WCAG AA (contrast.test passes); the KB selector sits in the sidebar below the RAG Studio brand and directly above Overview, reachable in the collapsed rail and the mobile drawer, and is gone from the top bar; AGENTS.md section 4 and docs/decisions.md say light white-and-blue M3

## Steps

none

## Done

- [x] Size: small, Accept written, drift check clean
- [x] Build: light blue tokens + contrast test, layout light, KB selector in sidebar/rail/drawer, e2e position test, docs
- [x] Review, final review
- [x] QA: frontend checks, rendered stack check (stack-kb + stack-mobile 18 passed; rebased on main, 142 vitest)
- [ ] Ship

## Decisions

- my call: M3 light scheme from a blue seed via token swap in globals.css only; components unchanged where tokens suffice — why: tokens drive every screen, and contrast.test guards AA.
- my call: "log in menu" = sidebar brand block (no login exists); selector goes between brand and Overview, removed from the top bar, icon-only in the collapsed rail, full in the drawer — why: user's words plus Lead note.
- my call: rewrite the e2e "KB selector sits top left" test to assert selector above Overview — why: the old position is the behaviour being changed.
- my call: inline review (reviewer role) instead of a dispatched reviewer subagent — why: no Agent tool in this card session.
- Drift check (researcher): Prompt keeps both asks (white+blue, selector above Overview); adds only "every screen" as the done criterion; nothing dropped.

## Open findings

Review (inline, git diff main..., 8 files): no blocking findings. Every Accept item met. Minor: dark mockup SVG is now a layout reference only (noted in decisions.md).
Final review: pass. Whole branch matches both asks, nothing extra; tokens.test guard sentence kept in AGENTS.md; old e2e position test replaced (behaviour changed by request); shadcn `dark:` variants now inert (no .dark class), harmless. No findings.

## Tests

QA: e2e stack-kb+stack-mobile 18 passed after drawer fix in knowledge-bases.spec; post-rebase lint 0 errors (1 pre-existing warning in chunk-preview.spec), typecheck ok, vitest 142, build ok. QA stack torn down.
lint 0, typecheck 0, vitest 141 passed (contrast.test 8 incl. white+blue check)

## External state

none

## Notes

UI is Material Design 3 dark since v0.22.0 (tokens, Roboto, state layers); AGENTS.md section 4 and docs/decisions.md record it, and say dark. The KB selector lives in the shell's top bar (frontend/src/components/kb-selector.tsx, app-shell.tsx). The app has no login; "the log in menu" is the user's word for the top of the sidebar (the RAG Studio brand block). Running in parallel: the ingestion-stages card (run view stage tiles) is in QA; expect a rebase.

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build; npx playwright test --no-deps --project=stack-kb --project=stack-mobile e2e/stack/knowledge-bases.spec.ts` -> lint 0 errors, typecheck ok, vitest 142 passed, build ok; e2e stack-kb+stack-mobile 18 passed (on c4cab64)
- Diff: 8 files changed, 71 insertions(+), 44 deletions(-)
- Commits: c4cab64 test(web): KB selector e2e opens the drawer below 768; 052df73 feat(ui): KB selector in the sidebar above Overview; docs say light white-and-blue M3; d471998 feat(ui): M3 light white-and-blue tokens
- Open findings: Review (inline, git diff main..., 8 files): no blocking findings. Every Accept item met. Minor: dark mockup SVG is now a layout reference only (noted in decisions.md). Final review: pass. Whole branch matches both asks, nothing extra; tokens.test guard sentence kept in AGENTS.md; old e2e position test replaced (behaviour changed by request); shadcn `dark:` variants now inert (no .dark class), harmless. No findings.
- [x] every screen uses white surfaces with blue M3 light tokens at WCAG AA — globals.css light tokens; contrast.test passes (vitest 142)
- [x] KB selector in sidebar below brand, directly above Overview, in rail and mobile drawer, gone from top bar — knowledge-bases.spec.ts:172 passes on stack-kb (1280) and stack-mobile (390, drawer); header has 0 selectors
- [x] AGENTS.md section 4 and docs/decisions.md say light white-and-blue M3 — commit 052df73

## Retro

- Slowed us: Mobile e2e: the selector lives only in the drawer below 768, so three KB specs needed to open it first; rebase clean.
- Fix waves: 0
- Open findings at ship: Review (inline, git diff main..., 8 files): no blocking findings. Every Accept item met. Minor: dark mockup SVG is now a layout reference only (noted in decisions.md). Final review: pass. Whole branch matches both asks, nothing extra; tokens.test guard sentence kept in AGENTS.md; old e2e position test replaced (behaviour changed by request); shadcn `dark:` variants now inert (no .dark class), harmless. No findings.

## Release

v-next (set by board.py ship), 2026-12-06, commits d471998..c4cab64
