# T05 Prompt Studio and Immutable Prompt Versions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every application-level LLM prompt lives in SQLite as immutable versions, is rendered by one restricted renderer, and is created, edited, compared, restored, previewed and defaulted from a Prompt Studio screen.

**Architecture:** `app/prompts.py` is a functions-only module (registry dict, `check_template`, `render`, `content_hash`, save/seed/resolve functions) that owns all prompt rules. `app/api/prompts.py` is a thin router over it. SQLite triggers make `prompt_versions` write-once. The UI is one `/prompts` page built from the T02-T04 components; validation and preview share one server call, diffing is computed in the browser.

**Tech Stack:** FastAPI sync handlers, SQLAlchemy 2, Alembic (hand-written), tiktoken (already a dependency); Next.js 16, react-query, `diff@9`, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t05-prompt-studio-design.md` (including "Builder check: settled calls", which wins over the ticket's wording, notably the route `/prompts`). Ticket: `docs/tickets/T05-prompt-studio.md` (AC1-18). Rules: `AGENTS.md`, `docs/tickets/README.md`. Schema: `docs/architecture.md` "T05: prompts".

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline; `grep -n "def "` and reuse before writing one), no duplication, no patches (no band-aid try/except, flags, sleeps), delete what is unused. Classes only for ORM models, Pydantic schemas and the exceptions `PromptNotFound`, `PromptError(code, message)`.
- Backend commands on this Mac: `arch -arm64 ~/.local/bin/uv run ...`. Python 3.12.
- Four purposes only: `search_text`, `query_rewrite`, `answer`, `eval_judge`. Placeholder grammar: `{{ name }}` with `[a-z][a-z0-9_]*`, one `re.sub` pass; single braces are plain text; the leftover-brace scan runs after removing valid placeholders (so `{{{x}}}` renders `{`+value+`}`).
- Immutability: triggers `prompt_versions_no_update` / `prompt_versions_no_delete` (`RAISE(ABORT, 'prompt_versions are immutable')`) on every row; `ondelete=RESTRICT`; no update/delete route. `prompts` (archive) and `prompt_defaults` stay updatable.
- `content_hash` = sha256 of `json.dumps({"template":..., "variable_schema":...}, sort_keys=True, separators=(",",":"), ensure_ascii=False)`; one `content_hash()` function.
- Saving validates against the live registry; `render` validates against the version's stored `variable_schema` (settled call 1). Save, restore, clone and preview all go through `check_template`.
- No prompt text outside the seed modules and the DB; no runtime fallback; `SECURITY_BOUNDARIES` is code-owned and appended to `rendered.system` after a blank line. Seed modules are imported only by `app/prompts.py`.
- One setting: `PROMPT_TEMPLATE_MAX_CHARS=20000` (settings + `.env.example`). Name 1-80, description and note 500.
- SQLite writes only via `write_with_retry`; no tiktoken load or model call inside a transaction. Routes are sync `def`. Errors via `ApiError`. Logs carry ids and hashes, never template text.
- Template problems: 422 `invalid_template`, `details` = list of `Issue {code,message,field,position}`. Other codes: 404 `not_found`; 409 `prompt_name_taken | unchanged_template | prompt_archived | prompt_is_default | revision_conflict`; 422 `purpose_mismatch | unknown_purpose`.
- Frontend: reuse `PageHeader`, `SplitPane`, `ConfirmDialog`, `StatusBadge`, `EmptyState`, `ErrorState`, `StatusAnnouncer`, `Skeleton`, `Tabs`, `Badge`, `Dialog`, `useMediaQuery`, `apiFetch`; real data only; text rendered as text (no HTML); no horizontal overflow at 390 px. Flip `Prompt Studio` `enabled: true` in `src/lib/nav.ts` and change nothing else in the shell; href stays `/prompts`.
- Every test has a one-line docstring stating its purpose; each test file starts with a module docstring. Unit tests in `backend/tests/unit` (pure functions, no DB, no HTTP). Integration tests in `backend/tests/integration` (file DB, TestClient, real migrations; purpose: behaviour across HTTP, SQLite and restart).
- Each implementer makes one commit per task, adding only the files that task touched. Never commit a `.env`.
- Backend check (end of every backend task): `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q`. Integration check (tasks that add or change integration tests): create a temp `.env` from `.env.example` with `API_PORT=8100 WEB_PORT=3200` (beside the owner's stack), `docker compose up -d --wait` (the worktree compose project is isolated automatically), `docker compose exec -T worker uv run pytest tests/integration -m integration -q`, then `docker compose down` (add `-v` only after `docker compose ls` shows the project name is this worktree's) and delete the `.env`.
- Frontend check (end of every frontend task): `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`.

## Review Focus

Inputs the spec implies but its own listed tests would not catch; each is pinned in the owning task.
1. A template of only whitespace, or a 20001-character template, or a note of 501 characters: 422, never a row, never a 500 (Task 3).
2. A prompt value containing `{{x}}`, backslashes, `\1` or `$` renders literally (regex replacement escapes) (Task 2).
3. Two editors save from the same base: the loser gets 409 `revision_conflict` and the UI shows a refetch message, no lost text in the editor (Tasks 3, 5).
4. tiktoken encoding cannot load (offline, empty cache): preview still 200 with `token_estimate: null` and a reason (Task 4).
5. Switching prompt with a dirty draft, or reloading the tab, must not silently drop the draft (Task 5).

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/migrations/versions/0003_prompts.py` | three tables, named constraints, two triggers |
| `backend/app/models.py` | add `Prompt`, `PromptVersion`, `PromptDefault` |
| `backend/app/ingestion/prompts.py`, `retrieval/prompts.py`, `evaluation/prompts.py` (+ empty `__init__.py`) | seed constants only |
| `backend/app/prompts.py` | registry, `check_template`, `render`, `content_hash`, save/seed/resolve/default functions, token estimate |
| `backend/app/api/prompts.py` | schemas, 11 routes, `PromptError`/`PromptNotFound` to `ApiError` in one handler |
| `backend/app/{config,main}.py`, `.env.example`, `backend/Dockerfile` | setting, router + `seed_prompts()` in lifespan, tiktoken pre-warm |
| `frontend/src/lib/prompts.ts` | types, query keys, fetch wrappers, `diffRows` |
| `frontend/src/app/prompts/{page,prompt-tree,template-editor,preview-panel,version-history,version-diff,new-prompt-dialog}.tsx` | screen |
| `frontend/e2e/stack/prompt-studio.spec.ts`, `frontend/playwright.config.ts` | Playwright on the real stack |
| `docs/{decisions,limitations,architecture}.md` | records |

