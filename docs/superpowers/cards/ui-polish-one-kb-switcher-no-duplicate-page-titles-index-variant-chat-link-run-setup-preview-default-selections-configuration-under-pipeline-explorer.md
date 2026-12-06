# Scratchpad: UI polish: one KB switcher, no duplicate page titles, index-variant chat link, run setup preview, default selections, Configuration under Pipeline Explorer

## Card line

- **UI polish: one KB switcher, no duplicate page titles, index-variant chat link, run setup preview, default selections, Configuration under Pipeline Explorer** (asked 2026-12-06) — user: "oveview page 2 knowledge switcher . remove what is on right. Also Overview and Knowladgebase pages these words repeates 2 times with small font and big fond. remove small font version and mkae sure other menu pages also does not follow that. then in index varianst i see chat icon but on clikc it does not open chat to talk with this knowlagde base. run setup firts page does not good.  hide the preview appars panel on right on first open of that page. and let all pages select first option what they are looking otherwise all pages shows emapty on open. configuration menu should be submenu of pipeline explorer.". Size: small. Phase: build. Scratchpad: `docs/superpowers/scratchpads/ui-polish-one-kb-switcher-no-duplicate-page-titles-index-variant-chat-link-run-setup-preview-default-selections-configuration-under-pipeline-explorer.md`. Branch: `feat/ui-polish-one-kb-switcher-no-duplicate-page-titles-index-variant-chat-link-run-setup-preview-default-selections-configuration-under-pipeline-explorer`.
  Accept: Overview has one KB switcher and no menu page repeats its title as a small breadcrumb; the index-variant Chat mark opens Chat Playground on that KB and Run setup step 1 has no preview pane; pages open on the first KB, dataset, profile or prompt, and Configuration sits under Pipeline Explorer in the nav

## Card

user: "oveview page 2 knowledge switcher . remove what is on right. Also Overview and Knowladgebase pages these words repeates 2 times with small font and big fond. remove small font version and mkae sure other menu pages also does not follow that. then in index varianst i see chat icon but on clikc it does not open chat to talk with this knowlagde base. run setup firts page does not good.  hide the preview appars panel on right on first open of that page. and let all pages select first option what they are looking otherwise all pages shows emapty on open. configuration menu should be submenu of pipeline explorer." Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Steps

none

## Done

- 3 Size: small, Accept written, Ready gate passed
- 5 Isolate: worktree created
- 6 Build: commit 63387b0 (20 files, +64 -23)
- 7 Review: approve, no blocking findings (reviewed inline: Agent tool is off in this agent)
- 8 Final review: approve; whole diff vs main covers all Accept items, no scope creep, no guard removed; minor findings unchanged
- 6 Build (rebased): d45ee49; e2e stack specs updated for default-first selection: 825c8e2
- 9 QA: stack 46 passed 2 skipped; commit 825c8e2

## Decisions

my call: one card for the six UI items — why: the user sent them as one message and they share the shell, PageHeader and KB-selection code.

my call: Size small — six frontend-only edits in known files, no backend, no new component.
my call: default selection lives in KbSelector (mounted once in the shell) — an effect selects items[0] when ?kb= is absent, so every KB page gets it with one change.
my call: title-only trails removed by making PageHeader trail optional; multi-level trails stay.
my call: Configuration is a nav sub-item (parent /pipeline, indented under Pipeline Explorer); its route stays /configuration so links and e2e keep working.
my call: run setup step 1 renders the form full width (no SplitPane) instead of hiding a pane.
my call: index-variant Chat badge becomes a link to /chat?kb=; the new-conversation dialog already defaults to the chat-selected variant.

## Open findings

- minor, kept: kb-selector.tsx effect adds ?kb= on non-KB pages too; harmless, replace() adds no history entry.
- minor, kept: dataset-step.tsx passes empty version id when a dataset has no latest version; same empty state as before.

## Tests

- npx vitest run src/lib/nav.test.ts: 8 passed
- npm run lint: 0 errors (1 pre-existing warning)
- npm run typecheck: OK
- npm run build: OK
- npx vitest run: 134 passed
- npx playwright test (navigation, desktop/tablet/mobile): 32 passed
- API_PORT=8100 WEB_PORT=3200 npx playwright test --project stack,stack-kb,stack-mobile,stack-documents,stack-documents-mobile --no-deps: 46 passed, 2 skipped, 0 failed

## External state

none

## Notes

Lead's pre-read before the user asked for kanban (screenshots at 1440px of the running stack on :3000):
- Overview shows two KB selectors: the shell's top-left one and a second in the page header's actions (right).
- PageHeader (frontend/src/components/page-header.tsx) renders a breadcrumb `trail` in small text above the h1; on Overview and Knowledge Bases the trail is just the title again.
- useSelectedKb (frontend/src/hooks/use-selected-kb.ts) reads `?kb=` only; with no `?kb=` pages show an empty "Select a knowledge base" state.
- Pipeline run setup (/pipeline) shows a right-hand pane "Previews appear as you configure chunking and the profile." on first open.
- Nav items live in frontend/src/lib/nav.ts (flat list; Configuration is its own item).

## Evidence

- Tests: `API_PORT=8100 WEB_PORT=3200 npx playwright test --project stack,stack-kb,stack-mobile,stack-documents,stack-documents-mobile --no-deps; npx playwright test e2e/navigation.spec.ts; npx vitest run; npm run lint; npm run typecheck; npm run build` -> stack 46 passed 2 skipped 0 failed; navigation 32 passed; vitest 134 passed; lint 0 errors; typecheck OK; build OK (on 825c8e2)
- Diff: 21 files changed, 69 insertions(+), 25 deletions(-)
- Commits: 825c8e2 e2e: stack specs follow the default-first KB selection; d45ee49 UI polish: one KB switcher, title-only breadcrumbs gone, default selections, Configuration under Pipeline Explorer
- Open findings: - minor, kept: kb-selector.tsx effect adds ?kb= on non-KB pages too; harmless, replace() adds no history entry. - minor, kept: dataset-step.tsx passes empty version id when a dataset has no latest version; same empty state as before.
- [x] Overview has one KB switcher and no menu page repeats its title as a small breadcrumb — Overview header selector removed and PageHeader trail optional with title-only trails dropped (d45ee49); navigation and knowledge-bases e2e specs pass
- [x] the index-variant Chat mark opens Chat Playground on that KB and Run setup step 1 has no preview pane — Chat badge is a link to /chat?kb=<id>; wizard step 0 renders without SplitPane; stack run-upload spec passes
- [x] pages open on the first KB, dataset, profile or prompt, and Configuration sits under Pipeline Explorer in the nav — KbSelector selects items[0] when ?kb= is absent; prompts/configuration/dataset pages default to first item; nav.ts parent /pipeline, nav.test.ts 8 passed; stack specs updated (825c8e2) and pass

## Retro

- Slowed us: Default-first KB selection broke two stack e2e specs that assumed an empty selection; found only in the stack QA run.
- Fix waves: 0
- Open findings at ship: - minor, kept: kb-selector.tsx effect adds ?kb= on non-KB pages too; harmless, replace() adds no history entry. - minor, kept: dataset-step.tsx passes empty version id when a dataset has no latest version; same empty state as before.
Lesson candidate: When a change alters default UI state, grep e2e specs for assertions on the old default before QA.

## Release

next version after v0.20.0 (set by ship), 2026-12-06, commits d45ee49..825c8e2
