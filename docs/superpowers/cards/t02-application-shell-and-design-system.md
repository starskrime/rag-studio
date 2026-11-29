# Scratchpad: T02 Application shell and design system

## Card line

- ~~**T02 Application shell and design system**~~ (asked 2026-11-29) — user: "Implement the application layout, sidebar navigation, dark theme, typography, spacing, reusable UI components, responsive layout, and shared loading, empty, processing, and error states. Use the supplied SVG mockups and visual design specification. Do not create a generic dashboard that ignores the provided design references.". Size: project. Phase: qa. Spec: `docs/superpowers/specs/2026-11-29-t02-app-shell-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t02-app-shell.md`. Branch: feat/t02-application-shell-and-design-system. Scratchpad: `docs/superpowers/scratchpads/t02-application-shell-and-design-system.md`. Ticket: `docs/tickets/T02-app-shell-design-system.md`. Depends on: T01.

## Card

user: "Implement the application layout, sidebar navigation, dark theme, typography, spacing, reusable UI components, responsive layout, and shared loading, empty, processing, and error states. Use the supplied SVG mockups and visual design specification. Do not create a generic dashboard that ignores the provided design references." (asked 2026-11-29). Ticket: `docs/tickets/T02-app-shell-design-system.md`. Shared rules: `docs/tickets/README.md`. Visual reference: `docs/mockups/pipeline-original.svg` + spec §19. Size: project. Spec/plan: to be written.

## Steps

none

## Done

- Plan tasks 1-8 — ccd1b39..6645393 — why: T02 plan (see ledger)

## Decisions

- my call: fg-muted lifted #8193a8→#8b9db1 for WCAG AA on raised (spec §19 requires verified AA).
- my call: keep the narrowed /api/v1 rewrite with API_URL as build arg (measured build-fixed; compose uses fixed api:8000).
- my call: Playwright runs locally in QA, not CI (owner wants fast CI).
- my call: Size project — why: theme tokens, shell, ~10 shared components, responsive breakpoints, API client and Playwright setup.

## Open findings

- Naming: page <title> is 'OpenRAG' while the SVG brand is 'RAG Studio'; no product name in the mobile top bar (T20 branding pass).
- Two 'Primary' nav landmarks while the Sheet is open (minor a11y; revisit in T19).

## Tests

Lead on 0b454ea: backend ruff+pytest 19 passed; frontend lint/typecheck/vitest 14/build ok; ./start.sh + playwright 58 passed, 51 skipped, 0 failed.

## External state

origin/main pushed; CI = backend + frontend jobs (compose-smoke removed by owner).

## Notes

- Owner rules: clean-code showcase (no sprawl/duplication/patches); polished, professional frontend; follow the SVG + §19 tokens exactly; no fake data.
- T01 facts: Next 16.4.6, TypeScript 5.9.3, Tailwind 4 via @tailwindcss/postcss, `npm run typecheck` = next typegen && tsc; API_URL is a build arg (rewrites fixed at build); /api/v1/ready returns {status, checks}.
- Host shell runs under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`.

## Evidence

- Tests: `ruff+pytest; npm lint/typecheck/test/build; ./start.sh + playwright (all projects incl. stack)` -> backend 19 passed; vitest 14 passed; build exit 0; playwright 58 passed, 51 skipped, 0 failed on 0b454ea (on 0b454ea)
- Diff: 54 files changed, 11360 insertions(+), 3674 deletions(-)
- Commits: 0b454ea fix(frontend): tinted StageTimeline, shared home item and media query, EmptyState not-found, degraded as failed, readable failure detail on mobile, JsonViewer brackets, 204 and Headers in apiFetch; 14dd4aa test(frontend): reduced-motion can fail, breadcrumb, tooltips, focus, flag-off 404, timeline; persist screenshots; trim redundant runs; f8940ee ci(frontend): run Vitest; move shadcn CLI to devDependencies; record contrast table; dcd762f test(frontend): stack specs for settings readiness; 6e14022 feat(frontend): proxy decision, security headers, decisions and nav note; dfa17be feat(frontend): responsive shell, rail, drawer and a11y; 6021e53 feat(frontend): timeline, split pane, json viewer, confirm dialog; b25acd8 feat(frontend): api client and settings readiness page; +3 more
- Open findings: - Naming: page <title> is 'OpenRAG' while the SVG brand is 'RAG Studio'; no product name in the mobile top bar (T20 branding pass). - Two 'Primary' nav landmarks while the Sheet is open (minor a11y; revisit in T19).
- [x] AC16 CI runs vitest — .github/workflows/ci.yml npm test
- [x] Settings backed by real /ready — stack specs pass (ok + degraded) on 0b454ea
- [x] Responsive 1440/1024/390 — playwright desktop/tablet/mobile projects green
- [x] Gallery flag-gated — :3000/dev/components 404

## Retro

- Slowed us: The whole-branch review caught a StageTimeline that ignored the SVG; no per-task review meant visual drift surfaced only at the end.
- Fix waves: 0
- Open findings at ship: - Naming: page <title> is 'OpenRAG' while the SVG brand is 'RAG Studio'; no product name in the mobile top bar (T20 branding pass). - Two 'Primary' nav landmarks while the Sheet is open (minor a11y; revisit in T19).
Lesson candidate: Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.

## Release

v0.2.0, 2026-11-29, commits ccd1b39..0b454ea (fast-forward onto main), pushed to origin/main.
