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
966468d (task 2)

## Step
build

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- size: project; Accept on the card; Ready gate passed
- spec docs/superpowers/specs/2026-12-08-embedding-model-dropdown-design.md, plan docs/superpowers/plans/2026-12-08-embedding-model-dropdown.md (on the branch)
- spec approval passed; worktree created
- task 1 e423bba: SetupOverrides.embedding + 2 integration tests (30 integration, 589 unit passed, ruff clean)
- task 2 966468d: Overrides.embedding + rerun prefill keeps embedding (vitest 146 passed, lint + typecheck clean)

## In flight

## Next action
Build task 3 (drop-down in the wizard + Playwright)

## Decisions
- my call: size project — why: backend override + wizard UI + availability checks + QA run per kind span API, UI and three runtimes.
- my call: Accept = grouped drop-down with disabled+reason; override checked by check_config and frozen in the snapshot, rerun prefills; one run per kind embeds with the chosen model — why: matches the Prompt's done-when and invariant 4.
- my call: no drift between the Prompt and the user's words — why: the Prompt names the same three kinds and the drop-down in ingestion setup.
- my call: backend change is one field, SetupOverrides.embedding — why: build_snapshot, check_config and index.py already validate, freeze and use the model.
- my call: choosing a model sends dimensions: null — why: TEI and connected models reject dimensions (dimensions_unsupported).
- my call: optgroups by runtime; availability from getSettingsStatus, getRuntime, testConnection, probed once when the step opens — why: existing endpoints, no new backend logic.
- Lead's call: unavailable models shown disabled with the reason — why: the user must not start a run that will fail.

## Open findings

## Tests

## External state
- worktree stack up on API_PORT=8100 WEB_PORT=3200 (rebuilt after task 1)

## Notes

## Release

## Ledger
