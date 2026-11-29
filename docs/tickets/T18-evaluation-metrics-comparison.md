# T18 — Evaluation metrics and experiment comparison

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T17 (experiments and raw results), transitively T16 (anchors), T14/T15 (candidates, citations)

## Objective
Turn the raw per-case outputs of an experiment into trustworthy numbers: deterministic evidence and operational metrics, an LLM judge with human review for subjective quality, a documented missing-data policy, and the dashboard (leaderboard, side-by-side comparison, drilldown, charts, exports) that lets a reviewer see exactly which configuration won on which questions and why. All numbers come from persisted results. Unavailable data shows as "unavailable", never zero.

## Context
- Spec §18: metrics list (evidence Recall@K via stable anchors, MRR, citation validity and evidence accuracy, rubric correctness, faithfulness, abstention, p50/p95 latency, tokens, cost, failure rate), formula and missing-data definitions, deterministic vs judge separation, fixed judge prompt/model/rubric across variants, blinded labels, stored judge output, human review, sample sizes, variability across repetitions, no unsupported significance claims, ingestion cost separate from query cost, optional raw-text diagnostic baseline explicitly labelled.
- Spec §18 step 7 and required UI: leaderboard sortable by metrics, side-by-side comparison filtered by modality and question, prompt/config diff, trace and citation drilldown, export CSV/JSON and Markdown report with config hashes. §19 Experiments/Evaluations layout, accessible charts with text alternatives. §20 routes `GET /experiments/{id}/results` and `/export`; mandatory tests "evaluation metrics match hand-calculated fixtures", "no fabricated metrics". §5 Overview experiment summaries. §10 metrics and baseline comparison with actual results only.

## Scope
- `backend/app/evaluation/metrics.py` (pure functions), `judge.py` (judge call, prompt rendering via T05 resolver), `reports.py` (aggregate, export), API routes below, migration for `evaluation_result_metrics`, `evaluation_judgments`, `evaluation_reviews`.
- `docs/evaluation.md`: every formula, rounding, missing-data policy, judge limitations, repetition variability, baseline labelling.
- Frontend: results page `/experiments/[id]/results` (leaderboard, comparison, drilldown, charts, human review), Overview experiment summary card, export buttons.
- Raw-text diagnostic baseline action (tightly constrained, below).

## Out of scope
- Running cases and persisting raw outputs, budgets for answer generation, SSE base, cancel/retry (T17). Dataset editing (T16). Prompt/config storage and selection (T05, T06); this ticket only selects the existing `eval_judge` prompt version.
- Chunk provenance extraction and coordinate conversion (T08/T09; this ticket consumes stored bboxes). PDF viewer component (T12 `PdfEvidenceViewer`; reused).
- README results section and measured-results publication (T20); the live smoke run (T19).
- Statistical significance testing (explicitly not claimed). Hybrid search, reranking (spec §13).

## Dependencies
T17 (results, manifest, snapshots, `experiment_events`), T16 (anchors, rubric, criteria), T14/T15 (candidate and citation shapes), T09/T08 (chunk `pages`, `section`, `source_elements` with bboxes), T05 (`eval_judge` prompt versions), T06 (pricing, judge config), T12 (Overview shell). Deterministic metrics need no key. Judge execution and the baseline's embeddings need `OPENAI_API_KEY`: without it those parts go to Blocked: waits on owner to add the key to `.env` (D11), and tests use the fake provider only.

## Technical implementation guidance

### Libraries & native APIs
- Backend: stdlib `math`, `statistics`; SQLAlchemy; Pydantic. Judge: `ChatOpenAI(model=..., timeout=..., max_retries=...)` then `.with_structured_output(JudgeResult, method="json_schema", include_raw=True, strict=True)`; usage from `result["raw"].usage_metadata`; refusals/`parsing_error` stored as judge failures (research §3). Strict mode: all fields required, optionals as `T | None`, no defaults.
- Frontend: Recharts 3 through shadcn `chart` with `accessibilityLayer`, `diff` for answer/prompt/config diffs, T12's `PdfEvidenceViewer`, T15's sanitized Markdown renderer, TanStack Query.

