# Scratchpad: Convert the whole UI to Material Design

## Card
user: "i want to convert whole project to Materail Desing Systems otherwise current desing is ai generated" Asked 2026-12-06. Size: project. Spec: docs/superpowers/specs/2026-12-06-material-design-design.md. Plan: docs/superpowers/plans/2026-12-06-material-design.md.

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
- Step 3 Size: project, Accept written (gate passed).
- Step 4: spec and plan written (5 tasks), linked on the card.

## In flight
none

## Next action
approval spec, then Step 5 worktree feat/convert-the-whole-ui-to-material-design.

## Decisions
- Route (b): re-theme the existing Tailwind tokens and shadcn primitives to M3 values and anatomy. Not MUI (rewrite ~100 files, Emotion runtime, SSR friction, new dep) nor @material/web (maintenance mode, web components SSR/React friction). Tokens are central in globals.css; e2e selectors do not depend on classes.
- Roboto + Roboto Mono via next/font/google (ships with Next: no new dependency).

## Open findings
none

## Tests
none

## External state
none

## Notes
Started from the web board (user pressed Start on this card, 2026-12-06). Previous ship v0.21.0 (UI polish) is on main and origin.
Known context: frontend is Next.js with Tailwind tokens from spec §19 and shadcn-style primitives in frontend/src/components/ui/; AGENTS.md §4 currently says to follow docs/mockups/pipeline-original.svg and the §19 tokens, which this card replaces as the design source.

## Release
none

## Ledger
none
