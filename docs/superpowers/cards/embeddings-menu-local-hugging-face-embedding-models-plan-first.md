# Scratchpad: Embeddings menu: local Hugging Face embedding models (plan first)

## Card line

- **Embeddings menu: local Hugging Face embedding models (plan first)** (asked 2026-12-06) — user: "we need to have a menu Embeddings whenre user can configure his local embedding, and in that page we should have download option from hugging face and start it. do the research and know the platform do not do coding first come with full plan how idea will work how pipeline, knowladgebase and other required componets will use and how will be hosting and inferencings process". Size: small. Phase: qa. Scratchpad: `docs/superpowers/scratchpads/embeddings-menu-local-hugging-face-embedding-models-plan-first.md`. Branch: `feat/embeddings-menu-local-hugging-face-embedding-models-plan-first`.
  Prompt: Research the platform and write a full plan, with no coding yet, for a new Embeddings menu page where the user configures their local embedding models, downloads a model from Hugging Face and starts it; the plan covers how the idea works, how the pipeline, knowledge bases and other required components use a local embedding, and how hosting and inference work; done when the plan document answers each of these and no app code has changed.
  Accept: docs/superpowers/plans/local-embeddings-plan.md answers each point (my call): the Embeddings menu flow (UI states, API, data model); how ingestion, knowledge bases, index variants, retrieval, chat and evaluations use a local model next to OpenAI (snapshots, dimensions, Chroma isolation, re-index); hosting and inference options in Compose (in-worker sentence-transformers, TEI, Ollama) with a Mac CPU/GPU, cache, download, start/stop, memory and concurrency answer; HF token, license, trust_remote_code and disk limits; a recommended option split into vertical-slice cards with checks; claims cite file:line or linked official docs, guesses are marked; git diff main shows no app code change

## Card

Embeddings menu: local Hugging Face embedding models (plan first). User words (verbatim, they win): "we need to have a menu Embeddings whenre user can configure his local embedding, and in that page we should have download option from hugging face and start it. do the research and know the platform do not do coding first come with full plan how idea will work how pipeline, knowladgebase and other required componets will use and how will be hosting and inferencings process"
Prompt: Research the platform and write a full plan, with no coding yet, for a new Embeddings menu page where the user configures their local embedding models, downloads a model from Hugging Face and starts it; the plan covers how the idea works, how the pipeline, knowledge bases and other required components use a local embedding, and how hosting and inference work; done when the plan document answers each of these and no app code has changed.

## Steps

size, spec and plan, build (plan document only), review, final review, QA, ship, retro

## Done

- [x] size (f1198d6)
- [x] spec and plan: deliverable is the plan doc itself
- [x] build: docs/superpowers/plans/local-embeddings-plan.md
- [x] review, final review: approve
- [x] QA: tests pass

## Decisions

- Docs-only card; plan at docs/superpowers/plans/local-embeddings-plan.md
- Query embedding runs in api (search.py:162), so a shared HTTP runtime is needed
- Recommend TEI CPU service under a compose profile; no Docker socket; revision in model id

## Open findings

Final review: approve, no findings. Whole branch is docs only; user words covered (menu, download, start, pipeline, KB, hosting, inference); token never in snapshots; out-of-scope named (plan line 206).
Review (inline, my call: no subagent tool — why: card agent has none): approve, no findings. Accept 1-5 map to plan sections 3.7/3.6/3.1, 3.5, 2, 4, 5; 8 file:line citations spot-checked against main and match; guesses marked; diff docs-only.

## Tests

ruff check + format --check + pytest (arm64 uv, UV_PYTHON aarch64 3.12): 529 passed, 667 deselected.

## External state

none

## Notes

Scratchpad of record is the main checkout copy (board root); branch carries only the plan.

## Retro

- Slowed us: Docs-only plan card; review inline since card agent has no subagent tool.
- Fix waves: 0
- Open findings at ship: none
Lesson candidate: On a Rosetta shell, run backend tests via arch -arm64 with UV_PYTHON pointed at an aarch64 3.12, or uv builds an x86_64 venv and onnxruntime fails.

## Evidence

- Tests: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest` -> 529 passed, 667 deselected; ruff check and format clean (arm64 uv) (on a2218fd)
- Diff: 1 file changed, 206 insertions(+)
- Commits: a2218fd docs: local embeddings plan (Embeddings menu, TEI hosting, slices)
- Open findings: Final review: approve, no findings. Whole branch is docs only; user words covered (menu, download, start, pipeline, KB, hosting, inference); token never in snapshots; out-of-scope named (plan line 206). Review (inline, my call: no subagent tool — why: card agent has none): approve, no findings. Accept 1-5 map to plan sections 3.7/3.6/3.1, 3.5, 2, 4, 5; 8 file:line citations spot-checked against main and match; guesses marked; diff docs-only.
- Note: branch not rebased on main
- [x] the Embeddings menu flow (UI states, API, data model) — docs/superpowers/plans/local-embeddings-plan.md sections 3.1, 3.6, 3.7
- [x] how ingestion, knowledge bases, index variants, retrieval, chat and evaluations use a local model next to OpenAI (snapshots, dimensions, Chroma isolation, re-index) — docs/superpowers/plans/local-embeddings-plan.md sections 1 and 3.2-3.5
- [x] hosting and inference options in Compose (in-worker sentence-transformers, TEI, Ollama) with a Mac CPU/GPU, cache, download, start/stop, memory and concurrency answer — docs/superpowers/plans/local-embeddings-plan.md section 2
- [x] HF token, license, trust_remote_code and disk limits — docs/superpowers/plans/local-embeddings-plan.md section 4
- [x] a recommended option split into vertical-slice cards with checks — docs/superpowers/plans/local-embeddings-plan.md section 5 (4 slices, each with checks)
- [x] claims cite file:line or linked official docs, guesses are marked — 8 file:line citations spot-checked against main; guesses labelled in the plan
- [x] git diff main shows no app code change — git diff main --stat on branch = 1 file, docs/superpowers/plans/local-embeddings-plan.md

## Release

Docs-only: docs/superpowers/plans/local-embeddings-plan.md, the full plan for an Embeddings menu with local Hugging Face models (TEI under Compose profile, download via Celery snapshot_download pinned to a sha, hf: catalog ids, 4 vertical-slice cards). No app code changed.
