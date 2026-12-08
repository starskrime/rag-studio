# Embedding model drop-down in the run setup

## Goal
In the ingestion run setup the user picks the embedding model from one drop-down that lists
all three kinds: OpenAI, a connected OpenAI-compatible server (`conn:<name>`) and an in-app
Hugging Face model (`hf:`/`local:`, served by TEI). The run embeds with the chosen model.

## Backend (one field)
- `SetupOverrides` (backend/app/snapshots.py) gains `embedding: dict | None = None`.
- Nothing else: `build_snapshot` already overlays overrides, runs `check_config` (unknown model,
  wrong kind, `dimensions_unsupported` -> 422 `validation_error`), freezes the result in
  `config.effective.embedding` and `models.embedding` (id, applied_params, capabilities).
- The embed stage (backend/app/ingestion/index.py) already reads the model from the snapshot,
  so the chosen model is the one used (invariant 4). A new model gives a new
  `index_variant_key`, so the old index stays isolated (invariant 12).

## Frontend
- `Overrides` in frontend/src/lib/runs.ts gains `embedding`; the rerun prefill keeps it.
- run-wizard.tsx, profile step: an "Embedding model" `<select>` built from
  `schema.model_catalog` filtered to kind `embedding`, with `<optgroup>`s
  OpenAI / Connected servers / In-app models (by `runtime`). Default = the profile's model.
- Choosing a model calls `mergeOverrides({embedding: {model, dimensions: null}})`; dimensions
  reset because local and connected models have a fixed size and reject `dimensions`.
- Unavailable options are `disabled` and their label says why (the Lead's call: the user must
  not start a run that will fail):
  - OpenAI: `getSettingsStatus().openai_api_key.configured` false -> "no API key".
  - In-app: `getRuntime()` not reachable, or its `catalog_id` differs -> "not running".
  - Connected: `testConnection(name)` fails -> "connection failing" (one probe per connection
    when the step opens, not per render).
- The review step already shows `embedding.model`.

Out of scope: starting or switching the TEI model, or editing connections, from the wizard.

## Tests
- Integration (backend/tests/integration/test_snapshots.py): the override lands in effective and
  models; an unknown model and a `dimensions` on a TEI model give 422.
- Playwright (frontend/e2e/): the grouped drop-down, a disabled option with its reason, and the
  run's snapshot naming the chosen model.
- QA: one real run per kind, the snapshot and chunk vectors' model checked.
