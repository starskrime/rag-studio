# Scratchpad: Show a final summary when ingestion finishes, with a button to chat

## Card
User words (verbatim, they win; asked 2026-12-25): "Okay, so I didn't just document, okay, it's completed successful, but the thing is, okay, it's everything complete and I'm on validation. Okay, nothing happened, but after everything done, we should have, like a final, like a, document successful uploaded, like a overall, like a summary, we give like a how many, like a maybe chunks, partitioning, document size, injected, like overall summary, how many minutes it took, how many token it took, like a final, yeah. And then also we should have a button like go to chat playground, and automatically, like basically we need to drive a process like a UX, like okay, injection done, nice, then final gives us summary, like again how many partitions, how many chunks, how many summarize, how many token we spent, embeddings, indexes, and then button to go back to chat playground.". Size: ?

## Prompt
When an ingestion run finishes, automatically show a final summary saying the document was ingested successfully, with document size, partitions, chunks, summaries, embeddings, indexed records, tokens spent and total time taken, and a button that goes to the Chat Playground; done when a finished run shows this without the user clicking a stage, every number comes from that run, and the button opens the chat.

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size

## Steps
none

## Done
- [ ] Size
- [ ] Build
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Size the card: read explorer.tsx, metric-card.tsx, the stage counts and the chat page, then write Size, Accept and the plan.

## Decisions
- my call (Lead): show the summary on the run page itself and let the user press the button, no automatic jump to chat — why: the user asked for a summary and then a button.
- my call (Lead): no paid OpenAI call for this card — why: "use economic"; finished runs can be made with the mocked tests or an all-text document and a local embedding.

## Open findings
none

## Tests
none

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
