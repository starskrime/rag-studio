# Scratchpad: Chat Playground second in the menu

## Card
user: "chat playground should be 2nd in menu from top" Asked 2026-12-06. Size: small. Spec: none. Plan: in this scratchpad.

## Branch
feat/chat-playground-second-in-the-menu

## Worktree
.claude/worktrees/chat-playground-second-in-the-menu

## Head
15e8b25 (rebased on main ab2b23e)

## Step
7 QA passed; next Ship

## Steps
none

## Plan
1. frontend/src/lib/nav.ts: move the Chat Playground entry to index 1. 2. nav.test.ts: assert navItems[1] is Chat Playground (red first). 3. e2e/ui/navigation.spec.ts items list: same order. 4. RAG_STUDIO_SPEC.md section 19 navigation list: same order.

## Done
- [x] Plan 1-4 (nav.ts, nav.test.ts red then green, navigation.spec.ts, spec section 19) — b4f82ba, rebased f5597c3
- [x] Review: clean (docs/tickets/T02 lists the old order as a historical ticket; left as is)
- [x] Final review: pass, no findings
- [x] QA: Playwright e2e/ui/navigation.spec.ts desktop/tablet/mobile 32 passed, 19 skipped (per-project skips); stack on 8104/3204 torn down

## In flight
none

## Next action
Ship: board.py ship chat-playground-second-in-the-menu.

## Decisions
- my call: "2nd from top" = index 1, right after Overview — why: Overview is first and the landing screen (homeItem); every other item keeps its relative order.

## Open findings
none

## Tests
vitest src/lib/nav.test.ts red (1 failed) then 9/9 pass; lint 0 errors (1 pre-existing warning in e2e/stack-partition/chunk-preview.spec.ts, untouched); typecheck pass. QA: npx playwright test e2e/ui/navigation.spec.ts (desktop, tablet, mobile) 32 passed, 19 skipped.

## External state
none

## Notes
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.
QA note: the worktree's frontend/node_modules was a symlink to the main checkout; Turbopack's next build refuses it (outside root), so replaced with a real npm ci in the worktree.

## Evidence

- Tests: `cd frontend && npx vitest run src/lib/nav.test.ts && npx playwright test e2e/ui/navigation.spec.ts --project=desktop --project=tablet --project=mobile` -> vitest 9/9; playwright 32 passed, 19 skipped (on 15e8b25)
- Diff: 4 files changed, 9 insertions(+), 3 deletions(-)
- Commits: 15e8b25 Chat Playground second in the menu, right after Overview
- Open findings: none
- [x] Chat Playground is the second sidebar item, right after Overview — frontend/src/lib/nav.ts index 1; navigation.spec.ts order check passed on desktop/tablet/mobile
- [x] Vitest and Playwright nav-order tests assert the new order — nav.test.ts 'Chat Playground is second' red then green; e2e/ui/navigation.spec.ts items list updated, 32 passed
- [x] spec section 19 navigation list matches — RAG_STUDIO_SPEC.md navigation list now Overview, Chat Playground, Knowledge Bases, ...

## Retro

- Slowed us: QA lost two runs: the worktree's frontend/node_modules was a symlink to the main checkout, which Turbopack's next build rejects as outside its root
- Fix waves: 0
- Open findings at ship: none
Lesson candidate: In a worktree, run npm ci in frontend instead of symlinking node_modules; Turbopack refuses a node_modules outside the project root.

## Release
Frontend-only nav reorder: Chat Playground is the second sidebar item, right after Overview. Patch release. Retest: frontend npm ci, lint, typecheck, vitest, build.

## Ledger
none
