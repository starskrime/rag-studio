# Scratchpad: Show a final summary when ingestion finishes, with a button to chat

## Card
User words (verbatim, they win; asked 2026-12-25): "Okay, so I didn't just document, okay, it's completed successful, but the thing is, okay, it's everything complete and I'm on validation. Okay, nothing happened, but after everything done, we should have, like a final, like a, document successful uploaded, like a overall, like a summary, we give like a how many, like a maybe chunks, partitioning, document size, injected, like overall summary, how many minutes it took, how many token it took, like a final, yeah. And then also we should have a button like go to chat playground, and automatically, like basically we need to drive a process like a UX, like okay, injection done, nice, then final gives us summary, like again how many partitions, how many chunks, how many summarize, how many token we spent, embeddings, indexes, and then button to go back to chat playground.". Size: ?

## Prompt
When an ingestion run finishes, automatically show a final summary saying the document was ingested successfully, with document size, partitions, chunks, summaries, embeddings, indexed records, tokens spent and total time taken, and a button that goes to the Chat Playground; done when a finished run shows this without the user clicking a stage, every number comes from that run, and the button opens the chat.

## Branch
feat/show-a-final-summary-when-ingestion-finishes-with-a-button-to-chat

## Worktree
.claude/worktrees/show-a-final-summary-when-ingestion-finishes-with-a-button-to-chat

## Head
ab1c1c5

## Step
9 Ship

## Steps
none

## Done
- [x] Size — small, Accept on the card
- [x] Build — 3805bcc (helpers), abe7637 (summary), 16c676e (UI spec)
- [x] Review — 5 findings (2 Important), all fixed in the one fix round, ab1c1c5
- [x] Final review and QA — nothing new found; real run viewed on desktop and mobile
- [ ] Ship

## In flight
none

## Next action
Ship: merge the branch to main per the card-lead ship phase, then move the card. Not pushed, not merged yet.

## Plan
1. src/lib/runs.ts: stageCount takes several keys and sums them ("unavailable" if one is missing); formatDuration(ms). Vitest first.
2. src/app/pipeline/run-summary.tsx: the existing four-metric grid (moved), plus heading, chat button and more cards when the run is completed; explorer.tsx renders it.
3. explorer.tsx: announce the finish; keep polling stages until the completed run's rows are final.
4. e2e/ui/run-summary.spec.ts with mocked API: completed, failed, missing counts and null cost, chat button.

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

## Release
none

## Ledger
none
