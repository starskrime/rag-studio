# Refuse Unanswerable Questions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A question the evidence cannot answer gets an explicit refusal with no citation, in chat and experiments.

**Architecture:** The seeded answer prompt asks for the token `[NO_ANSWER]`. `generate_answer`, shared by chat and experiments, turns it into `ABSTAIN_TEXT` and `refused=True`. Startup appends the new seed version to untouched prompts.

**Tech Stack:** FastAPI, SQLAlchemy, LangChain, pytest.

**Spec:** `docs/superpowers/specs/2026-12-24-refuse-unanswerable-design.md`

## Global Constraints

- AGENTS.md: functions first, no duplication, one-line docstring per test. No new dependency, migration or endpoint.
- Token exactly `[NO_ANSWER]`. Refusal text is the existing `ABSTAIN_TEXT`, unchanged.
- No phrase matching. `METRICS_VERSION` stays `"1"`. Do not edit `docs/results.md`, `docs/results/*` or the judge.
- No paid call before Task 4, and Task 4 only on the Lead's go-ahead. Never print or commit `.env`.
- Never write a held-out question from the spec into the prompt or its tests.

## Review Focus

1. The token split over several streamed chunks: never shown, not even partly (Task 1).
2. An ordinary answer that starts with `[S1]`, or a reply that ends while still a prefix such as `[NO`: delivered whole (Task 1).
3. A refusal followed by "[S1]": no citation row (Task 1).
4. An experiment result saved before this change: same metric as before (Task 1).
5. A user-chosen default, an edited prompt, an archived prompt, two processes starting together (Task 2).

---

### Task 1: Refusal signal through chat, experiments and metric

**Files:**
- Modify: `backend/app/retrieval/prompts.py` (constant only), `backend/app/retrieval/generate.py`, `backend/app/chat.py`, `backend/app/experiments/run.py`, `backend/app/evaluation/metrics.py:66`, `backend/app/evaluation/reports.py:647`, `backend/app/ai.py` (fake model)
- Test: `backend/tests/unit/test_generate.py`, `test_metrics.py`, `backend/tests/integration/test_chat_flow.py`, `test_experiment_run.py`

**Interfaces:**
- Produces: `NO_ANSWER = "[NO_ANSWER]"` in `retrieval/prompts.py`; `ABSTAIN_TEXT` moved to `retrieval/generate.py` (chat and run import it from there); `Generated.refused: bool = False`; result JSON `citations["refused"]: bool`; a fake-model input marker, named like its neighbours, that makes it reply `[NO_ANSWER] see [S1]`.

- [ ] **Step 1: Write failing unit tests** in `test_generate.py`, feeding scripted chunks through the model:
  - `test_refusal_token_becomes_the_abstain_text`, chunks `["\n[NO_", "ANSWER]", " see [S1]"]`: `result.refused is True`, `result.text == ABSTAIN_TEXT`, `"".join(deltas) == ABSTAIN_TEXT`, `result.usage` is that of the last chunk.
  - `test_ordinary_replies_are_never_held_back_or_lost`, parametrised over `["[S1]", " says so"]`, `["[NO", "TE] x [S1]"]`, `["[NO"]`, `["Partly [S1]. ", "[NO_ANSWER]"]`: `refused is False`, and text and joined deltas equal the joined chunks without the token.
- [ ] **Step 2: Write the failing metric test** `test_model_refusal_counts_as_abstention`: with sources selected, `refused: True` gives `abstained is True`; `refused: False` and a missing key both give `False`.
- [ ] **Step 3: Run** `cd backend && uv run pytest tests/unit/test_generate.py tests/unit/test_metrics.py -q`. Expected: the new tests fail.
- [ ] **Step 4: Implement.** In `generate_answer` hold text while its left-stripped form is a prefix of `NO_ANSWER`; decide once; flush held text when it is not the token, or at the end of the stream. Read the stream to its end in every case. Chat: `m.abstained = generated is None or generated.refused`; `mode` is `skipped_no_evidence` only when abstained and `usage["answer"]` is empty. Experiments store `refused`. Metric: `not row["selected_sources"] or row["citations"].get("refused", False)`. Correct the `reports.py:647` note: only a refusal without the token is missed.
- [ ] **Step 5: Add integration tests.** `test_model_refusal_has_no_citations` in chat: `abstained is True`, content `== ABSTAIN_TEXT`, no `Citation` row, `mode == "model"`, answer usage present, and no persisted delta event contains `NO_ANSWER`. In the experiment run: the refused case stores `citations == {"valid": [], "invalid": [], "refused": True}`.
- [ ] **Step 6: Run** the Step 3 command, `uv run ruff check . && uv run ruff format --check .`, and the two integration files (they need Redis and Chroma: use compose in this worktree, or record them as pending for QA). Expected: pass.
- [ ] **Step 7: Commit** `feat: make a model refusal explicit and uncited`.