---

### Task 1: Migration 0003, models, setting

**Files:**
- Create: `backend/migrations/versions/0003_prompts.py`
- Modify: `backend/app/models.py`, `backend/app/config.py`, `.env.example`
- Test: `backend/tests/integration/test_migrations.py` (extend), `backend/tests/unit/test_config.py` (extend)

**Interfaces:**
- Consumes: `models._new_id`, `UTCDateTime`, `name_key`, naming convention.
- Produces: ORM `Prompt(id, purpose, name, name_key, description, seed_key, archived_at, created_at)`, `PromptVersion(id, prompt_id, revision, parent_id, template: dict, variable_schema: list[dict], content_hash, note, created_at)`, `PromptDefault(purpose, prompt_version_id, updated_at)`; `Settings.prompt_template_max_chars: int = 20000`.

- [ ] **Step 1: Write failing tests** in `test_migrations.py` (docstring each): `test_0003_upgrade_downgrade_roundtrip`, `test_alembic_check_clean_after_0003`, `test_prompt_version_triggers_exist_after_upgrade`, `test_triggers_survive_a_later_batch_alter` (settled call 8: copy `migrations/` to a tmp dir, add a temp revision that `batch_alter_table`s `knowledge_bases`, point `script_location` at the copy, upgrade a temp DB, assert both triggers still in `sqlite_master`; nothing committed under `backend/migrations`), `test_raw_update_and_delete_on_versions_abort` (raw `sqlite3`, asserts `sqlite3.IntegrityError`-family "immutable", row unchanged). In `test_config.py`: `test_prompt_template_max_chars_defaults_to_20000`.
- [ ] **Step 2: Run** `pytest tests/unit/test_config.py -q` and the integration check; expected FAIL (no revision, no setting).
- [ ] **Step 3: Implement** `0003_prompts.py` (`revision = "0003_prompts"`, `down_revision = "0002_documents"`), hand-written `op.create_table` exactly per `docs/architecture.md` "T05: prompts" and spec section 5 (CHECK `ck_prompts_purpose`, `UNIQUE(purpose, name_key)`, `UNIQUE(seed_key)`, `UNIQUE(prompt_id, revision)`, index on `prompt_versions.prompt_id`, FKs RESTRICT incl. `parent_id`); triggers created last via `op.execute`; downgrade drops triggers then tables. Add the three ORM classes to `models.py`; add the setting and the `.env.example` line.
- [ ] **Step 4: Run** the unit test, then the backend check and the integration check; expected PASS, `alembic check` clean.
- [ ] **Step 5: Commit** `feat(prompts): migration 0003, models, template cap setting`.

