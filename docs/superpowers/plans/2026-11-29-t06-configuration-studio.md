# T06 Configuration Studio and Execution Snapshots Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every runtime pipeline setting is edited in the UI, validated by one Pydantic schema and stored as immutable hashed versions of fully resolved values; `create_snapshot` freezes a run's resolved config, exact prompt text, model parameters, document version and code/dependency versions into one secret-free hashed row.

**Architecture:** `app/pipeline_config.py` is a functions-only module (schema, `field_meta`, defaults, `overlay`, `check_config`, compare, `index_variant_key`, `estimate_cost`, profile/version store functions). `app/snapshots.py` holds `create_snapshot`. `app/canonical.py` is the one canonical-JSON hasher. SQLite triggers make `config_versions` and `run_snapshots` write-once. Routers are thin. The UI is a `/configuration` page that renders the server's `ui_fields`; validation and save share one server function.

**Tech Stack:** FastAPI sync handlers, Pydantic v2, SQLAlchemy 2, Alembic (hand-written), `importlib.metadata`; Next.js 16, react-query, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t06-configuration-studio-design.md` (its "my call" choices win over the ticket's wording where they differ). Ticket: `docs/tickets/T06-configuration-studio-snapshots.md` (AC1-AC15, AC10b). Rules: `AGENTS.md`, `docs/tickets/README.md`, plan "Cross-ticket contracts".

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline; `grep -n "def "` and reuse before writing one), no duplication, no patches (no band-aid try/except, flags, sleeps), delete what is unused. Classes only for ORM models and Pydantic schemas.
- Backend commands on this Mac: `arch -arm64 ~/.local/bin/uv run ...`. Python 3.12. Verify every library API against the pinned version (pydantic via fastapi, chromadb 1.5.9) before use.
- Migration `0004_config.py`, `down_revision = "0003_prompts"`, hand-written `op.create_table` (no batch mode), triggers last. Immutability triggers on `config_versions` and `run_snapshots`: `no_update`, `no_delete`, and a `BEFORE INSERT` `no_replace` that aborts on an `id` or natural-key collision (so `INSERT OR REPLACE` cannot rewrite a row). `config_profiles` has no trigger.
- One canonical hasher: `app/canonical.py` (`canonical_json`, `canonical_hash`); `prompts.content_hash` delegates to it with identical bytes.
- One validator: `check_config(session, data) -> ConfigCheck`; save, validate, create-profile and `create_snapshot(overrides=)` all call it. Domain functions raise `ApiError` directly (422 `validation_error` with `details:[{path,message,code}]`; 409 `profile_name_taken | revision_conflict`; 404 `not_found`).
- Stored `effective` is the `model_dump(mode="json")` of the validated model: fully resolved, never overrides. `extra="forbid"` everywhere; no coercion or clamping.
- Writes only via `write_with_retry`; no network or model call inside a transaction; `create_snapshot` runs in the caller's transaction and never commits. Routes are sync `def`.
- No secret in any stored or returned JSON or log: snapshots are built from allowlisted fields only (never `Settings` or `os.environ`), with a substring assertion at the end. `GET /settings/status` returns `configured` booleans only, no key characters, no absolute paths.
- Default model ids come from `Settings.openai_chat_model` and `openai_embedding_model` (env), not literals. No invented model ids, prices or benchmark-style numbers; unverified catalog entries carry `verified:false`.
- Every test has a one-line docstring; each test file starts with a module docstring. Unit tests in `backend/tests/unit` (no DB, no HTTP), integration in `backend/tests/integration` (file DB, TestClient, real migrations).
- Each implementer makes one commit per task (the frontend task may make two), adding only the files that task touched. Never commit a `.env`.
- Backend check (end of every backend task): `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q`. Integration check (tasks that add or change integration tests): create a temp `.env` from `.env.example` with `API_PORT=8100 WEB_PORT=3200`, `docker compose up -d --wait`, `docker compose exec -T worker uv run pytest tests/integration -m integration -q`, then `docker compose down` (`-v` only after `docker compose ls` shows this worktree's project) and delete the `.env`.
- Frontend check (end of every frontend task): `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`.
- Frontend rules: reuse `PageHeader`, `SplitPane`, `ConfirmDialog`, `StatusBadge`, `EmptyState`, `ErrorState`, `StatusAnnouncer`, `Skeleton`, `Tabs`, `Badge`, `Dialog`, `Tooltip`, `useMediaQuery`, `apiFetch`; real data only; skeleton, empty, error (correlation id, retry) states; keyboard reachable; no horizontal overflow at 390 px; flip only the Configuration `enabled` in `src/lib/nav.ts`.

## Review Focus

Inputs the spec implies that the listed tests alone would not catch; each is pinned in the owning task.
1. `INSERT OR REPLACE` into `config_versions` or `run_snapshots` with a colliding id or `(profile_id, revision)` / `(kind, hash)` must abort (Task 1).
2. Switching chunking strategy in a save must not leave the old strategy's keys behind (overlay replace) (Tasks 2, 3).
3. Two editors save from the same `parent_revision`: one 201, one 409, never two silent stacked revisions (Task 3).
4. A config version whose selector prompt was archived later must still produce a snapshot; a new save selecting an archived prompt must fail (Tasks 3, 5).
5. `index_variant_key` must not change for `retrieval.top_k` or `summarization.concurrency`, and must change for chunk size, the search_text prompt hash and `diagnostic` (Tasks 2, 5).
6. `OPENAI_API_KEY=sk-test-SECRET` must be absent from the snapshot, every API response, and captured logs (Tasks 5, 6).
7. A missing package in `importlib.metadata` gives `null`, never an exception (Task 5).
8. No pricing for a model: `estimate_cost` is `None`, the UI says "cost unavailable", never 0 (Tasks 2, 7).

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/migrations/versions/0004_config.py` | three tables, constraints, six triggers |
| `backend/app/models.py` | add `ConfigProfile`, `ConfigVersion`, `RunSnapshot` |
| `backend/app/canonical.py` | `canonical_json`, `canonical_hash` |
| `backend/app/config.py`, `.env.example`, `compose.yaml`, `backend/Dockerfile`, `start.sh` | settings (`openai_chat_model`, `openai_embedding_model`, `max_concurrency`, `max_render_dpi`, `git_revision`), `GIT_REVISION` build arg |
| `backend/app/model_catalog.json` | catalog entries with `verified` and `source_url` |
| `backend/app/pipeline_config.py` | schema, `field_meta`, `default_config`, `overlay`, `check_config`, compare, `index_variant_key`, `estimate_cost`, profile/version store functions, `seed_default_profile` |
| `backend/app/snapshots.py` | `create_snapshot`, preview builder |
| `backend/app/api/config.py`, `backend/app/api/settings.py`, `backend/app/main.py` | routers, lifespan seed |
| `frontend/src/lib/config.ts`, `frontend/src/app/configuration/*`, `frontend/src/app/settings/*`, `frontend/src/lib/nav.ts` | screens |
| `frontend/e2e/stack/configuration.spec.ts`, `frontend/playwright.config.ts` | Playwright on the real stack |
| `docs/{decisions,limitations,architecture}.md` | records |

