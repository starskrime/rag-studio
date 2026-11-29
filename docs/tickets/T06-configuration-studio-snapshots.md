# T06 — Configuration Studio and execution snapshots

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T05 (T03 and T02 transitively)

## Objective
Make every runtime pipeline setting editable in the UI, validated by one typed schema and stored as immutable, hashed versions. Provide `create_snapshot`, which freezes everything a run needs (resolved config, exact prompt text, model parameters, code and dependency versions) into one hashed, secret-free record. Later tickets read only that snapshot, which is what makes runs reproducible (invariants 3, 4, 5, 15).

## Context
Spec §16 defines the configuration groups and the rule "show effective values, not overrides". Spec §17 defines the snapshot contents and the rule that ingestion or embedding changes create a new index variant. §19 specifies the Configuration and Settings screens (`ConfigEditor`, `VersionSelector`). §20 lists `GET/POST /config-profiles`, `GET/POST /config-profiles/{id}/versions` and `GET /snapshots/{id}`. T05 supplies prompts, immutable prompt versions and `resolve_prompt_version`. T07 launches runs and calls `create_snapshot`. T09 owns the chunk preview, T11 owns `index_variants`.

## Scope
- Backend: Pydantic config schema covering every §16 group, exported as JSON schema with defaults, units, ranges and descriptions. Server-side validation of every save. Model capability rules. Pricing config and a cost helper that returns `None` when pricing is missing.
- Tables, migration and API for `config_profiles` and `config_versions`: create, list, save new version, clone, reset to default, compare, dry-run validate.
- Prompt-version selector fields validated by purpose against T05 data.
- `run_snapshots` table, `create_snapshot` and `GET /snapshots/{id}`, plus a non-persisting `POST /snapshots/preview` for the T07 wizard.
- Configuration screen (grouped form generated from the schema, compare view) and the Settings screen sections (masked credential status, model availability, limits, storage status).
- Seeding an idempotent `default` profile at startup.

## Out of scope
- Launching runs, enqueueing, the wizard (T07). Chunk preview and chunking logic (T09). Index variant rows, collections (T11). Prompt editing and storage (T05). Retrieval, chat, evaluation execution (T14, T15, T17); those tickets only call `create_snapshot` with their `kind`. Budget preview (T17).

## Dependencies
T05 (prompt tables, `resolve_prompt_version`, purposes `search_text`, `query_rewrite`, `answer`, `eval_judge`), T03 (engine, busy-retry helper, migrations, error envelope), T02 (shell, Settings page backed by `/ready`, `JsonViewer`, `ConfirmDialog`). Libraries: pydantic (version resolved by fastapi), `importlib.metadata`.

## Technical implementation guidance
### Libraries & native APIs
- Pydantic v2 models per group, composed into one `PipelineConfig`. Use `Field(default, ge=, le=, description=, json_schema_extra={"unit": ..., "requires_new_index_variant": bool, "capability": ...})` and `model_json_schema()`. Chunking is a discriminated union on `strategy` (title, count, recursive, basic).
- Hashing: `hashlib.sha256` over canonical JSON (`json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)`).
- Dependency versions: `importlib.metadata.version(name)`; a missing package gives `null`, never an exception.
- Files: `backend/app/pipeline_config.py` (schema, validation, compare, `index_variant_key`), `backend/app/snapshots.py` (`create_snapshot`), `backend/app/model_catalog.json` plus loader, `backend/app/api/config.py`, `backend/app/api/settings.py`. Plain functions; the only classes are Pydantic schemas and ORM models.
### Constraints
- Versions and snapshots are append-only. Enforce with SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers in the migration, not just API discipline.
- `effective` stored on a version is fully resolved (all defaults filled), never "overrides plus implicit defaults".
- Deployment ceilings (secrets, paths, max concurrency, pixel limits, from `config.py`) are not part of the schema; they are checked at validation time and a value above a ceiling is a 422 naming the ceiling.
- Unknown keys are rejected (`extra="forbid"`). Invalid input is never silently coerced or clamped.
### Data contracts
Tables (UUID text PKs, `created_at`, FKs on, names per T03 conventions):
- `config_profiles(id, name UNIQUE, parent_profile_id NULL, created_at)`.
- `config_versions(id, profile_id FK, revision, parent_version_id NULL, effective JSON, hash, schema_version, note, created_at)`; `UNIQUE(profile_id, revision)`.
- `run_snapshots(id, kind CHECK in ingestion|retrieval|generation|judge, canonical JSON, hash, created_at)`, `UNIQUE(kind, hash)`. These four kinds are the only ones (plan D14 contracts); an experiment manifest is not a snapshot (T17 stores it on `experiments`).
- No `knowledge_bases.config` and no per-KB default (plan D19): KB-level defaults are the `default` profile.

