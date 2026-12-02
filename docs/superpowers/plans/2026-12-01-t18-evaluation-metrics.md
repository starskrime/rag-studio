# T18 Evaluation Metrics and Comparison Implementation Plan

> **For agentic workers:** use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax. Work in a git worktree; do not commit unless the owner asks.

**Goal:** deterministic evaluation metrics persisted per result, an idempotent blinded LLM judge with append-only human review, an aggregate and per-question comparison API, CSV/JSON/Markdown exports with hashes, the Overview summary, the diagnostic baseline route, and the results page (sortable leaderboard, filters, accessible charts with data tables, drilldown with answer, prompt and config diffs, review).

**Spec:** `docs/superpowers/specs/2026-12-01-t18-evaluation-metrics-design.md` (section numbers below refer to it). Ticket: `docs/tickets/T18-evaluation-metrics-comparison.md`. The contracts table of `docs/implementation-plan.md` wins over the ticket; the spec's "my calls", section 2.3 (facts that change the ticket) and section 8 (owner-module changes) are part of this plan.

**Binding rules for every implementer (AGENTS.md sections 3, 5, 6 and 8 apply):**
- Functions first; classes only for Pydantic schemas and ORM models. No factories, builders, managers, generic repositories, registries, abstract bases with one implementation, or wrappers that only add a layer; no per-metric classes. A helper used once stays inline; grep `def ` before writing a helper and reuse (`percentile`, `canonical_hash`, `write_with_retry`, `ApiError`, `append_event`, `estimate_cost`, `is_transient`, `backoff_delay`, `failure_values`, `resolve_chunks`, `wrap_evidence`, `spend`, `render`, `experiment_detail`). No patching: fix root causes, no band-aid try/except, flags or sleeps. Delete what is unused. Blocking work off the event loop with `asyncio.to_thread`; SQLite writes via `write_with_retry` (BEGIN IMMEDIATE); no transaction across a model, Chroma or network call; secrets never logged or snapshotted. Verify every library API against the pinned version (langchain-openai 1.8.5, Recharts 3.10.1, SQLAlchemy as pinned) before use.
- Never zero-fill: unavailable is `null` with a reason. No p-values, no "significant", "best" or "winner" wording anywhere.
- Tests: every test has a one-line docstring saying what it protects; unit tests have no network; integration tests use real Redis and Chroma, file-backed SQLite, mocked AI. Markers `live`, `slow`, `integration` are excluded by default.
- Never (AGENTS.md section 8): commit secrets, a `.env` or PDFs; write fabricated numbers (the fixture numbers are hand derivations, labelled so, not measurements); run `graphify claude install`; promote spike code; pass `-p openrag` or set `COMPOSE_PROJECT_NAME=openrag`.

**NO LIVE OPENAI CALLS, ANYWHERE:** not in dev, unit, integration or e2e runs. The user pays for every call. Use `APP_ENV=test RAG_FAKE_AI=1` (fake chat model ids start with `fake-`, fake embeddings). This plan has no `live` test and no live run; the live judge run and any measured result are Blocked (D11) and the lead decides about one tiny final check. **Accepted lesson 1:** if a one-shot paid live test is ever added, it must create its output folder and write its results before asserting, so a run is never lost or repeated. **Accepted lesson 2:** every UI task below names the exact SVG elements to match (fills, borders, marks), not only token names (spec section 9 has the table; each UI task repeats the rows it needs).

**Commands**

```bash
# host uv on Apple silicon: /usr/local/bin/uv is x86_64 and fails on onnxruntime
cd backend && arch -arm64 ~/.local/bin/uv run pytest tests/unit -q -k "metrics or judge or anchor"
cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check .
# worktree stack (own compose project by directory name; never -p openrag; never the owner's stack or volumes)
API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_FAKE_AI=1 docker compose up -d --build --wait
docker compose exec -T worker uv run pytest tests/integration -m integration -k "metrics or judge or results or evaluation" -q
cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run
cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=stack-comparison --workers=1   # then -tablet, -mobile; WEB_PORT stays off 3100
```

Checklist: [ ] 1 Migration, models, settings, owner fixes, [ ] 2 Pure metrics and the hand-calculated fixture, [ ] 3 Metric persistence, aggregate and case routes, [ ] 4 Judge, review and fake provider, [ ] 5 Exports, Overview route, diagnostic baseline, [ ] 6 Frontend foundation, leaderboard and charts, [ ] 7 Frontend drilldown, review, judge actions, Overview card, [ ] 8 Docs, Playwright stack spec, final verification.

New dependencies: **none** (Recharts and `ui/chart.tsx` are installed). Do not `npm install` or `uv add` anything.

---

### Task 1: Migration, models, settings and the small owner-module fixes

Vertical slice: the three tables, the models, one setting, and the three tiny changes later tasks rely on. Closes: part of AC7, AC10 (rows and triggers), AC14 (422), DoD "migration proven".

