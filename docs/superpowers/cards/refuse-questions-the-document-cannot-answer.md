# Scratchpad: Refuse questions the document cannot answer

## Card line

- **Refuse questions the document cannot answer** (asked 2026-12-24) — user: "yes go ahead". Size: project. Phase: review. After: fix-the-failing-github-ci-on-main. Spec: `docs/superpowers/specs/2026-12-24-refuse-unanswerable-design.md`. Plan: `docs/superpowers/plans/2026-12-24-refuse-unanswerable.md`. Scratchpad: `docs/superpowers/scratchpads/refuse-questions-the-document-cannot-answer.md`. Branch: `feat/refuse-questions-the-document-cannot-answer`.
  Context: answers the Lead's proposal "makes the app refuse questions the document can't answer". In the v0.42.0 benchmark the answers to unanswerable questions declined in words but still cited sources (docs/limitations.md).
  Prompt: Make the app clearly refuse a question the document cannot answer, with no source cited as if it supported an answer, while answerable questions keep their cited answers; done when the benchmark's unanswerable questions are refused and its answerable ones are not.
  Accept: a real run refuses the 3 unanswerable benchmark questions, citing nothing; it refuses none of the 21 answerable ones and all keep citations; an untouched database gets the new prompt version, edited prompts and past results stay as they were

## Card

User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's proposal "makes the app refuse questions the document can't answer". Size: project

## Prompt

Make the app clearly refuse a question the document cannot answer, with no source cited as if it supported an answer, while answerable questions keep their cited answers; done when the benchmark's unanswerable questions are refused and its answerable ones are not.

## Steps

none

## Done

- [x] Size — 086309c
- [x] Spec and plan — 086309c
- [x] Task 1 Refusal signal through chat, experiments and metric — 5066d80
- [x] Task 2 New seed prompt and upgrade of untouched databases — 00d0371
- [x] Task 3 Documentation — aa5e2c8
- [x] Task 4 Real check — 81a4c66
- [x] Review — one Minor doc finding, fixed in 53f8b27 (fix round 1)
- [x] Final review and QA — 53f8b27, no open finding
- [ ] Ship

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
- Approval: the user approved the paid check on 2026-12-25 ("Ok", to about $0.02 to $0.03, hard limit $0.10 in total), relayed by the Lead. Terms: at most 36 paid calls per run, stop a run at $0.05, at most one repeat after one prompt revision.

## Open findings

none

## Tests

Review and QA at 53f8b27 (only docs/spike.md changed since 81a4c66; no paid call):
- `uv run --frozen pytest -q` in backend/: 680 passed, 725 deselected; ruff check and format check pass.
- `pytest -q -m integration` on test_prompt_store, test_prompt_api, test_experiment_run, test_chat_flow with a local Chroma: 88 passed. (Without Chroma they fail at setup with connection refused.)
- At 81a4c66: test_prompt_injection, test_prompt_resolution, test_prompt_sentinel, test_experiment_run_api: 12 passed.
- The paid results in docs/spike.md match the raw database (31 results, citations, tokens, cost, 3 chat turns); the 48 older results are unchanged. The paid check stands.
- Merges with main without conflicts (git merge-tree). The full integration and Docker suites were not rerun in review.
Build phase:
- Unit: 680 passed (includes test_docs); test_docs 20 passed after the last doc edit; ruff check and format check pass.
- Integration on the host with a local Chroma, no Docker, no Redis: 56 files, 524 passed, 2 skipped, 3 deselected; test_experiment_run passed earlier with Tasks 1 and 2.
- Docker integration (22 files that need Redis or the worker image, no key): 175 passed, 5 deselected. Docker slow: 4 passed, 1 skipped (partition_paper: the image has no sample paper).
- Paid experiment, one run, no prompt revision or repeat: 31 of 31 results succeeded, 31 calls, $0.01946272. Benchmark answerable 21: 0 refused, 21 cited. Benchmark unanswerable 3: 3 refused, 0 cited. Held-out unanswerable 5: 5 refused, 0 cited. Held-out partly answerable 2: 0 refused, 2 cited, both name the gap. No token leaked.
- Paid chat, 3 turns: cited, refused with 0 citations, cited. The same conversation in the real UI showed the fixed refusal text and no citation chips on the refusal (page text read, screenshot not viewed).
- Paid total: 34 calls (limit 36), $0.02080042 (limit $0.10); query-embedding tokens are estimated. No paid calls left to make.
- Limits: one paper, one model, one repetition, 8 unanswerable questions, answer correctness not judged, follow-ups with query rewriting not measured.
- Not run: embed_live and summarize_live (paid), frontend suites (no frontend change).

## External state

- The four t20-portfolio-documentation-reproducible-demo-and-release_* volumes are unchanged (mounted read-only for the copy).
- This card's stack is down; its own four volumes are kept (a copy of that data plus the paid results). The key is removed from the worktree's `.env`.

## Notes

Answers to the Lead's checks:
- Streaming: a possible partial token is held back, so the token is neither streamed nor stored, also when split across chunks or placed mid-answer (tested with the fake model).
- Mixed output: a cited answer with a later token stays an answer, without the token.
- Untrusted text: a token echoed later in the answer does nothing. Limit: a reply that begins with an echoed token is refused (docs/limitations.md).
- History: a refusal is stored as the plain abstain text; the next question is answered (tested).
- Upgrade: only untouched seeds get a new immutable version; edited prompts, past results and snapshots stay.
- Held-out questions were committed in the spec (086309c) before the prompt wording (00d0371).
- The seed-wording test was seen red only as a NameError, not for its real reason.
- The real model followed the new prompt on the small sample in Tests; nothing broader is proven.

## Evidence

- Tests: `uv run --frozen pytest -q (backend); pytest -q -m integration on prompt_store, prompt_api, experiment_run, chat_flow` -> 680 passed, 725 deselected; 88 passed (on 53f8b27)
- Diff: 24 files changed, 479 insertions(+), 63 deletions(-)
- Commits: 53f8b27 docs: say how the new answer prompt reached the real check; 81a4c66 docs: record the real refusal check; aa5e2c8 docs: explain refusals; 00d0371 feat: teach the answer prompt to refuse, and upgrade untouched seeds; 5066d80 feat: make a model refusal explicit and uncited; 086309c docs: spec and plan for refusing unanswerable questions
- Open findings: none
- Note: branch not rebased on main
- [x] a real run refuses the 3 unanswerable benchmark questions, citing nothing — paid run in docs/spike.md, checked against the raw database: 3 of 3 refused, 0 citations
- [x] it refuses none of the 21 answerable ones and all keep citations — same run: 0 of 21 refused, 21 cited
- [x] an untouched database gets the new prompt version, edited prompts and past results stay as they were — test_prompt_store.py test_untouched_seed_gets_the_new_version and test_upgrade_leaves_user_choices_alone pass; 48 older results unchanged in the real database copy

## Retro

- Slowed us: The copied benchmark database held an edited prompt, so the real check needed the new text added through the API.
- Fix waves: 1
- Open findings at ship: none

## Release

When a document does not answer a question, the app now says so with one fixed refusal and shows no citations; questions it can answer keep their cited answers. Databases with the untouched default answer prompt get the new version at startup; edited prompts and past results stay as they were.