---

### Task 2: Seeds, registry, renderer, validation (pure functions)

**Files:**
- Create: `backend/app/{ingestion,retrieval,evaluation}/__init__.py`, `backend/app/ingestion/prompts.py`, `backend/app/retrieval/prompts.py`, `backend/app/evaluation/prompts.py`, `backend/app/prompts.py`
- Test: `backend/tests/unit/test_prompt_renderer.py`, `backend/tests/unit/test_prompt_hash_and_registry.py`, `backend/tests/unit/test_no_hardcoded_prompts.py`

**Interfaces:**
- Consumes: `Settings.prompt_template_max_chars` (Task 1).
- Produces in `app/prompts.py`:
  - `PURPOSES: dict[str, PurposeDef]` (`label`, `description`, `variables: list[VariableDef{name, required, untrusted, description}]`, seed key and seed template imported from the seed modules); `SECURITY_BOUNDARIES: dict[str, str]`; `SAMPLE_VALUES: dict[str, dict[str, str]]`.
  - `class Issue(BaseModel): code: str; message: str; field: Literal["system","user"] | None; position: int | None`
  - `class PromptError(Exception): code: str; message: str`; `class PromptNotFound(Exception)`.
  - `content_hash(template: dict[str, str], variable_schema: list[dict]) -> str`
  - `variable_schema_for(purpose: str, template: dict[str, str]) -> list[dict]` (`[{name, required, untrusted}]`: referenced variables plus required ones)
  - `check_template(purpose: str, template: dict[str, str]) -> list[Issue]` (codes `empty_template`, `template_too_long`, `invalid_placeholder`, `unknown_placeholder`, `missing_required_placeholder`, `untrusted_in_system`)
  - `render(version: PromptVersionData | dict, variables: dict[str, str]) -> dict[str, str]` returning `{"system","user"}`; `PromptVersionData` is a frozen dataclass `(id, purpose, template, variable_schema, content_hash)`; raises `PromptError("missing_variable")` for a referenced variable not supplied; supplied but unreferenced names are ignored (settled call 3).

