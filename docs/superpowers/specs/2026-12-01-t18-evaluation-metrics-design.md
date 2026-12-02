# T18 design: Evaluation metrics, LLM judge and experiment comparison

Card (verbatim, source of truth): "Implement the evaluation metrics required by the specification. Support retrieval quality, answer correctness, faithfulness, citation accuracy, abstention behavior, latency, token consumption, and cost. Build side-by-side experiment comparison, aggregate metrics, per-question drill-down, configuration differences, and failure analysis. Preserve evaluation prompt versions, scoring methodology, and judge model information. Distinguish deterministic metrics from LLM-judged metrics. Never fabricate results or populate dashboards with simulated metrics presented as actual measurements."

Card Accept (binding): (1) Deterministic metrics (Recall@K, MRR, citation validity, evidence accuracy, abstention, p50/p95, tokens, cost, failure rate) match a hand-calculated fixture and missing data shows unavailable. (2) A fake-provider judge stores one blinded judgment per succeeded result with prompt version, model and usage, is idempotent, retries failures, and human reviews override it labelled human. (3) The results page has a sortable leaderboard, filters, per-question drilldown with answer, prompt and config diffs, accessible charts with data tables, and CSV, JSON and Markdown exports with hashes.

Ticket: `docs/tickets/T18-evaluation-metrics-comparison.md` (AC1..AC17). The "Cross-ticket contracts" table of `docs/implementation-plan.md` wins over the ticket. Format model: the T17 spec. Questions to the owner are opted out: every open choice is a "my call" with its reason.

## 1. What is built

1. **Deterministic metrics** (pure functions in `backend/app/evaluation/metrics.py`): evidence Recall@K and MRR through stable anchors, citation validity, evidence accuracy, structural abstention, p50/p95 latency, tokens, cost, failure rate, repetition variability. Per-result values are persisted (`evaluation_result_metrics`), aggregates are computed on request.
2. **LLM judge** (`backend/app/evaluation/judge.py`): one structured call per succeeded result with the experiment's single judge snapshot, blinded, bounded, idempotent, retryable. Stored in `evaluation_judgments`; human reviews are append-only rows in `evaluation_reviews` and win, labelled `human`.
3. **Reports** (`backend/app/evaluation/reports.py`): aggregate leaderboard, per-case grid, per-case drilldown, CSV/JSON/Markdown export, Overview summary.
4. **Routes**: `view` on the existing `GET /experiments/{id}/results`, `GET .../results/cases/{case_id}`, `POST /experiments/{id}/judge`, `POST /judgments/{id}/reviews`, `GET /experiments/{id}/export`, `GET /evaluation/overview`, `POST /knowledge-bases/{id}/diagnostic-baseline`.
5. **UI**: route `/experiments/[experimentId]/results` (tabs Leaderboard, Questions, Review), a link from the experiment page, an Overview card, export buttons.
6. **Docs**: `docs/evaluation.md` (every formula, missing-data table, judge limits, labelling), decisions, limitations.

### My calls on scope and shape

