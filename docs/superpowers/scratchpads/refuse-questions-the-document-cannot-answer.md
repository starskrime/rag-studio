# Scratchpad: Refuse questions the document cannot answer

## Card
User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's proposal "makes the app refuse questions the document can't answer". Size: project

## Prompt
Make the app clearly refuse a question the document cannot answer, with no source cited as if it supported an answer, while answerable questions keep their cited answers; done when the benchmark's unanswerable questions are refused and its answerable ones are not.

## Branch
feat/refuse-questions-the-document-cannot-answer

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/refuse-questions-the-document-cannot-answer

## Head
086309c

## Step
5 Build

## Steps
none

## Done
- [x] Size — 086309c
- [x] Spec and plan — 086309c
- [ ] Task 1 Refusal signal through chat, experiments and metric
- [ ] Task 2 New seed prompt and upgrade of untouched databases
- [ ] Task 3 Documentation
- [ ] Task 4 Real check (paid, only on the Lead's go-ahead)
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Build Task 1 of the plan (refusal signal), test first, in the worktree.

## Decisions
- my call (Lead): no paid OpenAI call before the Lead has the plan's estimate and has told the user — why: the user said "use economic".
- my call: the prompt asks for the exact token `[NO_ANSWER]`; `generate_answer` turns it into the existing abstain text with no citation — why: the model already declines in words, but the app has no signal for it and shows its markers as citations.
- my call: a partial answer stays a cited answer that names the gap — why: refusing it would lose supported content.
- my call: startup adds the new prompt version only to untouched seed prompts; edited prompts, chosen defaults, saved configurations and past results stay — why: versions are immutable and user edits win.
- my call: METRICS_VERSION stays "1" and the judge stays separate — why: the formula is unchanged, only its input is now correct.
- my call: paid check estimated at $0.02 to $0.025, ceiling $0.05 per run, at most one re-run — why: "use economic".

## Open findings
none

## Tests
none

## External state
- Docker volumes t20-portfolio-documentation-reproducible-demo-and-release_* hold the paid Transformer run's data, kept for this card. Docker Desktop was off on 2026-12-24.
- Task 4 waits for the Lead's go-ahead; it needs Docker running and `.env` copied without printing it.

## Notes
none

## Release
none
