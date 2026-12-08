# Scratchpad: Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model)

## Card line

- **Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model)** (asked 2026-12-08) — user: "And when we will have this, when we will do that ingestion pipeline, we will have ability to choose that embedding model from the drop-down list. That way, we will have like 3 solutions: using OpenAI directly, or using local OpenAI supported inference, or download it from Hugging Face and host it in our app directly." Size: project. Phase: spec. Scratchpad: `docs/superpowers/scratchpads/ingestion-choose-the-embedding-model-from-a-drop-down-openai-own-server-in-app-model.md`. After: embeddings-connect-an-openai-compatible-embedding-server-url-key-model-name. Branch: `feat/ingestion-choose-the-embedding-model-from-a-drop-down-openai-own-server-in-app-model`.
  Prompt: In the ingestion pipeline setup, let the user pick the embedding model from a drop-down that lists all three kinds: OpenAI directly, a connected OpenAI-compatible server, and a model downloaded from Hugging Face and hosted in the app; done when a run started with each kind uses the chosen model.
  Accept: The pipeline setup has an "Embedding model" drop-down grouped OpenAI / Connected servers / In-app models, with unavailable models disabled and their reason shown; The chosen model is a run override checked against the catalog and frozen in the run snapshot (config.effective.embedding and models.embedding), and a rerun prefills it; A run started with each kind (OpenAI, conn:, in-app hf:) embeds with the chosen model, shown by tests and a QA run per kind (my call)

## Card

Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model). User words (verbatim, they win): "And when we will have this, when we will do that ingestion pipeline, we will have ability to choose that embedding model from the drop-down list. That way, we will have like 3 solutions: using OpenAI directly, or using local OpenAI supported inference, or download it from Hugging Face and host it in our app directly."
Context: same message as the shipped v0.38.0 card (connect an OpenAI-compatible server) and the queued llama.cpp card. User: "be smart and drive the process and i need ro make this done".
Prompt: In the ingestion pipeline setup, let the user pick the embedding model from a drop-down that lists all three kinds: OpenAI directly, a connected OpenAI-compatible server, and a model downloaded from Hugging Face and hosted in the app; done when a run started with each kind uses the chosen model.

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