### Constraints
- Metric functions are pure (rows in, numbers out), unit-testable without a database. No per-metric classes or registries.
- Deterministic metrics are never mixed with judge scores in one number; every metric object carries `kind: "deterministic"|"judge"|"human"`.
- Judge settings (prompt version, model, parameters, rubric) are taken from the experiment's single judge snapshot; there is no per-variant judge.
- Metrics are derived data: compute from persisted raw rows; persist per-result deterministic values with a `metrics_version` so a later purge of chunks does not erase history.

### Data contracts
Formulas (document each in `docs/evaluation.md` with a worked example). Population = result rows with `status=succeeded` unless stated. K defaults to the retrieval snapshot's `top_k`; also report K in {1,3,5} not larger than it.
- Anchor coverage of a candidate chunk (persisted per hit as `match_basis`): same `document_sha256`, `page` in chunk `pages`, then: if the anchor has `bbox`, the intersection area of the anchor bbox with any chunk source-element bbox on that page, divided by the anchor bbox area, is ≥ `EVIDENCE_MIN_BBOX_OVERLAP` (default 0.5); else if the anchor has `section`, the normalised (case-folded, whitespace-collapsed) anchor section equals or is a prefix of the chunk section path; else if the anchor has `element.kind`, the chunk modalities include it; else page match only. Bboxes are in PDF points, top-left origin; stored chunk coordinates are converted with T08's helper.
- Recall@K (answerable cases) = |anchors covered by candidates ranked 1..K| / |anchors|, then mean over cases. MRR (answerable) = mean of 1/rank of the first candidate that covers ≥1 anchor, 0 if none in the candidate list. Candidates fewer than K: use all, noted.
- Citation validity = valid citations / total citations (micro, pooled); a citation is valid when T15 resolved its source id to an evidence item actually supplied. Evidence accuracy = valid citations whose chunk covers ≥1 expected anchor / valid citations (answerable cases only). Case without citations contributes to neither numerator nor denominator.
- Abstention: unanswerable cases: correct-abstention rate = abstained / unanswerable; answerable cases: false-abstention rate = abstained / answerable. The `abstained` flag comes from T15's structured field if one exists; otherwise from the judge output, labelled `kind: "judge"`.
- Latency p50, p95 over `total_ms` of succeeded rows, nearest-rank: value at index `ceil(q·n)` of the sorted list (1-based). Flag `low_n` when n < 20.
- Tokens: sum and mean of prompt and completion tokens per succeeded row; embedding tokens are estimates and labelled so. Cost: sum of `cost_usd` per category (query, judge) only if every included row has a cost, else unavailable with `rows_missing_cost`. Ingestion cost: summed over the index variant's member runs (`index_variant_documents.run_id`, plan D15; summarize usage plus estimated embedding cost, unavailable if any member lacks pricing), shown in its own column and never added to query cost.
- Failure rate = failed / (succeeded + failed); rows `pending` or `cancelled` are reported as "not run" and excluded from this denominator. Judge-failed rows are reported separately.
- Metric object: `{value|null, n, denominator, kind, unavailable_reason|null, low_n?, partial?}`. Denominator 0 ⇒ `value=null`, reason `no_applicable_cases`. Failed rows are excluded from quality metrics and always visible in failure rate. Never zero-fill.
- Repetitions: per-variant value = mean over repetitions of the per-repetition value; also `min`, `max`, sample std (n−1) when ≥2 repetitions, else `variability: unavailable`. Report sample sizes. No p-values or "significant" wording anywhere (UI, export, docs).
- Judge output schema `JudgeResult`: `criteria_met: list[bool]` aligned to the case's `answer_criteria`, `correctness: 0|1|2` (0 wrong, 1 partial, 2 correct), `faithfulness: 0|1|2` (0 unsupported claims, 1 mostly supported, 2 fully supported), `unsupported_claims: list[str]`, `abstained: bool`, `rationale: str`. Aggregates: mean score/2 in [0,1] and share of score 2. Faithfulness judged against the original evidence actually sent (`selected_sources`: text and table HTML; images only if `judge_include_images` is on, else the limitation is shown on the metric).
- Judge blinding: the judge input contains question, criteria, rubric, evidence and answer only, no variant label, config or model name. Cases are judged in a deterministic shuffled order (seeded by experiment id) so variants are not batched. Human review shows blind labels by default (`Variant A..` ordered by sha256(experiment_id|variant_id)) with a Reveal toggle; the leaderboard shows real labels and config hashes.

