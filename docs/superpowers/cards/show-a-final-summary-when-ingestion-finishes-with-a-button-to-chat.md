# Scratchpad: Show a final summary when ingestion finishes, with a button to chat

## Card line

- **Show a final summary when ingestion finishes, with a button to chat** (asked 2026-12-25) — user: "Okay, so I didn't just document, okay, it's completed successful, but the thing is, okay, it's everything complete and I'm on validation. Okay, nothing happened, but after everything done, we should have, like a final, like a, document successful uploaded, like a overall, like a summary, we give like a how many, like a maybe chunks, partitioning, document size, injected, like overall summary, how many minutes it took, how many token it took, like a final, yeah. And then also we should have a button like go to chat playground, and automatically, like basically we need to drive a process like a UX, like okay, injection done, nice, then final gives us summary, like again how many partitions, how many chunks, how many summarize, how many token we spent, embeddings, indexes, and then button to go back to chat playground.". Size: small. Phase: review. Scratchpad: `docs/superpowers/scratchpads/show-a-final-summary-when-ingestion-finishes-with-a-button-to-chat.md`. Branch: `feat/show-a-final-summary-when-ingestion-finishes-with-a-button-to-chat`.
  Context: said after a real run finished in the pipeline explorer and the page stayed on the Validate stage. The user dictates: injected and injection mean ingested and ingestion.
  Prompt: When an ingestion run finishes, automatically show a final summary saying the document was ingested successfully, with document size, partitions, chunks, summaries, embeddings, indexed records, tokens spent and total time taken, and a button that goes to the Chat Playground; done when a finished run shows this without the user clicking a stage, every number comes from that run, and the button opens the chat.
  Accept: A completed run shows Document ingested successfully with size, partitions, chunks, summaries, embeddings, indexed records, tokens and time, with no stage clicked; Every number comes from that run's stages, a missing count reads unavailable, and failed or cancelled runs show no success summary; The Go to Chat Playground button opens the chat for that run's knowledge base

## Card

User words (verbatim, they win; asked 2026-12-25): "Okay, so I didn't just document, okay, it's completed successful, but the thing is, okay, it's everything complete and I'm on validation. Okay, nothing happened, but after everything done, we should have, like a final, like a, document successful uploaded, like a overall, like a summary, we give like a how many, like a maybe chunks, partitioning, document size, injected, like overall summary, how many minutes it took, how many token it took, like a final, yeah. And then also we should have a button like go to chat playground, and automatically, like basically we need to drive a process like a UX, like okay, injection done, nice, then final gives us summary, like again how many partitions, how many chunks, how many summarize, how many token we spent, embeddings, indexes, and then button to go back to chat playground.". Size: ?

## Prompt

When an ingestion run finishes, automatically show a final summary saying the document was ingested successfully, with document size, partitions, chunks, summaries, embeddings, indexed records, tokens spent and total time taken, and a button that goes to the Chat Playground; done when a finished run shows this without the user clicking a stage, every number comes from that run, and the button opens the chat.

## Steps

none

## Done

- [x] Size — small, Accept on the card
- [x] Build — c797058 (helpers), 0e46c1e (summary), 3e53fd5 (UI spec)
- [x] Review — 5 findings (2 Important), all fixed in the one fix round, 5660709 (ab1c1c5 before the rebase on v0.43.0)
- [x] Final review and QA — nothing new found; real run viewed on desktop and mobile
- [ ] Ship

## Decisions

- my call (Lead): show the summary on the run page itself and let the user press the button, no automatic jump to chat — why: the user asked for a summary and then a button.
- my call (Lead): no paid OpenAI call for this card — why: "use economic"; finished runs can be made with the mocked tests or an all-text document and a local embedding.
- my call: frontend only, size small — why: the stage rows already hold every count.
- my call: time is the sum of the finished stages' duration_ms, labelled "Processing time" — why: started_at to finished_at includes idle waiting before a retry; failed attempts store no duration, so the hint says so.
- my call: AI tokens = summarize input + output; the embedding estimate is only a hint — why: summarize counts cover all attempts of the run, embed has only an estimate and may be local. Changed in the build: the estimate is not on the summary, only in the Embed stage detail.
- my call: summaries = ai_completed + cache_hits, embeddings = texts + reused, reuse named in the hint — why: that is what the run ended up with.
- my call: one grid, no duplicate cards — why: smallest diff, and the drill-down e2e needs unique labels.
- my call: the chat line says the chat uses the knowledge base's selected index — why: a diagnostic or older run's index may not be the selected one.
- my call: after an embed retry the hint adds "last attempt only"; Indexed records says "In the whole index, all its documents" — why: that is what the backend counts cover.
- my call: Indexed records = this document's prepared records, never more than the index count; the whole index only in the hint (replaces the earlier wording) — why: index.upserted counts all documents of the index; frontend only, so it also works for old runs.
- my call: scroll the summary into view once when the run finishes on screen, no toast — why: a toast vanishes in 5 s; the scroll is instant (reduced motion) and leaves focus and the chosen stage alone.

## Open findings

The five review findings are fixed in ab1c1c5. Remaining, accepted:
- Minor, known limit (docs/limitations.md): Indexed records can be too high when a local or connection model skips too-long records in an index with several documents.
- Note: stage durations of a minute or more now also read "N min N s" in the stage list.