Files:
- Modify `backend/app/models.py`: `EvaluationResultMetrics`, `EvaluationJudgment`, `EvaluationReview` next to the T17 models (spec section 3; follow `EvaluationResult` conventions: `_in(...)` CheckConstraints, `UTCDateTime`, `JSON`, `ondelete="RESTRICT"`). `JUDGMENT_STATUSES = ("pending", "running", "succeeded", "failed")`.
- Create `backend/migrations/versions/0015_evaluation_metrics.py` (`revision = "0015_evaluation_metrics"`, `down_revision = "0014_experiments"`, `op.f` names, no batch mode). Tables, `UNIQUE(result_id, judge_snapshot_id)`, index on `evaluation_reviews.judgment_id`. Triggers (same style as 0014, error text contains `immutable`): `evaluation_judgments` BEFORE UPDATE and BEFORE DELETE `WHEN OLD.status = 'succeeded'`; `evaluation_reviews` BEFORE UPDATE and BEFORE DELETE always. Downgrade drops triggers first.
- Modify `backend/app/config.py` and `.env.example`: `evidence_min_bbox_overlap: float = 0.5` (`ge=0, le=1`, env `EVIDENCE_MIN_BBOX_OVERLAP`).
- Create `backend/app/evaluation/metrics.py` containing only `percentile` (moved from `backend/app/api/overview.py:40-45`, nearest rank) for now; `overview.py` imports it. `grep -rn "percentile" backend` first and update every importer and test.
- Modify `backend/app/api/runs.py`: `IngestIn` gets `model_config = ConfigDict(extra="forbid")` (spec section 8.3). Grep the frontend (`frontend/src/lib/runs.ts`, `config.ts`) for the keys it posts to `/documents/.../ingest` and the run routes; none may be extra.

Tests (write first):
- `backend/tests/unit/test_config.py`: `evidence_min_bbox_overlap` default 0.5 and rejects 1.5.
- `backend/tests/unit/test_overview_percentile.py` or the existing overview test: the moved `percentile` keeps its results (n=1, 2, 20 and q 0.5 / 0.95); the import path `app.evaluation.metrics.percentile` works.
- `backend/tests/integration/test_evaluation_metrics_migration.py` (file-backed DB via the `alembic` fixture): head is `0015_evaluation_metrics`; tables and `uq` exist; upgrade, downgrade, re-upgrade; `test_migrations.py` drift check stays green; probes: UPDATE of a `succeeded` judgment aborts with `immutable`, UPDATE of a `pending` judgment passes, DELETE of a review and UPDATE of a review abort, duplicate `(result_id, judge_snapshot_id)` raises `IntegrityError`, CHECK rejects `correctness = 3`.
- `backend/tests/integration/test_runs_api.py` (extend, or the file that covers ingest): an ingest body with an unknown key (`{"diagnostic": "raw_text_only", ...}`) is 422 `validation_error`; a valid body still 202.

Steps:
- [ ] Write the tests and see them fail.
- [ ] Implement models, migration, setting, `percentile` move, `extra="forbid"`.
- [ ] `uv run pytest tests/unit -q`; worker `pytest tests/integration -m integration -k "migration or runs or overview" -q`; ruff.

Done when: migration upgrades, downgrades, re-upgrades with no drift; probes pass; run and overview tests unchanged and green; ruff clean.

---

### Task 2: Pure metric functions and the hand-calculated fixture

Vertical slice (no database): every formula of spec section 5 as pure functions plus the fixture that fixes the numbers. Closes: AC1, AC2, AC3, AC4, AC5, AC6 (unit half), Card Accept 1 (unit half).

Files:
- Extend `backend/app/evaluation/metrics.py` (`percentile` stays): `METRICS_VERSION = "1"`, `KS = (1, 3, 5)`, `LOW_N = 20`; `anchor_cover(anchor, chunk, min_overlap) -> str | None` (spec 5.2: `bbox|section|element|page`, no fall-through; `chunk = {document_sha256, pages, section_path, modalities, bboxes}`); `result_metrics(row, case, chunks, min_overlap, ks) -> dict` (per-result persisted fields of spec section 3: `covered_at`, `reciprocal_rank`, `anchor_hits`, `candidate_hits`, citations counts, structural `abstained`, `unavailable_reason`); `metric(value, n, denominator, kind, reason=None, **flags) -> dict` (spec 5.1, the only place the metric object is built); `aggregate_variant(rows, ...) -> dict` (spec 5.3 to 5.7: per repetition then mean/min/max/std, counts `planned/succeeded/failed/not_run`, failure rate, latency, tokens, cost parts with `rows_missing_cost`, abstention pairs, judge scores from supplied effective scores). Rows in, numbers out; no session, no clock, no I/O; helpers used once stay inline.
- Create `backend/tests/fixtures/metrics_handcalc.json`: inputs and expected outputs, every expected value with a `derivation` string. Contents below.

**The fixture (derived by hand, repeat the derivation in the file and later in `docs/evaluation.md`):** one variant, `top_k = 3`, report K in {1, 3}, 2 repetitions, 6 cases: Q1 answerable with 2 anchors, Q2 answerable 1 anchor, Q3 answerable 1 anchor, Q4 unanswerable, Q5 answerable (row failed), Q6 answerable (row pending). The fixture gives, per candidate rank, the set of anchor indices the chunk covers (the cover rule has its own tests).

Repetition 1: Q1 ranked cover `[{}, {0}, {1}]`; Q2 `[{0}, {}, {}]`; Q3 `[{}, {}, {}]`; Q4 none.
- Recall@1: Q1 0/2, Q2 1/1, Q3 0/1 gives (0+1+0)/3 = 1/3. Recall@3: Q1 2/2, Q2 1, Q3 0 gives 2/3. MRR: Q1 first covering rank 2 gives 1/2, Q2 1, Q3 0 gives 1.5/3 = 1/2. Q4, Q5, Q6 are outside the populations.
- Citations: Q1 cites S1 (valid, chunk covers no anchor), S2 (valid, covers anchor 0), S9 (invalid): total 3, valid 2, on-anchor 1. Q2 cites S1 (valid, on anchor): 1, 1, 1. Q3 none. Q4 cites S1 (valid): 1, 1 (not part of evidence accuracy, unanswerable). Citation validity = (2+1+0+1) / (3+1+0+1) = 4/5. Evidence accuracy = (1+1) / (2+1) = 2/3.
- Abstention (structural, `selected_sources` empty): Q3 and Q4 abstained. Correct-abstention = 1/1; false-abstention = 1/3 (answerable succeeded rows Q1, Q2, Q3).
- Latency `total_ms` of succeeded rows Q1..Q4 = 100, 200, 300, 400: p50 = index ceil(0.5*4) = 2 gives 200; p95 = ceil(3.8) = 4 gives 400; `low_n` true.
- Tokens (prompt, completion): Q1 (100, 10), Q2 (200, 20), Q3 (0, 0, no call), Q4 (0, 0, no call): sums 300 / 30, mean per succeeded row 75 / 7.5.
- Failure rate: failed Q5, succeeded Q1..Q4, Q6 pending: 1/5, `denominator = 5`, `not_run = 1`.

