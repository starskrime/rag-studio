# Scratchpad: Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model)

## Card
Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model). User words (verbatim, they win): "And when we will have this, when we will do that ingestion pipeline, we will have ability to choose that embedding model from the drop-down list. That way, we will have like 3 solutions: using OpenAI directly, or using local OpenAI supported inference, or download it from Hugging Face and host it in our app directly."
Context: same message as the shipped v0.38.0 card (connect an OpenAI-compatible server) and the queued llama.cpp card. User: "be smart and drive the process and i need ro make this done".
Prompt: In the ingestion pipeline setup, let the user pick the embedding model from a drop-down that lists all three kinds: OpenAI directly, a connected OpenAI-compatible server, and a model downloaded from Hugging Face and hosted in the app; done when a run started with each kind uses the chosen model.

## Branch
feat/ingestion-choose-the-embedding-model-from-a-drop-down-openai-own-server-in-app-model

## Worktree
.claude/worktrees/ingestion-choose-the-embedding-model-from-a-drop-down-openai-own-server-in-app-model

## Head
e1932f0 (review fixes)

## Step
QA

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

## In flight

## Next action
Ship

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

## Release

## Ledger
