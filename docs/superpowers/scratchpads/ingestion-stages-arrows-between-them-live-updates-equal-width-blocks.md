# Scratchpad: Ingestion stages: arrows between them, live updates, equal-width blocks

## Card
user: "i want to see arrow beetwen Upload Completed 0.0 s Partition Completed 41.4 s Chunk Completed 0.0 s Classify Completed 0.0 s Summarize Completed 49.7 s Prepare documents Completed 0.1 s Embed Completed 4.3 s Index Completed 0.1 s Validate Completed 0.0 s phaeses in in gestion process. also ingestion pipeline updates should be live. and that phases blokc should be aligned by width." Asked 2026-12-06. Size: ?. Spec: none. Plan: none.

## Prompt
In the ingestion pipeline run view, show an arrow between each stage block (Upload, Partition, Chunk, Classify, Summarize, Prepare documents, Embed, Index, Validate), make the stage blocks equal width, and make the ingestion pipeline updates live; done when a running ingestion shows arrows between all stages in equal-width blocks whose status and time update live without a reload.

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
Card agent: step 3 Size.

## Decisions
none

## Open findings
none

## Tests
none

## External state
none

## Notes
The pasted text is the run view's stage tiles (name, status, duration) for a completed run. Recent ships on the same screens: v0.15.0 run view tiles, v0.22.0 Material Design 3, v0.26.0 run history, v0.27.0 rerun (Pipeline Explorer lands on past runs). T07/T12 built SSE progress with replay for the run view; check why the user does not see live updates before building anything new.

## Release
none

## Ledger
none