Tables: `evaluation_result_metrics` (`result_id` PK/FK, `metrics_version`, `recall` JSON by K, `reciprocal_rank`, `citations_total`, `citations_valid`, `citations_on_anchor`, `anchor_hits` JSON with `match_basis`, `computed_at`); `evaluation_judgments` (`id`, `result_id` FK, `judge_snapshot_id`, `prompt_version_id`, `model` requested and returned, `output` JSON, `usage` JSON, `cost_usd` NULL, `latency_ms`, `status`, `error`, `created_at`; UNIQUE(`result_id`,`judge_snapshot_id`)); `evaluation_reviews` (append-only: `id`, `judgment_id`, `correctness` NULL, `faithfulness` NULL, `note`, `created_at`; latest review wins and is labelled `human`).

Routes:
- `POST /experiments/{id}/judge` → 202 (a Celery task on the same Redis queue, built like T17's experiment task, emitting `judge_progress` on `experiment_events`; judge calls use T10's `chat_model()` and T05 `render` with the experiment's judge snapshot; idempotent per unique key; retries failed judgments; honours `cost_ceiling_usd`/`max_llm_calls` remaining after T17). 409 when the experiment is not terminal.
- `GET /experiments/{id}/results?view=aggregate|cases&modality&category&answerable&question_id&variant_id&sort=<metric>&order&page&page_size` → aggregate: `{experiment_id, dataset_version_id, dataset_hash, filters, variants:[{variant_id,label,blind_label,config_hashes:{ingestion,retrieval,generation,judge},counts:{planned,succeeded,failed,not_run},metrics:{recall_at_k,mrr,citation_validity,evidence_accuracy,abstention,latency_ms,tokens,cost:{query,judge,ingestion},failure_rate,correctness,faithfulness},repetitions:{...}}]}`. Computes missing `evaluation_result_metrics` rows idempotently inside a short transaction before aggregating.
- `GET /experiments/{id}/results/cases/{case_id}` → all variants' results for that case: answer, candidates with per-anchor `match_basis`, citations, judgments plus reviews, snapshot and prompt-version ids for diffs (frontend loads `GET /snapshots/{id}` and `GET /prompt-versions/{id}`).
- `POST /judgments/{id}/reviews` body `{correctness?, faithfulness?, note}` → 201.
- `GET /experiments/{id}/export?format=csv|json|markdown&level=aggregate|cases` → attachment. JSON includes manifest, dataset hash, all config/snapshot/prompt hashes, code revision, metric objects with denominators, raw cases when `level=cases`. Markdown: title, manifest table with hashes, aggregate table with n and denominators, judge and limitation notes; no ranking prose or "best" claims. A banner is added when any model id starts with `fake`. CSV cells with leading `= + - @` are prefixed with `'`.
- `GET /evaluation/overview` → latest 3 experiments with planned/succeeded/failed counts and nullable headline values; empty list when none.
- Diagnostic baseline: `POST /knowledge-bases/{id}/diagnostic-baseline` body `{document_version_ids, config_version_id}` → 202. It calls T07 `launch_run(..., diagnostic="raw_text_only")` once per document version, so the flag lives in the ingestion snapshot (T06, plan D17) and in `index_variant_key`. T10 already honours it (no model call; multimodal chunks use original text, text-less chunks skipped with `diagnostic_no_text`) and T11 already flags the variant `diagnostic=true` and excludes it from chat selection; this ticket only adds the route, the labels and the tests below. The variant is badged "DIAGNOSTIC: raw-text baseline" everywhere (leaderboard, exports), and can only be created through this route.

### Persistence
Own migration (D4). Metrics rows carry `metrics_version="1"`; bumping it recomputes lazily. Judgments and reviews are never updated, only appended. Exports are generated on request, not stored, but include the hashes needed to reproduce them.

### Configuration options
`EVIDENCE_MIN_BBOX_OVERLAP=0.5` (deployment constant surfaced read-only in the results page footer), `low_n` threshold 20, judge model, prompt version, rubric, `judge_include_images` and concurrency come from the experiment's judge snapshot (T06 evaluation group). UI shows effective values.

### Edge cases
Chunk deleted or purged after the run (metric unavailable with reason `chunk_unavailable`, history preserved by persisted rows); anchor pointing at a document not in the variant; rotated page or non-zero CropBox (T08 helper handles; test with fixture); candidates with duplicate chunk ids; zero citations on an answerable case; judge returns refusal or invalid JSON (stored failure, retried, never scored); `criteria_met` length mismatch (rejected as invalid output); human override of one score only; filters yielding zero cases (all metrics unavailable with counts shown); experiments with one variant (leaderboard, no diff); baseline variant in an experiment with non-diagnostic ones (always labelled).

### Research first
- Confirm T15 persists a structured abstain flag; if not, decide judge-sourced abstention and document the label.
- Confirm the chunk source-element bbox storage format and the T08 pixel-to-point helper name; confirm the anchor coordinate convention against two real chunks from the paper before writing the overlap rule.
- Verify `with_structured_output(..., strict=True)` with this schema on the pinned langchain-openai, and that `include_raw` usage arrives (research §3). Models: read model ids and temperature support from config, do not hardcode (research: UNVERIFIED).
- Verify Recharts 3 `accessibilityLayer` behaviour in the pinned version; the research notes flag the accessibility doc as unverified.
- The diagnostic branches already exist in T10 (AC15) and T11 (AC18); confirm they are merged and green. Do not change T10/T11 logic here; a defect there is fixed in its owning module with a regression test.

### Security & reliability
Judge input treats answers and evidence as untrusted data (T05 placeholder rules, no tool access, structured output only). Rationale and answers render as sanitised text/Markdown (T15 renderer). Exports sanitised against CSV injection. Judge runs are bounded (concurrency, timeout, retry via the T10 helper), have no DB transaction open during the call, and are idempotent by unique key.

## Acceptance criteria
1. Given `backend/tests/fixtures/metrics_handcalc.json` (hand-derived inputs and expected outputs documented in the file), when metric functions run, then Recall@1/3/K, MRR, citation validity, evidence accuracy, abstention rates, p50/p95 (nearest-rank), token sums, failure rate and std across 2 repetitions equal the expected values exactly (floats to 1e-9).
2. Given an anchor with a bbox, a chunk element overlapping 40% and another chunk overlapping 60%, then only the second counts at the 0.5 threshold and `match_basis` is `bbox`; section-only and page-only anchors report `section` and `page`.
3. Given a variant with 10 planned rows, 7 succeeded, 2 failed, 1 cancelled, then failure rate is `2/9` with `denominator=9`, `not_run=1`, and failed rows are absent from Recall and latency populations.
4. Given no answerable case matches a filter, then Recall@K has `value=null`, `unavailable_reason="no_applicable_cases"`, and the UI renders "unavailable" with the reason, never 0.
5. Given pricing missing on any included row, then the cost metric is unavailable with `rows_missing_cost`; ingestion cost appears in a separate field and never inside query cost.
6. Given two repetitions, then per-variant means, min, max and sample std are present; with one repetition variability shows "unavailable". Nothing in UI, export or docs says "significant".
7. Given an experiment, when `POST /judge` runs with the fake provider, then one judgment per succeeded result exists with the stored raw output, usage, model and prompt version id; running it twice creates no duplicates; the same judge snapshot applies to all variants.
8. Given the judge call inputs captured by the fake, then no variant label, config hash or model name appears in them, and judging order is the seeded shuffle.
9. Given invalid judge JSON or a refusal, then the judgment is stored with status `failed` and error, is excluded from correctness/faithfulness, is counted in `judge_failed`, and succeeds on retry.
10. Given a human review on a judgment, then the effective score is the review value labelled `human`, the original judge output remains visible, and an unreviewed score stays `judge`.
11. Given `GET /results?view=aggregate&modality=table`, then only table cases are aggregated and `n` matches the case count; `sort=mrr&order=desc` orders variants correctly.
12. Given the case drilldown, then each variant's answer, ranked candidates with anchor hit flags, citations (valid/invalid), judgments, prompt-version ids and snapshot ids are returned; the UI shows an answer diff, prompt diff, config diff, and opens the source PDF at the cited page and region.
13. Given the export, then CSV, JSON and Markdown all contain dataset hash, every config/snapshot hash, code revision, `n` and denominators; the Markdown contains no "best/winner/significant" text; a fake-provider run carries the visible fake banner.
14. Given the diagnostic baseline route, then the resulting variant is flagged, absent from chat KB selection, badged in the leaderboard and exports, and a normal ingestion run cannot set the flag (422).
15. Given a fresh database with no experiments, then Overview shows an empty state with a link to Experiments; given experiments, it shows real counts and links; no value is hardcoded.
16. Given each chart, then a toggle reveals an equivalent data table with unavailable cells marked, the chart has an accessible name and description, colour is never the only differentiator, and unavailable values are omitted from bars and listed in the text alternative.
17. Given 1440, 1024 and 390px viewports, the results page has no horizontal page overflow; tables scroll in their containers; leaderboard sorts by keyboard.

## Testing requirements
- Unit (hand-calculated, mandatory test): each metric function against the fixture, including every missing-data branch; overlap rule edge cases (touching boxes, zero-area anchor rejected earlier by T16, rotated-page fixture); nearest-rank percentile at n=1, 2, 20.
- Unit: judge output validation (length mismatch, out-of-range scores); blind-label determinism; CSV injection prefix.
- Integration (mocked AI): experiment with 2 variants × 2 repetitions → results aggregate matches an independent in-test recomputation; judge idempotency and failure/retry; review override; chunk-deleted case; filters; export contents and fake banner.
- API: results, drilldown, export formats, 409 on non-terminal judge, 422 diagnostic misuse.
- Regression: "no fabricated metrics": scan the aggregate code path and fixtures to assert no constants are returned when the database has no results (empty experiment returns all-unavailable).
- Frontend E2E (`frontend/e2e/experiment-comparison.spec.ts`, seeded via API with mocked AI): leaderboard sort, filter by modality, drilldown with diffs, unavailable rendering, export download, human review, at 1440 and 390.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- `docs/evaluation.md` states every formula and the missing-data table, and its worked examples are the ones used by the fixture test.
- A real judged experiment on the Transformer dataset is recorded as evidence if a key exists; otherwise Blocked (D11) and only mocked evidence is attached, labelled as such. No measured number appears in the repo without a real run behind it.
- Diagnostic baseline limitation recorded in `docs/limitations.md` (image-only chunks are unsearchable in that variant by construction).

## Verification steps
```bash
cd backend && uv run pytest tests/unit/test_metrics.py tests/integration -k "metrics or judge or results" -q
API=http://localhost:8000/api/v1
curl -s "$API/experiments/$EXP/results?view=aggregate" | jq '.variants[0].metrics.recall_at_k,.variants[0].metrics.failure_rate,.variants[0].metrics.cost'
curl -s "$API/experiments/$EXP/results?view=aggregate&modality=table&sort=mrr&order=desc" | jq '.variants[].label'
curl -s "$API/experiments/$EXP/results/cases/$CASE" | jq '.variants[0].candidates[0],.variants[0].judgments'
curl -s -X POST $API/experiments/$EXP/judge -w '%{http_code}\n'            # 202 (needs key; fake provider in tests)
curl -s -X POST $API/judgments/$J/reviews -H 'content-type: application/json' -d '{"correctness":2,"note":"checked against PDF p3"}' -w '%{http_code}\n'
curl -s "$API/experiments/$EXP/export?format=markdown" | grep -inE "winner|best|significant" ; echo "grep exit=$? (expect 1)"
curl -s "$API/experiments/$EXP/export?format=json" | jq '.manifest.dataset_hash,.variants[0].config_hashes'
curl -s $API/evaluation/overview | jq
```
UI: Experiments → open a finished experiment → Results: sort the leaderboard by MRR; open Compare, filter modality = table; open a question, read answer diff, prompt diff and config diff, click a citation to open the PDF region; toggle "Show data table" under a chart; open human review (labels blinded), set a score, Reveal; Export Markdown. Overview shows the experiment card. Resize to 390px, no horizontal page scroll.