### Task 2: New seed prompt, and the upgrade of untouched databases

**Files:**
- Modify: `backend/app/retrieval/prompts.py:12-19`, `backend/app/prompts.py` (`seed_prompts`, `_seed_one`)
- Test: `backend/tests/unit/test_generate.py`, `backend/tests/integration/test_prompt_store.py`

**Interfaces:**
- Consumes: `NO_ANSWER` from Task 1.
- Produces: `seed_prompts() -> None`, same signature, now also upgrading untouched seeds.

- [ ] **Step 1: Write failing tests.**
  - `test_answer_seed_explains_the_refusal_token`: `NO_ANSWER` is in the seed's system text.
  - In `test_prompt_store.py`, where an "old" database is one seeded with the old template: `test_untouched_seed_gets_the_new_version`: revisions `[1, 2]`, revision 1's hash and template unchanged, default is revision 2, and a second `seed_prompts()` adds nothing.
  - `test_upgrade_leaves_user_choices_alone`, parametrised: edited prompt and archived prompt get no new version; a default pointing at another prompt stays there.
  - Extend `test_concurrent_seed_is_safe`: two threads upgrading an old seed give exactly one revision 2.
- [ ] **Step 2: Run** the two files. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Prompt text per the spec's Behaviour section. The upgrade reuses `_add_version` and the "Seeded default" note, and checks then appends inside one `write_with_retry` transaction, for every seeded purpose with no special case for `answer`.
- [ ] **Step 4: Run** the two files plus `uv run pytest -q` and ruff. Expected: pass.
- [ ] **Step 5: Commit** `feat: teach the answer prompt to refuse, and upgrade untouched seeds`.

### Task 3: Documentation

**Files:**
- Modify: `docs/decisions.md` (near :302), `docs/limitations.md:5,223`, `docs/evaluation.md:20,53`, `RAG_STUDIO_SPEC.md:129,268,354`, `README.md:209`

- [ ] **Step 1:** Record the decision (token against structured output, the upgrade rule, why `METRICS_VERSION` stays). Replace the statements that are no longer true. Limitations: the model must follow the token; customised prompts and saved configurations need the new text or version selected, with how to do it; a token in mid-answer is removed and does not refuse; a leading one always refuses.
- [ ] **Step 2:** Run `grep -rn "Structural abstention" docs README.md RAG_STUDIO_SPEC.md`. Expected: only true statements, and the v0.42.0 results untouched.
- [ ] **Step 3: Commit** `docs: explain refusals`.

### Task 4: Real check (paid, only on the Lead's go-ahead)

**Files:**
- Modify: `docs/spike.md`, `docs/limitations.md`

- [ ] **Step 1:** Copy the T20 volumes to this worktree's project volumes, mounting the originals read-only. Start with `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`.
- [ ] **Step 2:** Select the new prompt version; if the upgrade rightly skipped the edited T20 prompt, add the seed text as a version through the API. Create a dataset version of the 24 benchmark plus 7 held-out questions, and a one-variant experiment on the stored index with the judge off. Confirm 31 planned answers before running.
- [ ] **Step 3:** Run it once, then the 3-turn chat. Look at the refusal in the UI. Expected: 3/3 benchmark unanswerable refused with no citation, 0/21 answerable refused, all 21 with citations.
- [ ] **Step 4:** On failure, follow the spec: one prompt revision and one more run at most. Stop at $0.05 per run.
- [ ] **Step 5:** Record in `docs/spike.md` the command, call count, actual cost, per-question outcome including held-out ones, small-sample limits and verdict. Take the stack down without `-v`.
- [ ] **Step 6: Commit** `docs: record the real refusal check`.