- size: project; Accept on the card; Ready gate passed
- spec docs/superpowers/specs/2026-12-08-embedding-model-dropdown-design.md, plan docs/superpowers/plans/2026-12-08-embedding-model-dropdown.md (on the branch)
- spec approval passed; worktree created
- task 1 e423bba: SetupOverrides.embedding + 2 integration tests (30 integration, 589 unit passed, ruff clean)
- task 2 966468d: Overrides.embedding + rerun prefill keeps embedding (vitest 146 passed, lint + typecheck clean)
- task 3 24e4f64: EmbeddingModelSelect in the profile step + e2e/stack/run-embedding-model.spec.ts (vitest 146 passed; new spec 1 passed; run-rerun 3 passed; navigation 13 passed/5 skipped; lint, typecheck, build clean)
- task 4 ff3073e: one real run per kind (OpenAI 3-large 3072, conn:qa-tei 384, hf MiniLM 384), all completed, snapshot model and Chroma dim match, search 1 hit each; docs decisions + limitations; paid calls 3
- review: rebased on main (87dcb64, 84d730b, e9d8733, 958291b); 3 findings fixed in e1932f0 (Important: re-selecting the config's model cleared its dimensions, now clears the override; Minor: empty optgroups skipped; Minor: unrelated test_snapshots reformat reverted); lint, typecheck clean, vitest 146 passed, ruff clean
- final review: pass on e1932f0, no new findings
- QA on e1932f0 (worktree stack 8100/3200, test mode APP_ENV=test RAG_TEST_STAGES=true, local-embeddings profile): playwright stack-runs run-embedding-model + run-rerun 4 passed; desktop project 68 passed/7 skipped (navigation 13 passed); backend unit 589 passed; ruff check + format clean; worker `pytest -m integration tests/integration/test_snapshots.py tests/integration/test_runs_api.py` 30 passed; frontend lint, typecheck clean, vitest 146 passed, build clean; stack restored to real mode

## Decisions

- my call: size project — why: backend override + wizard UI + availability checks + QA run per kind span API, UI and three runtimes.
- my call: Accept = grouped drop-down with disabled+reason; override checked by check_config and frozen in the snapshot, rerun prefills; one run per kind embeds with the chosen model — why: matches the Prompt's done-when and invariant 4.
- my call: no drift between the Prompt and the user's words — why: the Prompt names the same three kinds and the drop-down in ingestion setup.
- my call: backend change is one field, SetupOverrides.embedding — why: build_snapshot, check_config and index.py already validate, freeze and use the model.
- my call: choosing a model sends dimensions: null — why: TEI and connected models reject dimensions (dimensions_unsupported).
- my call: optgroups by runtime; availability from getSettingsStatus, getRuntime, testConnection, probed once when the step opens — why: existing endpoints, no new backend logic.
- my call: SELECT className passed as a prop — why: avoids a circular import or a duplicate constant.
- my call: drop-down component in its own file (embedding-model-select.tsx) — why: over 40 lines.
- my call: e2e uses a connection to the TEI server (http://embeddings:80/v1) — why: covers the Connected servers group without a key.
- my call: spec runs in stack-runs (desktop only) and reaches the profile step via Rerun of the seed run — why: needs test stages so the seed run completes without a key; New run needs a fresh upload.
- Lead's call: unavailable models shown disabled with the reason — why: the user must not start a run that will fail.

## Open findings

- final review (whole branch e1932f0 vs main): pass, no new findings. Prompt/Accept covered (3 groups, disabled+reason, check_config + snapshot freeze, rerun prefill, one run per kind in task 4); nothing added beyond the card; key stays in the DB row; no guard or test removed; playwright.config.ts only adds run-embedding-model to stack testIgnore and stack-runs testMatch, mirroring run-setup/run-rerun

## Tests



## External state

- worktree stack up on API_PORT=8100 WEB_PORT=3200 in real mode, restored after QA (APP_ENV=development, RAG_TEST_STAGES=false, COMPOSE_PROFILES=local-embeddings, TEI paraphrase-MiniLM-L3-v2); QA KB 72d8e638 with doc 7fc8966a

## Notes

- task 4 QA (real stack, no test stages, KB 72d8e638, tiny text doc 7fc8966a): (a) OpenAI text-embedding-3-large run 2858ab26 completed, snapshot 33dd8142 model text-embedding-3-large, variant 01619373 3072 dims, Chroma idx_01619373 1 record dim 3072, search 1 hit; paid calls so far 2 (1 ingest embed, 1 search embed)
- task 4 QA (b) connection qa-tei (TEI http://embeddings:80/v1, test 384 dims) run 90a66c7f completed, snapshot 2bead5df model conn:qa-tei, variant 57f76eb5 384 dims, Chroma 1 record dim 384, search 1 hit; no paid calls
- task 4 QA (c) in-app hf:sentence-transformers/paraphrase-MiniLM-L3-v2@4ca7077 run 78cb63f7 completed, snapshot be17f44b model hf:..., variant 7f3067cc 384 dims, Chroma 1 record dim 384, search 1 hit; no paid calls. Paid OpenAI calls total for task 4: 3 (1 ingest embed, 2 search embeds: the first measure pass read a wrong collection field, re-measured once)

## Evidence

- Tests: `cd backend && ~/.local/bin/uv run ruff check . && ~/.local/bin/uv run ruff format --check . && ~/.local/bin/uv run pytest -q -p no:warnings && cd ../frontend && npm run lint && npm run typecheck && npm test && npm run build` -> 589 passed, 675 deselected; vitest 146 passed (23 files); ruff, lint, typecheck, build green (on e1932f0)
- Diff: 13 files changed, 303 insertions(+), 11 deletions(-)
- Commits: e1932f0 fix(review): keep the config's embedding when re-selected, skip empty groups, drop unrelated reformat; 958291b docs: embedding model per run decision and availability limitation; e9d8733 feat(pipeline): embedding model drop-down in the run wizard's profile step; 84d730b feat(runs): carry the embedding override in rerun prefill; 87dcb64 feat(snapshots): accept an embedding override on runs and previews; 6c7efbd docs: spec and plan for the embedding model drop-down
- Open findings: - final review (whole branch e1932f0 vs main): pass, no new findings. Prompt/Accept covered (3 groups, disabled+reason, check_config + snapshot freeze, rerun prefill, one run per kind in task 4); nothing added beyond the card; key stays in the DB row; no guard or test removed; playwright.config.ts only adds run-embedding-model to stack testIgnore and stack-runs testMatch, mirroring run-setup/run-rerun
- Note: branch not rebased on main
- [x] The pipeline setup has an Embedding model drop-down grouped OpenAI / Connected servers / In-app models, with unavailable models disabled and their reason shown — Playwright run-embedding-model spec (stack) passed in QA (run-embedding-model + run-rerun 4/4, dd-logs/qa-pw-stack.log); desktop 68 passed/7 skipped; vitest 146
- [x] The chosen model is a run override checked against the catalog and frozen in the run snapshot (config.effective.embedding and models.embedding), and a rerun prefills it — backend unit 589 + integration 30 passed (check_config override tests, snapshot freeze); Playwright run-rerun prefills the embedding model
- [x] A run started with each kind (OpenAI, conn:, in-app hf:) embeds with the chosen model, shown by tests and a QA run per kind — real QA runs on KB 72d8e638: 2858ab26 OpenAI text-embedding-3-large 3072 dims, 90a66c7f conn:qa-tei 384 dims, 78cb63f7 hf:paraphrase-MiniLM-L3-v2 384 dims, each completed with Chroma records at that dim and a search hit

## Retro

- Slowed us: Chunked one-agent-per-task kept the card alive; ship's retest needs the arm64 uv (~/.local/bin/uv), since /usr/local/bin/uv is x86_64 and arch -arm64 fails
- Fix waves: 0
- Open findings at ship: - final review (whole branch e1932f0 vs main): pass, no new findings. Prompt/Accept covered (3 groups, disabled+reason, check_config + snapshot freeze, rerun prefill, one run per kind in task 4); nothing added beyond the card; key stays in the DB row; no guard or test removed; playwright.config.ts only adds run-embedding-model to stack testIgnore and stack-runs testMatch, mirroring run-setup/run-rerun

## Release

Run Setup now has an Embedding model drop-down grouped OpenAI / Connected servers / In-app models. Models that cannot be used right now are disabled with the reason shown. The chosen model is frozen in the run's configuration snapshot, and a rerun keeps it.