---

### Task 1: Migration 0004, models, canonical hasher, settings

**Files:**
- Create: `backend/migrations/versions/0004_config.py`, `backend/app/canonical.py`
- Modify: `backend/app/models.py`, `backend/app/config.py`, `backend/app/prompts.py` (`content_hash` delegates), `.env.example`, `compose.yaml`, `backend/Dockerfile`, `start.sh` (`GIT_REVISION` build arg, `"unknown"` when no git)
- Test: `backend/tests/integration/test_migrations.py` (extend), `backend/tests/integration/test_config_immutability.py` (new), `backend/tests/unit/test_config.py` (extend), `backend/tests/unit/test_canonical.py` (new)

**Interfaces:**
- Produces: ORM `ConfigProfile(id, name, parent_profile_id, created_at)`, `ConfigVersion(id, profile_id, revision, parent_version_id, effective: dict, hash, schema_version, note, created_at)`, `RunSnapshot(id, kind, canonical: dict, hash, created_at)`; `canonical_json(obj) -> str`, `canonical_hash(obj) -> str` (64 hex); `Settings.openai_chat_model`, `openai_embedding_model`, `max_concurrency: int = 16`, `max_render_dpi: int = 300`, `git_revision: str = "unknown"`.

- [ ] **Step 1: Write failing tests** (docstring each): migrations `test_0004_upgrade_downgrade_roundtrip`, `test_alembic_check_clean_after_0004`, `test_config_triggers_exist_after_upgrade` (six names), extend the T05 batch-alter survival test to assert the new triggers; `test_config_immutability.py`: raw `UPDATE` and `DELETE` abort on both tables, `INSERT OR REPLACE` with a colliding `id`, `(profile_id, revision)` and `(kind, hash)` aborts and the original row is unchanged, a `kind` outside the four fails the CHECK; `test_canonical.py`: key-order independence, non-ASCII kept, 64-hex hash, `prompts.content_hash` output equals the pre-change value for a fixed fixture (pin the literal hash from the current code before editing); `test_config.py`: new settings defaults.
- [ ] **Step 2: Run** the unit tests and the integration check; expected FAIL.
- [ ] **Step 3: Implement** the migration per the spec section 7 (named constraints, `UNIQUE(profile_id, revision)`, index on `config_versions.profile_id`, FKs RESTRICT), the ORM classes, `canonical.py`, the delegation in `content_hash`, the settings, and the `GIT_REVISION` build arg plumbing (compose passes `${GIT_REVISION:-unknown}`, Dockerfile `ARG`/`ENV`, `start.sh` exports `git rev-parse --short HEAD` when available). Document the new env vars in `.env.example` (no secret values).
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS, `alembic check` clean.
- [ ] **Step 5: Commit** `feat(config): migration 0004, models, canonical hasher, settings`.

