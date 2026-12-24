# Evaluation metrics and experiment comparison (T18)

Everything on the results page and in the exports comes from stored experiment rows. Nothing is simulated, estimated from research, or filled in: a value that cannot be computed is `null` with a reason, never `0`. The numbers in the worked example below are a **hand derivation** from invented inputs, not measurements.

Deterministic metrics (retrieval, citations, structural abstention, latency, tokens, cost, failure rate) need no model. Judged metrics (correctness, faithfulness, judged abstention) come from an LLM judge and are labelled `judge` (or `human` after a review). The two kinds are never averaged together or merged into one score.

## Metric object

`{value, n, denominator, kind, unavailable_reason, low_n?, partial?}`. `kind` is `deterministic`, `judge` or `human`. No rounding in storage or in the API; the UI rounds for display (percentages to one decimal, latency to whole milliseconds, cost to the number of digits stored). Population: result rows with `status = succeeded` after the filters, unless stated.

## Formulas

Reported K are 1, 3, 5 not larger than the variant's `top_k`, plus `top_k` itself. All retrieval metrics use all ranked candidates of a row, including ones the token budget later dropped (retrieval quality, not selection).

- **Anchor coverage.** A chunk covers an anchor when the document checksum equals the anchor's `document_sha256` and the anchor page is among the chunk pages (an anchor without a page matches any page). Then the first applicable rule decides and is stored as `match_basis`: `bbox` (intersection area with a chunk box on that page divided by the anchor box area is at least `EVIDENCE_MIN_BBOX_OVERLAP`, default 0.5; touching edges are area 0), else `section` (the anchor section equals or is a path prefix of the chunk `section_path`), else `element` (the anchor element kind is among the chunk modalities), else `page`. There is **no fall-through**: an anchor with a box that does not overlap enough is not covered even when the page matches, because a weaker rule would count a wrong region as a hit and inflate Recall.
- **Recall@K** (answerable rows): per row, anchors covered by ranks 1..K divided by anchors; mean over rows.
- **MRR** (answerable rows): `1/rank` of the first candidate covering an anchor, 0 when none (a real zero: the list was searched).
- **Citation validity:** valid distinct cited source ids divided by all distinct cited source ids (valid plus invalid), pooled over succeeded rows. A repeated `[S1]` is one citation.
- **Evidence accuracy** (answerable rows): valid citations whose chunk covers an expected anchor, divided by valid citations.
- **Abstention.** Structural (deterministic): abstained means `selected_sources` is empty, or the model refused and the app recorded it (`citations.refused`). Correct-abstention rate is abstained over unanswerable rows; false-abstention rate is abstained over answerable rows. Judged abstention uses the judge's `abstained` flag with the same two rates and is shown beside, never added. The judged flag is the only signal for a model that declines in its own words, without the refusal token.
- **Latency:** p50 and p95 of `total_ms`, nearest rank (`ceil(p * n)`-th smallest); `low_n` when fewer than 20 rows.
- **Tokens:** prompt and completion sums over succeeded rows (answer plus query rewrite) and the per-row mean. A row with no model call counts 0.
- **Cost:** query cost is the sum of `cost_usd` of succeeded rows; judge cost is the sum over succeeded judgments. Ingestion cost is an estimate (embedding tokens are tiktoken estimates plus non-cached search-text calls of the variant's member runs), always `estimated: true`, shown as its own field and never added to query cost.
- **Failure rate:** `failed / (succeeded + failed)`; `pending` and `cancelled` rows are `not_run`. A failed judgment is reported as `judge_failed`, not as a failed answer.
- **Repetitions.** A value is computed per repetition, then the variant value is the mean over repetitions that have one, with `min`, `max` and the sample standard deviation (n-1) when at least two have a value; otherwise `variability` is `unavailable`. Tokens and cost are totals. Pooled ratios show the denominators summed over repetitions. The spread describes this run only: there is no p-value, no significance test and no ranking claim anywhere, so a difference between variants is a measurement of this experiment, not evidence of a real effect. Fake-model runs are deterministic and prove the plumbing only.

## Missing data

| Reason | When |
|---|---|
| `no_applicable_cases` | the denominator is 0 (for example no answerable row after a filter) |
| `chunk_unavailable` | a candidate's chunk no longer resolves; the row leaves the Recall, MRR and evidence-accuracy populations and is counted in `n_unavailable` |
| `usage_missing` | a row made a model call but has no usage, so tokens are unavailable, not 0 |
| `rows_missing_cost` | a succeeded row has no `cost_usd` (no pricing), so the cost sum is unavailable |
| `judge_not_run` | no succeeded row has a judgment yet; `partial: true` while only some do |
| `multiple_variants` | the Overview headline of an experiment with more than one variant (no variant is singled out) |

## Worked example (hand derivation, not a measurement)

Source: `backend/tests/fixtures/metrics_handcalc.json`, checked by `test_doc_examples_match_fixture` and `test_fixture_matches_hand_calculation`. Six questions (Q1 has 2 anchors, Q4 is unanswerable, Q5 fails, Q6 never runs) in two repetitions, K in {1, 3}.

| Metric | Value | Derivation |
|---|---|---|
| `counts.planned` | 12 | 6 cases x 2 repetitions. |
| `counts.succeeded` | 8 | Q1..Q4 in both repetitions. |
| `counts.failed` | 2 | Q5 in both repetitions. |
| `counts.not_run` | 2 | Q6 is pending in both repetitions. |
| `recall_at_k.1` | 0.5 | Population: answerable succeeded rows Q1, Q2, Q3 (Q4 unanswerable, Q5 failed, Q6 pending). Rep 1: Q1 0/2 (rank 1 covers nothing), Q2 1/1, Q3 0/1, mean 1/3. Rep 2: Q3 now covered at rank 1, so (0+1+1)/3 = 2/3. Variant: mean (1/3+2/3)/2 = 1/2, sample std sqrt(((1/6)^2+(1/6)^2)/1) = sqrt(1/18) = 0.2357022603955158. |
| `recall_at_k.3` | 0.8333333333333334 | Rep 1: Q1 2/2 (rank 2 covers anchor 0, rank 3 covers anchor 1), Q2 1, Q3 0, mean 2/3. Rep 2: (1+1+1)/3 = 1. Variant: mean 5/6, std sqrt(((1/6)^2*2)/1) = 0.2357022603955158. |
| `mrr` | 0.6666666666666666 | Reciprocal rank of the first covering candidate. Rep 1: Q1 1/2, Q2 1, Q3 0 (searched, nothing found: a real zero), mean 1/2. Rep 2: Q3 1, mean (1/2+1+1)/3 = 5/6. Variant: mean 2/3, std sqrt(1/18). |
| `citation_validity` | 0.8 | Distinct cited source ids of succeeded rows. Rep 1: Q1 cites S1, S2 (valid) and S9 (invalid) = 3 total, 2 valid; Q2 1, 1; Q3 0, 0; Q4 1, 1; total 5, valid 4, so 4/5. Rep 2 is identical (Q3 still cites nothing): 4/5. Mean 4/5, std 0, denominators summed 5+5 = 10. |
| `evidence_accuracy` | 0.6666666666666666 | Answerable rows only, valid citations whose chunk covers an anchor. Q1: S1 is rank 1 (covers nothing), S2 is rank 2 (covers anchor 0), so 1 of 2. Q2: S1 covers anchor 0, 1 of 1. Q3 cites nothing. Q4 is unanswerable and excluded. (1+1)/(2+1) = 2/3 in each repetition, denominators 3+3 = 6. |
| `correct_abstention` | 0.0 | Structural abstention is empty selected_sources or a recorded refusal. The only unanswerable row is Q4; it selected S1 and cited it, with no refusal, so it did not abstain: 0/1 in each repetition, a real zero. Denominators 1+1 = 2. |
| `false_abstention` | 0.16666666666666666 | Answerable succeeded rows Q1, Q2, Q3. Rep 1: only Q3 has no selected sources, 1/3. Rep 2: Q3 has a source, 0/3. Mean 1/6, std sqrt(((1/6)^2*2)/1) = 0.2357022603955158. |
| `latency_p50` | 200 | total_ms of succeeded rows Q1..Q4 = 100, 200, 300, 400 in both repetitions. Nearest rank: index ceil(0.5*4) = 2 gives 200. n = 8 < 20 so low_n. |
| `latency_p95` | 400 | ceil(0.95*4) = ceil(3.8) = 4, the 4th value is 400. |
| `tokens.prompt` | 650 | Prompt tokens of succeeded rows. Rep 1: 100+200+0+0 = 300 (Q3 and Q4 made no call, so 0). Rep 2: 100+200+50+0 = 350. Total 650 over 8 rows = 81.25 per row. |
| `tokens.completion` | 65 | Rep 1: 10+20 = 30. Rep 2: 10+20+5 = 35. Total 65 over 8 rows = 8.125 per row. |
| `cost.query` | 0.065 | Sum of cost_usd of succeeded rows. Rep 1: 0.010+0.020+0+0 = 0.030. Rep 2: 0.010+0.020+0.005+0 = 0.035. Total 0.065. Failed and pending rows are not counted. |
| `failure_rate` | 0.2 | failed / (succeeded + failed); pending rows are not_run. Each repetition: 1 failed (Q5), 4 succeeded, 1 pending: 1/5. Denominators 5+5 = 10, not_run 1+1 = 2. |

Missing-data branches (same fixture, `branches`):

| Branch | Metric | Value | Derivation |
|---|---|---|---|
| `single_rep_missing_cost` | `recall_at_k.1` | 1.0 | One repetition: the variant value is the repetition value 2/2 and variability is unavailable. |
| `single_rep_missing_cost` | `cost.query` | None | The only succeeded row has no cost_usd, so the sum is unavailable, never 0. |
| `answerable_free_filter` | `recall_at_k.1` | None | No answerable row: denominator 0. |
| `answerable_free_filter` | `mrr` | None | Same population as Recall. |
| `answerable_free_filter` | `evidence_accuracy` | None | Same population as Recall. |
| `answerable_free_filter` | `correct_abstention` | 1.0 | The unanswerable row selected nothing: 1/1. |
| `answerable_free_filter` | `false_abstention` | None | No answerable row. |
| `usage_missing` | `tokens.prompt` | None | llm_calls is 1 but the row has no usage: tokens are unavailable, not 0. |
| `usage_missing` | `tokens.completion` | None | Same row, same reason. |
| `chunk_unavailable` | `recall_at_k.1` | None | Candidate rank 2 no longer resolves to a chunk, so coverage is unknown and the row leaves the Recall population. |
| `chunk_unavailable` | `mrr` | None | Same row, same reason. |
| `chunk_unavailable` | `evidence_accuracy` | None | Same row, same reason. |
| `chunk_unavailable` | `citation_validity` | 1.0 | Validity needs no chunk: 1 valid of 1. |
| `partial_failures` | `counts.planned` | 10 | 10 rows. |
| `partial_failures` | `counts.succeeded` | 7 | c1..c7. |
| `partial_failures` | `failure_rate` | 0.2222222222222222 | 2 failed / (7 succeeded + 2 failed) = 2/9; the cancelled row is not_run. |
| `partial_failures` | `recall_at_k.1` | 1.0 | Failed rows are absent from the Recall population: 7 rows, all covered. |
| `partial_failures` | `latency_p50` | 40 | Only the 7 succeeded rows: ceil(0.5*7) = 4th of 10..70 is 40. |
| `partial_failures` | `latency_p95` | 70 | ceil(0.95*7) = ceil(6.65) = 7th is 70. |

## The judge

- **Schema.** `JudgeResult`, strict structured output, all fields required: `criteria_met` (one boolean per answer criterion), `correctness` (0, 1, 2), `faithfulness` (0, 1, 2), `unsupported_claims`, `abstained`, `rationale`. A `criteria_met` length different from the criteria count fails the judgment with `invalid_output`; a refusal fails it with `refusal`.
- **Recorded per judgment:** the stored `eval_judge` prompt version, the judge snapshot, requested and returned model, usage, cost, latency, attempts. Judgments move `pending`, `running`, `succeeded` or `failed`; a failed one is reset to `pending` by a retry (the unique key is `result_id` plus judge snapshot). A trigger makes a `succeeded` judgment immutable. Scoring methodology: correctness and faithfulness are reported as the mean of `score/2` and the share of rows scoring 2.
- **Blinding.** The judge messages contain the question, the criteria, the candidate answer (fenced in `<candidate_answer>` tags, with a forged tag neutralized like `<evidence>`) and the evidence text only: no variant label, snapshot or config hash, or model id. Judgments are processed in a deterministic order seeded by the experiment id, so variants are interleaved. The Review tab shows `Variant A`, `Variant B`... (letters from a hash of the experiment and variant ids) until Reveal; this is a UI convention for the reviewer, not an access control, the API returns both labels.
- **Budget.** Judge calls count against the remaining `max_llm_calls` and, when a cost ceiling is set, against the remaining ceiling; an unknown cost under a ceiling stops with `cost_unknown`. A stop leaves the rest `pending` and the page shows the reason.
- **What the judge does not see:** images. It gets evidence text and table HTML only, so the faithfulness of image-only evidence is not assessed.
- **Limits of LLM judging.** A judge is a model: scores are subjective, not reproducible across models or runs, and the judge may share biases with the answer model. Treat judged metrics as an inspectable opinion next to the deterministic ones.
- **Human review** is append-only: `POST /judgments/{id}/reviews` adds a row with an optional correctness (0..2), an optional faithfulness (0..2) and a note. For each field the latest review with a value wins and is labelled `human`; otherwise the judge value shows as `judge`. A metric with every row overridden has kind `human`; `human_overridden: k` of `n` is shown otherwise.
- **Abstention, structural versus judged.** Structural abstention is derived from empty `selected_sources` or a recorded refusal (deterministic). Judged abstention is the judge's flag. They answer different questions and are shown side by side.

## Diagnostic baseline

`POST /knowledge-bases/{id}/diagnostic-baseline` runs one raw-text-only ingestion per document version (flag `diagnostic = raw_text_only`): no summaries, no image or table representations. It exists so an experiment can compare the full pipeline with plain text. The UI labels it `DIAGNOSTIC: raw-text baseline`; chat never selects it. Limitation: image-only chunks are unsearchable in that variant by construction, so a low score there reflects the missing representations, not a bug.

## Routes

| Route | Notes |
|---|---|
| `GET /experiments/{id}/results?view=aggregate\|cases\|rows` | `rows` is the T17 default. Filters `modality, category, answerable, question_id, variant_id`; 404 unknown experiment, 422 unknown filter value |
| `GET /experiments/{id}/results/cases/{case_id}` | one question with all variants and repetitions: answer, candidates with hit flags and `match_basis`, citations, judgments, snapshots |
| `POST /experiments/{id}/judge` | 202 started, 200 when nothing is left or a judge run is already going (no second task is queued); 409 `experiment_not_terminal`, 409 `no_results` |
| `POST /judgments/{id}/reviews` | 201; 422 when no score and no note, or a score outside 0..2; 409 `judgment_not_succeeded` |
| `GET /experiments/{id}/export?format=csv\|json\|markdown&level=aggregate\|cases` | attachment, generated on request |
| `GET /evaluation/overview` | latest three experiments; the headline is null with `multiple_variants` when there is more than one variant |
| `POST /knowledge-bases/{id}/diagnostic-baseline` | 202 `{runs: [...]}`; 404 for a version outside the knowledge base |

## Exports

CSV, JSON and Markdown carry the dataset hash, manifest hash, source manifest hash, metrics version, judge settings (model, prompt version), each metric's value, denominator, kind and unavailable reason, and the limitations list. A CSV cell that starts with `=`, `+`, `-`, `@`, tab or carriage return gets a leading apostrophe so a spreadsheet never evaluates it. The export banner names a fake provider run. The words "significant", "best" and "winner" appear in no export or page.

## Live run (T20)

One live experiment and one judge pass were run on the real paper on 2026-12-22: 48 of 48 answers and 48 of 48 judgments succeeded. The numbers are in [results.md](results.md). The tests still use the fake provider (`APP_ENV=test RAG_FAKE_AI=1`). The separate anchor-convention check on two real chunks was not run.
