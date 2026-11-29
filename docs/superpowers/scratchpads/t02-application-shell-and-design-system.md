# Scratchpad: T02 Application shell and design system

## Card
user: "Implement the application layout, sidebar navigation, dark theme, typography, spacing, reusable UI components, responsive layout, and shared loading, empty, processing, and error states. Use the supplied SVG mockups and visual design specification. Do not create a generic dashboard that ignores the provided design references." (asked 2026-11-29). Ticket: `docs/tickets/T02-app-shell-design-system.md`. Shared rules: `docs/tickets/README.md`. Visual reference: `docs/mockups/pipeline-original.svg` + spec §19. Size: project. Spec/plan: to be written.

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
none

## In flight
none

## Next action
brainstorming (questions opted out): write docs/superpowers/specs/2026-11-29-t02-app-shell-design.md from the ticket + spec §19 + T01 frontend scaffold.

## Decisions
- my call: Size project — why: theme tokens, shell, ~10 shared components, responsive breakpoints, API client and Playwright setup.

## Open findings
none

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
none
