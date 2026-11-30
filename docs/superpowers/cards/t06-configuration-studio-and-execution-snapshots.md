# Scratchpad: T06 Configuration Studio and execution snapshots

## Card line

- ~~**T06 Configuration Studio and execution snapshots**~~ (asked 2026-11-29) — user: "Implement comprehensive UI-driven configuration management. Support partitioning, chunking, model selection, multimodal summarization, embedding, retrieval, generation, and evaluation settings. Allow users to select specific prompt versions for applicable stages. Persist immutable configuration versions and execution snapshots. Store resolved settings rather than references to mutable defaults. Record selected prompts, model identifiers, processing parameters, document versions, and other information necessary to reproduce and inspect an execution.". Size: project. Phase: qa. Scratchpad: `docs/superpowers/scratchpads/t06-configuration-studio-and-execution-snapshots.md`. Spec: `docs/superpowers/specs/2026-11-29-t06-configuration-studio-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t06-configuration-studio.md`. Branch: `feat/t06-configuration-studio-and-execution-snapshots`. Ticket: `docs/tickets/T06-configuration-studio-snapshots.md`. Depends on: T05.
  Accept: saving a config profile creates a new immutable, hashed, schema-validated version and old versions never change; the Configuration screen edits every spec §16 group with effective values, prompt-version selectors per purpose, compare, clone and reset; create_snapshot stores resolved settings, exact prompt text, model ids, document versions and code/dependency versions with no secrets, readable via GET /snapshots/{id}

## Card

user: "Implement comprehensive UI-driven configuration management. Support partitioning, chunking, model selection, multimodal summarization, embedding, retrieval, generation, and evaluation settings. Allow users to select specific prompt versions for applicable stages. Persist immutable configuration versions and execution snapshots. Store resolved settings rather than references to mutable defaults. Record selected prompts, model identifiers, processing parameters, document versions, and other information necessary to reproduce and inspect an execution."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T06-configuration-studio-snapshots.md. Depends on T05 (shipped v0.5.0).
Spec: docs/superpowers/specs/2026-11-29-t06-configuration-studio-design.md
Plan: docs/superpowers/plans/2026-11-29-t06-configuration-studio.md

## Steps

none

## Done

- [x] Size: project
- [x] Spec + plan + drift check — a8edece
- [x] Isolate worktree
- [x] Task 1 migration 0004, models, canonical hasher, settings — 40926b9
- [x] Task 2 schema, catalog, field meta, pure helpers — 2b3919a
- [x] Task 3 validation, profiles, versions store — d63bee8
- [x] Task 4 configuration API — a168545
- [x] Task 5 snapshots — 7ca9252
- [x] Task 6 settings status API + Settings sections — fd820ac
- [x] Task 7 Configuration screen — cd1fe5d
- [x] Task 8 Playwright stack spec + docs — 829bf3e
- [x] Final whole-branch review (opus): 2 Important, 3 Minor
- [x] Review fix round — f5fbdec (rebased c32be16)
- [ ] QA tests on rebased tip
- [ ] Ship

## Decisions

- my call: Size project — why: new tables, migration, API, schema, UI screen, snapshot contract for T07+.
- my call: Accept line from ticket objective (see card).

## Open findings

none (all 6 review findings fixed in f5fbdec; lead checked snapshots.py diff)

## Tests

Stack on c32be16: stack-config + mobile 18 passed; worker integration 182 passed.
QA on c32be16: backend unit 155 passed; integration (snapshots, config_api, config_store, immutability, migrations, settings_status) 69 passed; ruff clean.
T8 on 829bf3e: Playwright stack-config 9/9, stack-config-mobile 9/9, settings 5/5, prompts 11/11; worker integration 179 passed; curl secret check clean (preview+status+sqlite). Screenshots in session scratchpad config-{1440,1024,390}.png, overflow 0.
T1: pytest -q 136 passed; integration migrations+immutability 27 passed (redis/chroma tests fail only: services down) — 40926b9

## External state

none

## Notes