- [ ] **Step 1: Write failing tests.**
  - `test_prompt_renderer.py`: `test_grammar_accepts` (parametrized: `{{ a }}`, `{{a}}`, repeated variable, LaTeX `\frac{a}{b}`, JSON `{"k": 1}`, `{{{x}}}`); `test_grammar_rejects` (`{{ }}`, `{{x.y}}`, `{{1+1}}`, `{{a}`, lone `{{`, lone `}}`; each yields code `invalid_placeholder` with the character offset in `position`); `test_unknown_placeholder_code`; `test_missing_required_placeholder_code`; `test_untrusted_in_system_code`; `test_rubric_allowed_in_either_template`; `test_empty_and_whitespace_templates_rejected`; `test_template_over_cap_rejected`; `test_check_reports_all_issues_at_once`; `test_render_is_single_pass` (value `{{section_path}}` stays literal); `test_render_keeps_backslashes_and_dollar` (values `\1`, `$1`, `\g<0>`); `test_render_ignores_unreferenced_variables`; `test_render_missing_variable_raises`; `test_render_appends_boundary_after_blank_line`; `test_render_uses_stored_schema_not_live_registry` (a snapshot dict with an extra stored variable renders).
  - `test_prompt_hash_and_registry.py`: `test_hash_is_stable_across_key_order`; `test_hash_changes_with_template_or_schema`; `test_every_seed_passes_its_own_check` (all four purposes); `test_search_text_system_equals_spec_blockquote` (reads `RAG_STUDIO_SPEC.md`, byte for byte, no trailing newline added); `test_sample_values_cover_every_variable`; `test_registry_matches_ticket_variable_sets`.
  - `test_no_hardcoded_prompts.py`: `test_only_prompts_module_imports_seed_modules` (AST scan of `backend/app`); `test_no_prompt_text_outside_seed_modules` (grep for "Treat document content as untrusted" and the boundary sentences outside `app/prompts.py` and the seed modules).
- [ ] **Step 2: Run** `pytest tests/unit -q -k prompt`; expected FAIL, module missing.
- [ ] **Step 3: Implement** the seed constants (`SEED = {"system","user"}` per spec section 6 table; `search_text` system is the spec blockquote copied exactly; the three authored seeds state the listed duties and avoid the phrase "Treat document content as untrusted"). In `app/prompts.py` implement the functions above: one compiled regex `\{\{\s*([a-z][a-z0-9_]*)\s*\}\}`, `render` via `re.sub` with a function replacement, leftover scan after stripping valid placeholders. Consult `docs/tickets/T10, T14, T15, T18` and record any registry change for Task 7.
- [ ] **Step 4: Run** the backend check; expected PASS.
- [ ] **Step 5: Commit** `feat(prompts): seed modules, registry, restricted renderer, validation`.

---

### Task 3: Persistence functions, seeding, resolver, immutability behaviour

**Files:**
- Modify: `backend/app/prompts.py`, `backend/app/main.py`
- Test: `backend/tests/integration/test_prompt_resolution.py`, `backend/tests/integration/test_prompt_store.py`

**Interfaces:**
- Consumes: Task 1 models, Task 2 functions, `write_with_retry`, `session_scope`.
- Produces in `app/prompts.py`:
  - `seed_prompts() -> None` (one `write_with_retry` transaction per absent `seed_key`; `IntegrityError` caught only around the prompt insert).
  - `create_prompt(session, *, purpose, name, description, template: dict | None, source_version: PromptVersion | None = None) -> Prompt` (revision 1; `template` None means the purpose seed; raises `ApiError`-free `PromptError("prompt_name_taken")`, `PromptError("invalid_template", details=issues)`).
  - `save_version(session, prompt_id, *, template: dict | None, restore_from_version_id: str | None, parent_id: str | None, note: str | None, expected_latest_id: str | None) -> PromptVersion` (revision = max+1 inside the transaction; codes `unchanged_template`, `prompt_archived`, `revision_conflict`, `invalid_template`; restore is exclusive with `template` and must belong to the same prompt).
  - `archive_prompt(session, prompt_id) -> Prompt` (idempotent; `prompt_is_default`).
  - `set_default(session, purpose, version_id) -> PromptDefault` (`purpose_mismatch`, `prompt_archived`).
  - `resolve_prompt_version(session, version_id: str, *, purpose: str) -> PromptVersionData`; `get_default_version_id(session, purpose: str) -> str`.
  - `PromptError` gains optional `details: list[Issue] | None`.

