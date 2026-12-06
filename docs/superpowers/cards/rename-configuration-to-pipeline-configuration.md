# Scratchpad: Rename Configuration to Pipeline Configuration

## Card line

- **Rename Configuration to Pipeline Configuration** (asked 2026-12-06) — user: "and configuration is pipline Configuration". Size: small. Phase: build. Scratchpad: `docs/superpowers/scratchpads/rename-configuration-to-pipeline-configuration.md`. Branch: `feat/rename-configuration-to-pipeline-configuration`.
  Accept: the nav sub-item under Pipeline Explorer reads Pipeline Configuration and is not clipped; the /configuration page heading reads Pipeline Configuration; nav unit test and navigation e2e assert the new label and pass

## Card

user: "and configuration is pipline Configuration" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Steps

none

## Done

- [x] Build (TDD): nav.test.ts red then green; nav.ts label, configuration/page.tsx heading, vectors/sources-panel.tsx link text, e2e/ui/navigation.spec.ts item, RAG_STUDIO_SPEC.md nav list + screen table renamed. Commit 2b385d0.
- [x] Review: clean, no findings.
- [x] Final review: clean; branch does exactly the rename (nav, heading, link text, spec), no guard/test removed, no irreversible change. QA to check the sidebar label is not truncated (nav-list.tsx:37 truncate).
- [x] Rebase on main ab2b23e (ca6c4a7). QA on API 8102 / WEB 3202: full e2e 237 passed, 54 skipped. Finding: Pipeline Configuration label clipped 1px (scrollWidth 141 vs 140) at 1440/1024/390; fixed by --spacing-sidebar 232px -> 240px (spec allows 220-240) plus an e2e assertion that no nav label truncates (168cc09). Nav spec 32 passed. Stack torn down.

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

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build; npx playwright test e2e/ui/navigation.spec.ts (API_PORT=8102 WEB_PORT=3202)` -> vitest 137 passed; navigation e2e 35 passed, 19 skipped; full e2e before rebase 237 passed (on 570d427)
- Diff: 7 files changed, 17 insertions(+), 12 deletions(-)
- Commits: 570d427 Widen the sidebar to 240px so "Pipeline Configuration" is not clipped; dbf3770 Rename the Configuration screen to Pipeline Configuration
- Open findings: none (review clean: 6-file label rename; no stale screen-label refs in frontend/src, e2e, README, docs; stack specs match by substring)
- Note: rebased on main ec50188 (ab640cf..85284ee); spec nav list conflict with the Chat Playground reorder resolved keeping both
- [x] nav sub-item under Pipeline Explorer reads Pipeline Configuration and is not clipped — nav.ts:33 label; navigation.spec asserts no aside nav span.truncate overflows at 1440/1024/390 after sidebar 240px (570d427)
- [x] /configuration page heading reads Pipeline Configuration — configuration/page.tsx heading; stack-config specs 237-run green
- [x] nav unit test and navigation e2e assert the new label and pass — nav.test.ts in vitest 137 passed; navigation.spec 35 passed

## Retro

- Slowed us: The Accept line was first written with quotes and the gate refused it; QA found a 1px label clip only visible by measuring scrollWidth; spec nav-list rebase conflict with a parallel card
- Fix waves: 0
- Open findings at ship: none (review clean: 6-file label rename; no stale screen-label refs in frontend/src, e2e, README, docs; stack specs match by substring)
Lesson candidate: When a label gets longer, check truncation in the sidebar at all viewports before review

## Release

The Configuration screen is now called Pipeline Configuration: sidebar sub-item under Pipeline Explorer, page heading, the Vector Explorer link text and the spec. The route stays /configuration. The sidebar widens from 232px to 240px (spec range 220-240) so the longer label is not clipped, and the navigation e2e asserts no sidebar label truncates.
