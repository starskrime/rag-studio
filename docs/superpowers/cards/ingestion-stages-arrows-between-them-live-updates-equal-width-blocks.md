# Scratchpad: Ingestion stages: arrows between them, live updates, equal-width blocks

## Card line

- **Ingestion stages: arrows between them, live updates, equal-width blocks** (asked 2026-12-06) — user: "i want to see arrow beetwen Upload Completed 0.0 s Partition Completed 41.4 s Chunk Completed 0.0 s Classify Completed 0.0 s Summarize Completed 49.7 s Prepare documents Completed 0.1 s Embed Completed 4.3 s Index Completed 0.1 s Validate Completed 0.0 s phaeses in in gestion process. also ingestion pipeline updates should be live. and that phases blokc should be aligned by width.". Size: small. Phase: build. Scratchpad: `docs/superpowers/scratchpads/ingestion-stages-arrows-between-them-live-updates-equal-width-blocks.md`. Branch: `feat/ingestion-stages-arrows-between-them-live-updates-equal-width-blocks`.
  Prompt: In the ingestion pipeline run view, show an arrow between each stage block (Upload, Partition, Chunk, Classify, Summarize, Prepare documents, Embed, Index, Validate), make the stage blocks equal width, and make the ingestion pipeline updates live; done when a running ingestion shows arrows between all stages in equal-width blocks whose status and time update live without a reload.
  Accept: decorative aria-hidden arrows between all stage tiles, pointing down or hidden when stacked; equal-width stage tiles at 1280+, 768-1279 and below 768 with no horizontal page overflow; a running ingestion's stage status and time update live without a reload, with the cause found and fixed (my call)

## Card

user: "i want to see arrow beetwen Upload Completed 0.0 s Partition Completed 41.4 s Chunk Completed 0.0 s Classify Completed 0.0 s Summarize Completed 49.7 s Prepare documents Completed 0.1 s Embed Completed 4.3 s Index Completed 0.1 s Validate Completed 0.0 s phaeses in in gestion process. also ingestion pipeline updates should be live. and that phases blokc should be aligned by width." Asked 2026-12-06. Size: small. Spec: none. Plan: in ## Plan below.

## Prompt

In the ingestion pipeline run view, show an arrow between each stage block (Upload, Partition, Chunk, Classify, Summarize, Prepare documents, Embed, Index, Validate), make the stage blocks equal width, and make the ingestion pipeline updates live; done when a running ingestion shows arrows between all stages in equal-width blocks whose status and time update live without a reload.

## Steps

none

## Done

- Worktree, live repro on 8101/3201 (root cause found)
- Build: live tile lines (SSE done/total, elapsed seconds), equal-width tiles, aria-hidden arrows; vitest 141/141, lint, typecheck green
- Review: approve, no findings (started_at is tz-aware UTCDateTime so elapsed parses right; other StageTimeline users experiments progress-tab and gallery fine under grid/flex-1); vitest explorer+runs 24/24
- Final review: approve, no findings (all 3 Accept items covered, nothing extra; old inner-scroll e2e replaced by equal-width check, reason in Decisions; security rule untouched)
- QA on 8101/3201 (APP_ENV=test RAG_TEST_STAGES=true): gallery UI 21 passed, stack-explorer drilldown passed, stack-runs (pipeline-live + run-view) 14 passed; stack torn down
- Rebased on main 77d68e4; frontend checks green after rebase

## Decisions

- my call: a running tile shows live done/total from the SSE chunk.progress events, else seconds since started_at (1 s tick only while the run is active) — why: root cause, the stream already arrived but tiles only read the API row, whose counts and duration_ms stay null until the stage ends
- my call: tiles grid 3 per row below 768 with arrows hidden, a flex row of equal tiles from 768 with aria-hidden ChevronRight arrows; no horizontal scroll — why: Accept allows hidden arrows when stacked, and a wrapped row has no single direction
- my call: the gallery mobile spec that expected inner scroll now checks equal widths at 1280/900/390 — why: scrolling was the old behaviour this card replaces

## Open findings

none (review and final review: approve)

## Tests

cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build: exit 0, 22 files, 141 tests passed

## External state

none

## Notes

The pasted text is the run view's stage tiles (name, status, duration) for a completed run. Recent ships on the same screens: v0.15.0 run view tiles, v0.22.0 Material Design 3, v0.26.0 run history, v0.27.0 rerun (Pipeline Explorer lands on past runs). T07/T12 built SSE progress with replay for the run view; check why the user does not see live updates before building anything new.
Root cause: SSE events arrive and refetch stages, but a running tile line came only from the API row (counts null while running, duration_ms null until done), so Partition or Summarize read a static "Running" for up to a minute. Repro run 1cd95c07 also hit "2 of 36 chunks failed" in summarize: an AI provider error, unrelated to this card.
QA unrelated failures: drilldown fake-embedding tab (QA stack used the real OpenAI key) and mobile navigation.spec.ts:40 root redirect (flake); neither touches this diff.

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build` -> exit 0: 22 files, 141 tests passed; build ok (on fc93b13)
- Diff: 7 files changed, 58 insertions(+), 24 deletions(-)
- Commits: fc93b13 feat(web): live stage lines, equal-width stage tiles with arrows
- Open findings: none (review and final review: approve)
- Note: branch not rebased on main
- [x] arrows — gallery.spec chevrons = tiles-1, aria-hidden, hidden below 768
- [x] equal width — gallery.spec equal tile widths at 1280/900/390, run-view no horizontal overflow
- [x] live — explorer.test stageLine live done/total and elapsed seconds; stack-runs pipeline-live + run-view 14 passed

## Retro

- Slowed us: stack-runs QA failed until the stack started with APP_ENV=test RAG_TEST_STAGES=true
- Fix waves: 0
- Open findings at ship: none (review and final review: approve)
Lesson candidate: Start the QA stack for run-view specs with APP_ENV=test RAG_TEST_STAGES=true

## Release

Run view stage tiles: equal width at every breakpoint, arrows between stages, and running stages show live progress or elapsed seconds without a reload.