---

### Task 2: Schema, catalog, field metadata, pure helpers

**Files:**
- Create: `backend/app/pipeline_config.py` (schema part), `backend/app/model_catalog.json`
- Test: `backend/tests/unit/test_pipeline_config.py`

**Interfaces:**
- Produces: `PipelineConfig` (groups per spec section 5), `SCHEMA_VERSION = 1`, `load_catalog() -> dict[str, dict]` (lru_cached), `field_meta() -> dict[str, dict]`, `overlay(base, partial) -> dict`, `flatten(effective) -> dict[str, object]`, `compare_configs(a, b) -> {changes, requires_new_index_variant}`, `index_variant_key(effective, *, search_text_version_id, search_text_hash, diagnostic) -> str`, `estimate_cost(pricing, model_id, input_tokens, output_tokens=0) -> Decimal | None`. No DB, no network in this task.

- [ ] **Step 1: Research** (record results in the commit message body and, in Task 8, `docs/decisions.md`): verify against the pinned pydantic that `json_schema_extra`, a discriminated union on `strategy` and `Literal` render in `model_json_schema()` and that `extra="forbid"` rejects unknown keys inside the union; read the pinned `unstructured` for the accepted `partition_pdf` strategies and the `chunk_by_title`, `chunk_elements` parameters; read the OpenAI model docs for each catalog id taken from `.env.example` and `docs/research/backend-libraries.md` (temperature, vision, structured output, dimensions), marking anything unconfirmed `verified:false` with its `source_url`; read pinned chromadb 1.5.9 docs for hnsw options (add `vector_index` hnsw fields with a default only if confirmed, otherwise leave out); take numeric defaults from `docs/spike.md` where measured.
- [ ] **Step 2: Write failing tests** (docstring each): `test_title_defaults_match_spec` (4000, 3000, 0, true, overlap 0); `test_unknown_key_rejected`; `test_overlap_not_below_size_rejected`, `test_new_after_above_max_rejected`, `test_recursive_overlap_rule`; `test_extraction_field_rejected_unless_hi_res`; `test_hash_independent_of_key_order`; `test_overlay_replaces_group_when_strategy_given` (Review Focus 2); `test_every_spec_group_has_documented_fields` (default, description, unit/min/max where numeric); `test_field_meta_flags_and_units`; `test_compare_lists_both_changes_and_flags` (AC8: chunking.strategy true, retrieval.top_k false, top-level true; retrieval-only compare top-level false); `test_index_variant_key_ignores_runtime_knobs` (Review Focus 5) and `test_index_variant_key_changes_for_chunk_size_prompt_hash_and_diagnostic` (AC10b); `test_estimate_cost_none_without_pricing` and `test_estimate_cost_exact_with_pricing` (AC13); `test_catalog_entries_cite_source_and_flag_unverified`.
- [ ] **Step 3: Run** `pytest tests/unit/test_pipeline_config.py -q`; expected FAIL.
- [ ] **Step 4: Implement** the models, `field_meta` (one walk of `model_fields`, chunking variants merged, used by compare, key and the UI), `overlay`, `flatten`, `compare_configs`, `index_variant_key`, `estimate_cost`, catalog JSON and loader. `default_config` and `check_config` come in Task 3 (they need the DB).
- [ ] **Step 5: Run** the backend check; expected PASS.
- [ ] **Step 6: Commit** `feat(config): PipelineConfig schema, catalog, compare, index variant key`.