- T7 (cd1fe5d): frontend/src/app/configuration/* , lib/config.ts(+test), shared components/discard-guard.tsx + hooks/use-unsaved-warning.ts (prompts page now uses them), nav enabled; /config-schema adds chunking_defaults. Lists/objects edited as JSON text. Not run on stack, no screenshots.
- T6 (fd820ac): GET /api/v1/settings/status (app/api/settings.py); frontend lib/settings.ts + app/settings/status-sections.tsx; e2e/stack/settings.spec.ts extended (not run). StatusSections render only after readiness ok; no 2nd StatusAnnouncer. vitest 48 passed, build ok.
- T5 (7ca9252): app/snapshots.py build_snapshot/create_snapshot/dependency_versions; POST /snapshots/preview, GET /snapshots/{id}. Keys: schema_version, kind, config{profile_id,version_id,revision,hash,effective}, overrides, prompts, models, pricing, source, index_variant_id, diagnostic, code, dependencies, schema_versions (+index_variant_key for ingestion). Secret test with sk-test-SECRET passes; compose curl check not run. unstructured-inference null on host.
- T4 (a168545): app/api/config.py, /api/v1: GET /config-schema; GET,POST /config-profiles; GET /config-profiles/{id}; GET,POST /config-profiles/{id}/versions (201 change, 200 identical); GET /config-versions/compare?a&b; GET /config-versions/{id}; POST /config-profiles/{id}/clone; POST /config-profiles/{id}/reset; POST /config/validate (overlays on defaults, always 200). ui_fields carry path+field_meta, chunking fields a variants list.
- T3 (d63bee8): store fns take a session (caller wraps write_with_retry); seed_default_profile in lifespan; ConfigCheck errors/warnings/disabled_fields are list[dict]; name length 1-80 to validate in T4 request schema. Integration 150 passed, 1 failed test_celery_ping (no worker).
- T2 (2b3919a): app/pipeline_config.py + model_catalog.json; hnsw opts verified in chromadb 1.5.9 (defaults 100/16/100). Unsourced guesses to list in decisions.md at Task 8: crop_padding_pts, image_detail, batch_size, concurrency, token budgets, max_images_per_chunk, retrieval history_*/image_budget, visual policy. Null: temperatures, hi_res_model_name, score_threshold. Chat models verified:false (temperature support unconfirmed). unstructured params not checked against installed source (container-only).
- Spec agent my-calls: parent_revision 409 revision_conflict instead of retry-on-UNIQUE; one requires_new_index_variant flag per field; snapshots keep only groups relevant to kind; index_variant_id not FK until T11; archived prompt rejected on select but allowed in create_snapshot for stored versions; /settings/status availability null w/o key; default model ids from env settings; UI renders from flat ui_fields. hnsw opts deferred unless verified on chromadb 1.5.9. No seeded prices.
- T05 pattern to mirror: migration 0003 + immutability triggers, store, API, /prompts UI (see docs/superpowers/cards/t05-*.md and its spec/plan).
- No accepted lessons file in this project.

## Evidence

- Tests: `cd backend && uv run pytest -q; docker compose exec worker uv run pytest tests/integration -m integration; npx playwright test --project=stack-config --project=stack-config-mobile` -> 155 passed (unit); 182 passed (worker integration); 18 passed (stack-config e2e) (on c32be16)
- Diff: 49 files changed, 4532 insertions(+), 38 deletions(-)
- Commits: c32be16 fix(config): pins act as selector overrides, per-strategy chunking meta, preview index_variant_id; c9cd8f7 test(config): Playwright on the stack; docs; af152b1 feat(config-ui): configuration editor, history, compare, clone, reset; cbcfd2b feat(settings): status endpoint and Settings sections; 1501d76 feat(config): create_snapshot, preview, GET /snapshots; 5655023 feat(config): configuration API; 693bf6e feat(config): check_config, profiles, immutable versions, default seed; 605d0e7 feat(config): PipelineConfig schema, catalog, compare, index variant key; +1 more
- Open findings: none (all 6 review findings fixed in f5fbdec; lead checked snapshots.py diff)
- Note: branch not rebased on main
- [x] saving a config profile creates a new immutable, hashed, schema-validated version and old versions never change — migration 0004 UPDATE/DELETE + INSERT OR REPLACE triggers tested in tests/integration/test_config_immutability.py; save_version via check_config + canonical_hash in test_config_store.py; parent_revision 409 conflict; final review Accept 1 met
- [x] the Configuration screen edits every spec §16 group with effective values, prompt-version selectors per purpose, compare, clone and reset — /configuration, e2e/stack/configuration.spec.ts 18/18 on c32be16 (create, edit+save new version, history, compare, clone, reset, prompt selector, no overflow at 1440/1024/390); per-strategy chunking meta fixed in f5fbdec
- [x] create_snapshot stores resolved settings, exact prompt text, model ids, document versions and code/dependency versions with no secrets, readable via GET /snapshots/{id} — app/snapshots.py; tests/integration/test_snapshots.py (pins as selector overrides, equal index_variant_key, sk-test-SECRET absent from stored JSON, responses and logs); curl preview + SQLite grep for the key clean on the stack

## Retro

- Slowed us: The final review found a snapshot inconsistency (prompt pins bypassed config selectors, skewing index_variant_key) that per-task tests missed; one fix round.
- Fix waves: 1
- Open findings at ship: none (all 6 review findings fixed in f5fbdec; lead checked snapshots.py diff)
Lesson candidate: A snapshot field that feeds a hash or key must be derived from the same resolved config the snapshot stores, never patched in beside it.

## Release

Version: v0.6.0. Date: 2026-11-29. Commits d65c8f3..c32be16.
- Configuration Studio at /configuration: profiles, every pipeline setting group (partitioning, chunking, models, summarization, embedding, vector index, retrieval, generation, evaluation) with effective values, prompt-version selectors per purpose, version history, compare, clone and reset.
- Immutable, hashed, schema-validated config versions (SQLite triggers block UPDATE, DELETE and INSERT OR REPLACE); concurrent saves get a 409 revision_conflict.
- Execution snapshots: create_snapshot, POST /snapshots/preview and GET /snapshots/{id} record resolved settings, exact prompt text, model ids, document version, git revision and dependency versions, with no secrets.
- Settings page: credentials (configured or not, never the value), model availability, limits and storage via GET /settings/status.
