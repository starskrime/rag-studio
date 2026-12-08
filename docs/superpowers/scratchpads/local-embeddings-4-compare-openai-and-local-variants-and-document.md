# Scratchpad: Local embeddings 4: compare OpenAI and local variants and document

## Card
Local embeddings 4: compare OpenAI and local variants and document. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards); later: "do not stop process. continue till we have perfect solution implemented".
Prompt: Build card 4 of the local embeddings plan (section 5): compare an OpenAI and a local index variant in a real experiment on the same dataset version and update the docs, as the plan describes; done when the section 5 card 4 checks pass.

## Branch
feat/local-embeddings-4-compare-openai-and-local-variants-and-document

## Worktree
.claude/worktrees/local-embeddings-4-compare-openai-and-local-variants-and-document

## Head
4d215a2

## Step
9 Ship

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- [x] Size: small; Accept written (3 items)
- [x] Main green: unit, worker integration, frontend lint/typecheck/vitest/build, Playwright embeddings+nav — f7133a0 (nav spec stale after LE2 + light tokens, fixed)
- [x] Experiment OpenAI vs hf: variant, results recorded from the run (cc9b2815, completed 8/8, judged 8/8, exports in le4-logs)
- [x] Docs without numbers (5b9ea9c): decisions TEI over in-process/Ollama; limitations Mac CPU only, Docker VM disk; README Local embeddings section
- [x] Docs: experiment results (README/decisions/limitations) 4d215a2
- [x] Review 2026-12-08: approve, no Critical/Important; unit test_pipeline_config 19 passed, ruff ok
- [x] Final review 2026-12-08: approve (9 files +87/-12 vs main); Accept: real run cc9b2815 on same doc+dataset version, docs numbers match the run, nothing extra; no guard or test removed; build_snapshot callers (snapshots.py:279, matrix.py:128, plan.py:154, api/config.py:320) all get the variant overlay
- [x] QA 2026-12-08 on :8100: experiment cc9b2815 status completed, stop_reason null; JSON export fake_provider false, v1 (OpenAI) and v2 (index variant 5d122a95, hf) 4/4 succeeded each; web /evaluations 200

## In flight
2026-12-08 experiment cc9b2815-e3f1-4a2e-829d-5cf03c5ad774 (config 7cfb2633, dataset version 3c361070, 4 cases) completed, stop_reason null, 8/8 rows, 8 answer calls 11,442 in / 320 out tokens, $0.00130528; judge 8/8 $0.0014405. v1 OpenAI and v2 hf both 1.0 on recall@1/@3, MRR, citation validity, evidence accuracy, judge correctness/faithfulness; p50/p95 latency 3341/6271 ms vs 1543/2024 ms; retrieval_ms 560-1303 vs 50-82. Ingestion cost unavailable (rows_missing_cost). Next: docs on the branch.
2026-12-08 fix 4873be5: build_snapshot overlays the index variant's embedding model+dimensions on the effective config (queries embed with the variant's model), so variant pricing keeps text-embedding-3-small; estimate_cost returns 0 for hf: models. Next: rebuild api+worker on :8100, new experiment (frozen snapshots after the fix), dry run, run, judge, results, export.
2026-12-08 run 2 (the one allowed retry, experiment 70893395, config rev 4 7cfb2633: embedding prices added) -> budget_stopped again after 2 of 8 rows (2 luna answer calls, 3091 in / 50 out tokens, ~22 query-embedding tokens). Both rows cost_usd null. The merged variant pricing in the experiment holds only gpt-6-luna and hf:BAAI/bge-small-en-v1.5@5c38ec7: text-embedding-3-small is missing, so the OpenAI variant's query_embedding is unpriced and the ceiling stops as cost_unknown. Retry used up; Blocked.
2026-12-08 economic run: probe OK (text-embedding-3-small "hi", 1 token). Run A (OpenAI, d91d0c5f) retry -> completed (attempt 3, 12 summaries). Run B (hf bge-small, b734c4c5) retry -> completed (attempt 3). Economic setup: config version b3667101-5926-422e-b44c-acfb4c797df6 (le4-compare rev 3: top_k 3, gpt-6-luna answer+judge, max_output 512, luna price 0.10/0.50 per 1M from docs/research), dataset version 3c361070-42bf-4785-96bf-8e1d3349a36d (rev 2, cases q1 q3 q4 q7). Dry run: 2 variants (v1 OpenAI 9304d15b, v2 hf 5d122a95), 4 cases, 8 answer calls + 8 judge calls planned, est $0.008448. Run 1 (experiment 5d253c36) -> budget_stopped after 2 of 8 rows (2 luna answer calls, ~3.1k tokens): cost_unknown, because config pricing had no price for the embedding models (text-embedding-3-small, hf:bge-small), so message_cost is null and the ceiling stops the run. My setup error; finding: an hf (local) model has no price by design, so any experiment over a local variant with a cost ceiling stops at once. Next: config rev 4 with embedding prices (OpenAI 0.02/1M, hf 0), new experiment, the one allowed retry.
2026-12-08 retry: one probe (text-embedding-3-small, input "hi", in the worker) -> RateLimitError credit_balance_exhausted 429. Still Blocked. Waits on you: add OpenAI API credits (OpenAI answers 429 insufficient_quota / credit_balance_exhausted, "You have no credits remaining"). Both matrix ingestion runs failed at summarize (12 of 36 chunks, reported as rate_limited); /retry failed the same way. No repo files edited on the branch; tip f7133a0. QA stack on :8100 and TEI (bge-small-en-v1.5) left running; volumes keep all ids below.

