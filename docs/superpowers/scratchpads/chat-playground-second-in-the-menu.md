# Scratchpad: Chat Playground second in the menu

## Card
user: "chat playground should be 2nd in menu from top" Asked 2026-12-06. Size: small. Spec: none. Plan: in this scratchpad.

## Branch
feat/chat-playground-second-in-the-menu

## Worktree
.claude/worktrees/chat-playground-second-in-the-menu

## Head
f5597c3 (rebased on main)

## Step
6 Final review passed; next QA

## Steps
none

## Plan
1. frontend/src/lib/nav.ts: move the Chat Playground entry to index 1. 2. nav.test.ts: assert navItems[1] is Chat Playground (red first). 3. e2e/ui/navigation.spec.ts items list: same order. 4. RAG_STUDIO_SPEC.md section 19 navigation list: same order.

## Done
- [x] Plan 1-4 (nav.ts, nav.test.ts red then green, navigation.spec.ts, spec section 19) — b4f82ba, rebased f5597c3
- [x] Review: clean (docs/tickets/T02 lists the old order as a historical ticket; left as is)
- [x] Final review: pass, no findings

## In flight
none

## Next action
QA: Playwright e2e/ui/navigation.spec.ts on API_PORT=8104 WEB_PORT=3204.

## Decisions
- my call: "2nd from top" = index 1, right after Overview — why: Overview is first and the landing screen (homeItem); every other item keeps its relative order.

## Open findings
none

## Tests
vitest src/lib/nav.test.ts red (1 failed) then 9/9 pass; lint 0 errors (1 pre-existing warning in e2e/stack-partition/chunk-preview.spec.ts, untouched); typecheck pass.

## External state
none

## Notes
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Release
none

## Ledger
none