Repetition 2 differs only in Q3: ranked cover `[{0}, {}, {}]`, sources present (not abstained), still no citation, tokens (50, 5), `total_ms` 300 unchanged.
- Recall@1 = (0+1+1)/3 = 2/3; Recall@3 = (1+1+1)/3 = 1; MRR = (1/2+1+1)/3 = 5/6. False-abstention 0/3 = 0. Everything else as repetition 1.
- Variant values: Recall@1 mean (1/3+2/3)/2 = 1/2, min 1/3, max 2/3, sample std sqrt(((1/6)^2 + (1/6)^2)/1) = sqrt(1/18) = 0.2357022603955158. Recall@3 mean 5/6, std 0.2357022603955158. MRR mean 2/3, std 0.2357022603955158. False-abstention mean 1/6, std = sqrt(((1/6)^2*2)/1) = 0.2357022603955158. Citation validity 4/5 (std 0), evidence accuracy 2/3, correct-abstention 1, p50 200, p95 400 (std 0). Tokens summed over both reps: prompt 300 + 350 = 650, completion 30 + 35 = 65 over 8 succeeded rows (means 81.25 and 8.125). Failure rate mean 1/5, denominator 10, `not_run` 2.
- Missing-data branches in the same file: a variant whose rows lack `cost_usd` (`rows_missing_cost`), an answerable-free filter (`no_applicable_cases`), one repetition (`variability: "unavailable"`), a row with `llm_calls = 1` and no usage (`usage_missing`), a row with a missing chunk (`chunk_unavailable`), AC3 (10 planned, 7 succeeded, 2 failed, 1 cancelled: `2/9`, denominator 9, `not_run` 1, failed rows absent from recall and latency).

Tests (write first, `backend/tests/unit/test_metrics.py`, no database):
- `test_fixture_matches_hand_calculation`: loads the fixture, runs `aggregate_variant` over the inputs, asserts every expected value (floats `pytest.approx(abs=1e-9)`, exact for ints and null); the fixture's own sums are re-added in the test from its inputs so the file cannot drift silently.
- `test_anchor_cover_bbox_overlap_threshold` (AC2): an anchor box with one chunk overlapping 40% and another 60%: only the second covers, `match_basis == "bbox"`; touching boxes (area 0) do not cover; a failing bbox does not fall back to page; section-only anchors give `section` (case, whitespace and prefix cases), element-only gives `element`, page-only gives `page`; anchor on a page not in `chunk.pages` and a different `document_sha256` give `None`; a rotated-page chunk fixture (boxes as stored points) behaves as upright.
- `test_percentile_nearest_rank_n1_n2_n20`; `test_unavailable_is_null_never_zero` (every missing-data branch asserts `value is None` and the reason string); `test_empty_inputs_return_all_unavailable` (the "no fabricated metrics" regression at unit level); `test_no_significance_wording` (the metric module source and fixture contain none of `significant`, `p-value`, `best`, `winner`).
- Judge validation (`backend/tests/unit/test_judge_schema.py` is created in Task 4; not here).

Steps:
- [ ] Write the fixture and tests; see them fail.
- [ ] Implement the functions until green.
- [ ] `uv run pytest tests/unit -q`; ruff.

Done when: AC1 to AC6 hold at unit level with the fixture, every branch of the missing-data table has a test, ruff clean.

---

### Task 3: Metric persistence, aggregate view, case view and drilldown

Vertical slice: compute and store per-result metrics, serve the aggregate, the per-case grid and the drilldown. Closes: AC3, AC4, AC11, AC12 (API half), AC5/AC6 end to end, the "no fabricated metrics" regression, Card Accept 1 and part of 3.

Files:
- Create `backend/app/evaluation/reports.py`: `ensure_metrics(experiment_id)` (loads succeeded results without a row of the current `METRICS_VERSION`, loads the chunks of their candidates in one query with `Document.checksum`, calls `result_metrics`, inserts via `write_with_retry` in a short transaction with `on_conflict_do_nothing` on the PK; a missing chunk yields a row with `unavailable_reason = "chunk_unavailable"`); `aggregate(session, experiment, filters, sort, order) -> dict` (spec section 4: variants with `label`, `blind_label`, `config_hashes` from the manifest, `diagnostic` from `IndexVariant.diagnostic`, counts, metrics, `repetitions`, `judge` block, `methodology`); `cases_grid(...)`; `case_drilldown(...)` (candidates with `hit` flags and `match_basis` from the persisted `candidate_hits`, citations with chunk, document id, pages and `bbox_frac` computed from the chunk's `bboxes` by dividing `bbox_pts` by the page size in the run's elements file via `locate_elements` and `read_json` (`backend/app/api/elements.py:30-60`), exactly as `chat.py:408-435` does, null when the page is rotated or the file is gone; reuse that code by extracting the loop from `chat.py` into one function in `api/elements.py` that both call, no copy). Ingestion cost per variant (`IndexVariant.usage` + `SearchRepresentationRow.cost` over `index_variant_documents.run_id`, spec 5.5). `blind_labels(experiment_id, variant_ids)` (sort by `sha256(experiment_id|variant_id)`, letters A, B, ...).
- Modify `backend/app/api/experiments.py`: `view` query parameter on the results route (`rows` default delegating to the existing `list_results`, `aggregate`, `cases`), a typed enum for `view`, `sort` validated against the metric key list (422 otherwise); add `GET /experiments/{id}/results/cases/{case_id}`. The aggregate handler calls `ensure_metrics` through `asyncio.to_thread`-free sync code (the route is a plain `def`, FastAPI runs it in the threadpool like its neighbours).
- Pydantic response models only where the neighbours use them; the metric object stays a dict built by `metric(...)`.

