# Scratchpad: T06 Configuration Studio and execution snapshots

## Card
user: "Implement comprehensive UI-driven configuration management. Support partitioning, chunking, model selection, multimodal summarization, embedding, retrieval, generation, and evaluation settings. Allow users to select specific prompt versions for applicable stages. Persist immutable configuration versions and execution snapshots. Store resolved settings rather than references to mutable defaults. Record selected prompts, model identifiers, processing parameters, document versions, and other information necessary to reproduce and inspect an execution."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T06-configuration-studio-snapshots.md. Depends on T05 (shipped v0.5.0).
Spec: docs/superpowers/specs/2026-11-29-t06-configuration-studio-design.md
Plan: docs/superpowers/plans/2026-11-29-t06-configuration-studio.md

## Branch
feat/t06-configuration-studio-and-execution-snapshots

## Worktree
.claude/worktrees/t06-configuration-studio-and-execution-snapshots

## Head
829bf3ec277c56e0b060de2614a493a5c5f06140

## Step
7 Review: final whole-branch review (opus)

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
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): the ticket is 121 lines and spans backend, migration, API and UI; drafting both docs is reading-heavy, keep it out of lead context.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = migration/immutability triggers, secrets excluded from snapshots, change well over 300 lines.
- Lead: drift check, diff checks, QA tests, ship.

## In flight
none

## Next action
Dispatch final_review agent (opus) on the whole branch.

## Decisions
- my call: Size project — why: new tables, migration, API, schema, UI screen, snapshot contract for T07+.
- my call: Accept line from ticket objective (see card).

## Open findings
- Archived prompt: validation rejects selecting archived prompt (prompt_archived) but plan text says archived prompts selectable — reviewer to settle against spec.
- No test for 'model without temperature support disables field' on real data (catalog has none); unit/integration tests monkeypatch.
- Config screen: merged overlap meta takes unit from count strategy -> title/basic show 'count' not 'characters' (backend ui_fields merge / chunking_defaults).
- backend/app/snapshots.py: when prompt_version_ids overrides a selector, snapshot prompts holds the pinned version but config.effective keeps the old selector -> inconsistent record; fix in review round (effective must reflect the override).
- Retrieval preview via route always 422 (no index_variant_id param, per spec) — check with reviewer whether acceptable until T11.

## Tests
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

## Release
none

## Ledger
none
