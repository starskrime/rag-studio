# Scratchpad: UI polish: one KB switcher, no duplicate page titles, index-variant chat link, run setup preview, default selections, Configuration under Pipeline Explorer

## Card
user: "oveview page 2 knowledge switcher . remove what is on right. Also Overview and Knowladgebase pages these words repeates 2 times with small font and big fond. remove small font version and mkae sure other menu pages also does not follow that. then in index varianst i see chat icon but on clikc it does not open chat to talk with this knowlagde base. run setup firts page does not good.  hide the preview appars panel on right on first open of that page. and let all pages select first option what they are looking otherwise all pages shows emapty on open. configuration menu should be submenu of pipeline explorer." Asked 2026-12-06. Size: ?. Spec: none. Plan: none.

## Branch
none

## Worktree
none

## Head
none

## Step
2 Pick

## Steps
none

## Done
none

## In flight
none

## Next action
Card agent: step 3 Size (read the frontend code the card touches, write Size and Accept).

## Decisions
my call: one card for the six UI items — why: the user sent them as one message and they share the shell, PageHeader and KB-selection code.

## Open findings
none

## Tests
none

## External state
none

## Notes
Lead's pre-read before the user asked for kanban (screenshots at 1440px of the running stack on :3000):
- Overview shows two KB selectors: the shell's top-left one and a second in the page header's actions (right).
- PageHeader (frontend/src/components/page-header.tsx) renders a breadcrumb `trail` in small text above the h1; on Overview and Knowledge Bases the trail is just the title again.
- useSelectedKb (frontend/src/hooks/use-selected-kb.ts) reads `?kb=` only; with no `?kb=` pages show an empty "Select a knowledge base" state.
- Pipeline run setup (/pipeline) shows a right-hand pane "Previews appear as you configure chunking and the profile." on first open.
- Nav items live in frontend/src/lib/nav.ts (flat list; Configuration is its own item).

## Release
none

## Ledger
none
