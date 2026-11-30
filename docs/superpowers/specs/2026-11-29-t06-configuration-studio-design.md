# T06 Configuration Studio and execution snapshots: design

Date 2026-11-29. Ticket: `docs/tickets/T06-configuration-studio-snapshots.md` (AC numbers below are its). The kanban card is autonomous and questions are opted out, so every choice the owner did not state is marked "my call: ... why: ...". Plan "Cross-ticket contracts" win over ticket text where they differ.

Card (owner's words): "Implement comprehensive UI-driven configuration management. Support partitioning, chunking, model selection, multimodal summarization, embedding, retrieval, generation, and evaluation settings. Allow users to select specific prompt versions for applicable stages. Persist immutable configuration versions and execution snapshots. Store resolved settings rather than references to mutable defaults. Record selected prompts, model identifiers, processing parameters, document versions, and other information necessary to reproduce and inspect an execution."

Accept: (1) saving a config profile creates a new immutable, hashed, schema-validated version and old versions never change; (2) the Configuration screen edits every spec 16 group with effective values, prompt-version selectors per purpose, compare, clone and reset; (3) `create_snapshot` stores resolved settings, exact prompt text, model ids, document versions and code/dependency versions with no secrets, readable via `GET /snapshots/{id}`.

## 1. Intent

Invariants 3, 4, 5, 15: every runtime setting is editable in the UI, validated by one typed schema, and stored as an immutable hashed version holding the fully resolved values. `create_snapshot` freezes one run's inputs (resolved config, exact prompt text, model parameters, document version, code and dependency versions) into one hashed, secret-free row. Later tickets read only that snapshot.

## 2. Goals, non-goals, anti-goals

Goals
- One Pydantic model `PipelineConfig` with every spec 16 group; its JSON schema, defaults, units and ranges are served to the UI.
- Profiles and immutable versions: create, list, save new version, clone, reset, compare, dry-run validate.
- Prompt-version selector fields checked by purpose against T05.
- `run_snapshots`, `create_snapshot`, `GET /snapshots/{id}`, `POST /snapshots/preview`.
- Configuration screen and the Settings sections (credential status, model availability, limits, storage).

Non-goals (owned elsewhere): launching runs, the wizard (T07); chunk preview and chunking code (T09); `index_variants` rows (T11); prompt storage (T05); retrieval, chat, evaluation execution (T14, T15, T17); budget preview (T17); the `unstructured` partition/chunk calls that read these fields (T08-T10).

Anti-goals: a second settings store, per-KB config (D19), a provider/model registry class, a form builder framework, runtime reads of `prompt_defaults`, silent clamping or coercion of input, any secret in any stored or returned JSON.

## 3. Constraints

- Functions first. New modules: `app/canonical.py` (canonical JSON + sha256), `app/pipeline_config.py` (schema, defaults, overlay, validation, compare, `index_variant_key`, `estimate_cost`, profile/version store functions), `app/snapshots.py` (`create_snapshot`), `app/model_catalog.json` plus `load_catalog()`, `app/api/config.py`, `app/api/settings.py`. Classes only for Pydantic schemas, ORM models.
- Writes via `write_with_retry` (`BEGIN IMMEDIATE`); no network or model call inside a transaction. Routes are sync `def`. Domain functions raise `ApiError` directly (`create_snapshot` runs inside T07's request transaction, so one error type; no second exception-to-envelope layer). The T05 `PromptRoute` stays T05's.
- IDs `models._new_id`, timestamps `UTCDateTime`, constraint names per the naming convention.
- Unknown keys rejected (`extra="forbid"` on every model), no coercion (`strict` on numbers via `Field` types, bools stay bools).
- `app/canonical.py` is the only place that dumps canonical JSON: `json.dumps(obj, sort_keys=True, separators=(",",":"), ensure_ascii=False)` then sha256. `prompts.content_hash` is changed to call it (its output bytes stay identical; the T05 hash tests guard that).

## 4. Approaches

Schema source
- A. Hand-written JSON schema plus a Python validator. Two sources of truth.
- B. Pydantic models with `Field(...)` metadata, `model_json_schema()` served as is. The UI resolves `$ref` and `oneOf` itself.
- C. B plus a flat `ui_fields` list generated from the same models by one walk (`field_meta()`).
- my call: C. why: the ticket allows a flattened `ui_schema` when `oneOf` is awkward for the form renderer, and the chunking union is exactly that. `field_meta()` is also the lookup `compare` and `index_variant_key` need (unit, flag, selector purpose by path), so the walk is written once and the form renderer needs no `$ref` resolution.

Immutability
- A. App discipline only. B. Triggers on every row (T05 precedent).
- my call: B on `config_versions` and `run_snapshots`: `BEFORE UPDATE` and `BEFORE DELETE` abort, plus `BEFORE INSERT` triggers that abort when the new row collides with an existing `id` or the natural key. why: T05 learned that `INSERT OR REPLACE` deletes the colliding row without firing the DELETE trigger; a BEFORE INSERT trigger fires before conflict resolution. `config_profiles` rows have no update route and no trigger (like `prompts`, a name row, nothing historical lives in it).

Concurrent saves
- The ticket says a UNIQUE violation retries once with the next revision. `BEGIN IMMEDIATE` already serialises writers and the revision is computed inside the transaction, so the real race is two editors saving from the same base.
- my call: the body's `parent_revision` must equal the latest revision at write time, otherwise 409 `revision_conflict` (T05's `expected_latest_id` precedent); `UNIQUE(profile_id, revision)` stays as backstop; no retry loop. why: a retry would silently stack one editor's text over the other's.

Key and compare flags
- A. Flag whole groups. B. A per-field flag, with the whole group's flag as the default.
- my call: B, one mechanism: `json_schema_extra={"requires_new_index_variant": bool}` set on the group's fields. Runtime knobs that cannot change stored output (`summarization` and `embedding` `concurrency`, `timeout_s`, `max_retries`; `embedding.batch_size`) are `False`; everything in `partition`, `chunking`, `visual_association`, `vector_index`, and the rest of `summarization` and `embedding` is `True`; `retrieval`, `generation`, `evaluation`, `pricing` are `False`. `compare` and `index_variant_key` both read the same flags through `field_meta()`, so they cannot disagree. why: a concurrency change must not mint a new index variant and re-embed a corpus.

## 5. Schema (`pipeline_config.py`)

`PipelineConfig` has one nested model per group, `SCHEMA_VERSION = 1`. Each field: `Field(default, ge=, le=, description=, json_schema_extra={"unit":..., "requires_new_index_variant":..., ...})`. Extra keys used: `unit`; `requires_new_index_variant`; `prompt_purpose` (selector fields); `model_kind` (`chat|embedding`) and `requires` (`["vision","structured_output"]`) on model fields; `model_field` on a temperature field (names the model it depends on); `enabled_when` (e.g. `{"partition.strategy":"hi_res"}`).

| Group | Fields (beyond the ticket's list nothing is added) |
|---|---|
| `partition` | `strategy` (`hi_res` default, `fast`, `ocr_only`, `auto`), `infer_table_structure`, `extract_image_block_types` (list of literals), `languages`, `hi_res_model_name`, `render_dpi`. The three extraction fields carry `enabled_when strategy=hi_res`. |
| `chunking` | discriminated union on `strategy`: `title` (max_characters 4000, new_after_n_chars 3000, combine_text_under_n_chars 0, multipage_sections true, overlap 0), `count` (unit element or token, target_count, overlap in the same unit, tokenizer encoding), `recursive` (chunk_size, chunk_overlap, separators, keep_separator), `basic` (max_characters, new_after_n_chars, overlap). Default strategy `title`. |
| `visual_association` | `policy`, `crop_padding_pts`, `formula_crop_dpi`, `formula_heuristics_enabled`. |
| `summarization` | `model`, `prompt_version_id`, `temperature`, `max_output_tokens`, `concurrency`, `timeout_s`, `max_retries`, `image_detail`, `include_table_image`, `prefix_section_title` (false), `max_images_per_chunk`. |
| `embedding` | `model` (default `text-embedding-3-small`), `dimensions` (null = model native), `batch_size`, `concurrency`, `timeout_s`, `max_retries`. |
| `vector_index` | `distance_metric` (`cosine` default, `l2`, `ip`). |
| `retrieval` | `top_k` 8, `score_threshold`, `rewrite_enabled`, `rewrite_prompt_version_id`, `rewrite_model`, `rewrite_temperature`, `rewrite_max_output_tokens`, `history_turns`, `history_max_tokens`, `context_token_budget`, `image_budget`, `image_detail`. |
| `generation` | `model`, `prompt_version_id`, `temperature`, `max_output_tokens`, `timeout_s`, `max_retries`, `history_messages`. |
| `evaluation` | `judge_model`, `prompt_version_id`, `rubric`, `judge_include_images` (false), `concurrency`, `budget` (null = none, in the pricing currency). |
| `pricing` | `currency`, `models: dict[model_id, {input_per_1m, output_per_1m}]`; embedding models use `output_per_1m = null`. |

Decisions:
- my call: `vector_index` carries only `distance_metric`; the hnsw options (`ef_construction`, `max_neighbors`, `ef_search`) are left out. why: the ticket says "only if verified", and the spike (`docs/spike.md` S6) verified `space` only. Task 2 re-reads the pinned chromadb 1.5.9 docs; if it confirms them they are added in the same task with a default, otherwise `docs/limitations.md` records the omission. Nothing is exposed that cannot be applied.
- my call: `pricing.models` defaults to `{}`; no price is seeded. why: no verified price table exists and the rules forbid invented numbers; `estimate_cost` then returns `None` and the UI says "cost unavailable" (AC13). Users enter prices; they are versioned like any setting.
- my call: default model ids come from `Settings.openai_chat_model` and `openai_embedding_model` (new env-backed fields, `.env.example` already lists them), not literals in code. `default_config(session)` returns `PipelineConfig()` with those ids and with each selector set to `get_default_version_id(purpose)`. why: `docs/decisions.md` already says model ids come from env, never code; stored versions hold the resolved ids so later env changes do not rewrite history. `GET /config-schema` returns this effective default as `defaults`.
- Selector fields have no schema default (required `str`); `default_config` supplies them. A stored version always holds concrete version ids (AC1).
- Numeric defaults not in the spec (dpi, concurrency, timeouts, retries, token budgets, image limits) are taken from `docs/spike.md` where measured and otherwise set conservatively; each is listed with its source in `docs/decisions.md` (ticket DoD). No benchmark-style numbers.
- Cross-field validators live on the model (`model_validator`): `overlap < max_characters`, `new_after_n_chars <= max_characters`, `chunk_overlap < chunk_size`, count overlap < target_count, non-default values of `enabled_when` fields rejected when the condition is false ("requires partition.strategy hi_res"). my call: reject rather than ignore. why: "never silently apply invalid settings".
- Checks that need the DB, env or the catalog (selector purpose, archived, capability, ceilings) are in `check_config` (section 6), not in the model.

`field_meta() -> dict[str, dict]` walks `PipelineConfig.model_fields` (all four chunking variants merged under `chunking.<field>`), returns path to `{group, unit, requires_new_index_variant, prompt_purpose, model_kind, requires, model_field, enabled_when, title, description, type, enum, minimum, maximum, default}`. `GET /config-schema` returns `{schema_version, json_schema, groups:[{key,title,order}], ui_fields: field_meta() values plus chunking `variants`, defaults, index_affecting_paths, model_catalog}`.

Model catalog: `model_catalog.json` entries `{id, kind, vision, structured_output, supports_temperature, supports_dimensions, verified, source_url}`. Ids come from `.env.example` and `docs/research/backend-libraries.md` only; capabilities not confirmed on the provider docs are `verified:false` and shown that way. Task 2 reads each model page and records what was confirmed. A model absent from the catalog is a 422 naming the catalog.

## 6. Validation: one function

`check_config(session, data: dict) -> ConfigCheck` (Pydantic result `{valid, errors[{path,message,code}], warnings[{path,message}], resolved, disabled_fields[{path,reason}]}`) is the only validator. Save, `POST /config/validate`, `POST /config-profiles` and `create_snapshot(overrides=)` all call it; save and create raise `ApiError("validation_error", 422, details=errors)` when `valid` is false.

Steps in order, errors accumulate:
1. `PipelineConfig.model_validate(data)` (types, ranges, unknown keys, cross-field rules). Error `path` is the dotted loc. Messages cap echoed input at 200 characters.
2. Catalog: each model field must exist in the catalog with the right `kind` and `requires` capabilities; else error naming the catalog. Unverified entries give a warning.
3. Capabilities: a temperature field whose model has `supports_temperature=false` must be null, else error; the path is listed in `disabled_fields` with the reason whenever the rule applies (also when valid). `embedding.dimensions` set on a model with `supports_dimensions=false` is an error.
4. Ceilings: `Settings.max_concurrency` (new, default 16, env `MAX_CONCURRENCY`) bounds every `concurrency` field; `Settings.max_render_dpi` (new, default 300) bounds `render_dpi` and `formula_crop_dpi`. Error message names the ceiling and its env var. These are deployment config, not schema fields (ticket constraint). my call: only the ceilings that have a field to bound, plus the two already existing upload limits shown in Settings. why: no other ceiling has a config field to check.
5. Selectors: for each path with `prompt_purpose`, `resolve_prompt_version(session, id, purpose=...)`: unknown id gives 422 at that path; wrong purpose gives a message naming the expected purpose (AC7); an archived prompt is rejected here (save/validate only, see below).
6. Warnings: model has no pricing entry ("cost unavailable"), model `verified:false`.

my call: the archived check is applied to what a user selects (save, validate, overrides), not when `create_snapshot` re-reads an already stored version. why: T07 retry and T17 reuse must keep working for versions whose prompt was archived later; `resolve_prompt_version` already resolves archived prompts for exactly that reason.

## 7. Tables and migration 0004

`backend/migrations/versions/0004_config.py`, `down_revision = "0003_prompts"`, hand-written `op.create_table` (no batch mode), triggers last, downgrade drops triggers then tables. Columns per the ticket:
- `config_profiles(id, name UNIQUE, parent_profile_id NULL FK RESTRICT, created_at)`.
- `config_versions(id, profile_id FK RESTRICT, revision, parent_version_id NULL FK RESTRICT, effective JSON, hash, schema_version, note NULL, created_at)`; `UNIQUE(profile_id, revision)`; index on `profile_id`.
- `run_snapshots(id, kind CHECK in ingestion|retrieval|generation|judge, canonical JSON, hash, created_at)`; `UNIQUE(kind, hash)`.
- Triggers: `config_versions_no_update/no_delete/no_replace`, `run_snapshots_no_update/no_delete/no_replace` (`RAISE(ABORT, '<table> are immutable')`; the `no_replace` ones are `BEFORE INSERT ... WHEN EXISTS (SELECT 1 FROM t WHERE id = NEW.id OR <natural key>)`).
- Migration tests: upgrade/downgrade round trip, `alembic check` clean, all six triggers exist, raw-SQL UPDATE, DELETE and `INSERT OR REPLACE` abort (AC5), and the T05 batch-alter survival test is generalised to also assert the new triggers.
- No `knowledge_bases.config`; no per-KB default (D19).

## 8. Versions, profiles, hashing

- `version.hash = canonical_hash({"schema_version": N, "effective": effective})`. `effective` is `model_dump(mode="json")` of the validated model, so all defaults are filled: never overrides plus implicit defaults. A body that omits fields is filled from the schema defaults; the screen always sends the complete document.
- `overlay(base: dict, partial: dict) -> dict` (used by `POST /config-profiles` to overlay the request on defaults and by `create_snapshot` overrides): recursive dict merge; a group dict that contains `strategy` replaces the base group instead of merging (so switching chunking strategy does not leave the other strategy's keys behind and trip `extra="forbid"`).
- Save (`POST /config-profiles/{id}/versions`, body `{effective, note?, parent_revision}`): inside one `write_with_retry`: load latest; `parent_revision != latest.revision` gives 409 `revision_conflict`; `check_config`; equal hash to latest gives the existing row and the route answers 200; else insert revision+1 with `parent_version_id = latest.id`, 201. Note max 500 characters.
- `POST /config-profiles` `{name, effective?}`: name 1-80, 409 `profile_name_taken`; revision 1 = `overlay(default_config, effective)` validated. 201.
- Clone `{name, from_revision?}`: new profile with `parent_profile_id`, revision 1 = copy of the chosen (default latest) version's effective, `parent_version_id` = that version, revalidated through `check_config` (so a stale selector fails loudly instead of cloning a broken config). Reset: appends a version equal to `default_config(session)` (200 if it already equals latest); history stays.
- Compare (`GET /config-versions/compare?a=&b=`): flatten both `effective` to dotted leaf paths (lists and `pricing.models` entries are leaves), emit differing paths with `group`, `a`, `b`, `unit`, `requires_new_index_variant` from `field_meta()` (paths absent from `field_meta`, i.e. `pricing.models.<id>`, use the pricing flag false); top-level flag is the OR. Both versions must exist, else 404.
- Seed: `seed_default_profile()` in the API `lifespan` after `seed_prompts()`: if no profile named `default`, create it and revision 1 (`default_config` with T05's seeded default version ids) in one transaction; `UNIQUE(name)` makes a concurrent API plus worker start safe (IntegrityError on the profile insert means someone else seeded). Present means untouched (AC1).

## 9. Snapshots (`snapshots.py`)

`create_snapshot(session, *, kind, config_version_id, prompt_version_ids=None, document_version_id=None, index_variant_id=None, overrides=None, diagnostic=None) -> RunSnapshot`, exactly the ticket's signature, in the caller's transaction (no commit, no `write_with_retry` inside).

Canonical JSON: the ticket's key list. Choices the ticket leaves open:
- my call: `config.effective` holds only the groups relevant to `kind` (`KIND_GROUPS`: ingestion = partition, chunking, visual_association, summarization, embedding, vector_index, pricing; retrieval = embedding, vector_index, retrieval, pricing; generation = retrieval, generation, pricing; judge = evaluation, pricing). `config.hash` is still the full version's hash. why: the ticket says only groups relevant to `kind` are required, and identical retrieval inputs must dedupe even when an ingestion-only knob differs between two config versions (T14, T15, T17 rely on the shared row).
- `prompts` per kind (`KIND_PROMPTS`: ingestion `search_text`; retrieval `query_rewrite`; generation `answer`; judge `eval_judge`): the selected version id comes from the (overridden) effective selector, or from `prompt_version_ids[purpose]`, which wins and is validated by `resolve_prompt_version(..., purpose=)`. Stored per purpose: `prompt_id, version_id, revision, hash, template, variable_schema`. The full text is copied, so a later T05 edit cannot change the snapshot (AC12). Retrieval always records the `query_rewrite` prompt even when `rewrite_enabled` is false; why: one rule, no conditional; it only costs a dedupe split on an unused selector.
- `models` per role (`ingestion`: summarization, embedding; `retrieval`: embedding, rewrite; `generation`: generation; `judge`: judge): `{id, applied_params, capabilities}`; `applied_params` is the role's parameter fields (temperature, max output tokens, dimensions, image detail, ...) taken from effective, `capabilities` from the catalog entry. A small module dict `MODEL_ROLES` maps role to `(group, model_field, param_fields)`.
- `pricing`: the effective pricing for the models used, so `estimate_cost` can be rerun from the snapshot.
- `source{document_id, document_version_id, sha256, page_count}` for ingestion (required, else 422 `document_version_required`): from `DocumentVersion` and `Document.checksum` (the upload hash; T04 computes it as sha256, Task 5 verifies and uses the same value) and `Document.page_count`; null for other kinds.
- `index_variant_id`: required for `retrieval`, recorded in the canonical JSON, rejected for other kinds. T11's table does not exist yet, so it is not foreign-key checked here; T11 owns that check. my call. why: referencing a table that does not exist yet is not possible; the id is part of the hash so retrieval snapshots for different variants stay distinct.
- `diagnostic`: `None` or `"raw_text_only"`, anything else raises; no route or config field sets it (D17).
- `index_variant_key` (ingestion only): `canonical_hash({flagged effective values, search_text version id and hash, diagnostic})` where "flagged" means every path whose `field_meta` flag is true. It excludes the source, code revision, dependency versions and timestamps (AC10b).
- `code{git_revision}` from `Settings.git_revision` (env `GIT_REVISION`, a build arg in the backend Dockerfile and compose; default and explicit value `"unknown"`); `dependencies` from `importlib.metadata.version` for the ticket's fourteen names, `None` on `PackageNotFoundError`; `schema_versions{config, snapshot, db_migration_head}`, the head read from the `alembic_version` table (what is actually applied).
- `hash = canonical_hash(canonical)`; the dict has no timestamp. `create_snapshot` looks up `(kind, hash)` first and returns the existing row; the caller's `BEGIN IMMEDIATE` makes select-then-insert safe.
- Secrets: the dict is built only from the allowlisted fields above, never from `Settings` or `os.environ`. Defence in depth: after building, if `Settings.openai_api_key` is non-empty and its value occurs in the canonical string, raise (a 500 and a bug, never stored) (AC11).
- `POST /snapshots/preview` `{kind, config_version_id, prompt_version_ids?, document_version_id?}` runs the same builder without inserting and returns `{canonical, hash, index_variant_key?}`. `index_variant_id` and `overrides` are not accepted by the route (T07 wizard needs neither); the function parameters stay for T14/T15/T17. `GET /snapshots/{id}` returns `{id, kind, canonical, hash, created_at}`; 404 otherwise.
- `estimate_cost(pricing, model_id, input_tokens, output_tokens=0) -> Decimal | None`: `None` when the model has no entry; else exact `Decimal` arithmetic over `input_per_1m` and `output_per_1m` (AC13). Lives in `pipeline_config.py`; no caller in T06 beyond the UI hint and the test.

## 10. API (`/api/v1`, schemas in `app/api/config.py`)

Exactly the ticket's routes. Route order: `/config-versions/compare` before `/config-versions/{id}`. Errors: 404 `not_found`; 409 `profile_name_taken | revision_conflict`; 422 `validation_error` with `details:[{path,message,code}]`. `POST /config/validate` always answers 200 with `ConfigCheck`. Lists `{items,total,limit,offset}` like T05. `GET /config-profiles` carries `latest_revision`, `latest_version_id`, `latest_hash`. `GET /settings/status` (`app/api/settings.py`): `{credentials:{openai_api_key:{configured}}, models:[{id,kind,available,capabilities,verified}], limits:{max_upload_mb, max_pdf_pages, max_concurrency, max_render_dpi}, storage:{db_bytes, artifacts_bytes, free_bytes}}`. my call: `available` is `null` (unknown) with no key and `true` with a key and a catalog entry; no provider call is made. why: probing the provider needs a network call on a status page and a billable key use; the UI labels it "listed in catalog, not probed" and `docs/limitations.md` says so. Storage numbers come from `os.stat(sqlite_path)`, a walk of `storage_root`, and `shutil.disk_usage`; no paths and no key characters are returned. Logs carry ids and hashes, never effective values.

## 11. Configuration screen and Settings sections

Route: `src/app/configuration/page.tsx`, flip `enabled` for Configuration in `src/lib/nav.ts` only (href already `/configuration`; `nav.test.ts` locks the shell).

```
| Profiles           | Form (group tabs/sections)                 | History + Compare        |
| * default  r4      |  Chunking  [strategy v] max chars [4000]   | r4 note  hash  [Compare] |
|   chunk-4k r2      |  ...effective values, units, ranges        | r3 ...                   |
| [New] [Clone]      |  Summarization prompt: [Prompt v][Version v]| Compare a|b: changes,    |
|                    |  Note [____] [Save version] [Reset]        |  badge "requires new     |
|                    |                                            |  index variant"          |
```

Files in `frontend/src/app/configuration/`: `page.tsx` (selection, draft state, queries), `profile-list.tsx`, `config-form.tsx` (renders `ui_fields` by group; field kinds: number, text, boolean, enum select, list, model select, prompt-version selector), `prompt-version-select.tsx`, `version-history.tsx`, `compare-panel.tsx`, `new-profile-dialog.tsx` (new and clone). `frontend/src/lib/config.ts`: types, query keys, thin `apiFetch` wrappers, `visibleFields(fields, draft)` (conditional strategy fields) (compare is a server route; no client diff).
- Draft form shows effective values (the version's stored document), never overrides. Validation uses `POST /config/validate` debounced 400 ms, the same server function as save; errors render inline by `path`, `StatusAnnouncer` reads the count, Save is disabled while invalid, unchanged or pending. `disabled_fields` render the control disabled with the reason in a `Tooltip` that is keyboard reachable (AC6). No client copy of range rules beyond HTML `min/max` attributes from `ui_fields`.
- Prompt-version selector per purpose: two selects (prompt of that purpose, version of that prompt; newest first) from the T05 list routes, archived prompts hidden, showing revision, note and hash prefix, with a link to `/prompts`. Prefilled with the version's stored id.
- Save: note input, `parent_revision` from the loaded version; 409 shows "changed since you loaded it", refetch. Unchanged document answers 200 and the UI says "no changes". Reset and Clone use `ConfirmDialog` / the dialog; Reset appends a version.
- Compare: pick two history rows; list of changes grouped by `group` with `unit`, a `Badge` "requires new index variant" per change and a top-level one; "cost unavailable" shown when a model has no pricing entry (never 0).
- Dirty draft: switching profile or version asks first (`ConfirmDialog`), plus a `beforeunload` guard (T05 pattern).
- Layout: >=1280 three `SplitPane` panes; below that `Tabs` (Form, History, Compare); at 390 profile list becomes a `Select`; no horizontal overflow. States: skeleton, empty with "New profile", processing counts not applicable, ErrorState with correlation id and retry.
- Settings (`src/app/settings/page.tsx`) gains sections under the readiness block, from `GET /settings/status`: credential status ("configured" or "not configured", no characters), model availability table (unknown without a key), limits, storage. Real data only (AC15).

## 12. Tests

Unit (no DB, no HTTP; module docstring and one-line test docstrings)
- `test_pipeline_config.py`: defaults equal spec values (title 4000/3000/0/true), cross-field rules, unknown key rejected, hash independent of key order, `overlay` strategy replace, `field_meta` flags and units, `index_variant_key` changes only for flagged paths (not `retrieval.top_k`, not `summarization.concurrency`), compare marker logic, `estimate_cost` with and without pricing, `config-schema` documents every group with default and description.
- `test_canonical.py` (or inside the above): T05's `content_hash` unchanged after delegating.
Integration (file-backed SQLite, real migrations, TestClient; mocked AI): `test_config_api.py` (AC1, 3, 4, 6-9, status codes 404/409/422, seed idempotence over three app starts, persistence after engine disposal and app restart, save race: two threads same `parent_revision` give 201 and 409, different parents give distinct revisions), `test_config_immutability.py` (AC5 raw SQL incl. `INSERT OR REPLACE`, both tables), `test_snapshots.py` (AC10, 10b, 11 with `OPENAI_API_KEY=sk-test-SECRET`, 12, kind rules, secret substring absent from the response and caplog), `test_settings_status.py` (AC15 shape, no key characters). Failed save leaves no partial row.
Frontend: Vitest for `visibleFields` and the field renderer; Playwright `e2e/stack/configuration.spec.ts` (AC14, at 1440 and 390, an API restart through `compose("restart","api")`).
Verification before done: ruff, `pytest`, integration run in the worker, `alembic check`, `npm run lint && typecheck && test && build`, Playwright.

## 13. Left to the builder

Exact numeric defaults not set by the spec (with sources in `docs/decisions.md`); catalog entries and which fields the provider docs confirm; whether hnsw options verify against 1.5.9; the `partition.strategy` literal set (what the pinned `unstructured` accepts); Select/Tabs markup; the `ui_fields` JSON shape details beyond section 5.

## 14. AC mapping

| AC | Where |
|---|---|
| 1 | section 8 seed, `test_config_api.py` |
| 2 | section 5, unit schema test |
| 3 | section 8 save, API test |
| 4 | section 6, API test |
| 5 | section 7, `test_config_immutability.py` |
| 6 | section 6 step 3, API test, Playwright |
| 7 | section 6 step 5 |
| 8, 9 | section 8 compare, reset, clone |
| 10, 10b, 11, 12 | section 9, `test_snapshots.py` |
| 13 | section 9 `estimate_cost` |
| 14 | section 11, Playwright |
| 15 | sections 10, 11, `test_settings_status.py`, Playwright |
