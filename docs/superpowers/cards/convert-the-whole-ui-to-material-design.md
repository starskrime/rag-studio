# Scratchpad: Convert the whole UI to Material Design

## Card line

- **Convert the whole UI to Material Design** (asked 2026-12-06) — user: "i want to convert whole project to Materail Desing Systems otherwise current desing is ai generated". Size: project. Phase: spec. Spec: `docs/superpowers/specs/2026-12-06-material-design-design.md`. Plan: `docs/superpowers/plans/2026-12-06-material-design.md`. Scratchpad: `docs/superpowers/scratchpads/convert-the-whole-ui-to-material-design.md`. Branch: `feat/convert-the-whole-ui-to-material-design`.
  Accept: the globals.css token layer is the Material 3 dark scheme (colour roles, Roboto type scale, shape scale, motion) and every screen inherits it; primitives and shell follow M3 anatomy (pill buttons with state layers, outlined text fields, primary tab indicator, pill nav indicator, 28px dialogs) with no legacy hard-coded hex colours; AGENTS.md section 4, spec section 19 and docs/decisions.md name Material 3, and frontend lint, typecheck, build and the e2e ui specs pass
  ## Plan
  - [ ] Task 1 Tokens, fonts, state layer
  - [ ] Task 2 Primitives
  - [ ] Task 3 Shell and nav
  - [ ] Task 4 Screens sweep
  - [ ] Task 5 Docs and full verification

## Card

user: "i want to convert whole project to Materail Desing Systems otherwise current desing is ai generated" Asked 2026-12-06. Size: project. Spec: docs/superpowers/specs/2026-12-06-material-design-design.md. Plan: docs/superpowers/plans/2026-12-06-material-design.md.

## Steps

none

## Done

- Step 3 Size: project, Accept written (gate passed).
- Step 4: spec and plan written (5 tasks), linked on the card; approval spec exit 0.
- Step 5: worktree created from main 2e97456.
- Step 6 Task 1 done: 182bb85 feat(ui): M3 dark tokens, Roboto, state layer.
- Step 6 Task 2 done: c1dd150 feat(ui): M3 anatomy for primitives (lint, typecheck, 135 unit, gallery e2e desktop+mobile pass).
- Step 6 Task 3 done: 846fb2e feat(ui): M3 navigation and shell (navigation.spec 29 pass; focus-outline test now expects M3 primary #d0bcff).
- Step 6 Task 4 done: 86b66fe feat(ui): screens read M3 tokens only (tokens.test.ts; 19 files swept; 136 unit, lint, typecheck pass).
- Step 8 QA: each Accept item checked on worktree stack 3200 (served CSS has M3 roles, Roboto, M3 easing, 28px) plus t5 logs; evidence written.
- Step 7 Final review: approved, no findings (scope matches Accept; no guard/test removed, only the focus-outline colour expectation updated; no nav reorder or rename; no new dependency).
- Step 7 Review: approved, no findings (40 files; state-layer `relative` precedes `.absolute` in built CSS so dialog/sheet close buttons keep their position; no hex left outside globals.css; tokens+contrast vitest 8 pass).
- Step 6 Task 5 done: 6318f67 docs: Material Design 3 is the UI design source (npm ci, lint, typecheck, 136 unit, build pass; Playwright desktop+tablet+mobile 150 passed 0 failed 51 skipped vs worktree stack API 8100).

## Decisions

- Route (b): re-theme the existing Tailwind tokens and shadcn primitives to M3 values and anatomy. Not MUI (rewrite ~100 files, Emotion runtime, SSR friction, new dep) nor @material/web (maintenance mode, web components SSR/React friction). Tokens are central in globals.css; e2e selectors do not depend on classes.
- Roboto + Roboto Mono via next/font/google (ships with Next: no new dependency).
- my call: inputs keep h-8 (M3 field anatomy via border/focus only) — why: no layout shift across screens.
- my call: dialog footer band removed (M3 dialogs have plain right-aligned actions) — why: M3 anatomy.
- my call: 5px radii (chips, tags, list items) map to rounded-md (M3 small shape 8px), 3-4px to rounded-sm — why: M3 chip shape.
- my call: no new unit test for Task 2 — why: class-only change, covered by gallery.spec.ts + lint/typecheck per plan.

## Open findings

- Review (Step 7): none.
- Final review (Step 7): none.
- (resolved) navigation.spec.ts:35 passes on all 3 projects against the clean worktree stack (API 8100); the failure was data on the owner's stack.

## Tests

none

## External state

none

## Notes

Started from the web board (user pressed Start on this card, 2026-12-06). Previous ship v0.21.0 (UI polish) is on main and origin.
Known context: frontend is Next.js with Tailwind tokens from spec §19 and shadcn-style primitives in frontend/src/components/ui/; AGENTS.md §4 currently says to follow docs/mockups/pipeline-original.svg and the §19 tokens, which this card replaces as the design source.

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build && npx playwright test (desktop, tablet, mobile; API 8100 WEB 3200)` -> lint, typecheck, 136 unit, build pass; Playwright 150 passed, 0 failed, 51 skipped (on 6318f67)
- Diff: 40 files changed, 191 insertions(+), 109 deletions(-)
- Commits: 6318f67 docs: Material Design 3 is the UI design source; 86b66fe feat(ui): screens read M3 tokens only; 846fb2e feat(ui): M3 navigation and shell; c1dd150 feat(ui): M3 anatomy for primitives; 182bb85 feat(ui): M3 dark tokens, Roboto, state layer
- Open findings: - Review (Step 7): none. - Final review (Step 7): none. - (resolved) navigation.spec.ts:35 passes on all 3 projects against the clean worktree stack (API 8100); the failure was data on the owner's stack.
- Note: branch not rebased on main
- [x] globals.css token layer is the M3 dark scheme (colour roles, Roboto type scale, shape scale, motion), every screen inherits it — globals.css @theme M3 roles (#141218 canvas, #d0bcff primary), type scale 14/20 22/28, radius 4/8/12/16, easing 200ms cubic-bezier(0.2,0,0,1); live CSS on :3200 serves them with Roboto
- [x] primitives and shell follow M3 anatomy (pill buttons with state layers, outlined text fields, primary tab indicator, pill nav indicator, 28px dialogs) — button.tsx rounded-full state-layer, input.tsx outlined 2px brand focus, tabs.tsx 3px brand indicator, nav-list.tsx rounded-full, dialog.tsx rounded-[28px]; gallery and navigation e2e pass
- [x] no legacy hard-coded hex colours — src/lib/tokens.test.ts guards bg/text/border/fill/stroke-[#hex] and off-scale radii across src; passes
- [x] AGENTS.md section 4, spec section 19 and docs/decisions.md name Material 3 — AGENTS.md:54, RAG_STUDIO_SPEC.md:360 and :372, docs/decisions.md:312
- [x] frontend lint, typecheck, build and the e2e ui specs pass — t5 run: lint, typecheck, build pass; Playwright ui specs 150 passed 0 failed

## Retro

- Slowed us: An owner-stack data failure in navigation.spec cost a debug round before rerunning against the clean worktree stack.
- Fix waves: 0
- Open findings at ship: - Review (Step 7): none. - Final review (Step 7): none. - (resolved) navigation.spec.ts:35 passes on all 3 projects against the clean worktree stack (API 8100); the failure was data on the owner's stack.
Lesson candidate: Run e2e against the worktree stack (API_PORT 8100) first; owner-stack data can fail specs unrelated to the card.

## Release

next version after v0.21.0 (set by ship), 2026-12-06, commits 2e97456..6318f67