## Tests

At 5660709, after the rebase on main b94f27d (frontend/ identical to ab1c1c5), in the worktree's frontend/:
- npx vitest run src/lib/explorer.test.ts src/lib/runs.test.ts src/lib/tokens.test.ts: 27 passed
- npx playwright test e2e/ui/run-summary.spec.ts --project=desktop --project=tablet --project=mobile: 21 passed

At ab1c1c5, in the worktree's frontend/:
- npx playwright test e2e/ui/run-summary.spec.ts e2e/ui/navigation.spec.ts e2e/ui/gallery.spec.ts --project=desktop --project=tablet --project=mobile: 77 passed, 43 skipped
- npx vitest run src/lib/explorer.test.ts src/lib/runs.test.ts src/lib/tokens.test.ts: 27 passed
- npm run lint, npm run typecheck, next build: exit 0
- QA on port 3300 against the user's API, GET only (0 other requests attempted), the user's finished run, 1440 and 390 wide: 1.4 MB, 8 pages (page header), 107 elements, 32 chunks, 4 images, 5 tables, 9 summaries, 23 text-only skipped, 32 embeddings, 32 indexed, 19,275 tokens (16,994 + 2,281), 34.5 s, no cost shown; no page overflow, no console errors; the button opened /chat for the run's knowledge base. Server stopped.
- Not run: a live run finishing on the real stack (that transition is covered by the mocked spec only).

## External state

none

## Notes

Facts from the Lead, read on main at e4e6c47 and in the user's real run (read-only):
- frontend/src/app/pipeline/explorer.tsx:102 selects the first unfinished stage, else the last one, so a finished run just shows Validate.
- Reuse: MetricCard, METRICS and stageCount in explorer.tsx, hrefWithKb (src/lib/nav.ts), formatBytes (src/lib/documents.ts). documents/index-variants/page.tsx:144 already links to chat for a knowledge base.
- Stage counts already hold: partition elements, pages, images, tables; chunk chunks; summarize ai_completed, skipped_text_only, input_tokens, output_tokens, cost; embed texts, reused, tokens_estimated; index upserted; validate expected, found.
- embed only has tokens_estimated: label it as an estimate, and do not present it as OpenAI spend when the embedding model is local.
- cost can be null: then show no cost, never a made-up one.
- Time: the user's run was retried after an expired key, so started_at to finished_at (4 min 52 s) includes idle waiting, while the stages add up to far less. Decide which time to show and label it truthfully.
- Tokens of a retried stage: check whether the last attempt's counts cover the whole run before calling them the run's total.
- Cases to cover: old finished runs opened from history, runs with nothing summarized, diagnostic runs and runs whose index is not the one chat uses, failed and cancelled runs (no success summary), selecting a stage still works.

## Evidence

- Tests: `npx playwright test e2e/ui/run-summary.spec.ts --project=desktop --project=tablet --project=mobile` -> 21 passed (35.2s) (on 5660709)
- Diff: 9 files changed, 241 insertions(+), 24 deletions(-)
- Commits: 5660709 fix: run summary counts this document's records and comes into view when the run finishes; 3e53fd5 test: cover the run summary in the mocked UI suite; 0e46c1e feat: show a final summary with a chat button when a run completes; c797058 feat: sum several stage counts and format durations in minutes
- Open findings: The five review findings are fixed in ab1c1c5. Remaining, accepted: - Minor, known limit (docs/limitations.md): Indexed records can be too high when a local or connection model skips too-long records in an index with several documents. - Note: stage durations of a minute or more now also read "N min N s" in the stage list.
- Note: branch not rebased on main
- [x] A completed run shows Document ingested successfully with size, partitions, chunks, summaries, embeddings, indexed records, tokens and time, with no stage clicked — run-summary.spec.ts 'a finished run shows every total of that run without a click' passed on desktop, tablet and mobile (mocked API); read-only QA at ab1c1c5 on a real finished run showed all eight
- [x] Every number comes from that run's stages, a missing count reads unavailable, and failed or cancelled runs show no success summary — run-summary.spec.ts 'a count the run did not report reads unavailable' and the failed and cancelled run tests passed at 5660709; vitest runs and explorer helpers passed
- [x] The Go to Chat Playground button opens the chat for that run's knowledge base — run-summary.spec.ts asserts the href and the opened URL /chat?kb=k1; in read-only QA the button opened the real run's knowledge base

## Retro

- Slowed us: The rebase on v0.43.0 changed no frontend file; a live run finishing on the real stack was not tried, only the mocked transition.
- Fix waves: 1
- Open findings at ship: The five review findings are fixed in ab1c1c5. Remaining, accepted: - Minor, known limit (docs/limitations.md): Indexed records can be too high when a local or connection model skips too-long records in an index with several documents. - Note: stage durations of a minute or more now also read "N min N s" in the stage list.

## Release

When a document finishes processing, its pipeline page now shows "Document ingested successfully" by itself, with the document size, partitions, chunks, summaries, embeddings, indexed records, AI tokens and processing time of that run. A Go to Chat Playground button opens the chat for its knowledge base. A number the run did not record reads "unavailable", and failed or cancelled runs show no success message.