Routes (prefix `/api/v1`, errors use the shared envelope with `details:[{path,message}]` for 422):
- `GET /config-schema` returns `{schema_version, json_schema, groups:[{key,title,order}], index_affecting_paths:[...], model_catalog:[...]}`.
- `GET /config-profiles` (list with latest revision). `POST /config-profiles` body `{name, effective?}` returns 201 with revision 1 (defaults overlaid with `effective`). Duplicate name returns 409.
- `GET /config-profiles/{id}`; `GET /config-profiles/{id}/versions`; `POST /config-profiles/{id}/versions` body `{effective, note?, parent_revision}` returns 201. If the hash equals the latest revision, return 200 with the existing version and create nothing. `GET /config-versions/{id}`.
- `POST /config-profiles/{id}/clone` body `{name, from_revision?}` returns 201. `POST /config-profiles/{id}/reset` appends a new version equal to current defaults (never deletes history).
- `POST /config/validate` body `{effective}` returns 200 `{valid, errors[], warnings[], resolved, disabled_fields[{path, reason}]}`.
- `GET /config-versions/compare?a=<id>&b=<id>` returns `{changes:[{path,group,a,b,unit,requires_new_index_variant}], requires_new_index_variant}`.
- `POST /snapshots/preview` body `{kind, config_version_id, prompt_version_ids?, document_version_id?}` returns the resolved snapshot JSON and hash, not persisted. `GET /snapshots/{id}` returns `{id, kind, canonical, hash, created_at}`.
- `GET /settings/status` returns `{credentials:{openai_api_key:{configured}}, models:[{id,kind,available,capabilities,verified}], limits:{...deployment ceilings}, storage:{db_bytes, artifacts_bytes, free_bytes}}`. It never returns key characters (not even a suffix) or absolute paths.