- my call: the T18 aggregate and per-case views extend the route T17 already owns, `GET /experiments/{id}/results`, through a `view` parameter (`rows` is the default and today's T17 behaviour, `aggregate`, `cases`) — why: spec section 20 and the ticket name this path, and T17's raw-row route and its Results tab are in use (`backend/app/api/experiments.py:72`, `frontend/src/lib/experiments.ts:167`); a default keeps them unchanged.
- my call: judge progress is polled, not streamed — why: `tail_events` ends the stream once the experiment is terminal (`backend/app/api/sse.py:8-40`) and the judge only runs on a terminal experiment, so a stream would close at once. The aggregate carries a `judge` block (`planned, succeeded, failed, pending, running, stopped_reason`) the page refetches every 2 s while `pending + running > 0`. `judge_progress` and `judge_finished` events are still appended with `append_event` for history, nothing consumes them live.
- my call: no per-variant judge, no judge on failed rows, no judge image input (`judge_include_images` is recorded, never honoured: the metric carries `limitation: "images_not_sent"` when the snapshot flag is on) — why: smallest design; the ticket allows showing the limitation.
- my call: Recharts and the shadcn `chart.tsx` are already in the repo (`recharts` 3.10.1, `frontend/src/components/ui/chart.tsx`, used by `vector-scatter.tsx`), so no new dependency. One horizontal bar chart per selected metric, plus a "Show data table" toggle.
- my call: no run of the live judge, no live baseline, no real-model measurement in this card; the live part is Blocked (D11) and the lead decides about one tiny final check.
- deferred: statistical tests (not claimed), pairwise per-case win/loss counts (the per-case grid shows both values side by side; counting wins would invite "best" wording), judge on images, a stored export history, SSE for judge progress, per-criterion aggregate (stored per judgment in `criteria_met`, shown in the drilldown only).

## 2. Research findings (read from the code on 2026-12-01)

### 2.1 Answers to the ticket's "Research first"

| Question | Finding |
|---|---|
| Does T15 persist a structured abstain flag? | Yes on chat, no on experiment rows. `Message.abstained = generated is None` (`backend/app/chat.py:482`); `generated` is None exactly when retrieval selected no source. The experiment row stores no flag: `execute_row` calls `generate_answer` only `if run.sources` and otherwise stores `ABSTAIN_TEXT` (`backend/app/experiments/run.py:~345-352`). The same fact is derivable and exact: `abstained = not selected_sources`. No T17 change is needed. The model saying "the evidence is insufficient" while sources exist is **not** flagged anywhere; only the judge can detect it. Decision: two metrics, never merged (section 5.4). |
| Chunk source-element bbox format and the T08 pixel-to-point helper | Chunks store `bboxes = [{element_id, page, bbox_pts}]` with `bbox_pts = [x0,y0,x1,y1]` in unrotated, CropBox-relative PDF points, top-left origin (`backend/app/ingestion/chunk.py:80-87`, `backend/app/models.py` `Chunk.bboxes`). The conversion helper is `bbox_pts(points, layout_w, layout_h, page_w, page_h)` (`backend/app/ingestion/elements.py:26`) and it runs at partition time. **Nothing is converted at metric time**: stored chunk boxes and T16 anchor boxes are already in the same space (`docs/evaluation-datasets.md:29`: points, unrotated page, origin top left). The ticket's "converted with T08's helper" is a no-op here. The paper check "against two real chunks" is a live-data step; this card has no live run, so the overlap rule is proven on constructed fixtures and the check is recorded as not run (limitations). |
| T16 anchor shape | `Anchor{document_sha256, page?, section?, element?{kind: figure|table|equation|text, label?}, bbox?{x0,y0,x1,y1}, quote?}` (`backend/app/evaluation/datasets.py:66-72`). The sha is the document checksum (`Document.checksum`, `backend/app/models.py:99`; the experiment plan compares anchors to `source_manifest[].checksum`, `backend/app/experiments/plan.py:210-213`). Chunk page comes from `Chunk.pages`; chunk section from `Chunk.section_path` (list); modalities from `Chunk.modalities`. |
| T17 result columns | `evaluation_results`: `status, attempt, attempts, question_sent, history_sent, rewritten_query, answer, candidates, selected_sources, citations, trace_ref, usage, retrieval_ms, generation_ms, total_ms, cost_usd (str|None), error_code, error_message` (`backend/app/models.py:1023-1062`). `candidates = [{rank, chunk_id, distance, dropped_reason, selected}]` (`backend/app/retrieval/search.py:441-453`, `context.py:101`); `selected_sources = [{source_id, chunk_id, filename, section_path, pages, distance}]` (`run.py:~357-367`); `citations = {"valid": {source_id: [spans]}, "invalid": [{source_id, code, marker_spans}]}` (`generate.py:31-48`); `usage = {answer, rewrite, llm_calls, query_embedding{tokens, estimated}}` where `answer`/`rewrite` are provider usage dicts (`input_tokens, output_tokens`) or null when no call was made. Snapshot ids sit on `experiment_variants` (`retrieval_snapshot_id, generation_snapshot_id, judge_snapshot_id`); the manifest holds hashes, prompt version ids and the judge block (`plan.py:~420-440`, `judge.executed` is frozen `false`). **Gap**: `selected_sources` has no evidence text; the judge must reload the chunk text (section 6.2). |
| T05 render, `eval_judge` | `render(version, variables)` fills `{{name}}` in one pass and appends the code-owned boundary (`backend/app/prompts.py:278-306`). Variables: `question, answer_criteria, candidate_answer, evidence_text, rubric` (`prompts.py:105-125`, `158-164`). Seed: system carries `{{rubric}}`, user carries the other four (`backend/app/evaluation/prompts.py`). The judge snapshot already stores the version id, hash, model id and effective `evaluation` config (rubric, `judge_include_images`, `concurrency`) (`plan.py:~422-432`). |
| `chat_model()` and fake provider | `chat_model(model, **params)` returns `FakeChatModel` under `RAG_FAKE_AI` (`backend/app/ai.py:125-130`). The fake answers any `tools` call with a hard-coded **search-text reply** (`ai.py:~99-112`), so a judge call under the fake would not produce `JudgeResult`. The fake must learn one more tool name (section 8). Fake ids start with `fake-` (`ai.py:17-18`). |
| T07 `launch_run` diagnostic, T10/T11 branches | All exist: `create_run(..., diagnostic=)` and `launch_run(**inputs)` (`backend/app/ingestion/pipeline.py:166-186`, `297-302`); `build_snapshot(diagnostic=)` folds it into `index_variant_key` (`backend/app/snapshots.py:128-132, 237`); T10 `skip_values` (`backend/app/ingestion/summarize.py:97-107`, `diagnostic_raw_text` / `diagnostic_no_text`); T11 sets `IndexVariant.diagnostic` (`backend/app/ingestion/index.py:542`) and chat refuses it (`backend/app/api/index_variants.py:175`). **Defect for AC14**: `IngestIn` has no `diagnostic` field and no `extra="forbid"` (`backend/app/api/runs.py:34-38`), so `diagnostic` in a normal run body is silently ignored, not 422. Smallest fix in the owner module: `model_config = ConfigDict(extra="forbid")` on `IngestIn` plus a regression test (check the frontend sends no extra keys). |
| Latest migration | `0014_experiments` (`backend/migrations/versions/0014_experiments.py:11`); T18 adds `0015_evaluation_metrics`. |
| Structured output on the pinned langchain-openai | Installed `langchain-openai` 1.8.5 (`backend/uv.lock:1267`; source read at `~/.cache/uv/archive-v0/pjx5cXJsRCFHULNq/langchain_openai/chat_models/base.py`). `with_structured_output(schema, method="json_schema", include_raw=True, strict=True)`: `json_schema` binds `response_format` (`base.py:2915-2937`); with `include_raw=True` the result is `{"raw": AIMessage, "parsed": Model|None, "parsing_error": Exception|None}`, built by `RunnablePassthrough.assign(parsed=..., parsing_error=None)` with a fallback that fills `parsing_error` (`base.py:2955-2963`); a refusal raises `OpenAIRefusalError` inside the parser and lands in `parsing_error` (`base.py:2555-2584`, `4538-4552`). Transport errors (HTTP, timeout) are not caught by that fallback and raise from `ainvoke`. Usage is `result["raw"].usage_metadata`. The same call shape already runs in production code: `backend/app/ingestion/summarize.py:551` (call), `:255-262` (error handling), `:266-282` (usage and cost). Strict mode needs every field required and no defaults; `Literal[0,1,2]` becomes an enum. The plan checks the generated schema offline (no network) in a unit test. |
| Recharts and shadcn chart | Installed: `recharts` 3.10.1 (`frontend/package.json:29`), `ui/chart.tsx` exports `ChartContainer`, `ChartTooltip`. In 3.10.1 `accessibilityLayer` is `true` by default for Cartesian charts (`node_modules/recharts/es6/chart/CartesianChart.js:24`); `vector-scatter.tsx:57-59` already wraps the chart in `role="img"` with an `aria-label` and passes `accessibilityLayer`. The research note's "unverified" is resolved for the installed version. Keyboard behaviour of the layer is not relied upon: the data table is the accessible equivalent. |
| Frontend pieces to reuse | `DiffView` + `diffRows` (`frontend/src/components/diff-view.tsx`, `frontend/src/lib/prompts.ts:97-138`) for answer and prompt text diffs; `Markdown` (`components/markdown.tsx`, sanitised) for answers and rationales; `EvidenceView`/`DocumentPreview`/`PdfEvidenceViewer` for the cited page and region (`components/evidence-view.tsx`, `pdf-evidence-viewer.tsx`; boxes are page fractions `PdfBox{id,page,frac}`); `JsonViewer` for config diffs input; `MetricCard`, `StatusBadge`, `PageHeader`, `Pager`, `ConfirmDialog`, `EmptyState`, `ErrorState`, `StatusAnnouncer`, `Tabs`, `SplitPane`. T17 pages: `frontend/src/app/experiments/[experimentId]/{page,results-tab,result-detail,manifest-tab}.tsx` (the page has tabs Progress, Results, Manifest, `page.tsx:88-103`). Overview: `frontend/src/app/overview/overview.tsx` (sections as `<section aria-label>` blocks), `frontend/src/lib/overview.ts`. Nav: `Experiments` is already enabled (`frontend/src/lib/nav.ts:35`); the results page is a route under it, **no nav change**. |

### 2.2 Reused as is

`percentile` (nearest rank, `ceil(q*n)`, 1-based; `backend/app/api/overview.py:40-45`), moved to `metrics.py` and imported by `overview.py` (single definition). `write_with_retry`, `ApiError`, `canonical_hash`, `append_event` (`backend/app/events.py`), `estimate_cost` (`pipeline_config.py:505`, None when unpriced), `is_transient`, `backoff_delay`, `failure_values` (`summarize.py`, `pipeline.py:392`), `resolve_chunks` (`backend/app/retrieval/search.py:260`), `wrap_evidence`/`EvidenceItem` (`backend/app/retrieval/context.py:23-80`), `spend` (`backend/app/experiments/read.py:45`), the Celery pattern of `app.run_experiment` (`backend/app/worker.py:~78`, `experiments/run.py:609`), `launch_run`, `experiment_detail`.

### 2.3 Facts that change the ticket

1. Route collision on `/experiments/{id}/results` (section 1, first call).
2. No stored abstain flag on result rows; structural abstention is derived, model-declined abstention is judge-only.
3. No coordinate conversion at metric time.
4. `selected_sources` lacks evidence text; the judge reloads chunks, so a purged chunk makes the judgment `failed(evidence_unavailable)`, never scored.
5. The fake provider cannot answer a judge call today.
6. `IngestIn` ignores unknown keys, so AC14's 422 needs `extra="forbid"` in the owner module.
7. The manifest is frozen with `judge.executed=false`; judge state lives only in `evaluation_judgments`.
8. Ingestion cost: `IndexVariant.usage.cost` (estimated embedding cost, str|None, `ingestion/index.py:569-575`) and `SearchRepresentationRow.cost` (float|None, `cache_hit` flag, `models.py:527-530`) exist; both are used (section 5.5).

## 3. Data model (migration `0015_evaluation_metrics`, no batch mode, `op.f` names)

`evaluation_result_metrics` — derived, one row per succeeded result:
`result_id` PK/FK `evaluation_results.id` (RESTRICT), `metrics_version` String, `anchors_total` int, `covered_at` JSON `{"1": n, "3": n, ...}` (anchors covered by candidates ranked 1..K, count not ratio, so the aggregate divides exactly), `reciprocal_rank` Float NULL, `anchor_hits` JSON `[{anchor_index, rank, chunk_id, match_basis}]`, `candidate_hits` JSON `[{rank, chunk_id, covers: [anchor_index]}]` (drives the drilldown flags), `citations_total, citations_valid, citations_on_anchor` int, `abstained` bool (structural), `unavailable_reason` String NULL (`chunk_unavailable`), `computed_at`. Rows are recomputed only when `metrics_version` differs (constant `"1"` in `metrics.py`). Why persist: a later chunk purge must not change history (ticket).

`evaluation_judgments`: `id, result_id FK, judge_snapshot_id FK, prompt_version_id, requested_model, returned_model NULL, status` (`pending|running|succeeded|failed`, CHECK), `attempt` int, `attempts` JSON (one entry per attempt: status, error_code), `output` JSON NULL (`{"parsed": {...}, "raw_text": str|null}`), `usage` JSON NULL, `cost_usd` String NULL, `latency_ms` NULL, `error_code, error_message` NULL, `created_at, finished_at`; `UNIQUE(result_id, judge_snapshot_id)`; trigger `evaluation_judgments_succeeded_immutable` aborts UPDATE and DELETE when `OLD.status = 'succeeded'` (error text contains `immutable`). my call: a judgment row moves `pending -> running -> succeeded|failed` and a failed one is reset to `pending` on retry, instead of "never updated" in the ticket — why: the ticket also demands retry under `UNIQUE(result_id, judge_snapshot_id)`; a separate row per attempt would break the unique key. The guarantee that matters (a stored judgment output never changes) is the trigger.

`evaluation_reviews`: `id, judgment_id FK (RESTRICT), correctness` NULL (CHECK 0..2), `faithfulness` NULL (CHECK 0..2), `note` String, `created_at`; triggers abort UPDATE and DELETE. Index on `judgment_id`.

Models next to the T17 ones in `backend/app/models.py`; settings: `evidence_min_bbox_overlap: float = 0.5` (env `EVIDENCE_MIN_BBOX_OVERLAP`, `ge=0, le=1`, in `.env.example`). `LOW_N = 20` and `KS = (1, 3, 5)` are code constants in `metrics.py` (not tunables: the ticket fixes them). No change to `Experiment` or its triggers.

## 4. Routes

| Route | Behaviour |
|---|---|
| `GET /experiments/{id}/results` | `view=rows` (default, unchanged T17). `view=aggregate`: ensures metrics rows (one short `write_with_retry` transaction, idempotent), then `{experiment_id, dataset_version_id, dataset_hash, filters, methodology{metrics_version, evidence_min_bbox_overlap, low_n, ks, k_primary}, judge{...}, variants[...]}` as in the ticket. `view=cases`: paged per-case grid `{items:[{case_id, position, question, modality, category, answerable, cells:[{variant_id, repetitions_succeeded, recall_at_k, reciprocal_rank, correctness, faithfulness, abstained, failed}]}], total}`. Filters: `modality, category, answerable, question_id, variant_id`; `sort=<metric key>&order=asc|desc` (aggregate; nulls last); `page, page_size` (cases). 404 unknown experiment, 422 unknown sort key or filter value. |
| `GET /experiments/{id}/results/cases/{case_id}` | One case, all variants and repetitions: question, expected answer, criteria, anchors, per variant `{variant_id, label, blind_label, repetitions:[{repetition, status, answer, candidates (with `hit` flags and `match_basis`), citations (valid or invalid, with chunk, document id, pages, `bbox_frac`), judgment (output, status, prompt_version_id, model, usage, effective scores with `source: judge|human`, reviews[]), metrics, snapshot ids, prompt hashes, error}]}`. |
| `POST /experiments/{id}/judge` | 409 `experiment_not_terminal` unless the status is one of `completed, completed_with_failures, cancelled, budget_stopped, failed`; 409 `no_results` when no succeeded row exists. In one write: insert `pending` judgments for succeeded results without one (`on_conflict_do_nothing(result_id, judge_snapshot_id)`), reset `failed` to `pending`; if nothing is pending answer 200 `{pending: 0}`, else enqueue `app.run_judge` and answer 202 with the judge block. Same Celery queue as `app.run_experiment`. |
| `POST /judgments/{id}/reviews` | Body `{correctness?: 0..2, faithfulness?: 0..2, note: str <= 2000}`, at least one score or a non-empty note; 409 unless the judgment is `succeeded`; 201 with the review and the effective scores. |
| `GET /experiments/{id}/export?format=csv|json|markdown&level=aggregate|cases` | Attachment, generated on request. |
| `GET /evaluation/overview` | Latest 3 experiments `{id, name, status, planned, succeeded, failed, not_run, judged, headline{recall_at_k, mrr, correctness}}` with nullable headline values (the best-populated variant is never chosen: headline is per experiment only when it has exactly one variant, otherwise `null` with reason `multiple_variants`); `[]` when none. my call — why: any "best variant" headline is a ranking claim. |
| `POST /knowledge-bases/{id}/diagnostic-baseline` | Body `{document_version_ids: [..], config_version_id}`; one `launch_run(..., diagnostic="raw_text_only", idempotency_key="diagnostic:{kb}:{dv}:{config}")` per version; 202 `{runs:[{run_id, created}]}`; 404 for a version outside the KB. |

## 5. Metric formulas (documented in `docs/evaluation.md` with worked examples; the examples are the fixture)

Population: result rows with `status = succeeded` after the filters unless stated. `K_primary` is the retrieval snapshot's `top_k`; reported K are `{1,3,5}` not larger than it, plus `K_primary`. Rows of an experiment may differ in `top_k` per variant; K are per variant.

### 5.1 Metric object

`{value: float|null, n, denominator, kind: "deterministic"|"judge"|"human", unavailable_reason: str|null, low_n?: true, partial?: true}`. Denominator 0 gives `value=null, reason="no_applicable_cases"`. A metric that cannot be computed for another reason gives its own reason (`chunk_unavailable`, `usage_missing`, `rows_missing_cost`, `judge_not_run`). No value is ever zero-filled; no constant is returned when the database has no results (the regression test).

### 5.2 Anchor coverage (pure, `anchor_cover(anchor, chunk, min_overlap) -> basis|None`)

A chunk covers an anchor when `document_sha256` equals the chunk document checksum and the anchor `page` is in `chunk.pages` (anchor without `page`: any page), then the first applicable rule decides and its name is `match_basis`: `bbox` (anchor has a bbox: intersection area with any chunk box on that page divided by the anchor box area `>= min_overlap`; touching edges are area 0, so they do not count), else `section` (the case-folded, whitespace-collapsed anchor section equals or is a path prefix of the chunk `section_path` joined with ` > `), else `element` (the anchor `element.kind` is in the chunk modalities), else `page`. A failing rule does not fall through to a weaker one: an anchor with a bbox that does not overlap enough is not covered even if the page matches. my call — why: falling through would count a wrong region as a hit and inflate Recall; the ticket reads "then: if ... else if ..." as a choice of rule, not a cascade of fallbacks.

### 5.3 Retrieval and citation metrics

- Candidates used: all candidates of the row ranked by `rank`, including ones the budget later dropped (retrieval quality, not selection). my call — why: Recall@K is a property of the ranked list; `dropped_reason` is shown in the drilldown. Fewer than K candidates: all used and `candidates_lt_k` noted on the row.
- Recall@K (answerable): per case `|anchors covered by ranks 1..K| / |anchors|`, mean over cases. MRR (answerable): `1/rank` of the first candidate covering at least one anchor, 0 when none (a real zero: the list was searched). A case with zero anchors cannot be answerable (T16 rejects it) and is skipped.
- Citation validity: `valid / total` pooled over distinct cited source ids of all succeeded rows (`total = len(valid) + len(invalid)`). Evidence accuracy: among answerable rows, valid citations whose chunk covers at least one expected anchor, over valid citations. A row with no citation adds nothing to either side. my call: distinct source ids, not markers — why: a repeated `[S1]` is one citation, and it is what T15 stores.
- Chunk unavailable: if any chunk of a row's candidates is gone, the row's coverage fields are null and `unavailable_reason = chunk_unavailable`; the row leaves the Recall, MRR and evidence-accuracy populations and is counted in `n_unavailable`. History stays because computed rows are persisted.

### 5.4 Abstention (two metrics, never added together)

- Structural (deterministic): `abstained = not selected_sources`. Correct-abstention rate = abstained / unanswerable rows; false-abstention rate = abstained / answerable rows.
- Judged (`kind: judge`): the judge's `abstained` flag, same two rates, shown beside the structural pair. It is the only signal for a model that declines while evidence was supplied.

### 5.5 Latency, tokens, cost, failure rate

- p50/p95 over `total_ms` of succeeded rows, nearest rank via the shared `percentile`; `low_n` when `n < 20`.
- Tokens: sum and mean per succeeded row of prompt (answer + rewrite input) and completion (answer + rewrite output) tokens; a row whose `llm_calls > 0` but whose usage is missing makes the metric unavailable for the variant (`usage_missing`), a row with no call counts 0 (nothing was sent). Embedding tokens are reported separately, `estimated: true`.
- Cost: query cost = sum of `cost_usd` of succeeded rows, unavailable with `rows_missing_cost` when any row has none. Judge cost = sum of succeeded judgments' `cost_usd`, same rule. Ingestion cost = for the index variant's member runs (`index_variant_documents.run_id`): `IndexVariant.usage.cost` (estimated embedding cost) plus the sum of `SearchRepresentationRow.cost` of `ai_search_text` rows with `cache_hit = false`; unavailable if either part is missing; always `estimated: true`; its own field, never added to query cost. my call: cache hits excluded — why: they were paid by another run and would count twice.
- Failure rate = `failed / (succeeded + failed)`; `pending` and `cancelled` are `not_run`. Judge-failed rows are reported as `judge_failed`, not as failures of the answer.

### 5.6 Repetitions

Per-repetition value, then the variant value is the mean over the repetitions that have a value, with `min`, `max`, sample std (n-1) when at least 2 repetitions have a value, otherwise `variability: "unavailable"`. Applied to ratios, MRR, latency percentiles and judge scores. Tokens and cost are totals over all rows of the variant (plus a per-row mean for tokens), no variability. Denominators of pooled ratios (failure, citation validity) are summed over repetitions in the displayed `denominator`. No p-value, no "significant", no "best", no "winner" anywhere (UI, export, docs); a test greps the exports and the built page strings.

### 5.7 Judge scores

Effective score per judgment and field: the latest review that has a non-null value for that field wins and is labelled `human`; otherwise the judge value, labelled `judge`. Aggregates: correctness and faithfulness = mean of `score/2` in [0,1] and share of score 2, over judged succeeded rows after filters; `kind: "judge"` with `human_overridden: k` of `n`, `"human"` when every row of the metric is overridden. `partial: true` while some succeeded rows are not yet judged; `judge_not_run` when none is. Faithfulness note: evidence text and table HTML only; images are not sent (`limitation`).

## 6. Judge

### 6.1 Output schema

`JudgeResult` (Pydantic, strict-compatible: all required, no defaults): `criteria_met: list[bool]`, `correctness: Literal[0,1,2]`, `faithfulness: Literal[0,1,2]`, `unsupported_claims: list[str]`, `abstained: bool`, `rationale: str`. Post-parse check: `len(criteria_met) == len(answer_criteria)` else the judgment fails with `invalid_output` (and the parsed value is stored in `output` for inspection).

### 6.2 One judgment (`judge_one`)

1. Read inputs in one short transaction: result row, case, judge snapshot, evidence chunks via `resolve_chunks(kb_id, index_variant_id, chunk_ids)` for the `selected_sources` chunk ids (kb and index variant from the manifest variant), source ids from `selected_sources` order. A source whose chunk is gone fails the judgment with `evidence_unavailable`.
2. Build evidence text with `wrap_evidence(EvidenceItem(...))` for each source (same escaping as the answer prompt; no label, config hash or model name inside the wrapper: filename, pages, section only), render the stored `eval_judge` version with `render(...)` using `{question, answer_criteria (numbered lines), candidate_answer, evidence_text, rubric}`; the candidate answer is escaped by the same untrusted-variable rule T05 applies. No variant label, hash or model enters the messages (AC8).
3. `chat_model(judge_model, timeout=..., max_retries=..., **applied_params).with_structured_output(JudgeResult, method="json_schema", include_raw=True, strict=True)`; timeout and `max_retries` come from the snapshot's effective `generation` group (my call: the evaluation group has neither; verify the key at implementation, the judge snapshot is built from a full config version).
4. Loop with `is_transient` and `backoff_delay` for transport errors only. `parsing_error` or a refusal, or a length mismatch, is a failed judgment with its code (`refusal`, `invalid_output`); no retry inside the call, a user retry goes through `POST /judge`.
5. One guarded write: `UPDATE ... WHERE id = :id AND status = 'running' AND attempt = :attempt`, storing output, usage (`input_tokens, output_tokens, total_tokens`), `returned_model` from `raw.response_metadata["model_name"]`, `latency_ms`, `cost_usd` via `estimate_cost(snapshot pricing, model, in, out)` (None, never 0, when unpriced), then a `judge_progress` event. No transaction is open during the model call (AGENTS section 3).

### 6.3 Task loop (`app.run_judge`, one task per call to `POST /judge`)

Claim: `running -> pending` for rows left by a crashed delivery, then claim `pending -> running` row by row with `attempt + 1` (guarded `UPDATE ... RETURNING`). Order: the pending judgment ids sorted by `sha256(experiment_id | result_id)` — a deterministic shuffle seeded by the experiment id, so variants are interleaved (AC8). Concurrency: `asyncio.Semaphore(evaluation.concurrency)` from the judge snapshot. Before each claim the budget check: remaining LLM calls = `experiment.max_llm_calls - answer-side llm_calls (spend()) - judge calls so far`, and when `cost_ceiling_usd` is set, `ceiling - query cost - judge cost so far` must stay positive; unknown cost under a ceiling stops with `cost_unknown` (the T17 rule, `run.py:268-280`). A stop leaves the rest `pending`, appends `judge_finished {stopped_reason}` and the page shows it. Task-level error handling copies `run_experiment_task`. Duplicate tasks are safe through the guarded claim and write; at worst a call is wasted (documented, same as T17).

## 7. Blinding

- Judge: section 6.2 step 2 and 6.3 order; the fake-provider test captures every message and asserts none contains a variant label, snapshot or config hash, or a model id.
- Human review: `blind_label = "Variant " + letter`, letters assigned by sorting variants on `sha256(experiment_id|variant_id)`; the Review tab shows blind labels with a "Reveal" toggle (client state, not persisted); the leaderboard shows real labels and config hashes. The API returns both labels (blinding of the reviewer is a UI convention, stated in the docs, not an access control).

## 8. Owner-module changes (each with its own test)

1. `backend/app/ai.py`: `FakeChatModel._generate` returns a deterministic `JudgeResult` reply when the bound tool name is `JudgeResult`: `criteria_met` has as many entries as numbered lines between `Criteria:` and `Candidate answer:` in the user text, scores from `sha256(text)` modulo 3, `abstained = False`. Markers (same style as `FAIL_ONCE_MARKER`): `[fake-judge-invalid]` (wrong `criteria_met` length), `[fake-judge-refuse]` (reply without a tool call, so `parsing_error` is set), `[fake-judge-fail-once]` (a stored-failure-then-success pair keyed by digest). Search-text branch unchanged.
2. `backend/app/api/overview.py` / `metrics.py`: `percentile` lives in `metrics.py`; `overview.py` imports it.
3. `backend/app/api/runs.py`: `IngestIn` gets `extra="forbid"` (AC14).
4. `backend/app/api/experiments.py`: the `view` parameter on the results route; the T17 default is untouched.

## 9. UI (follows `docs/mockups/pipeline-original.svg` and spec section 19)

Tokens: canvas `#101722`, panel `#182231`, card `#1d2939`, raised `#222f40`, border `#344153`, text `#f1f5f9`/`#a3b3c7`/`#8193a8`, accent `#38bdf8`, success `#6ee7b7`, warning `#fbbf24`, error `#f87171` (spec section 19).

SVG elements to match (viewBox 760 x 435; mapped to tokens, not copied as pixels):

| Part | SVG element | Fill / stroke / marks |
|---|---|---|
| Page title | `text` 20 bold `#f1f5f9`, subtitle 11 `#a3b3c7`, breadcrumb 10 `#8193a8` ("Experiments / name / Results") | `PageHeader` |
| Judge or experiment status pill | `rect` 98x24 rx5 `#173e36`, `text` 10 `#6ee7b7` "● Processing" | judge running; other states reuse the geometry with the existing `StatusBadge` colours |
| Headline metric cards | `rect` 134x57 rx6 `#1d2939` stroke `#344153`; label 10 `#9aaec2`; value 21 bold `#f1f5f9`; 10 px gaps | Variants, Cases, Judged, Failed rows, Query cost; a value that is null prints the word "unavailable" at the label size, never `0` |
| Panels | `rect` rx6 `#182231` stroke `#344153`; title 12 bold `#e2e8f0` | leaderboard panel, chart panel, comparison panel, review panel |
| Table rows | `rect` 250x25 rx3 `#222f40`; first column key `text` 9 `#7dd3fc`; values `text` 9 `#cbd5e1` | leaderboard rows, per-case grid rows, citation rows |
| Variant tiles | `rect` 88x48 rx5; done `#163c33` stroke `#347b64` mark "✓" `#6ee7b7`; running `#173a53` stroke `#38bdf8` mark "◉" `#7dd3fc`; waiting `#202b3a` stroke `#344153` mark "○" `#64748b`; label 10 `#dbe5ef` | judge progress per variant (all judged / judging / not judged) and the hit flag on candidates ("✓" covered, "○" not) |
| Detail wells | `rect` rx4 `#101722`; mono 10; keys `#86efac`; punctuation `#cbd5e1` | judge `output` JSON, config diff JSON (`JsonViewer`) |
| Kind marker | none in the SVG: three text badges "deterministic", "judge", "human" built from the pill geometry (rx5) with `#202b3a` fill, `#344153` border and the label text in `#dbe5ef` (colour is never the only differentiator) | next to every metric header |

Charts: bars use `#38bdf8` (accent) for the sort metric; per-variant differentiation is by label on the axis and a direct value label, not by colour; unavailable variants have no bar and are listed in the text alternative ("X: unavailable (no_applicable_cases)").

Screens (route `/experiments/[experimentId]/results`, reached from a "Results and comparison" link on the experiment page that shows when the status is terminal; the existing raw Results tab stays):
- Header: name, status pill, actions `Run judge` (disabled with the reason while not terminal, disabled while pending > 0 and running; label `Retry failed judgments` when failed exist), export menu (CSV, JSON, Markdown; aggregate or cases). A fake-provider banner when any model id starts with `fake` (same text as in exports).
- Filter bar (shared by the tabs, URL query state): modality, category, answerable, question, variant.
- Tab **Leaderboard**: cards row, a table `Variant | Label | n | Recall@K | MRR | Citation validity | Evidence acc. | Correct abstention | False abstention | p50 | p95 | Tokens | Query cost | Judge cost | Ingestion cost | Failure rate | Correctness | Faithfulness`, headers are `button`s with `aria-sort`, sortable by keyboard, each cell shows the value plus `n/denominator` in muted text and `unavailable` with a `title` reason; repetition range as `min–max` when available; a "DIAGNOSTIC: raw-text baseline" badge on flagged variants; kind markers in the header; config hash chips (`ingestion, retrieval, generation, judge`, first 8 chars, full on hover). Beneath: the chart panel (metric select, bar chart, "Show data table" toggle, `role="img"` with `aria-label` and a `<details>`-style description) and the methodology footer (`metrics_version`, `EVIDENCE_MIN_BBOX_OVERLAP`, `low_n`, K list).
- Tab **Questions**: the per-case grid (rows = questions, one column group per variant: recall, correctness, abstained, failed), pager, row opens the drilldown (right split pane >= 1280, drawer below). Drilldown: question, expected answer and criteria, anchors; for each selected variant pair (two selects, default first and second) side-by-side columns with the answer, `DiffView` of the answers, a prompt diff (answer prompt text from `GET /prompt-versions/{id}`) and a config diff (`GET /snapshots/{id}` canonical `config.effective`, diffed key by key, changed keys only), ranked candidates with hit flag and `match_basis`, citations (valid/invalid, a click opens `EvidenceView` at the cited page with the chunk boxes), judgment (rationale, unsupported claims, criteria met, effective scores with `judge`/`human` label, prompt version id, model, usage), error code and message for failed rows, and an attempts line.
- Tab **Review**: blind labels by default, `Reveal` toggle, one judgment at a time (next/previous), the judge output beside two 0..2 radio groups and a note; saving posts a review; the list shows who/what labelled each score.
- States: skeleton while loading, empty ("No finished experiment yet", link to Experiments) , error with correlation id and retry (`ErrorState`), processing (judge counts), announcements through `StatusAnnouncer`.
- Overview: a "Recent experiments" section with up to 3 rows (name, status, planned/succeeded/failed, judged, headline values or "unavailable"), links to the results page, empty state with a link to Experiments.
- Responsive: >= 1280 split panes; 768-1279 drawer; < 768 stacked, tables scroll inside their containers, no page overflow (AC17 at 1440, 1024, 390). Reduced motion respected (no chart animation: `isAnimationActive={false}`).

## 10. Test plan (AGENTS section 6)

- Unit, no network, `backend/tests/unit/test_metrics.py` against `backend/tests/fixtures/metrics_handcalc.json` (the worked example of `docs/evaluation.md`, expected values derived by hand and written in the file's `derivation` fields): AC1, AC3, AC4, AC5, AC6; `anchor_cover` rules (AC2: 40% vs 60% overlap, touching boxes, section-only, element-only, page-only, no fall-through); nearest rank at n=1, 2, 20; every missing-data branch; `JudgeResult` validation (length mismatch, out of range); blind label determinism; CSV injection prefix; `JudgeResult` strict schema generation offline.
- Integration (real Redis and Chroma, file-backed SQLite, fake AI; run in the worker): metrics rows persisted and recomputed idempotently, aggregate equals an independent in-test recomputation for 2 variants x 2 repetitions, filters, sort, chunk-deleted case, judge run (one judgment per succeeded row, rerun creates none, invalid and refuse markers store `failed` and succeed on retry, captured inputs contain no label/hash/model and follow the seeded order, budget stop leaves pending), review override and the single-field override, 409 on a non-terminal experiment, export contents and the fake banner, overview empty and filled, diagnostic route (flag set, absent from chat selection, 422 for `diagnostic` in a normal ingest body), migration upgrade/downgrade/re-upgrade with triggers probed, "no fabricated metrics" (empty experiment returns all-unavailable; a grep test over `app/evaluation/` for float literals returned as values).
- Frontend: Vitest for the pure client logic (sort, blind labels, config diff, unavailable formatting, chart alt text); Playwright `frontend/e2e/stack-comparison/experiment-comparison.spec.ts` on the real stack with fake AI at 1440 and 390 (the repo's stack projects live in `stack-<name>/` folders, the same call T17 made).
- No `live` test is added; there is no paid call anywhere in this card.

## 11. Acceptance map

| Criterion | Where it is proven |
|---|---|
| Card 1, AC1, AC3, AC5, AC6 | `test_metrics.py` + fixture; integration aggregate recomputation |
| AC2 | `test_anchor_cover` |
| AC4 | unit + `test_results_filters` + Playwright "unavailable" |
| Card 2, AC7-AC10 | `test_judge.py` (integration) + unit validation |
| AC11, AC12 | `test_results_api.py`, Playwright drilldown |
| AC13 | `test_export.py` (hashes, banner, no "best|winner|significant" grep) |
| AC14 | `test_diagnostic_baseline.py` |
| AC15 | `test_overview_evaluation.py`, Playwright on a fresh stack step |
| AC16, AC17, Card 3 | Playwright (data table toggle, `aria-sort`, overflow at 1440/1024/390) |

## 12. Risks and limitations to record

- A judge is a model: scores are subjective, not reproducible across models or runs; the judge may share biases with the answer model. Never merged with deterministic metrics.
- Structural abstention misses a model that declines with evidence in hand (judge-only).
- A purged chunk makes judging that row impossible (`evidence_unavailable`) and removes its row from recall, with the persisted metrics row kept for the earlier computation.
- Judge images are not sent; faithfulness of image-only evidence is not assessed.
- Ingestion cost is an estimate (embedding tokens are tiktoken estimates); carry-forward members are attributed to the variant that holds them.
- Percentiles averaged across repetitions are a summary of a small sample; `low_n` is flagged.
- Duplicate concurrent judge tasks can waste one call per row (guarded writes keep the data right).
- The paper-based anchor convention check, the live judge run and any measured number are Blocked (D11); nothing measured is written in the repo by this card.
- Diagnostic baseline: image-only chunks are unsearchable in that variant by construction.
