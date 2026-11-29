# Scratchpad: T02 Application shell and design system

## Card
user: "Implement the application layout, sidebar navigation, dark theme, typography, spacing, reusable UI components, responsive layout, and shared loading, empty, processing, and error states. Use the supplied SVG mockups and visual design specification. Do not create a generic dashboard that ignores the provided design references." (asked 2026-11-29). Ticket: `docs/tickets/T02-app-shell-design-system.md`. Shared rules: `docs/tickets/README.md`. Visual reference: `docs/mockups/pipeline-original.svg` + spec §19. Size: project. Spec/plan: to be written.

## Branch
feat/t02-application-shell-and-design-system

## Worktree
.claude/worktrees/t02-application-shell-and-design-system

## Head
664539322090575e6a21381549e69e2552961eb7

## Step
7 Review done → QA

## Steps
none

## Done
- Plan tasks 1-8 — ccd1b39..6645393 — why: T02 plan (see ledger)

## In flight
none

## Next action
Rebase, run the full suite on the tip, verification, ship.

## Decisions
- my call: fg-muted lifted #8193a8→#8b9db1 for WCAG AA on raised (spec §19 requires verified AA).
- my call: keep the narrowed /api/v1 rewrite with API_URL as build arg (measured build-fixed; compose uses fixed api:8000).
- my call: Playwright runs locally in QA, not CI (owner wants fast CI).
- my call: Size project — why: theme tokens, shell, ~10 shared components, responsive breakpoints, API client and Playwright setup.

## Open findings
- Naming: page <title> is 'OpenRAG' while the SVG brand is 'RAG Studio'; no product name in the mobile top bar (T20 branding pass).
- Two 'Primary' nav landmarks while the Sheet is open (minor a11y; revisit in T19).

## Tests
none

## External state
origin/main pushed; CI = backend + frontend jobs (compose-smoke removed by owner).

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); polished, professional frontend; follow the SVG + §19 tokens exactly; no fake data.
- T01 facts: Next 16.4.6, TypeScript 5.9.3, Tailwind 4 via @tailwindcss/postcss, `npm run typecheck` = next typegen && tsc; API_URL is a build arg (rewrites fixed at build); /api/v1/ready returns {status, checks}.
- Host shell runs under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`.

## Release
none

## Ledger
# SDD ledger — plan: /Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t02-application-shell-and-design-system/docs/superpowers/plans/2026-11-29-t02-app-shell.md
Spec: docs/superpowers/specs/2026-11-29-t02-app-shell-design.md. Lean flow: 1 implementer per task, no per-task review; one final whole-branch review.
Task 1: complete 9f8a1a6 (fg-muted lifted #8193a8→#8b9db1 for AA on raised, per spec §19 "verify WCAG AA"; shadcn cn import fixed; Geist removed; Radix base; resizable v4 API; TooltipProvider → Task 2)
Ruling: keep the AA-lifted fg-muted — spec §19 requires verified AA; record in docs/decisions.md — cost if wrong: one token.
Task 2: complete b133d33 (desktop nav 6/6; tablet/mobile until Task 6; trailer says Sonnet per harness reminder)
Task 3: complete 7de5eab (desktop e2e 8/8; gallery client file for onRetry)
Task 4: complete 648bdb6 (vitest 13, e2e desktop 13; real API ok + degraded verified). Note for Task 8: playwright webServer should run the standalone server (node .next/standalone/server.js), not next start (warning).
Task 5: complete face8a0 (gallery specs 25 pass, 8 skipped by project)
Task 6: complete 0b4ed25 (e2e ui 64 pass/35 skipped across 3 viewports)
Task 7: complete a2cdbcc (proxy measured build-fixed → keep narrowed rewrites + API_URL build arg; SSE through standalone unbuffered with compress:false; playwright on standalone server; decisions.md T02 section)
Task 8: complete 6645393 (e2e 70 pass/35 skipped incl 3 stack specs; curl :3000 checks)
ALL TASKS COMPLETE — head 6645393
Final review (opus): ready with fixes; 0 Critical, 7 Important, 12 Minor; AC16 unmet (CI no vitest). Rebased → 8093a35
Fix round: 48e5c51 2b25248 65ddde2 (all 7 Important + AC16 fixed; lead spot-checked: npm test in CI, aria-current on timeline, no eslint-disable/ts-ignore/any/!important). Skipped minors: duplicate Primary landmark with Sheet open; title OpenRAG vs RAG Studio naming → open finding.
