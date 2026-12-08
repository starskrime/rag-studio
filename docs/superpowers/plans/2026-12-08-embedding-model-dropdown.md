# Plan: embedding model drop-down

Spec: docs/superpowers/specs/2026-12-08-embedding-model-dropdown-design.md
Build in .claude/worktrees/<slug> on feat/<slug>; test first; run only the touched groups.

## Task 1: backend override
- Files: backend/app/snapshots.py (`SetupOverrides.embedding: dict | None = None`).
- Tests first, backend/tests/integration/test_snapshots.py (run in the worker, `-m integration -q`):
  - an `embedding` override sets `config.effective.embedding.model` and `models.embedding.id`
    and changes `index_variant_key`;
  - an unknown model gives 422 `validation_error`;
  - `dimensions` set on an `hf:` model gives 422 (`dimensions_unsupported`).
- Also: `POST /runs` with the override (backend/tests/integration/test_runs_api.py) stores it in the run's snapshot.
- Check: ruff check, ruff format --check.

## Task 2: client types and rerun prefill
- Files: frontend/src/lib/runs.ts (`Overrides.embedding`, prefill list gains "embedding").
- Test: extend the existing prefill test if one exists, else none (one-line type change).
- Check: npm run lint, npm run typecheck.

## Task 3: the drop-down in the wizard
- Files: frontend/src/app/pipeline/run-wizard.tsx (profile step); the select itself inline unless
  it passes ~40 lines, then frontend/src/app/pipeline/embedding-model-select.tsx.
- Options: `schema.data.model_catalog` with kind `embedding`, `<optgroup>` by runtime
  (openai -> "OpenAI", openai-compatible -> "Connected servers", tei -> "In-app models").
- Availability, fetched once when the step opens: `getSettingsStatus`, `getRuntime`,
  `testConnection` per connection; disabled options carry the reason in the label.
- Change -> `mergeOverrides({embedding: {model, dimensions: null}})`.
- Uses ui primitives and tokens only; label, focus and keyboard as the other selects.
- Test: Playwright spec frontend/e2e/run-embedding-model.spec.ts: groups shown, a disabled
  option with its reason, a run started with another model has it in its snapshot.
- Check: lint, typecheck, build, the spec.

## Task 4: QA and docs
- QA in the worktree: `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` plus the
  local-embeddings profile; one ingestion run per kind (OpenAI model, a `conn:` server, an `hf:`
  model in TEI); record each run's snapshot `models.embedding.id` and the index variant.
- Without a key the OpenAI run is reported Blocked, never simulated.
- Docs: docs/decisions.md (embedding as a run override, dimensions reset, disabled-with-reason),
  docs/limitations.md (TEI runs one model; availability is checked when the step opens).