---

### Task 3: Validation, profiles and versions (store functions)

**Files:**
- Modify: `backend/app/pipeline_config.py` (add `ConfigCheck`, `check_config`, `default_config`, `create_profile`, `save_version`, `clone_profile`, `reset_profile`, `seed_default_profile`), `backend/app/main.py` (seed in `lifespan` after `seed_prompts()`)
- Test: `backend/tests/integration/test_config_store.py`

**Interfaces:**
- Consumes: Task 1 tables and settings, Task 2 helpers, T05 `resolve_prompt_version`, `get_default_version_id`.
- Produces: `check_config(session, data) -> ConfigCheck {valid, errors, warnings, resolved, disabled_fields}`; `default_config(session) -> dict`; `create_profile(session, name, effective=None) -> ConfigVersion`; `save_version(session, profile_id, *, effective, note, parent_revision) -> tuple[ConfigVersion, bool]` (bool = created); `clone_profile(session, profile_id, name, from_revision=None)`; `reset_profile(session, profile_id)`; `seed_default_profile()`.

- [ ] **Step 1: Write failing tests** (docstring each; file DB, real migrations, T05 seed run first): seed gives one `default` profile at revision 1 with the T05 seed v1 ids, three starts leave one (AC1); `check_config` cases: capability rules (`supports_temperature=false` with a temperature gives an error and the path in `disabled_fields`; with null gives no error but still disabled; AC6), model missing from catalog names the catalog, summarization without vision or structured output rejected, ceilings (`concurrency` above `max_concurrency`, `render_dpi` above `max_render_dpi`) name the ceiling, selector wrong purpose names the expected purpose (AC7), unknown id, archived prompt rejected on save but the same stored version still resolves in `resolve_prompt_version` (Review Focus 4), error messages cap echoed input at 200 characters; `save_version`: new revision with hash (201 path), identical content returns the existing row and the row count is unchanged (AC3), invalid input stores nothing (AC4), `parent_revision` mismatch raises 409 `revision_conflict`, two threads from the same parent give one success and one conflict, switching strategy leaves no old keys (Review Focus 2); reset at revision 3 appends revision 4 equal to `default_config` and leaves 1-3 unchanged, reset when already default is a no-op; clone creates revision 1 with `parent_profile_id`; duplicate name gives 409 `profile_name_taken` (AC9); a failed save leaves no partial profile or version.
- [ ] **Step 2: Run** the new file; expected FAIL.
- [ ] **Step 3: Implement** per spec sections 6 and 8: `check_config` accumulates all errors in the listed order; selector rules come from `field_meta` (`prompt_purpose`), capability and ceiling rules from the catalog and `Settings`; save, create, clone and reset run inside `write_with_retry` and call `check_config`; `ApiError` for the three error classes; `default_config` builds `PipelineConfig()` with the env model ids and each selector from `get_default_version_id`.
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(config): check_config, profiles, immutable versions, default seed`.

---

### Task 4: Configuration API

**Files:**
- Create: `backend/app/api/config.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/integration/test_config_api.py`

**Interfaces:**
- Consumes: Task 3 functions. Produces the routes `GET /config-schema`; `GET/POST /config-profiles`; `GET /config-profiles/{id}`; `GET/POST /config-profiles/{id}/versions`; `GET /config-versions/compare` (declared before `/config-versions/{id}`); `GET /config-versions/{id}`; `POST /config-profiles/{id}/clone`; `POST /config-profiles/{id}/reset`; `POST /config/validate`. Request and response schemas are Pydantic classes in this file. List items carry `latest_revision`, `latest_version_id`, `latest_hash`. Status codes per the ticket (201 create, 200 unchanged, always 200 for validate).

- [ ] **Step 1: Write failing tests** (docstring each; TestClient, file DB): `GET /config-schema` returns `schema_version`, `json_schema`, `groups`, `ui_fields`, `defaults` (every select field filled), `index_affecting_paths`, `model_catalog`, and every spec 16 group with default and description (AC2); create profile 201 with revision 1 overlaying `effective` on defaults; save 201 then repeat 200 same id (AC3); 422 lists `details[].path` for overlap, unknown key and ceiling together and stores nothing (AC4); validate returns 200 `valid:false` for `recursive chunk_overlap 500 > chunk_size 100` and lists `disabled_fields` (AC6); wrong-purpose selector 422 naming `search_text` (AC7); compare returns both changes with the right flags and top-level flag, 404 on unknown ids (AC8); reset and clone (AC9); 404 and 409 envelope shape with `correlation_id`; settings survive engine disposal and a fresh app instance (mandatory spec 20 test); versions list newest first with `total`.
- [ ] **Step 2: Run** the new file; expected FAIL.
- [ ] **Step 3: Implement** the thin router (no logic beyond calling Task 3 functions and shaping responses). `GET /config-schema` assembles from `PipelineConfig.model_json_schema()`, `field_meta()`, `default_config`, `load_catalog()`; group titles and order are one module constant.
- [ ] **Step 4: Run** the backend check and the integration check; also `curl` the verification steps from the ticket against the running stack (`config-schema`, create profile, validate 200 with `valid:false`, compare). Expected PASS.
- [ ] **Step 5: Commit** `feat(config): configuration API`.

---

### Task 5: Snapshots

**Files:**
- Create: `backend/app/snapshots.py`
- Modify: `backend/app/api/config.py` (`POST /snapshots/preview`, `GET /snapshots/{id}`)
- Test: `backend/tests/unit/test_snapshot_secrets.py`, `backend/tests/integration/test_snapshots.py`

**Interfaces:**
- Consumes: Tasks 2-4, T05 `resolve_prompt_version`, `Document`, `DocumentVersion`.
- Produces: `create_snapshot(session, *, kind, config_version_id, prompt_version_ids=None, document_version_id=None, index_variant_id=None, overrides=None, diagnostic=None) -> RunSnapshot`; `build_snapshot(...) -> tuple[dict, str]` (canonical dict and hash; the pure builder used by both `create_snapshot` and the preview route); constants `KIND_GROUPS`, `KIND_PROMPTS`, `MODEL_ROLES`, `DEPENDENCIES` (the ticket's fourteen names).

- [ ] **Step 1: Write failing tests** (docstring each): unit `test_dependencies_missing_package_is_null` (monkeypatch `importlib.metadata.version` to raise `PackageNotFoundError`; Review Focus 7), `test_secret_substring_assertion_raises` (a builder fed a canonical dict containing the key value raises); integration: canonical JSON has `schema_version`, `kind`, `config{profile_id, version_id, revision, hash, effective}`, full prompt `template`, `variable_schema` and hash, `models{role:{id, applied_params, capabilities}}`, `pricing`, `source`, `diagnostic`, `code.git_revision`, non-empty `dependencies` from `importlib.metadata`, `schema_versions` incl. the applied `alembic_version` head, and a 64-hex hash, identical on re-creation (AC10); two identical calls give one row and one id; two ingestion snapshots differing only in `document_version_id` have different hashes and equal `index_variant_key`, a different `diagnostic` or chunk size changes the key, a retrieval-only config change leaves the key equal (AC10b, Review Focus 5); `effective` holds only `KIND_GROUPS[kind]` groups; ingestion without `document_version_id` gives 422 `document_version_required`, retrieval without `index_variant_id` 422, `diagnostic="x"` raises; `prompt_version_ids` pins the selector (written into `effective`, so equal pins give equal `index_variant_key`) and a wrong-purpose or archived id is rejected with 422; `overrides={"retrieval":{"top_k":3}}` is applied to `effective`, recorded under `overrides`, and re-validated; a version whose prompt was archived afterwards still snapshots (Review Focus 4); after a later T05 prompt version the stored snapshot still has the original template (AC12); with `OPENAI_API_KEY=sk-test-SECRET` neither `GET /snapshots/{id}`, the preview response, the stored JSON nor `caplog` contain `SECRET` (AC11, Review Focus 6); preview persists nothing; `GET /snapshots/{id}` 404 for unknown.
- [ ] **Step 2: Run** the new tests; expected FAIL.
- [ ] **Step 3: Implement** per spec section 9: build from allowlisted fields only; `Document.checksum` is recorded as `source.sha256` after confirming in `app/api/documents.py` that it is the sha256 hex; dependency versions via `importlib.metadata.version` with `PackageNotFoundError` mapped to `None`; hash over the dict without any timestamp; select by `(kind, hash)` before insert; the preview route calls `build_snapshot` and inserts nothing; the preview body accepts only `kind`, `config_version_id`, `prompt_version_ids`, `document_version_id`.
- [ ] **Step 4: Run** the backend check and the integration check; then, with `OPENAI_API_KEY=sk-test-SECRET` in the compose `.env`, `curl` a preview and a stored snapshot and `grep -c SECRET` both (expect 0). Expected PASS.
- [ ] **Step 5: Commit** `feat(config): create_snapshot, preview, GET /snapshots`.

---

### Task 6: Settings status API and Settings sections

**Files:**
- Create: `backend/app/api/settings.py`, `frontend/src/lib/settings.ts` (types and fetch wrapper only if not already in `api.ts`), `frontend/src/app/settings/status-sections.tsx`
- Modify: `backend/app/main.py`, `frontend/src/app/settings/page.tsx`
- Test: `backend/tests/integration/test_settings_status.py`, `frontend/e2e/stack/settings.spec.ts` (extend)

**Interfaces:**
- Produces: `GET /settings/status` per spec section 10: `{credentials:{openai_api_key:{configured}}, models:[{id,kind,available,capabilities,verified}], limits:{max_upload_mb, max_pdf_pages, max_concurrency, max_render_dpi}, storage:{db_bytes, artifacts_bytes, free_bytes}}`; `available` is `null` without a key and `true` with a key and a catalog entry.

- [ ] **Step 1: Write failing tests** (docstring each): response shape and real numbers (db bytes equal `os.stat`, storage walk matches files written to a temp `storage_root`); with no key `configured:false` and every model `available:null` (AC15); with `sk-test-SECRET` set, `configured:true`, the body contains no `sk-` characters and no absolute path (assert against `storage_root` and `sqlite_path` strings); extend `settings.spec.ts` to assert the three new sections, "not configured", and "unknown" availability.
- [ ] **Step 2: Run** backend test; expected FAIL.
- [ ] **Step 3: Implement** the route (sync `def`; walk and stat are blocking calls in a threadpool by design) and `status-sections.tsx` (credential status, model availability table with a "listed in catalog, not probed" note, limits, storage; skeleton and `ErrorState` with retry; `StatusAnnouncer` for status), then add it under the existing readiness block of the settings page.
- [ ] **Step 4: Run** the backend check, the integration check and the frontend check; run `npx playwright test e2e/stack/settings.spec.ts` against the stack. Expected PASS.
- [ ] **Step 5: Commit** `feat(settings): status endpoint and Settings sections`.

---

### Task 7: Configuration screen

**Files:**
- Create: `frontend/src/lib/config.ts`, `frontend/src/lib/config.test.ts`, `frontend/src/app/configuration/{page,profile-list,config-form,prompt-version-select,version-history,compare-panel,new-profile-dialog}.tsx`
- Modify: `frontend/src/lib/nav.ts` (flip Configuration `enabled`; `nav.test.ts` stays green)
- Test: Vitest `frontend/src/lib/config.test.ts`

**Interfaces:**
- Consumes: Task 4-5 routes (`GET /config-schema`, profiles, versions, `POST /config/validate`, compare, reset, clone) and T05 list routes for the selector (check which filter params `GET /prompts` and `GET /prompts/{id}/versions` accept before relying on any).
- Produces: `visibleFields(fields, draft)` (conditional strategy fields via `ui_fields[*].enabled_when` and the chunking `variants`), types, query keys, thin `apiFetch` wrappers.

- [ ] **Step 1: Write failing Vitest tests** (docstring each): `visibleFields` shows only the selected chunking strategy's fields; hides `enabled_when` fields (disabled with reason, not removed) when the condition is false; the renderer maps `ui_fields` types to control kinds (number, boolean, enum, list, model, prompt selector).
- [ ] **Step 2: Implement the editor** (commit 1): `page.tsx` (selection in `?profile=&revision=`, draft state, queries), `profile-list.tsx` (profiles with latest revision, New), `config-form.tsx` grouped by `groups` order, showing effective values with unit, range and description, model selects from the catalog, `prompt-version-select.tsx` (prompt then version, newest first, archived hidden, revision, note and hash prefix, link to `/prompts`), debounced (400 ms) `POST /config/validate` with inline errors by `path`, disabled fields with a keyboard-reachable `Tooltip` reason, note input, Save disabled while invalid, unchanged or pending, 409 shows the "changed since you loaded it" message and refetches, 200 shows "no changes". Skeleton, empty (with New profile) and `ErrorState` states, `StatusAnnouncer`. Dirty-draft guard (`ConfirmDialog` plus `beforeunload`). Commit `feat(config-ui): configuration editor`.
- [ ] **Step 3: Implement history, compare, clone, reset** (commit 2): `version-history.tsx` (newest first, revision, note, hash prefix, time, pick two), `compare-panel.tsx` (changes grouped by group, unit, per-change and top-level "requires new index variant" `Badge`, "cost unavailable" when a used model has no pricing entry), `new-profile-dialog.tsx` (new and clone), Reset through `ConfirmDialog` (appends a version; says so). Layout: >=1280 three `SplitPane` panes, below that `Tabs` (Form, History, Compare), 390 profile list as a `Select`, no horizontal overflow. Commit `feat(config-ui): history, compare, clone, reset`.
- [ ] **Step 4: Run** the frontend check and open the page against the stack at 1440, 1024 and 390 (screenshots checked by the implementer against `docs/mockups/pipeline-original.svg` and spec 19 tokens). Expected PASS.

---

### Task 8: Playwright on the stack, docs

**Files:**
- Create: `frontend/e2e/stack/configuration.spec.ts`
- Modify: `frontend/playwright.config.ts` (projects `stack-config` and `stack-config-mobile`, matched to the new spec, serial like the prompt ones), `docs/decisions.md`, `docs/limitations.md`, `docs/architecture.md`, `README.md` (only if it lists screens)

**Interfaces:**
- Consumes: the whole feature through the real compose stack on `WEB_PORT`; `compose` helper from `e2e/stack/compose.ts`.
- Produces: nothing for later tasks. Specs (header comment states the purpose; profile names carry a per-run id because profiles are never deleted):
  - `test("schema form shows effective defaults for every group")` (AC2)
  - `test("an invalid value shows an inline error and disables Save")` (AC14)
  - `test("a model without temperature support disables the field with a reachable reason")` (AC6)
  - `test("editing chunk size, saving with a note, reload and API restart keep the new revision")` (AC14; `compose("restart","api")`)
  - `test("compare shows the requires new index variant badge")` (AC8, AC14)
  - `test("clone and reset append or create versions without changing history")` (AC9)
  - `test("a stale save shows the conflict message")` (Review Focus 3; second save through the API)
  - `test("Settings shows masked credential status and unknown model availability without a key")` (AC15; the stack runs without a key)
  - `test("layout at 1440, 1024 and 390 has no horizontal overflow")`

- [ ] **Step 1: Write the spec** and the two projects; run `npx playwright test e2e/stack/configuration.spec.ts` against the stack (temp `.env` with `API_PORT=8100 WEB_PORT=3200`, `docker compose up -d --wait --build`); expected FAIL on anything not yet matching the UI.
- [ ] **Step 2: Fix** only real defects found, in the file that owns them (no test-only code in the app).
- [ ] **Step 3: Write docs.** `decisions.md`: chosen defaults and their source (spike or conservative), catalog entries and verification status with source URLs, `vector_index` hnsw verification result, one flag mechanism for compare and `index_variant_key`, `parent_revision` conflict instead of the retry, `KIND_GROUPS` and `KIND_PROMPTS`, archived-prompt rule (a new selection, override or pin of an archived prompt is 422; a stored version that names a prompt archived later still snapshots), `ui_fields` flat list, `available` semantics, `index_variant_id` not foreign-key checked until T11, canonical hasher and the snapshot field list with the hash rule, `GIT_REVISION` build arg. `limitations.md`: no provider probe for model availability, hnsw options absent unless verified, no prices seeded (cost unavailable until entered), a retrieval snapshot records the `query_rewrite` prompt even when rewrite is off, `Document.checksum` as source hash, git revision `"unknown"` outside the compose build. `architecture.md`: tables (`config_profiles`, `config_versions`, `run_snapshots`), triggers, and the consumer contract for T07/T09/T11/T14/T15/T17/T18 (`create_snapshot`, `check_config`, `index_variant_key`, config paths).
- [ ] **Step 4: Run all checks:** backend check, integration check, frontend check, `cd frontend && npx playwright test` (all projects, against the worktree stack), the ticket's verification `curl` and `sqlite3 UPDATE` steps, then `docker compose down` (`-v` only after `docker compose ls` confirms the worktree's project) and delete the temp `.env`; expected everything green.
- [ ] **Step 5: Commit** `test(config): Playwright on the stack; docs`.

---

## Self-Review

- **Coverage:** AC1 Task 3-4; AC2 Tasks 2, 4; AC3 Tasks 3-4; AC4 Tasks 3-4; AC5 Task 1; AC6 Tasks 3, 4, 8; AC7 Task 3-4; AC8 Tasks 2, 4, 8; AC9 Tasks 3-4, 8; AC10, 10b, 11, 12 Task 5; AC13 Tasks 2, 7; AC14 Tasks 7-8; AC15 Task 6. Ticket scope: schema export (2, 4), validation and capability rules (3), pricing config and cost helper (2), tables, migration and API (1, 3, 4), prompt selectors (3, 7), `run_snapshots`, `create_snapshot`, `GET /snapshots/{id}`, preview (5), Configuration and Settings screens (6, 7), idempotent `default` seed (3). Card words: comprehensive UI configuration (7), prompt versions per stage (3, 7), immutable versions and snapshots (1, 3, 5), resolved settings (3), prompts, models, parameters, document versions, other reproduction data (5).
- **Not in this plan (owned elsewhere):** run launching and wizard (T07), chunk preview (T09), `index_variants` (T11), budget preview (T17), prompt storage (T05).
- **Types:** `ConfigCheck`, `check_config`, `default_config`, `field_meta`, `overlay`, `compare_configs`, `index_variant_key`, `build_snapshot`, `create_snapshot` and `visibleFields` names are consistent across tasks.
- **Proportion:** signatures and test names only; bodies are left to the implementers.
