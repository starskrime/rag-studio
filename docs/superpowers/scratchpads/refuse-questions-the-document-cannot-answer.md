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
aa5e2c8

## Step
5 Build

## Steps
none

## Done
- [x] Size — 086309c
- [x] Spec and plan — 086309c
- [x] Task 1 Refusal signal through chat, experiments and metric — 5066d80
- [x] Task 2 New seed prompt and upgrade of untouched databases — 00d0371
- [x] Task 3 Documentation — aa5e2c8
- [ ] Task 4 Real check (paid, only on the Lead's go-ahead)
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Free Docker tests: start the isolated stack in the worktree with no key (never the t20 volumes), run the integration files listed under Tests that still need Redis or the worker image. Then Task 4 (paid), only once the Lead has the user's OK on cost.

## Decisions
- my call (Lead): no paid OpenAI call before the Lead has the plan's estimate and has told the user — why: the user said "use economic".
- my call: the prompt asks for the exact token `[NO_ANSWER]`; `generate_answer` turns it into the existing abstain text with no citation — why: the model already declines in words, but the app has no signal for it and shows its markers as citations.
- my call: a partial answer stays a cited answer that names the gap — why: refusing it would lose supported content.
- my call: startup adds the new prompt version only to untouched seed prompts; edited prompts, chosen defaults, saved configurations and past results stay — why: versions are immutable and user edits win.
- my call: METRICS_VERSION stays "1" and the judge stays separate — why: the formula is unchanged, only its input is now correct.
- my call: paid check estimated at $0.02 to $0.025, ceiling $0.05 per run, at most one re-run — why: "use economic".
- my call: only a reply that starts with the token is a refusal; a later token is removed and the cited text stays — why: a supported partial answer must not be thrown away, nor may a token echoed from a document force a refusal.
- my call: a seed prompt is untouched while its latest version has the note "Seeded default" and it is not archived; a user version saved with that same note would count too — why: that is the only mark the app keeps.
- my call: the seed upgrade runs at startup in one short write transaction per purpose, and the swallowed IntegrityError is gone — why: BEGIN IMMEDIATE makes the check and the insert safe together.

## Open findings
none

## Tests
- Unit: 680 passed (includes test_docs); test_docs 20 passed after the last doc edit; ruff check and format check pass.
- Integration on the host with a local Chroma, no Docker, no Redis: 56 files, 524 passed, 2 skipped, 3 deselected; test_experiment_run passed earlier with Tasks 1 and 2.
- Not run, they mention Redis, Celery, the worker or unstructured and were left for Docker (some may not need it): celery_ping, chunk_stage, concurrent_writers, documents_api, embed_live, experiment_queue, experiment_worker_kill, judge, local_model_download, partition_failures, partition_formats, partition_paper, partition_pdf_real, partition_sample, partition_stage, pipeline_launch, pipeline_recovery, pipeline_runner, pipeline_sse, ready, runs_api, secret_canary, summarize_live, vector_lifecycle.
- Not run: real model, frontend (no frontend change).

## External state
- Docker volumes t20-portfolio-documentation-reproducible-demo-and-release_* hold the paid Transformer run's data, kept for this card. Docker Desktop was off on 2026-12-24.
- Task 4 waits for the Lead's go-ahead; it needs Docker running and `.env` copied without printing it.

## Notes
Answers to the Lead's checks:
- Streaming: a possible partial token is held back, so the token is neither streamed nor stored, also when split across chunks or placed mid-answer (tested with the fake model).
- Mixed output: a cited answer with a later token stays an answer, without the token.
- Untrusted text: a token echoed later in the answer does nothing. Limit: a reply that begins with an echoed token is refused (docs/limitations.md).
- History: a refusal is stored as the plain abstain text; the next question is answered (tested).
- Upgrade: only untouched seeds get a new immutable version; edited prompts, past results and snapshots stay.
- Held-out questions were committed in the spec (086309c) before the prompt wording (00d0371).
- The seed-wording test was seen red only as a NameError, not for its real reason.
- Whether the real model follows the new prompt is unproven until Task 4.

## Release
none
