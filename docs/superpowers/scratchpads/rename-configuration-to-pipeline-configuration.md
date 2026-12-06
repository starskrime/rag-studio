# Scratchpad: Rename Configuration to Pipeline Configuration

## Card
user: "and configuration is pipline Configuration" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Branch
feat/rename-configuration-to-pipeline-configuration

## Worktree
.claude/worktrees/rename-configuration-to-pipeline-configuration

## Head
168cc09

## Step
8 Ship

## Steps
none

## Done
- [x] Build (TDD): nav.test.ts red then green; nav.ts label, configuration/page.tsx heading, vectors/sources-panel.tsx link text, e2e/ui/navigation.spec.ts item, RAG_STUDIO_SPEC.md nav list + screen table renamed. Commit 2b385d0.
- [x] Review: clean, no findings.
- [x] Final review: clean; branch does exactly the rename (nav, heading, link text, spec), no guard/test removed, no irreversible change. QA to check the sidebar label is not truncated (nav-list.tsx:37 truncate).
- [x] Rebase on main ab2b23e (ca6c4a7). QA on API 8102 / WEB 3202: full e2e 237 passed, 54 skipped. Finding: Pipeline Configuration label clipped 1px (scrollWidth 141 vs 140) at 1440/1024/390; fixed by --spacing-sidebar 232px -> 240px (spec allows 220-240) plus an e2e assertion that no nav label truncates (168cc09). Nav spec 32 passed. Stack torn down.

## In flight
none

## Next action
Ship: merge locally, evidence, release, retro, board.py ship.

## Decisions
- my call: Size small, no spec/plan — why: label and heading text only (nav.ts:32, configuration/page.tsx:287), plus tests.
- my call: also rename the screen reference "Raise the budget in Configuration" (vectors/sources-panel.tsx:17) — why: it names the screen; "Configuration profile/version/snapshot" labels name things, not the screen, and stay.
- my call: rename RAG_STUDIO_SPEC.md nav list (L376) and screen table row (L385) — why: the spec is authoritative and names the screen.
- my call: route stays /configuration — why: user asked for the name only; URL change would break links.

## Open findings
none (review clean: 6-file label rename; no stale screen-label refs in frontend/src, e2e, README, docs; stack specs match by substring)

## Tests
frontend vitest: 22 files, 136 passed (red first: 1 failed, nav.test.ts). lint 0, typecheck 0. e2e full 237 passed / 54 skipped; navigation.spec after fix 32 passed.

## External state
none

## Notes
Picked with 3 other cards in parallel (WIP 4): run history, rename Configuration, project name RAG Studio, Chat Playground second in menu. The three small ones all touch the nav (frontend/src/lib/nav.ts); expect a rebase at ship. Material Design 3 restyle shipped as v0.22.0 just before.

## Release
none

## Ledger
none