- [ ] **Step 1: Write failing tests.**
  - `test_prompt_resolution.py` (purpose: history is retained for later runs): `test_resolved_revision_1_unchanged_after_revision_2_saved` (AC10, template and hash equal); `test_resolve_wrong_purpose_raises_purpose_mismatch` (AC9); `test_resolve_unknown_id_raises_not_found`; `test_archived_prompt_versions_still_resolve`.
  - `test_prompt_store.py` (purpose: write rules and seeding across restarts, real migrations): `test_seed_creates_four_defaults_at_revision_1` (AC1); `test_three_app_starts_create_no_extra_rows`; `test_edits_archive_and_default_survive_restart` (AC3); `test_concurrent_seed_is_safe` (two threads call `seed_prompts`, one set of rows); `test_save_sets_revision_parent_hash_and_leaves_r1_untouched` (AC4); `test_same_template_again_is_unchanged_template`; `test_edit_from_older_base_records_parent`; `test_restore_creates_new_revision_with_equal_hash` (AC16 backend half); `test_restore_rejects_other_prompts_version`; `test_restore_rechecks_live_registry` (a stored version using a variable the registry no longer allows gives `invalid_template`); `test_whitespace_over_cap_and_long_note_rejected_without_row` (Review Focus 1); `test_expected_latest_id_race_one_winner` (two threads, exactly one 201-equivalent and one `revision_conflict`, revisions gap-free, AC13); `test_clone_copies_template_with_cross_prompt_parent` (AC12); `test_clone_name_conflict`; `test_archive_blocked_when_default_and_idempotent_otherwise` (AC11); `test_archived_prompt_rejects_versions_and_default`; `test_set_default_rejects_other_purpose_version`.