`create_snapshot(session, *, kind, config_version_id, prompt_version_ids=None, document_version_id=None, index_variant_id=None, overrides=None, diagnostic=None) -> RunSnapshot` runs in the caller's transaction (T07 needs snapshot, run and outbox in one commit). It returns the existing row when `(kind, hash)` already exists, so identical inputs share one snapshot (T14, T15, T17 rely on this). `prompt_version_ids` is `{purpose: version_id}` and overrides the config version's selectors (validated by purpose). `document_version_id` is required for `ingestion` (one run = one document version, plan D15); `index_variant_id` is required for `retrieval`; `overrides` holds request-level values (e.g. T14 `top_k`) recorded under `overrides` and applied to `effective`; `diagnostic` accepts only `None` or `"raw_text_only"` and is set only by T18's baseline route through T07's `launch_run` (no API or config field exposes it, plan D17). Canonical JSON contains: `schema_version`, `kind`, `config{profile_id, version_id, revision, hash, effective}`, `prompts{purpose:{prompt_id, version_id, revision, hash, template, variable_schema}}`, `models{role:{id, applied_params, capabilities}}`, `pricing`, `source{document_id, document_version_id, sha256, page_count}`, `diagnostic` (null or `"raw_text_only"`), `index_variant_key` (ingestion kind only: sha256 of canonical JSON of the index-affecting groups' effective values, the resolved `search_text` prompt version ID and hash, and `diagnostic`; it excludes the source document, code revision, dependency versions and timestamps, so runs of different documents with the same settings share a key; T11 groups variants by it and T17 reuses variants by it), `code{git_revision}`, `dependencies{name: version|null}` for unstructured, unstructured-inference, pymupdf, langchain-core, langchain-openai, langchain-text-splitters, langchain-chroma, chromadb, openai, tiktoken, celery, sqlalchemy, pydantic, fastapi, `schema_versions{config, snapshot, db_migration_head}`. `hash` excludes `created_at`. Only the groups relevant to `kind` are required.
### Persistence
SQLite is the only store. The default profile is seeded after T05's prompt seed, idempotently (running twice yields one profile, one revision). Prompt selectors in the default hold the seeded v1 version IDs. Settings survive API restart because they are rows.
### Configuration options
Groups (§16): `partition` (strategy default hi_res, infer_table_structure, extract_image_block_types, languages, hi_res_model_name, render_dpi; extraction flags disabled unless hi_res), `chunking` (title defaults from §3: max_characters 4000, new_after_n_chars 3000, combine_text_under_n_chars 0, multipage_sections true, overlap 0; count: unit element|token, target_count, overlap in same unit, tokenizer encoding; recursive: chunk_size, chunk_overlap, separators, keep_separator; basic: max_characters, new_after_n_chars, overlap), `visual_association` (policy, crop_padding_pts, formula_crop_dpi, formula_heuristics_enabled), `summarization` (model, prompt_version_id, temperature, max_output_tokens, concurrency, timeout_s, max_retries, image_detail, include_table_image, prefix_section_title default false, max_images_per_chunk), `embedding` (model default text-embedding-3-small, dimensions, batch_size, concurrency, timeout_s, max_retries), `vector_index` (distance_metric default cosine; hnsw ef_construction, max_neighbors, ef_search only if verified), `retrieval` (top_k default 8, score_threshold, rewrite_enabled, rewrite_prompt_version_id, rewrite_model, rewrite_temperature, rewrite_max_output_tokens, history_turns, history_max_tokens, context_token_budget, image_budget, image_detail), `generation` (model, prompt_version_id, temperature, max_output_tokens, timeout_s, max_retries, history_messages), `evaluation` (judge model, prompt_version_id, rubric, judge_include_images default false, concurrency, budget), and `pricing` (per model: input and output price per 1M tokens, currency; embedding price). Where the spec gives no default, set it from the T01 findings in `docs/spike.md`, state the source in `docs/decisions.md`, and do not invent benchmark-style numbers. Fields flagged `requires_new_index_variant`: partition, chunking, visual_association, summarization (model, prompt, params), embedding, vector_index. Not flagged: retrieval, generation, evaluation, pricing. These group and field names are the contract: T08–T18 read them by exactly these paths and do not define their own. A consumer that needs a missing UI-editable field adds it here in its own PR (schema plus default plus test), never a second settings store.
### Edge cases
- Capability rules: `model_catalog.json` entries `{id, kind chat|embedding, vision, structured_output, supports_temperature, supports_dimensions, verified, source_url}`. If `supports_temperature` is false, temperature must be null (422 otherwise) and the UI field is disabled with the reason. Summarization requires `vision` and `structured_output`; embedding requires `kind=embedding`. A model absent from the catalog is rejected with a message naming the catalog.
- Prompt selectors: `summarization.prompt_version_id` must be a `search_text` version, rewrite a `query_rewrite` version, generation an `answer` version, judge an `eval_judge` version. Wrong purpose, unknown ID or an archived prompt gives 422 with the field path.
- Unit mismatches are rejected (overlap >= size, new_after_n_chars > max_characters, dimensions on a model that cannot shorten).
- Saving while another save races: `UNIQUE(profile_id, revision)` violation retries once with the next revision.
### Research first
- Verify, against the pinned pydantic, that `json_schema_extra`, discriminated unions and `Literal` render usefully in `model_json_schema()`. If `oneOf` is awkward for the form renderer, serve a flattened `ui_schema` alongside.
- Read each catalog model's capabilities (temperature, vision, structured output, dimensions) from the OpenAI model docs. Research marks gpt-6.x temperature support UNVERIFIED. Entries not confirmed carry `verified:false` and are shown as such. Do not invent model IDs.
- Confirm the Chroma hnsw options (`space`, `ef_construction`, `max_neighbors` are creation-time; `ef_search` is modifiable) against the pinned 1.5.9 before exposing them.
- Confirm with T05 how archived prompts and "default version" are represented, then align the selector rules.
- Check how the git revision is obtained inside the Docker image (no `.git`): use a build-arg env, and make `"unknown"` an explicit value.
### Security & reliability
- No secret may enter any config version, snapshot, API response or log. `create_snapshot` copies from explicit allowlisted fields, never from the settings object or `os.environ`. Defence in depth: after building, assert that no deployment-secret value occurs as a substring of the canonical JSON.
- `GET /settings/status` and the Settings UI expose only `configured: true|false`.
- Validation messages must not echo submitted values for free-text fields at length (cap at 200 characters).

## Acceptance criteria
- AC1. Given a fresh database, when the app starts twice, then exactly one `default` profile with revision 1 exists and its prompt selectors point at the T05 seed v1 versions.
- AC2. Given `GET /config-schema`, then every §16 group is present, each field has `default`, `description`, and where applicable `unit` and `minimum`/`maximum`.
- AC3. Given a valid `effective` posted to `/config-profiles/{id}/versions`, then 201 returns revision N+1 with a hash. When the same content is posted again, then 200 returns the same version and the row count is unchanged.
- AC4. Given `overlap` larger than `max_characters`, an unknown key, or a value above a deployment ceiling, when saving, then 422 lists `details[].path` for each problem and nothing is stored.
- AC5. Given an existing `config_versions` row, when any `UPDATE` or `DELETE` is attempted (including via raw SQL), then SQLite aborts with the trigger error.
- AC6. Given a model with `supports_temperature=false`, when temperature is set, then validation returns 422, and `/config/validate` lists the path in `disabled_fields` with a reason. In the UI the field is disabled and the explanation is reachable by keyboard.
- AC7. Given a summarization selector pointing at an `answer` prompt version, when saving, then 422 names the expected purpose `search_text`.
- AC8. Given two versions differing in `chunking.strategy` and in `retrieval.top_k`, when comparing, then both changes are listed, the first has `requires_new_index_variant=true`, the second false, and the top-level flag is true. A compare differing only in retrieval returns the top-level flag false.
- AC9. Given `reset`, when called on a profile at revision 3, then revision 4 equals the schema defaults and revisions 1 to 3 are unchanged. Cloning creates a new profile at revision 1 with `parent_profile_id` set.
- AC10. Given a config version and prompt version IDs, when `create_snapshot` runs, then the stored canonical JSON holds the full prompt template text and hash, resolved model parameters, `git_revision`, non-empty `dependencies` with versions from `importlib.metadata`, schema versions and a 64-hex `hash`. Re-creating from the same inputs yields the same hash (the timestamp is excluded).
- AC11. Given `OPENAI_API_KEY=sk-test-SECRET` in the environment, when a snapshot is created and fetched via `GET /snapshots/{id}`, then neither the canonical JSON, the API response nor logs contain the secret.
- AC10b. Given two `create_snapshot` calls with identical inputs, then one row exists and both return its ID; given two ingestion snapshots that differ only in `document_version_id`, then their `hash` differs and their `index_variant_key` is equal; given a different `diagnostic` value or chunk size, then the key differs.
- AC12. Given a prompt version created in T05 after the snapshot was taken, when the snapshot is read back, then it still holds the original template text.
- AC13. Given no pricing for a model, when `estimate_cost` is called, then it returns `None` and the UI shows "cost unavailable", never 0. Given pricing, then the exact `usage × price` figure is returned.
- AC14. Given the Configuration screen (UI), when a user edits chunk size, saves with a note, reloads the page and restarts the API container, then the new revision and value are shown, and the invalid input shows an inline error with the save button disabled. The compare view shows the "requires new index variant" badge.
- AC15. Given the Settings screen, then it shows masked credential status, model availability from the catalog, deployment limits and storage status from real data, and with no key set it shows "not configured" and model availability "unknown".

## Testing requirements
- Unit: schema defaults equal the spec values (title 4000/3000/0/true), proving §3 compliance. Cross-field validators (overlap, ceilings, capability rules, selector purposes) protect against silent bad configs. Canonical hash determinism and key order independence. `index_variant_key` changes only for index-affecting fields. Compare marker logic. Snapshot secret-exclusion test (AC11). Cost helper with and without pricing.
- Integration (file-backed SQLite): trigger immutability (AC5). Concurrent save race yields distinct revisions. UI settings persist after engine disposal and app restart (mandatory §20 test). Seed idempotency. Snapshot unchanged after a later prompt version (AC12).
- API: each route's success, 404, 409, 422 shapes and status codes; the `GET /settings/status` response never includes key material.
- Frontend E2E (`frontend/e2e/configuration.spec.ts`): edit, invalid, save, reload persistence, compare badge, disabled unsupported field at 1440 and 390 widths without horizontal overflow. Vitest only for the schema-to-field renderer.
- Failure recovery: a failed migration or failed save leaves no partial profile; the version list stays consistent.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- `docs/decisions.md` records chosen defaults and their source, catalog entries and their verification status, snapshot field list and the hash rule.
- Model catalog entries cite a source URL; unverified ones are flagged.
- The immutability triggers ship in the migration and are tested.
- T07 can call `create_snapshot` and `POST /snapshots/preview` without further changes to this ticket's code.

## Verification steps
```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/unit tests/integration -k "config or snapshot" -q
curl -s localhost:8000/api/v1/config-schema | jq '.json_schema | keys'
curl -s -X POST localhost:8000/api/v1/config-profiles -H 'content-type: application/json' \
  -d '{"name":"chunk-4k","effective":{"chunking":{"strategy":"title","max_characters":4000,"new_after_n_chars":3000}}}' | jq '.id,.revision,.hash'
curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/api/v1/config/validate -H 'content-type: application/json' \
  -d '{"effective":{"chunking":{"strategy":"recursive","chunk_size":100,"chunk_overlap":500}}}'   # 200 with valid:false
curl -s "localhost:8000/api/v1/config-versions/compare?a=<vA>&b=<vB>" | jq '.requires_new_index_variant,.changes[].path'
curl -s -X POST localhost:8000/api/v1/snapshots/preview -H 'content-type: application/json' \
  -d '{"kind":"ingestion","config_version_id":"<vA>"}' | jq '.hash,.canonical.dependencies,.canonical.code'
sqlite3 <db> "UPDATE config_versions SET note='x';"   # expect: error from immutability trigger
OPENAI_API_KEY=sk-test-SECRET docker compose up -d --wait && curl -s localhost:8000/api/v1/snapshots/<id> | grep -c SECRET   # expect 0
cd ../frontend && npx tsc --noEmit && npm run lint && npx playwright test e2e/configuration.spec.ts
```
UI path: Configuration, pick profile `default`, change Chunking max characters, Save as new version with a note, reload, open Compare against revision 1, confirm the "requires new index variant" badge. Open Settings and confirm credential status shows only "configured" or "not configured".