## Next action
Ship: rebase on main, retro, ship, archive, compose down on :8100, cleanup.

## Decisions
my call: fix the snapshot (variant's embedding model) rather than add prices to config — why: root cause; chat.py merges pricing the same way and gets the fix too.
my call: hf: models cost 0 in estimate_cost — why: local TEI has no API cost; a None would stop every cost-ceilinged run.
my call: summarize.py insufficient_quota->rate_limited stays a finding, documented in limitations — why: not a one-line fix (ERROR_CODES maps by exception type).
my call: retry the failed runs rather than re-ingest — why: /retry re-calls only the failed chunks and keeps the same KB, document version and dataset version (controlled comparison).

## Open findings
- Ship attempt 2 (2026-12-08): back to Doing because --tests got prose, not a command (tooling misuse, no code failure). Resolved: rerun ship with the real command (ruff + unit pytest).
- Final review (4d215a2): approve, no Critical/Important. Minor carried: summarize.py:59 quota->rate_limited (limitations line).
- Review (4d215a2): Run 2 and cost-ceiling findings below are fixed by 4873be5 (snapshot overlays variant model; hf: cost 0). Minor, pre-existing: summarize.py:59 quota->rate_limited stays a limitations line, no code change on this card. Retrieval snapshot config hash now records the variant's model (intended).
- Run 2: config rev 4 pricing did not reach the variant pricing for text-embedding-3-small (merged models: gpt-6-luna, hf bge only); check how the retrieval snapshot's pricing is taken (run.py:225-231).
- Experiments with a cost ceiling stop as budget_stopped/cost_unknown after the first row when a variant uses an hf: (TEI) embedding model: the catalog gives local models no price (decisions.md:355), estimate_cost returns None, message_cost nulls the total, stop_reason (experiments/run.py:275) stops. Workaround: price the hf model at 0 in config pricing.
- backend/app/ingestion/summarize.py:59: openai.RateLimitError maps to rate_limited, so an exhausted quota (code insufficient_quota, not retried per :192) shows the user "rate_limited"; misleading. Candidate follow-up card or limitations line.

## Tests
4d215a2 (ship): ruff ok; unit 567 passed; worker integration 663 passed 7 skipped, 1 failed: flaky test_judge_inputs_are_blind_and_shuffled (3/3 isolated reruns pass; only docs changed since 4873be5)
4873be5: red first (unit 1 failed; integration 1 failed 10 passed); then unit 567 passed; worker integration 664 passed 7 skipped; ruff ok
f7133a0: backend unit 566 passed; ruff ok; worker APP_ENV=test -m integration 663 passed 7 skipped; frontend lint/typecheck/vitest 146/build ok; Playwright nav+embeddings-states 3 projects ok; stack embeddings spec 1 passed

## External state

## Notes
- API prefix /api/v1. TEI: TEI_TAG=cpu-arm64-1.10 LOCAL_EMBEDDINGS_MODEL=<org>--<name>/<sha> docker compose --profile local-embeddings up -d embeddings (compose.yaml:146-161).
- Experiment API: POST /experiments with matrix {mode: one_factor, base: Variant, factors: {index_variant_id: [a, b]}} (backend/app/experiments/plan.py:46-91); index variants come from ingestion runs whose config sets the embedding model; hf: prefix routes to TEI (backend/app/ai.py:177, ingestion/index.py:104).

- IDs on the :8100 stack: KB 0096c77d-44d9-43f2-b728-73a597bdf903; document version 42f3c263-9ea3-49a6-b5e9-accdc74fae12; profile versions OpenAI text-embedding-3-small 4de97e11-ca99-491b-a795-6a29a043c565, hf 3bdab3ca-21ff-407b-9098-57f1d733fef3; prompts answer 581b1e3e-0c7c-45d9-b3c7-dc872dfc4fe0, eval_judge 765413ad-a1a3-46dd-b844-f8ea229deaee, query_rewrite 9178d7a5-8462-44ef-9702-02771edf4ffc; dataset "LE4 Transformer facts" c0fd95ad-ddd7-418c-ab8a-9f068cb48327 rev 1 (8 cases), version 795df4b8-839e-43ab-bc74-595c88e5a26a; runs OpenAI d91d0c5f-69c2-4a0c-8bc7-2568544da090, hf b734c4c5-ed25-4350-8548-9b90056b3f4d.
- TEI start: TEI_TAG=cpu-arm64-1.10 LOCAL_EMBEDDINGS_MODEL=BAAI--bge-small-en-v1.5/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a API_PORT=8100 WEB_PORT=3200 docker compose --profile local-embeddings up -d embeddings (in the worktree).
- Docs to extend, not duplicate: docs/decisions.md:334,341,350 (TEI profile, no Docker socket already covered); docs/limitations.md:232,239; README has no local-embeddings section yet.

## Evidence

- Tests: `ruff check+format; pytest unit; worker pytest -m integration` -> ruff ok; unit 567 passed; integration 663 passed 7 skipped, 1 flaky judge shuffle test (3/3 isolated reruns pass) (on 4d215a2)
- Diff: 9 files changed, 87 insertions(+), 12 deletions(-)
- Commits: 4d215a2 docs: measured OpenAI against local embeddings comparison; 4873be5 fix(experiments): price the variant's embedding model; local models cost 0; 5b9ea9c docs: local embeddings: TEI over in-process, Mac CPU only, Docker VM disk, README section; f7133a0 test(e2e): nav spec lists the Embeddings item and the light brand focus ring; drop an unused type
- Open findings: - Final review (4d215a2): approve, no Critical/Important. Minor carried: summarize.py:59 quota->rate_limited (limitations line). - Review (4d215a2): Run 2 and cost-ceiling findings below are fixed by 4873be5 (snapshot overlays variant model; hf: cost 0). Minor, pre-existing: summarize.py:59 quota->rate_limited stays a limitations line, no code change on this card. Retrieval snapshot config hash now records the variant's model (intended). - Run 2: config rev 4 pricing did not reach the variant pricing for text-embedding-3-small (merged models: gpt-6-luna, hf bge only); check how the retrieval snapshot's pricing is taken (run.py:225-231). - Experiments with a cost ceiling stop as budget_stopped/cost_unknown after the first row when a variant uses an hf: (TEI) embedding model: the catalog gives local models no price (decisions.md:355), estimate_cost returns None, message_cost nulls the total, stop_reason (experiments/run.py:275) stops. Workaround: price the hf model at 0 in config pricing. - backend/app/ingestion/summarize.py:59: openai.RateLimitError maps to rate_limited, so an exhausted quota (code insufficient_quota, not retried per :192) shows the user "rate_limited"; misleading. Candidate follow-up card or limitations line.
- Note: branch not rebased on main
- [x] Main green, real failures fixed at root — f7133a0 (stale nav e2e), 4873be5 (snapshot uses variant embedding model; hf: cost 0); unit 567 passed, integration 664 passed at 4873be5
- [x] Real experiment OpenAI vs TEI hf: on one dataset version — experiment cc9b2815, dataset version 3c361070, 8/8 rows completed, judged 8/8; both 1.0 quality; p50/p95 3341/6271 ms vs 1543/2024 ms
- [x] Docs updated (decisions, limitations, README local embeddings) — 5b9ea9c and 4d215a2, numbers taken from the cc9b2815 export

## Retro

- Slowed us: OpenAI quota exhaustion and the cost-ceiling stop on unpriced hf: models cost two experiment runs before the root-cause fix
- Fix waves: 0
- Open findings at ship: - Final review (4d215a2): approve, no Critical/Important. Minor carried: summarize.py:59 quota->rate_limited (limitations line). - Review (4d215a2): Run 2 and cost-ceiling findings below are fixed by 4873be5 (snapshot overlays variant model; hf: cost 0). Minor, pre-existing: summarize.py:59 quota->rate_limited stays a limitations line, no code change on this card. Retrieval snapshot config hash now records the variant's model (intended). - Run 2: config rev 4 pricing did not reach the variant pricing for text-embedding-3-small (merged models: gpt-6-luna, hf bge only); check how the retrieval snapshot's pricing is taken (run.py:225-231). - Experiments with a cost ceiling stop as budget_stopped/cost_unknown after the first row when a variant uses an hf: (TEI) embedding model: the catalog gives local models no price (decisions.md:355), estimate_cost returns None, message_cost nulls the total, stop_reason (experiments/run.py:275) stops. Workaround: price the hf model at 0 in config pricing. - backend/app/ingestion/summarize.py:59: openai.RateLimitError maps to rate_limited, so an exhausted quota (code insufficient_quota, not retried per :192) shows the user "rate_limited"; misleading. Candidate follow-up card or limitations line.
Lesson candidate: Before a paid experiment, run a dry cost estimate for every variant model so an unpriced model fails fast

## Release
- Retrieval snapshots now embed queries with the index variant's own model and dimensions, so OpenAI and local (hf:) variants compare fairly in one experiment.
- Local hf: embedding models cost 0, so a cost ceiling no longer stops experiments that use them.
- Docs: measured OpenAI vs local TEI comparison (decisions, limitations, README local-embeddings section).

## Ledger
none