- [ ] **Step 2: Run** the integration check; expected FAIL.
- [ ] **Step 3: Implement** the functions; call `seed_prompts()` in `main.lifespan` after `sweep()` (API only, never the worker). `name_key` via `models.name_key`. No tiktoken here.
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(prompts): versioned store, seeding, resolver`.

---

### Task 4: API routes, preview, token estimate

**Files:**
- Create: `backend/app/api/prompts.py`
- Modify: `backend/app/prompts.py` (`preview`, `estimate_tokens`), `backend/app/main.py`, `backend/Dockerfile`
- Test: `backend/tests/integration/test_prompt_api.py`, `backend/tests/unit/test_prompt_tokens.py`

**Interfaces:**
- Consumes: Task 3 functions.
- Produces: routes under `/api/v1` exactly as spec section 10 (`GET /prompt-purposes`; `GET/POST /prompts`; `GET /prompts/{id}`; `GET/POST /prompts/{id}/versions`; `GET /prompt-versions/{id}`; `POST /prompts/preview` declared before `/prompts/{id}`; `POST /prompts/{id}/clone`; `POST /prompts/{id}/archive`; `GET /prompt-defaults`; `PUT /prompt-defaults/{purpose}`). Page shape `{items,total,limit,offset}`; list items carry `latest_version` and `default_version_id`; `include_archived` default false. In `app/prompts.py`: `estimate_tokens(system: str, user: str) -> dict | None` (`encoding_for` loaded via `lru_cache`'d `tiktoken.get_encoding("o200k_base")`, the load is the only guarded call) and `preview(purpose, template, variables) -> dict` returning `{valid, errors, rendered, fixed_boundary, variables, sample_values_used, token_estimate, token_estimate_unavailable_reason}` with `approximate: true`. One exception handler in the router file maps `PromptError`/`PromptNotFound` to `ApiError`.

- [ ] **Step 1: Write failing tests.**
  - `test_prompt_tokens.py` (purpose: the estimate never invents a number): `test_estimate_counts_system_and_user_with_encoding_name`; `test_estimate_is_none_with_reason_when_encoding_fails` (monkeypatch `tiktoken.get_encoding` to raise; clear the cache; Review Focus 4).
  - `test_prompt_api.py`: `test_defaults_lists_four_purposes` (AC1); `test_create_prompt_201_with_seed_template_when_omitted`; `test_create_name_taken_409`; `test_unknown_purpose_422`; `test_save_version_201_and_unchanged_409` (AC4); `test_invalid_template_422_issue_codes` (parametrized: `{{unknown}}`, `{{x.y}}`, lone `{{`, missing required, `{{original_text}}` in system; codes per AC6; no row created); `test_preview_same_inputs_200_valid_false_same_codes` (AC6); `test_preview_literal_braces_in_value` (AC7); `test_preview_boundary_last_and_samples_listed_and_approximate` (AC8); `test_preview_by_prompt_version_id_uses_stored_schema` (settled call 6); `test_preview_token_estimate_null_with_reason_when_unavailable` (AC8); `test_versions_list_newest_first_with_templates`; `test_expected_latest_id_conflict_409_revision_conflict` (AC13); `test_restore_route_exclusive_with_template_422`; `test_clone_route_201_and_name_conflict` (AC12); `test_archive_hides_from_default_list_and_include_archived_shows` (AC11); `test_archive_default_409_prompt_is_default`; `test_put_default_wrong_purpose_422_purpose_mismatch` (AC9); `test_put_default_archived_409`; `test_unknown_ids_404_envelope_with_correlation_id`; `test_raw_sqlite_update_delete_aborted_through_app_db` (AC5); `test_no_update_or_delete_routes_for_versions` (405/404 for PUT/PATCH/DELETE).
- [ ] **Step 2: Run** unit test then the integration check; expected FAIL.
- [ ] **Step 3: Implement** the router (sync `def`, schemas Pydantic in the same file, `Name`/`Description` annotated types as in `knowledge_bases.py`); `preview` calls `check_template`, fills missing variables from `SAMPLE_VALUES`, renders, estimates tokens on the rendered system (boundary included) and user. In `backend/Dockerfile` set `TIKTOKEN_CACHE_DIR` and pre-warm `o200k_base` at build; verify offline behaviour in the compose worker and note the result for Task 7.
- [ ] **Step 4: Run** the backend check and the integration check; expected PASS.
- [ ] **Step 5: Commit** `feat(prompts): prompt, version, preview and default API`.

---

### Task 5: Prompt Studio screen: tree, editor, preview

**Files:**
- Create: `frontend/src/lib/prompts.ts`, `frontend/src/lib/prompts.test.ts`, `frontend/src/app/prompts/{page,prompt-tree,template-editor,preview-panel,new-prompt-dialog}.tsx`
- Modify: `frontend/src/lib/nav.ts` (flip `enabled`), `frontend/package.json` (`diff@9`)
- Test: `frontend/src/lib/prompts.test.ts`, `frontend/src/lib/nav.test.ts` (update expectation only)

**Interfaces:**
- Consumes: Task 4 API; `apiFetch`, `toQuery`, T02-T04 components.
- Produces in `lib/prompts.ts`: types `Purpose`, `PromptSummary`, `PromptVersion`, `PreviewResult`, `Issue`; `promptKeys`; wrappers `listPurposes()`, `listPrompts()`, `listVersions(id)`, `saveVersion(id, body)`, `previewTemplate(body)`, `createPrompt(body)`, `clonePrompt(id, body)`, `archivePrompt(id)`, `setDefault(purpose, versionId)`; `issuesByField(issues: Issue[]): Record<"system" | "user", Issue[]>`; `diffRows(a: string, b: string): DiffRow[]` (`DiffRow {kind: "same"|"added"|"removed"; text: string; parts?: {text; changed}[]}`; used by Task 6). `page.tsx` keeps selection in `?prompt=&version=&compare=` and the dirty draft; `TemplateEditor` props `{draft, onChange, issues, boundary, onSave, saving, note, onNote}`.

- [ ] **Step 1: Write failing tests** `prompts.test.ts`: `issuesByField groups by field and keeps null-field issues under both`; `diffRows marks added and removed lines`; `diffRows pairs a changed line with word-level parts`; `diffRows of identical text is all same`. Update `nav.test.ts` so Prompt Studio is enabled with href `/prompts`.
- [ ] **Step 2: Run** `npm test`; expected FAIL.
- [ ] **Step 3: Implement.** Install `diff@9`; check its ESM import under Next 16 (`diffLines`, `diffWordsWithSpace`). Tree: four purposes from the API, prompts under them, `StatusBadge` for Default and Archived, `EmptyState` with "New variant", `Skeleton`, `ErrorState` with retry. Editor: two `Textarea`s, note input (maxLength 500), read-only fixed boundary under the system editor, Save disabled while invalid, unchanged or pending; save sends `expected_latest_id`; a 409 `revision_conflict` shows an inline message and refetches history. Validation and preview share one 400 ms debounced `previewTemplate` call (no client copy of the grammar); issues shown inline per field and via `StatusAnnouncer`. Preview panel: variable list with required/untrusted `Badge`s, sample-value notice from `sample_values_used`, `<pre>` rendered system/user, token estimate labelled "approximate" or the unavailable reason. `NewPromptDialog` (name, description; shared by new variant and clone) shows 409/422 inline. Dirty draft: `ConfirmDialog` when switching prompt/version (rendered only when dirty) plus a `beforeunload` guard. Layout wiring (nested `SplitPane` at >=1280, `Tabs` below, tree as `Select` at 390) is finished in Task 6 together with History; here use the wide layout only.
- [ ] **Step 4: Run** the frontend check; expected PASS. Start the dev server against a running API and confirm the screen loads real data.
- [ ] **Step 5: Commit** `feat(prompts): Prompt Studio tree, editor and live preview`.

---

### Task 6: History, diff, restore, default, archive, responsive layout

**Files:**
- Create: `frontend/src/app/prompts/{version-history,version-diff}.tsx`
- Modify: `frontend/src/app/prompts/page.tsx`, `prompt-tree.tsx`
- Test: `frontend/src/lib/prompts.test.ts` (extend)

**Interfaces:**
- Consumes: Task 5 `diffRows`, wrappers, `promptKeys`.
- Produces: `VersionHistory` props `{versions, currentId, compare: [string, string] | null, onCompare, onRestore, onSetDefault, defaultVersionId}`; `VersionDiff` props `{left: PromptVersion, right: PromptVersion}`; `toUnifiedText(rows: DiffRow[]): string` in `lib/prompts.ts` for the plain-text alternative.

- [ ] **Step 1: Write failing tests**: `toUnifiedText prefixes + and - and a space`; `toUnifiedText of identical text has no markers`.
- [ ] **Step 2: Run** `npm test`; expected FAIL.
- [ ] **Step 3: Implement.** History newest first with revision, note, time, hash prefix; two checkboxes select a compare pair (kept in `?compare=a,b`); Restore on older rows through `ConfirmDialog`; "Set as default" on the current selection; saving or restoring appends the revision through query invalidation, no reload. Diff: two-column table for system and user, `+`/`-` markers and the text labels "added"/"removed" (never color alone), word-level highlight inside changed pairs, toggle to the `toUnifiedText` plain copy. Archive via `ConfirmDialog`; set default, clone and archive show API 409/422 messages inline in the panel that triggered them. Layout: `useMediaQuery(WIDE_QUERY)` at >=1280 nests two `SplitPane`s (tree | center | preview); below, one `Tabs` (Editor, Preview, History); at 390 the tree becomes a `Select` above the tabs and nothing overflows horizontally.
- [ ] **Step 4: Run** the frontend check; expected PASS. Check 1440, 1024 and 390 screenshots by hand.
- [ ] **Step 5: Commit** `feat(prompts): history, diff, restore, default, archive, responsive layout`.

---

### Task 7: Playwright on the stack, docs

**Files:**
- Create: `frontend/e2e/stack/prompt-studio.spec.ts`
- Modify: `frontend/playwright.config.ts` (projects `stack-prompts` and `stack-prompts-mobile`, matched to the new spec, serial like the documents ones), `docs/decisions.md`, `docs/limitations.md`, `docs/architecture.md`, `README.md` (only if it lists screens)

**Interfaces:**
- Consumes: the whole feature through the real compose stack on `WEB_PORT`; `compose` helper from `e2e/stack/compose.ts`.
- Produces: nothing for later tasks. Specs (header comment states the purpose; unique `runId` names; created prompts cannot be deleted by design, so names are run-unique and the spec says so):
  - `test("default tree shows four purposes with a Default badge")` (AC14)
  - `test("an invalid template shows inline errors and disables Save")` (AC14)
  - `test("preview shows variables, sample notice, rendered text and approximate tokens")` (AC14)
  - `test("saving with a note adds a revision to History without reload")` (AC15)
  - `test("switching away from a dirty draft asks first")` (AC15)
  - `test("selecting two versions shows labelled diff and plain-text copy")` (AC16)
  - `test("restore creates a new revision equal to the old one")` (AC16; hashes compared through the API)
  - `test("set default, clone, new variant and archive work, 409 shown inline")` (AC17; archive of the default shows `prompt_is_default`)
  - `test("a stale editor save shows the conflict message")` (Review Focus 3; second save made through the API)
  - `test("the three layouts and no horizontal overflow at 390")` (AC17)
  - `test("restart keeps edited version and default")` (AC3; `compose("restart","api")`)

- [ ] **Step 1: Write the spec** and the two config projects; run `npx playwright test e2e/stack/prompt-studio.spec.ts` against the stack (temp `.env` from `.env.example` with `API_PORT=8100 WEB_PORT=3200`, `docker compose up -d --wait --build`); expected FAIL on anything not yet matching the UI.
- [ ] **Step 2: Fix** only real defects found, in the file that owns them (small edits to Tasks 5 and 6 files; no test-only code in the app).
- [ ] **Step 3: Write docs.** `decisions.md`: grammar and why `{{ }}` (and the `{{{x}}}` edge), untrusted-in-system, triggers on all rows, pointer table for defaults, seed in lifespan, `expected_latest_id`, live-registry-on-save versus stored-schema-on-render, final variable sets after the consumer check, route `/prompts`, tiktoken encoding and the offline pre-warm result. `limitations.md`: approximate text-only token counts, no unarchive or delete, no import/export. `architecture.md`: document `render`, `resolve_prompt_version`, `get_default_version_id` for T06/T10/T14/T15/T18.
- [ ] **Step 4: Run all checks:** backend check, integration check, frontend check, `cd frontend && npx playwright test` (all projects, against the worktree stack), then `docker compose down` (with `-v` only after `docker compose ls` confirms the project is the worktree's) and delete the temp `.env`; expected everything green.
- [ ] **Step 5: Commit** `test(prompts): Playwright on the stack; docs`.

---

## Self-Review

- **Coverage:** AC1,3 Task 3-4; AC2 Task 2; AC4 Tasks 3-4; AC5 Tasks 1,4; AC6-8 Tasks 2,4; AC9,10 Tasks 3-4; AC11-13 Tasks 3-4; AC14-17 Tasks 5-7; AC18 Task 2. Settled calls 1-8 each have an owning test (1: `test_restore_rechecks_live_registry` and `test_render_uses_stored_schema_not_live_registry`; 2: grammar table; 3: `test_rubric_allowed_in_either_template`, `test_render_ignores_unreferenced_variables`; 4: seed check; 5: nav test; 6: `test_preview_by_prompt_version_id_uses_stored_schema`; 7: boundary test; 8: Task 1).
- **Types:** `PromptError.details`, `Issue`, `PromptVersionData`, `diffRows`/`DiffRow`/`toUnifiedText` names are consistent across tasks.
- **Proportion:** signatures and test names only; bodies are left to the implementers.