Tests (write first):
- `backend/tests/integration/test_evaluation_results.py` (reuse the `api`, `variant`, `calls`, `make` helpers from `test_experiment_run.py`; extract them to `conftest.py` only if a second file needs them, no copy): experiment with 2 variants x 2 repetitions run with fake AI; `test_aggregate_matches_independent_recomputation` (the test recomputes Recall, MRR, citation validity, failure rate, latency, tokens from the raw result rows with its own few lines of arithmetic and compares); `test_metrics_rows_idempotent` (two calls, one row per succeeded result, `computed_at` unchanged); `test_failed_rows_in_failure_rate_only` (AC3 through the API with an injected failing row, `denominator`, `not_run`); `test_filter_by_modality_changes_n` (AC11, `n` equals the case count, `sort=mrr&order=desc` orders variants, unknown sort 422); `test_filter_without_answerable_cases_is_unavailable` (AC4: `value null`, `unavailable_reason == "no_applicable_cases"`); `test_chunk_deleted_after_run` (delete a chunk row used by a candidate after the metrics exist: persisted row keeps its values; delete before the first aggregate: `chunk_unavailable`, row out of the Recall population, counted in `n_unavailable`); `test_missing_pricing_is_unavailable_not_zero` (AC5 with `cost_usd` null on one row; ingestion cost in its own field); `test_one_repetition_has_no_variability` and `test_two_repetitions_report_min_max_std` (AC6); `test_empty_experiment_all_unavailable` (draft experiment: every metric `value null`, no constants); `test_case_drilldown_shape` (AC12 fields: answers, candidates with hit flags, citations valid and invalid, judgments empty list, prompt-version ids, snapshot ids, blind labels).
- `backend/tests/integration/test_experiment_run_api.py` (existing): the T17 raw-rows route without `view` is unchanged (regression).
- A guard test `test_no_numeric_literals_returned_without_data` scanning `backend/app/evaluation/reports.py` for `return 0`/`"value": 0` patterns is not added; the empty-experiment test above is the regression (a source scan is brittle).

Steps:
- [ ] Write the tests; see them fail in the worker.
- [ ] Implement `reports.py`, the route changes and the `chat.py`/`elements.py` extraction (chat tests stay green).
- [ ] `uv run pytest tests/unit -q`; worker `pytest tests/integration -m integration -k "evaluation_results or experiment or chat" -q`; ruff.
- [ ] Manual check on the worktree stack with the ticket's curls: `jq '.variants[0].metrics.recall_at_k,.variants[0].metrics.failure_rate,.variants[0].metrics.cost'`.

Done when: AC3, AC4, AC5, AC6, AC11, AC12 (API) pass; every existing experiment and chat test is unchanged and green; ruff clean.

---

### Task 4: Judge, task, reviews and the fake provider

Vertical slice: the judge end to end with the fake provider, human review, effective scores in the aggregate. Closes: AC7, AC8, AC9, AC10, Card Accept 2.

Files:
- Modify `backend/app/ai.py` (spec section 8.1): `FakeChatModel._generate` returns a `JudgeResult` reply when `kwargs["tools"][0]["function"]["name"] == "JudgeResult"`: `criteria_met` length from the numbered lines between `Criteria:` and `Candidate answer:` in the last human message, scores from `sha256(text)`, `abstained=False`; markers `[fake-judge-invalid]` (wrong length), `[fake-judge-refuse]` (message without a tool call), `[fake-judge-fail-once]` (fails once per digest, pattern of `FAIL_ONCE_MARKER`). The search-text branch is untouched; existing fake tests stay green.
- Create `backend/app/evaluation/judge.py`: `JudgeResult` (spec 6.1), `judge_one(...)` and `run_judge(experiment_id)` (spec 6.2, 6.3), the claim, ordering by `sha256(experiment_id|result_id)`, `asyncio.Semaphore(evaluation.concurrency)`, budget stop, `judge_progress` and `judge_finished` events via `append_event`, `run_judge_task(experiment_id)` with the same task-level failure handling as `run_experiment_task` (`experiments/run.py:609`). Helpers used once stay inline; `effective_scores(judgment, reviews)` (latest non-null review per field, source `judge|human`) is used by reports and lives in `reports.py`.
- Modify `backend/app/worker.py`: `@celery_app.task(name="app.run_judge")` importing inside the body like its neighbours.
- Create `backend/app/api/evaluation_metrics.py` (router registered in `backend/app/main.py` in the same style): `POST /experiments/{id}/judge` (spec section 4: 409 `experiment_not_terminal`, 409 `no_results`, `on_conflict_do_nothing` inserts, failed reset to pending, enqueue, 202 or 200) and `POST /judgments/{id}/reviews` (201, 409 `judgment_not_succeeded`, 422 empty body).
- Modify `backend/app/evaluation/reports.py`: the aggregate adds correctness, faithfulness (mean `score/2`, share of 2, `human_overridden`, `partial`, `judge_not_run`, `judge_failed`), the judged abstention pair and the `judge` block; the drilldown fills `judgments` with `output`, `usage`, `model`, `prompt_version_id`, effective scores and `reviews`.

Tests (write first):
- `backend/tests/unit/test_judge_schema.py`: strict schema generation offline (`langchain_openai.chat_models.base._convert_to_openai_response_format(JudgeResult, strict=True)`: every property required, `additionalProperties: false`, no `default`, no `minimum`; this uses the installed 1.8.5 private helper only in a test, so a rename fails loudly and is fixed at the pin); `criteria_met` length mismatch rejected, out-of-range score rejected; `blind_labels` deterministic and stable under input order; CSV prefix helper is in Task 5.
- `backend/tests/integration/test_judge.py` (fake AI, worker, the Task 3 experiment helpers):
  - `test_judge_creates_one_blinded_judgment_per_succeeded_result` (AC7: count equals succeeded rows, each has `prompt_version_id` equal to the judge snapshot's, `requested_model` `fake-...`, usage, `latency_ms`, `output.parsed`, the same `judge_snapshot_id` for all variants; failed rows have none);
  - `test_judge_twice_creates_no_duplicates` (idempotent, second call 200 `pending: 0`, the fake was not called again);
  - `test_judge_inputs_are_blind_and_shuffled` (AC8: wrap `chat_model` with a recorder; no message contains a variant label, a snapshot hash, a config hash or the generation model id; the call order equals the `sha256(experiment_id|result_id)` order and interleaves variants);
  - `test_invalid_and_refused_judgments_are_stored_failed_and_retried` (AC9: questions carrying `[fake-judge-invalid]` and `[fake-judge-refuse]`; status `failed`, `error_code` `invalid_output` / `refusal`, excluded from correctness, counted in `judge_failed`; `[fake-judge-fail-once]` succeeds on the second `POST /judge`; the third call creates nothing);
  - `test_judge_409_when_not_terminal` and `test_judge_409_without_succeeded_results`;
  - `test_judge_budget_stop_leaves_rows_pending` (`max_llm_calls` set so only part fits; `judge.stopped_reason == "max_llm_calls"`, rest `pending`; `cost_unknown` under a ceiling without pricing);
  - `test_evidence_unavailable_fails_the_judgment` (chunk row deleted before judging);
  - `test_review_overrides_labelled_human` (AC10: a review with only `correctness` changes that field to `human`, `faithfulness` stays `judge`, original output unchanged, a later review wins, a second review does not mutate the first (append-only), 409 on a pending judgment);
  - `test_succeeded_judgment_output_cannot_change` (trigger via a raw SQL probe).
- `backend/tests/unit/test_ai_fake.py` (existing or new): the judge branch returns a parsable `JudgeResult` and the search-text branch is unchanged.

Steps:
- [ ] Write the tests; see them fail.
- [ ] Implement fake branch, `judge.py`, task, routes, reports additions.
- [ ] `uv run pytest tests/unit -q`; worker `pytest tests/integration -m integration -k "judge or evaluation_results or summarize or experiment" -q`; ruff.
- [ ] `grep -rn "judge_include_images" backend/app` shows the flag is only read to set the metric `limitation`, never to send an image.

Done when: AC7 to AC10 pass with the fake provider and no network; existing summarize, retrieval and experiment tests unchanged and green; ruff clean.

---

### Task 5: Exports, Overview route and the diagnostic baseline

Vertical slice: the three export formats, the Overview feed and the baseline route. Closes: AC13, AC14, AC15 (API half).

Files:
- Extend `backend/app/evaluation/reports.py`: `export(session, experiment, format, level) -> (bytes, media_type, filename)`. JSON: manifest, dataset hash and content hash, `config_hashes` per variant (ingestion, retrieval, generation, judge snapshot hashes from the manifest), prompt version ids and hashes, `git_revision`, dependency pins from `manifest.app`, metric objects with `n` and denominators, judge settings (prompt, model, rubric, `executed` derived from judgments), limitations list, raw cases when `level=cases`. CSV: aggregate has one row per variant (`<metric>`, `<metric>_n`, `<metric>_denominator`, `<metric>_unavailable_reason` columns plus hashes); cases one row per result; `csv.writer` from the standard library; one helper `safe_cell` prefixes `'` to values starting with `=`, `+`, `-`, `@` (also tab and CR). Markdown: title, manifest table with hashes, aggregate tables with `n` and denominators, the judge block, the limitations list; no ranking prose; a fixed banner line when any model id starts with `fake` (JSON carries `"fake_provider": true`, CSV a first comment-free column `fake_provider`). Variant labels are copied verbatim (documented). `overview(session) -> list[dict]` (spec section 4, latest 3 by `created_at`, headline only for single-variant experiments).
- Modify `backend/app/api/evaluation_metrics.py`: `GET /experiments/{id}/export` (`Content-Disposition: attachment; filename=...`, 422 on a bad format or level), `GET /evaluation/overview`, `POST /knowledge-bases/{id}/diagnostic-baseline` (body `{document_version_ids, config_version_id}`, one `launch_run(..., diagnostic="raw_text_only", idempotency_key=f"diagnostic:{kb}:{dv}:{config}")` per version, document versions validated against the KB first, 404 otherwise, 202).

Tests (write first):
- `backend/tests/unit/test_export_format.py`: `safe_cell` prefix cases; the Markdown renderer over a hand-built aggregate contains the dataset hash, every config hash, `n` and denominator, and none of `best`, `winner`, `significant` (case-insensitive); unavailable cells render `unavailable (reason)`, never `0`.
- `backend/tests/integration/test_export.py` (AC13): CSV, JSON and Markdown of a fake-provider experiment each contain the dataset hash, every snapshot/config hash, `git_revision`, `n` and denominators; the fake banner appears in all three; a result row whose answer starts with `=` is prefixed in `level=cases` CSV; `jq`-style assertions on the JSON metric objects; 422 on `format=xls`; the verification grep (`winner|best|significant`) over the Markdown returns nothing for a fixture with neutral labels.
- `backend/tests/integration/test_overview_evaluation.py` (AC15): fresh DB returns `[]`; with experiments returns real counts (compared to `experiment_detail`) and null headlines for multi-variant experiments.
- `backend/tests/integration/test_diagnostic_baseline.py` (AC14): the route launches runs with the flag in the ingestion snapshot and `index_variant_key` (the run completes through the existing test stages to a ready variant, `IndexVariant.diagnostic` true), the variant cannot be chat-selected (409 `diagnostic_variant`), a non-KB document version is 404, repeating the call is idempotent (`created: false`), a normal ingest body with `diagnostic` is 422 (Task 1 test cross-referenced), and the leaderboard payload of an experiment that uses it carries `diagnostic: true`.

Steps:
- [ ] Write the tests; see them fail.
- [ ] Implement exports, overview, baseline route.
- [ ] `uv run pytest tests/unit -q`; worker `pytest tests/integration -m integration -k "export or overview or diagnostic" -q`; ruff.
- [ ] Ticket's curls: `curl -s "$API/experiments/$EXP/export?format=markdown" | grep -inE "winner|best|significant"` exits 1; `... format=json | jq '.manifest.dataset_hash,.variants[0].config_hashes'`; `curl -s $API/evaluation/overview | jq`.

Done when: AC13 to AC15 pass (API half), ruff clean.

---

### Task 6: Frontend foundation, results page, leaderboard and charts

Vertical slice: types and fetchers, route, header, filters, leaderboard, chart panel with data table. Closes: AC4 (UI), AC11 (UI), AC16, AC17 (leaderboard part), Card Accept 3 (first half).

SVG elements to match (spec section 9; repeated): page title `text` 20 bold `#f1f5f9`, subtitle 11 `#a3b3c7`, breadcrumb 10 `#8193a8` (`PageHeader`); metric cards `rect` 134x57 rx6 fill `#1d2939` stroke `#344153`, label 10 `#9aaec2`, value 21 bold `#f1f5f9`, 10 px gaps (`MetricCard`; a null value prints "unavailable" at label size); panels `rect` rx6 `#182231` stroke `#344153`, title 12 bold `#e2e8f0`; table rows `rect` 250x25 rx3 `#222f40`, first-column key `text` 9 `#7dd3fc`, values 9 `#cbd5e1`; kind badges built from the pill geometry rx5, fill `#202b3a`, border `#344153`, text `#dbe5ef` ("deterministic", "judge", "human"); diagnostic badge uses the same geometry with `#fbbf24` text on `#202b3a`; chart bars `#38bdf8`, no animation.

Files:
- Create `frontend/src/lib/evaluation-results.ts` (+ `evaluation-results.test.ts`): response types mirroring the backend (`MetricObject`, `VariantResult`, `AggregateResponse`, `CaseGridRow`, `Drilldown`), query keys, fetchers (`getAggregate`, `getCases`, `getDrilldown`, `runJudge`, `postReview`, `exportUrl`), pure helpers: `formatMetric(metric, kind)` (null gives "unavailable" with the reason, never `0`; percentages for ratios, ms for latency, USD with 4 decimals), `sortVariants(variants, key, order)` (nulls last), `chartAlt(title, variants, key)` (text alternative that lists unavailable variants with their reasons), `shortHash`.
- Create `frontend/src/app/experiments/[experimentId]/results/page.tsx` plus `results-view.tsx`, `leaderboard.tsx`, `metric-chart.tsx`, `filters.tsx`: URL-query state for filters and sort; TanStack Query; the header, cards, filter bar, leaderboard table (sortable header `button`s with `aria-sort`, keyboard operable; `unavailable` cells with `title` reason; `n/denominator` in muted text; config hash chips; kind badges; diagnostic badge), chart panel (`ChartContainer` + `BarChart` horizontal, `accessibilityLayer` kept on, `isAnimationActive={false}`, wrapper `role="img"` with `aria-label` from `chartAlt` as in `vector-scatter.tsx:57-59`, a "Show data table" toggle (a real `<table>` with the same values, unavailable cells marked), colour never the only differentiator: each bar has a direct text value label), methodology footer (`metrics_version`, `evidence_min_bbox_overlap`, `low_n`, K list, the judge limitation line).
- Modify `frontend/src/app/experiments/[experimentId]/page.tsx`: a "Results and comparison" link in the header when the status is terminal; nothing else. `src/lib/nav.ts` is not touched.
- States: `Skeleton` while loading, `EmptyState` with a link to `/experiments` when none, `ErrorState` with correlation id and retry, `StatusAnnouncer` for sort changes and judge progress.

Tests (write first):
- Vitest `evaluation-results.test.ts`: `formatMetric` never prints `0` for null; `sortVariants` nulls last both orders; `chartAlt` lists unavailable variants and their reasons; `shortHash`.
- Playwright UI spec with route mocks `frontend/e2e/ui/experiment-results.spec.ts` (the `ui` project matches `e2e/ui`; runs at 1440, 1024, 390): the leaderboard renders mocked metric objects; a null Recall shows "unavailable" and the reason; clicking a header and pressing Enter on another sorts (`aria-sort` changes) in the mocked order; "Show data table" reveals a table with the same row count and an "unavailable" cell; the chart wrapper has an accessible name; no horizontal page overflow (`noHorizontalOverflow` helper from `../stack/runs`); loading, empty and error states.

Steps:
- [ ] Write the Vitest and UI specs and see them fail.
- [ ] Implement lib, page and components.
- [ ] `npm run lint && npm run typecheck && npx vitest run`; `npx playwright test e2e/ui/experiment-results.spec.ts --project=desktop --project=tablet --project=mobile`.
- [ ] Compare against the SVG at 1440 and 390 and record the check.

Done when: AC4, AC11, AC16, AC17 (leaderboard) hold in the mocked UI specs; the page uses only real API data (no static mock in app code); lint and typecheck clean.

---

### Task 7: Frontend drilldown, comparison diffs, review, judge actions, Overview card

Vertical slice: the Questions and Review tabs, run/retry judge, export menu, Overview section. Closes: AC10 (UI), AC12 (UI), AC15 (UI), AC13 (buttons), Card Accept 3.

SVG elements to match (repeat from Task 6, plus): variant tiles `rect` 88x48 rx5, done fill `#163c33` stroke `#347b64` mark "✓" `#6ee7b7`, running `#173a53` stroke `#38bdf8` mark "◉" `#7dd3fc`, waiting `#202b3a` stroke `#344153` mark "○" `#64748b`, label 10 `#dbe5ef` (judge progress per variant; candidate hit flag "✓" covered / "○" not); detail wells `rect` rx4 `#101722`, mono 10, keys `#86efac`, punctuation `#cbd5e1` (judge output JSON via `JsonViewer`); status pill `rect` 98x24 rx5 `#173e36`, text 10 `#6ee7b7` for the running judge.

Files:
- Create under `frontend/src/app/experiments/[experimentId]/results/`: `questions-tab.tsx` (per-case grid, pager, row opens the drilldown in a `SplitPane` >= 1280 and a `Sheet` drawer below), `drilldown.tsx` (question, expected answer, criteria, anchors; two variant selects; per variant column: answer through `Markdown`, `DiffView` of the two answers via `diffRows`, prompt diff (loads `GET /prompt-versions/{id}` for each answer prompt version and diffs the template text with `diffRows`), config diff (loads `GET /snapshots/{id}`, flattens `canonical.config.effective` to dotted keys in `evaluation-results.ts` `configDiff(a, b)`, lists changed keys only, "no differences" otherwise), candidates table with hit flag and `match_basis`, citations (valid/invalid; click opens `EvidenceView` for the document at the cited page with `bbox_frac` boxes converted to `PdfBox`), judgment panel with the effective scores labelled `judge`/`human`, rationale as sanitised text, unsupported claims, criteria met, prompt version id, model, usage, failed-row error code and message with attempts), `review-tab.tsx` (blind labels with a `Reveal` toggle, previous/next judgment, two 0..2 radio groups with labels "wrong/partial/correct" and "unsupported/mostly supported/fully supported", a note, Save posts a review and refetches; shows the review history), `judge-controls.tsx` (button `Run judge` / `Retry failed judgments`, disabled with the reason while not terminal or while pending + running > 0, per-variant tiles from the aggregate `judge` block, polling every 2 s only while pending + running > 0 via `refetchInterval`), `export-menu.tsx` (links built with `exportUrl`, `download` attribute, aggregate and cases levels).
- Modify `frontend/src/lib/explorer.ts` or the existing helper if the chunk inspector already converts boxes (`frontend/src/app/chunks/[id]/chunk-inspector.tsx`): reuse it for `bbox_frac` to `PdfBox`; if it is inline there, extract it once into `lib/explorer.ts` and use it in both places (no copy; `lib/chat.ts:185 toBoxes` already converts the chat shape, so check whether it can be reused directly).
- Modify `frontend/src/app/overview/overview.tsx` and `frontend/src/lib/overview.ts`: a "Recent experiments" `<section aria-label="Recent experiments">` below Recent runs: up to 3 rows (name, status badge, `succeeded/planned`, failed, judged, headline values or "unavailable"), each linking to the results page; `EmptyState` with a link to `/experiments` when the list is empty. Data from `GET /evaluation/overview` through TanStack Query; nothing hardcoded.

Tests (write first):
- Vitest: `configDiff` (changed, added, removed keys, identical gives empty), blind label reveal mapping, `reviewPayload` (only changed fields sent).
- Playwright UI specs with route mocks, `frontend/e2e/ui/experiment-drilldown.spec.ts` and `experiment-overview.spec.ts` at 1440, 1024, 390: the drilldown shows answers, the answer diff markers (the `sr-only` "added"/"removed"), prompt diff, config diff with only changed keys, candidate hit flags, a citation opens the PDF region viewer (mock the file route with the existing fixture pattern or assert the viewer mounts with the cited page), a failed variant row shows code and message; review tab blind by default, `Reveal` shows real labels, saving a score sends only that field and the UI relabels it `human`; the judge button states (disabled reasons, polling stops when pending hits 0); the Overview section empty state and filled rows, no hardcoded values (assert the numbers come from the mock); no horizontal overflow.

Steps:
- [ ] Write Vitest and UI specs and see them fail.
- [ ] Implement components and lib additions.
- [ ] Lint, typecheck, vitest, UI projects.
- [ ] Compare against the SVG at 1440 and 390 and record the check.

Done when: AC10, AC12, AC13 (UI), AC15 (UI), AC17 hold in the mocked UI specs; lint and typecheck clean.

---

### Task 8: Documentation, Playwright stack spec and final verification

Vertical slice: docs, real-stack e2e, the verification run. Closes: DoD docs, Card Accept 1 to 3 end to end, AC16 and AC17 on the real stack.

Files:
- Create `docs/evaluation.md`: every formula of spec section 5 with rounding (no rounding in storage, display rounding documented), the missing-data table (reason strings), the worked example **identical to `backend/tests/fixtures/metrics_handcalc.json`** (a test or a script line checks the numbers in the doc appear in the fixture: `test_doc_examples_match_fixture` greps the doc for the fixture's `derivation` values), the judge: schema, prompt version, blinding, order, budget, what it does not see (images), limitations of LLM judging, human review semantics, repetition variability and the no-significance statement, abstention (structural vs judged), anchor coverage and the no-fall-through rule, the diagnostic baseline label and its limitation, ingestion cost estimate, export formats and the CSV injection rule, the routes with their 409/422 codes, and "Live run: Blocked (D11)".
- Modify `docs/decisions.md` ("T18: evaluation metrics"): the `view` parameter on the T17 results route, polling instead of SSE for the judge and why, judgments updated through status with a trigger instead of append-only rows, no coordinate conversion at metric time, structural abstention derived from `selected_sources`, no fall-through anchor rule, distinct source-id citation counting, candidates (not selected sources) for recall, no per-variant judge and no judge images, `IngestIn` `extra="forbid"`, `percentile` move, the fake provider judge branch and markers, the `chat.py` box extraction, the stack spec folder (`stack-comparison/`) vs the ticket's path.
- Modify `docs/limitations.md`: spec section 12 items, plus "the anchor-convention check on two real chunks of the paper was not run (no live run)", "judge cost unavailable without pricing", "metrics rows are recomputed lazily when `METRICS_VERSION` changes".
- Modify `docs/experiments.md` (one short pointer to `docs/evaluation.md` and the judge routes) and `docs/implementation-plan.md` contracts table only if a contract name changed (the `evaluation_results ... metrics computed only by T18` row stays).
- Create `frontend/e2e/stack-comparison/experiment-comparison.spec.ts` and add projects `stack-comparison`, `stack-comparison-tablet`, `stack-comparison-mobile` to `frontend/playwright.config.ts` (same shape as `stack-datasets*`, lines about 251-266). The spec follows `e2e/stack-experiments/experiments.spec.ts` for seeding (fake AI, `tiny.pdf`, the API helpers), runs a 2-variant experiment, then: opens Results, sorts the leaderboard by MRR, filters by modality, opens a question, reads the answer diff, prompt diff and config diff, toggles "Show data table", sees "unavailable" for a metric with no data, runs the fake judge and sees judged counts, reviews one judgment in the blind tab and reveals, exports Markdown and asserts the download text has the dataset hash and no `best|winner|significant`, at 1440 and 390 with no horizontal overflow. It needs `APP_ENV=test RAG_FAKE_AI=1`; no OpenAI call.

Steps:
- [ ] Write the stack spec and see it fail against the stack.
- [ ] Write the docs.
- [ ] Full verification in the worktree stack (own compose project, `API_PORT=8100 WEB_PORT=3200`, never `-p openrag`, never the owner's volumes): ruff check and format, `uv run pytest tests/unit -q`, `docker compose exec -T worker uv run pytest tests/integration -m integration -q`, `npm run lint && npm run typecheck && npx vitest run`, the UI projects (`desktop`, `tablet`, `mobile`), then the three `stack-comparison*` projects with `--workers=1`; the ticket's verification curls (`jq` on aggregate, drilldown, export, overview; the Markdown grep exits 1).
- [ ] Self-review against the spec's acceptance map (section 11): every row has a green test; record commands and results in the final notes; anything not run is reported as not run. Confirm with `git grep -inE "significan|winner" -- backend/app frontend/src docs/evaluation.md` that nothing outside tests and "no significance" disclaimers appears.

Done when: all of the above pass; docs updated; AGENTS.md section 7 is satisfied; the live judge run and the paper anchor check are reported Blocked, not simulated.

---

## Self-review against the ticket and the card

- Card words: retrieval quality (Recall@K, MRR), answer correctness and faithfulness (judge plus human), citation accuracy (validity, evidence accuracy), abstention (structural and judged), latency, tokens, cost (query, judge, ingestion separate): Tasks 2 to 4. Side-by-side comparison, aggregate, per-question drilldown, configuration differences, failure analysis (failure rate, failed rows with codes, judge failures, `not_run`): Tasks 3, 6, 7. Preserved prompt versions, scoring methodology and judge model: judgment columns and manifest block, Tasks 1, 4, 5. Deterministic vs LLM-judged: the `kind` field, separate abstention pairs, UI badges. Never fabricated: null with a reason, the empty-experiment regression, fixture numbers labelled hand derivations.
- Nothing added that was not asked: no significance tests, no win/loss counts, no judge images, no per-variant judge, no SSE for the judge, no stored exports (spec section 1 "deferred").
- Ticket ACs: 1-6 Tasks 2 and 3, 7-10 Task 4, 11-12 Tasks 3 and 7, 13 Task 5, 14 Tasks 1 and 5, 15 Tasks 5 and 7, 16-17 Tasks 6 to 8.
- Card Accept: 1 Tasks 2 and 3; 2 Task 4; 3 Tasks 5 to 8.
