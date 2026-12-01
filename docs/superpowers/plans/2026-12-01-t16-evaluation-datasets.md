# T16 Evaluation datasets Implementation Plan

> **For agentic workers:** use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax. Work in a git worktree; do not commit unless the owner asks.

**Goal:** versioned, immutable evaluation datasets whose ground truth is anchored to the source PDF (not to chunk ids): migration with immutability triggers, validation, canonical hash, diff, CSV/JSON import, routes, a verified 24-case Transformer seed with `verify_dataset.py`, and the `/evaluations` UI (list, editor, history with diff, import).

**Spec:** `docs/superpowers/specs/2026-12-01-t16-evaluation-datasets-design.md` (section numbers below refer to it). Ticket: `docs/tickets/T16-evaluation-datasets.md`. The contracts table of `docs/implementation-plan.md` wins over ticket text. The spec's "my call" list (seed under `backend/app/evaluation/`, limit/offset paging, archive route, manifest `format`, identical-hash no-op across the whole dataset, no client-side rule duplication, no per-case routes) is binding for this plan.

**Binding rules (AGENTS.md):** functions first; classes only for Pydantic schemas and ORM models; no managers, repositories, factories or wrappers; a helper used once stays inline; grep `def ` before writing a helper and reuse (`canonical_hash`, `write_with_retry`, `ApiError`, `Page`, `NOTE_MAX_CHARS`); no try/except band-aids; SQLite writes via `write_with_retry` (BEGIN IMMEDIATE); no transaction across a file or network call; every test has a one-line docstring; ruff and format pass; no secrets, no `.env` printing; never commit the PDF or `examples/data/`.

**NO OPENAI, NO LLM:** nothing in this ticket calls a model. There is no `live` test. **Lesson 1 (paid one-shot live test writes its results before asserting)** does not apply because nothing here is paid; if a later change adds a paid test, it must create its output folder and write the results before it asserts. **Lesson 2:** every UI task below quotes the exact SVG element to match.

**Test commands**

```bash
cd backend && uv run pytest tests/unit -q -k dataset                       # unit (arm64 uv on Apple silicon; a Rosetta x86_64 uv cannot install onnxruntime)
cd backend && uv run ruff check . && uv run ruff format --check .
API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_FAKE_AI=1 docker compose up -d --build --wait   # worktree stack; never pass -p openrag
docker compose exec -T worker uv run pytest tests/integration -m integration -k dataset -q    # integration needs redis + chroma, so it runs in the worktree's compose worker
cd backend && uv run pytest -m slow -k verify_dataset -q                   # host; needs examples/data/attention-is-all-you-need.pdf
cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run
cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=stack-datasets --workers=1   # then -tablet, -mobile
python3 examples/download_transformer_paper.py                             # sample paper into examples/data/ (git-ignored), prints sha256 and the arXiv listing
```

Checklist of tasks: [ ] 1 Migration, models, triggers, settings, [ ] 2 Pure dataset functions, [ ] 3 Save, import and routes, [ ] 4 Seed dataset and verify_dataset.py, [ ] 5 Frontend list and import, [ ] 6 Frontend editor, history and diff, [ ] 7 E2E and docs.

Dependencies to add: **none** (`pymupdf` is in `backend/pyproject.toml:21`, locked 2.2; `diff` ^9.0.0 is in `frontend/package.json:18`, locked 9.0.0; `python-multipart` is in `pyproject.toml:10`). Do not run `npm install` of anything new.

Facts for the whole plan (spec section 2): downloaded edition is arXiv `1706.03762v7`, stamp `arXiv:1706.03762v7  [cs.CL]  2 Aug 2023`, file `examples/data/attention-is-all-you-need.pdf`, sha256 `bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697`, 15 pages of 612 x 792 pt, rotation 0; `pymupdf.Page.search_for(text, *, clip=None, quads=False, flags=None, textpage=None) -> list[Rect]` (pymupdf 2.2), case-insensitive, several rects for a multi-line quote.

---

### Task 1 Migration, models, triggers, settings

Vertical slice: the three tables and everything later tasks import. Files:

- Modify `backend/app/models.py`: `EvaluationDataset`, `DatasetVersion`, `EvaluationCase` (spec section 3: columns, `UNIQUE(name)`, `UNIQUE(dataset_id, revision)`, `UNIQUE(dataset_id, content_hash)`, `UNIQUE(version_id, case_id)`, `UNIQUE(version_id, position)`, CHECKs on `revision >= 1`, `modality`, `difficulty`; index on `dataset_versions.dataset_id` and `evaluation_cases.version_id`; `ondelete="RESTRICT"`). Put `MODALITIES = ("text","diagram","formula","table","cross_section","mixed","none")` and `DIFFICULTIES = ("easy","medium","hard")` where the models can import them without a cycle (build the CHECK text from them the way `0003_prompts.py` builds `_PURPOSES`); the constants live in `app/models.py` and `app/evaluation/datasets.py` imports them.
- Create `backend/migrations/versions/0013_evaluation_datasets.py` (`revision = "0013_evaluation_datasets"`, `down_revision = "0012_conversations"`, `op.f(...)` names, no batch mode). After the tables, a loop over `("dataset_versions", natural_keys_versions)` and `("evaluation_cases", natural_keys_cases)` creating `{table}_no_update`, `{table}_no_delete` (BEFORE UPDATE / DELETE, `SELECT RAISE(ABORT, '{table} are immutable')`) and `{table}_no_replace` (BEFORE INSERT `WHEN EXISTS (SELECT 1 FROM {table} WHERE id = NEW.id OR ...)`): copy the loop of `0004_config.py:77-100` including its comment about why REPLACE needs the third trigger (REPLACE deletes without firing DELETE triggers). `downgrade` drops the six triggers first, then the tables in reverse order (cases, versions, datasets).
- Modify `backend/app/config.py`: `dataset_max_cases: int = 500`, `dataset_import_max_bytes: int = 2_097_152`; modify `.env.example` (comment style of the neighbouring sections: `DATASET_MAX_CASES`, `DATASET_IMPORT_MAX_BYTES`).
- Tests (write first): `backend/tests/unit/test_config.py` (the two defaults); `backend/tests/integration/test_dataset_migration.py` (file-backed DB via the `alembic` fixture of `test_migrations.py`): head is `0013_evaluation_datasets`; the three tables exist with the unique constraints (inspect `get_unique_constraints`); `PRAGMA foreign_key_check` empty (AC1); `alembic check` shows no drift; downgrade then upgrade works and removes then restores the triggers (`sqlite_master`); then, with real rows inserted by plain INSERT through `sqlite3` with `PRAGMA foreign_keys=ON`: `UPDATE`, `DELETE`, `INSERT OR REPLACE` with the same `id`, and `INSERT OR REPLACE` with the same natural key each fail with `immutable` for BOTH `dataset_versions` and `evaluation_cases` (parametrised, 8 cases); a plain INSERT of a new case into an existing version succeeds only inside the save flow's rules (the trigger does not block a fresh row); a duplicate name on `evaluation_datasets` fails the unique constraint; `archived_at` UPDATE on `evaluation_datasets` works (no trigger there).

Steps:

- [ ] Write the tests above; run `cd backend && uv run pytest tests/unit -q -k "config"` and see the config test fail.
- [ ] Implement models, migration, settings.
- [ ] `cd backend && uv run pytest tests/unit -q -k config`, then `docker compose exec -T worker uv run pytest tests/integration -m integration -k "dataset_migration or migrations" -q` (the existing `test_migrations.py` drift check must stay green).
- [ ] `cd backend && uv run ruff check . && uv run ruff format --check .`

Done when: migration upgrades, downgrades and re-upgrades on a file DB; no drift; eight immutability probes abort; ruff clean.

### Task 2 Pure dataset functions

Files: Create `backend/app/evaluation/datasets.py` (functions and Pydantic models only, no DB, no I/O; spec sections 4 and 6):

- Models: `BBox`, `Element`, `Anchor`, `Case`, `ManifestEntry`, `Rubric` (`extra="forbid"`, limits as spec section 4); `Issue` (a small Pydantic model `{index, case_id, path, code, message}`, the shape of `PromptError` details in `app/prompts.py`: grep it first and reuse its model if it is generic).
- `validate_cases(raw_cases: list[dict], manifest: list[dict]) -> tuple[list[Case], list[ManifestEntry], list[Issue]]`: one function; per-case `TypeAdapter(Case)` errors mapped to bracket paths (`cases[3].evidence_anchors[0].page`), then the cross-case rules (answerable/anchors, duplicate id, parent unknown/self/cycle, forward parent allowed, anchor sha not in manifest, `page_required`, `bbox_not_pdf`, `anchor_unlocated`, `too_many_cases`, `no_cases`, `manifest_invalid`). Limits come from `get_settings()`.
- `content_hash(cases, manifest, rubric) -> str` using `app.canonical.canonical_hash` (do not write a second hash function).
- `diff_versions(a: list[dict], b: list[dict]) -> dict` keyed by `case_id` (`added`, `removed`, `changed`, `unchanged_count`; `position` counts as a field; `manifest_changed` and `rubric_changed` are added by the route from the two version rows, not here).
- `parse_json(raw: bytes) -> dict` (UTF-8, `json.loads`, object with `cases` list; strip the metadata keys; unknown top-level keys become an error) and `parse_csv(raw: bytes) -> tuple[list[dict], list[dict], list[Issue]]` (spec section 6: BOM, CRLF, quoted newlines, `|` criteria, flat evidence columns or `evidence_json`, derived manifest, `row` = record index + 2; field-name mapping back to CSV columns). `bad_encoding` raises `ApiError("bad_encoding", ..., 422)`.
- Tests (first) `backend/tests/unit/test_dataset_validation.py`: the full AC6 matrix, one assertion set per rule with `path`, `case_id`, `code`; an anchor containing `chunk_id`, `element_id` or `chroma_id` is rejected (contracts row); `bbox` with `x0>=x1`; `page=0`; non-PDF manifest entry allows `page=None` and needs `quote` or `element`; forward `parent_case_id` accepted; two-case and three-case parent cycle rejected; `DATASET_MAX_CASES` enforced with a monkeypatched setting; unanswerable with `modality none` valid. `backend/tests/unit/test_dataset_hash.py`: key order and whitespace independence, a JSON round trip (dump, load, validate, hash) is stable, changing `position` changes the hash, `note` is not an input, defaults dumped (a missing `label` equals `"label": null`). `backend/tests/unit/test_dataset_import.py`: CSV with BOM and CRLF, a quoted newline in a question, `=SUM(A1)`, `+1`, `-1`, `@x` cells stored verbatim (AC9), `answerable` `TRUE`/`false`, bad boolean error at the right row and column, unknown and missing column, `evidence_json` with two anchors, flat columns plus `evidence_json` is `evidence_conflict`, three bad rows among ten give exactly three row numbers (AC7 core), invalid UTF-8 is `bad_encoding`, JSON equals the GET-detail shape including ignored metadata, CSV and JSON of the same single-anchor dataset give the same hash (AC8). `backend/tests/unit/test_dataset_diff.py`: hand-made two-version expectation for added, removed, changed field names, a moved case reports `position` only, unchanged count (AC10).

Steps:

- [ ] Tests first: `cd backend && uv run pytest tests/unit -q -k dataset` fails.
- [ ] Implement `datasets.py`.
- [ ] `cd backend && uv run pytest tests/unit -q -k dataset` passes; `uv run ruff check . && uv run ruff format --check .`
- [ ] Self-check against the grep rules: `grep -n "^def \|^class " backend/app/evaluation/datasets.py` shows no helper used once that could be inline and no class that is not a Pydantic model.

Done when: all unit tests pass; the module imports no DB, FastAPI or file code.

### Task 3 Save, import and routes

Vertical slice: persistence plus API. Files:

- Extend `backend/app/evaluation/datasets.py` with the two write functions that take a `Session` (called inside `write_with_retry`; same module, no new layer): `create_dataset(session, name, description, version_payload | None) -> (dataset, version | None)` and `save_version(session, dataset_id, *, parent_version_id, cases, manifest, rubric, note) -> tuple[DatasetVersion, bool]` (bool = created). `save_version` order (spec section 1): dataset exists (404), not archived (`dataset_archived` 409), latest version, `parent_version_id != latest.id` raises `ApiError("stale_parent", ..., 409, {"latest_version_id": latest.id})`, hash already present for the dataset returns `(existing, False)`, else insert the version (`revision = latest.revision + 1`, `parent_version_id`), then the cases in order with `position = index`; `session.flush()` once; `IntegrityError` on `uq_dataset_versions_dataset_id_revision` re-raised as `stale_parent`. Case rows are built from the validated `Case` models only. Detail and summary readers `version_detail(session, version)` (the importable JSON; cases ordered by `position`) and `case_count` via one count query (a small function each, used by several routes).
- Create `backend/app/api/evaluation_datasets.py`: the routes of spec section 5 (`APIRouter(tags=["evaluation-datasets"])`), `Page[T]` reused from `app/api/prompts.py:154` (import it; if importing a model from another router module reads wrong, move `Page` to a neutral module in the same commit and update both imports: one definition only); body models use `extra="forbid"`; `cases` and `source_manifest` are accepted as loose `list[dict]` and validated by `validate_cases` so that all problems come back together as `ApiError("invalid_cases", ..., 422, [issue.model_dump() ...])`; the import route reads at most `dataset_import_max_bytes + 1` bytes (413 `import_too_large`), runs `parse_json`/`parse_csv` then `validate_cases`, supports `dry_run`, the `seed=transformer-v1` shortcut (reads `app/evaluation/transformer-v1.json` with `importlib.resources`-free `Path(__file__)` like `app/model_catalog.json` is read: grep its loader and reuse the same style; 404 `unknown_seed` for any other value), and returns 200 for an identical no-op and 201 for a created version (set `response.status_code`). Archive route sets `archived_at` once (idempotent). Diff route loads both versions' cases and calls `diff_versions`, adds `manifest_changed` and `rubric_changed`.
- Modify `backend/app/main.py`: import and `api.include_router(evaluation_datasets_router, prefix="/api/v1")` after `conversations_router` (`app/main.py:85`). Route order: `POST /evaluation-datasets/import` must be declared before `/{id}` routes so `import` is not read as an id.
- Seed loading in this task: create `backend/app/evaluation/transformer-v1.json` with a minimal 2-case placeholder ONLY inside the test fixture (`tmp_path`, monkeypatch of the seed path); the real file arrives in task 4 and the route test of the real seed runs there. Do not commit a placeholder seed.
- Tests (first) `backend/tests/integration/test_dataset_api.py` (file-backed SQLite through the `TestClient`/`client` fixtures used by `tests/integration/test_prompts_api.py`: grep for the fixture names; no fake AI needed): AC2 (201, recomputed hash equals `content_hash`, second same-name call 409 `dataset_name_taken`); AC3 (`POST versions` with the edited case: revision 2, v1 cases and hash byte-identical via `GET`, same `case_id` in both, `parent_version_id` set); AC4 (v2 latest, parent v1 gives 409 `stale_parent` with `latest_version_id`; same content as v2 gives 200 and `GET versions` has two items, no revision 3; content equal to v1 saved with parent v2 returns 200 with v1); AC6 (each invalid case shape gives 422 `invalid_cases` with per-case, per-field `details`, row counts unchanged); the mandatory "dataset edits do not mutate historical rows": snapshot every v1 case row via SQL before and after v2 and compare; AC7 (CSV of 10 rows, 3 bad: `dry_run=true` 200 `valid:false` with the three row numbers and zero rows written; `dry_run=false` 422 `invalid_import` with the same errors and zero rows); AC8 (the GET detail JSON posted to `import` for a new name gives the same `content_hash`; a CSV of the same single-anchor cases gives the same hash; `evidence_json` multi-anchor); AC9 end to end (cell `=1+1` stored and returned verbatim); AC10 (diff route against a hand-made expectation, both directions); archive hides the dataset from the default list and shows it with `include_archived=true`, a save to an archived dataset is 409; pagination (`limit`, `offset`, `total`); `include=cases`; version of another dataset is 404; oversize upload is 413 `import_too_large`; `seed=transformer-v1` with the patched tiny seed twice returns 201 then 200; a version GET re-hashes to its `content_hash`.

Steps:

- [ ] Tests first; run in the worker to see them fail: `docker compose exec -T worker uv run pytest tests/integration -m integration -k dataset_api -q`.
- [ ] Implement the write functions, router, registration.
- [ ] Re-run the integration file and the unit set; `cd backend && uv run ruff check . && uv run ruff format --check .`
- [ ] Manual curl smoke of the ticket's verification steps that do not need the seed (create, 422 shape, version detail, import dry run) against `API_PORT=8100`.

Done when: every AC route behaviour above passes on a file DB; no route returns a row id inside a case; ruff clean.

### Task 4 Seed dataset and verify_dataset.py

Vertical slice: the verified ground truth. Files:

- Create `backend/scripts/verify_dataset.py` (functions, argparse with positionals `seed` and `pdf`; imports `validate_cases` from `app.evaluation.datasets` and `canonical`-free; spec section 7 for the checks and printed lines; exit 0 only when all pass; on any failure print `case_id` and reason, exit 1). The script is run on the host: `cd backend && uv run python scripts/verify_dataset.py app/evaluation/transformer-v1.json ../examples/data/attention-is-all-you-need.pdf; echo "exit=$?"`.
- Create `backend/app/evaluation/transformer-v1.json`: 24 cases, method of spec section 7 (hand-written, no LLM, no case-generating script). Steps of the method: (1) `python3 examples/download_transformer_paper.py`; (2) extract per-page text to the scratchpad with pymupdf and READ it; (3) write each case from the text, quotes verbatim (normalise whitespace only); (4) get bboxes from `page.search_for(quote)` with a scratch script and paste them; (5) for unanswerable cases search every page for the answer-bearing terms and write them down for the docs; (6) run `verify_dataset.py`. The ten §10 questions are tf-001..tf-010 verbatim, in the order of the spec table (spec section 7); tf-011..tf-024 per the coverage rules: at least 5 follow-ups with valid `parent_case_id` (tf-004 counts), at least 2 cases per modality `text`, `diagram`, `formula`, `table`, `cross_section`, at least 2 unanswerable (tf-010 plus at least one genuinely absent), difficulty spread, categories as in the spec. The manifest uses the sha and arXiv stamp read in step 1 (`arxiv_id "1706.03762"`, `arxiv_version "v7"` unless a fresh download says otherwise: if the sha differs, stop and report, do not edit the sha to make it pass).
- Tests (first, they will fail until the file exists): `backend/tests/unit/test_dataset_seed.py` (fast, no PDF): the seed loads and `validate_cases` returns no issues; `case_id` unique; at least 20 cases (exactly the planned 24 is not pinned); all ten spec §10 questions present as exact strings; at least 2 cases per modality of the five; at least 2 unanswerable, one whose question contains `GPT-5`; every unanswerable case has `modality == "none"` and no anchors; at least 5 cases with `parent_case_id`; every `parent_case_id` resolves; every answerable case has an anchor with a non-empty `quote` and a `page` between 1 and 15; manifest sha equals the 64-hex constant recorded in the doc test below; the content hash is deterministic. `backend/tests/unit/test_verify_dataset.py`: the script's functions on a tiny PDF built with `pymupdf` in `tmp_path` (page text `"Hello Transformer"`): wrong sha exits 1 and names the manifest; missing quote prints the case id and exits 1; present quote with a bbox from `search_for` exits 0; a bbox outside the page exits 1; an answerable case without anchors exits 1. `backend/tests/slow/` or the existing slow location (`grep -n "slow" backend/pyproject.toml backend/tests -r`): `test_verify_dataset_on_real_pdf` marked `slow`, runs the script with `subprocess` on `examples/data/attention-is-all-you-need.pdf`, `pytest.skip("download the PDF first")` if the file is absent, asserts exit code 0 and that the stdout contains the sha256 and `arXiv:1706.03762v7`. Add the seed route test from task 3 in `test_dataset_api.py`: `seed=transformer-v1` against the real file returns 201 with `case_count >= 20`, the second call 200, and `GET /evaluation-datasets` shows the real counts.

Steps:

- [ ] Tests first: `cd backend && uv run pytest tests/unit -q -k "dataset_seed or verify_dataset"` fails.
- [ ] Download the PDF, extract text, write the seed and the script (spec section 7). Never commit the PDF: `git status` must show nothing under `examples/data/`.
- [ ] `cd backend && uv run pytest tests/unit -q -k dataset` passes; `uv run python scripts/verify_dataset.py ...; echo "exit=$?"` prints `exit=0`; copy its printed arXiv stamp and sha256 into the spec's section 2 table only if they differ (they should not); `uv run pytest -m slow -k verify_dataset -q` passes.
- [ ] A person (the implementer, deliberately, once) reads all 24 cases against the PDF pages for answer correctness and records "reviewed" with the date in the PR notes; the script cannot check expected answers.
- [ ] `cd backend && uv run ruff check . && uv run ruff format --check .`

Done when: the script exits 0 on the real PDF and non-zero on each probe; the seed passes the coverage test; the real-seed API test passes in the worker.

### Task 5 Frontend: list and import

Vertical slice with the API of task 3. Files:

- Create `frontend/src/lib/evaluation-datasets.ts` (types, `evalKeys`, `listDatasets`, `getVersion`, `listVersions`, `importFile` using `FormData`, `importSeed`, `archiveDataset`, `MODALITIES`, `DIFFICULTIES`; all through `apiFetch`, pattern of `src/lib/prompts.ts`).
- Create `frontend/src/app/evaluations/page.tsx` (client, `Suspense` wrapper like `src/app/chat/page.tsx`), `frontend/src/app/evaluations/dataset-list.tsx`, `frontend/src/app/evaluations/import-form.tsx` (used in a `Dialog` here and inline in task 6).
- Modify `frontend/src/lib/nav.ts:36`: `Evaluations` `enabled: false` becomes `true`; nothing else in the shell. Update `frontend/src/lib/nav.test.ts` if it pins the enabled set.
- UI contract (the exact SVG elements, from `docs/mockups/pipeline-original.svg`; use the existing Tailwind tokens that map to them, no new colours):
  - Panel (dataset table container): `<rect x="175" y="252" width="274" height="164" rx="6" fill="#182231" stroke="#344153"/>`, title `font-size="12" font-weight="bold" fill="#e2e8f0"`.
  - Table row tile: `<rect x="187" y="285" width="250" height="25" rx="3" fill="#222f40"/>`, 25 px high, 5 px gap, first-column text `font-size="9" fill="#7dd3fc"`, other columns `font-size="9" fill="#cbd5e1"`; hash prefix in monospace.
  - Latest pill: `<rect x="643" y="43" width="98" height="24" rx="5" fill="#173e36"/>` with `fill="#6ee7b7" font-size="10"` text `● Latest`; Archived pill the neutral tile `fill="#202b3a" stroke="#344153"` rx 5.
  - Valid import result: `<rect ... width="88" height="48" rx="5" fill="#163c33" stroke="#347b64"/>` ("Valid: N cases"); selected filter/active chips `fill="#173a53" stroke="#38bdf8"`, inactive `fill="#202b3a" stroke="#344153"`.
  - Title 20-24 px bold `#f1f5f9`, subtitle 11px `#a3b3c7`, breadcrumb 10px `#8193a8` (existing `PageHeader`).
- Behaviour (spec section 8): loading skeleton rows with `aria-busy`, `ErrorState` with correlation id and retry, `EmptyState` titled "No evaluation datasets yet" with actions "Import bundled Transformer dataset" (posts `seed=transformer-v1`, then `router.push` to `/evaluations/{id}`) and "Import file"; list table with name link, `r<N>`, cases, answerable/unanswerable, 12-character hash prefix with `title`, created, Archived pill; `Pager` at 25 over the limit/offset route; "Show archived" checkbox; the table sits in an `overflow-x-auto` container. Import dialog: format select (guessed from the file extension), `FileDropZone`, name (new dataset), note, an immediate `dry_run=true` on file choice, the valid tile plus 5-row preview, or the error table (Row, Field, Message; `overflow-auto`, `tabIndex={0}`, `aria-label="Import errors"`); the Import button is `disabled` until `valid === true` and while a request is in flight (no duplicate submit); success navigates to the dataset and announces through `StatusAnnouncer`; a 200 identical result shows "Already imported: revision N" and still navigates. No file text is ever rendered as HTML.
- Tests (first): `frontend/src/lib/nav.test.ts` stays green (Evaluations now enabled); a Vitest only if a pure function appears (the extension-to-format guess is one line: inline it, no test). Visual and flow tests come in task 7.

Steps:

- [ ] Write/adjust the nav test first and see it fail.
- [ ] Implement lib, page, list, import form, nav flip.
- [ ] `cd frontend && npm run lint && npm run typecheck && npx vitest run`.
- [ ] Against the worktree stack (`API_PORT=8100 WEB_PORT=3200`), open `/evaluations`, click the bundled import (the seed exists after task 4), check empty state, list row, bad CSV error table, and 390 px: the page has no horizontal overflow (`document.documentElement.scrollWidth <= innerWidth`).

Done when: lint, typecheck and vitest pass; the empty state imports the real seed and the list shows real counts and hash prefix.

### Task 6 Frontend: dataset page, editor, history and diff

Vertical slice. Files:

- Create `frontend/src/app/evaluations/[datasetId]/page.tsx` (client, `Suspense`; params via `use(params)` or `useParams` as `src/app/runs/[id]/page.tsx` does: copy that file's approach), `dataset-view.tsx` (header, metric row, tabs, URL state `?version`, `?tab`, `?case`, `?compare`, `?kb`), `cases-table.tsx`, `case-editor.tsx`, `anchor-editor.tsx`, `history-tab.tsx`, `save-dialog.tsx`.
- Extract the diff row renderer: create `frontend/src/components/diff-view.tsx` from `Cell` and `sideBySide` in `frontend/src/app/prompts/version-diff.tsx` (exported, props `rows: DiffRow[]`), make `prompts/version-diff.tsx` use it, and make no behaviour change there (`grep -rn "sideBySide\|Cell" frontend/src/app/prompts` first; run `npx vitest run src/lib/prompts.test.ts` and the prompt-studio e2e project later in task 7). The history diff uses `diffRows` from `src/lib/prompts.ts:107` for text fields and one-item-per-line joins for list fields.
- Modify `frontend/src/lib/evaluation-datasets.ts`: `saveVersion`, `getDiff`, constants for new-case defaults.
- UI contract (exact SVG elements, spec section 8; no new colours):
  - Metric cards (Revision, Cases, Answerable, Unanswerable): `<rect x="175" y="91" width="134" height="57" rx="6" fill="#1d2939" stroke="#344153"/>`, label `font-size="10" fill="#9aaec2"`, value `font-size="21" font-weight="bold" fill="#f1f5f9"` (existing `MetricCard`).
  - Panels (table, editor, history, diff, save dialog body): `<rect x="175" y="252" width="274" height="164" rx="6" fill="#182231" stroke="#344153"/>` with title 12px bold `#e2e8f0`.
  - Table rows: `<rect x="187" y="285" width="250" height="25" rx="3" fill="#222f40"/>`, first column `font-size="9" fill="#7dd3fc"` (case id), others `fill="#cbd5e1"`; the selected row uses the active tile `<rect x="8" y="168" width="140" height="29" rx="5" fill="#28465b"/>` colours (`#28465b` fill, `#e0f2fe` text), plus a leading `>` and `aria-current="true"` so selection is not colour alone.
  - Chips: selected `fill="#173a53" stroke="#38bdf8"`, unselected `fill="#202b3a" stroke="#344153"`, rx 5; the latest-revision pill `fill="#173e36"` with `#6ee7b7` text `● Latest`.
  - Quote and JSON panes inside a panel: `<rect x="473" y="286" width="255" height="116" rx="4" fill="#101722"/>`, monospace.
  - Diff: `+` / `-` in a fixed 12 px column plus a `sr-only` "added"/"removed" word (existing row renderer), changed rows `bg-raised` (`#222f40`); `~ case_id` for changed cases; counts line "2 added, 1 removed, 3 changed, 18 unchanged".
- Behaviour (spec section 8): the Cases tab: `SplitPane` at >= 1280 px (table | editor), `Sheet` drawer for the editor at 768-1279, stacked below 768; filters (text, modality, answerable chips, difficulty), 25-row `Pager`, "N draft changes", Add case, per-case editor with every field, anchors list with document select (manifest entries plus "Add document from knowledge base" using `GET /knowledge-bases/{kb}/documents` for the selected KB; read `checksum`, `filename`, `format`), warning when a sha is not in the KB, "Preview page" through `PdfEvidenceViewer` (loaded with `next/dynamic({ssr:false})` like its other users) with the bbox converted to page fractions only when the page size is known (otherwise no box and no claim). Draft state keyed to its base version; `useUnsavedWarning` and `DiscardGuard`; "Save as new version" dialog (note <= 500 chars, local summary of added/removed/changed counts, posts `parent_version_id = base`); 201 selects the new version and announces "Saved revision N"; 200 "Identical to revision N, nothing saved"; 409 `stale_parent` panel with "Reload latest" behind a `ConfirmDialog`; 422 shows the per-field list in the same error table as import and marks problem rows with `!` (`aria-label`). Non-latest versions are read-only with the banner "Viewing revision N (read only). Open the latest to edit." and a link. History tab: revision rows (`r2 ● Latest note created case_count hash-prefix`), "Open", "Compare with previous", two selects for any pair, the diff view from `GET .../diff?against=` (newer as `version_id`, older as `against`), "Source manifest changed" / "Rubric changed" lines. Import tab: the `ImportForm` of task 5 targeting this dataset ("Saves as a new version of <name>"). Archive action behind `ConfirmDialog`. Loading skeletons, `ErrorState` with correlation id and retry everywhere; all user text rendered as React text.
- Tests (first): Vitest only for the local draft-versus-base summary if it is written as a pure function (`summarizeDraft(base, draft) -> {added, removed, changed}` in `src/lib/evaluation-datasets.ts`, `evaluation-datasets.test.ts`: added, removed, changed field, reorder-only counts as changed, unchanged); the prompts unit tests stay green after the extraction.

Steps:

- [ ] Write the `summarizeDraft` test first and see it fail.
- [ ] Extract `diff-view.tsx`, then build the page and tabs.
- [ ] `cd frontend && npm run lint && npm run typecheck && npx vitest run`.
- [ ] Against the worktree stack: open the seeded dataset, edit a question, save with a note (r2), History: compare r1 and r2 (markers visible), open r1 (read-only banner), try saving from the stale tab (open the dataset in two tabs, save in one, then save in the other: 409 panel), 1024 px drawer, 390 px no horizontal overflow.

Done when: lint, typecheck, vitest pass; the manual flow above works against the real API; the prompts screen still renders its diff.

### Task 7 E2E and docs

Files:

- Modify `frontend/playwright.config.ts`: add `stack-datasets` (Desktop Chrome 1440x900, `baseURL: webUrl`, `testMatch: /stack-datasets\/.*\.spec\.ts/`), `stack-datasets-tablet` (1024x768, `dependencies: ["stack-datasets"]`) and `stack-datasets-mobile` (Pixel 7, 390x844, `dependencies: ["stack-datasets-tablet"]`) next to the `stack-chat` trio (lines 231-248); the global `workers: 1` stays. These projects need the compose stack up on `WEB_PORT`; they do not need a model key (no AI call exists in T16). The existing `stack` project's `testMatch: /stack\/.*/` does not match the new folder, so no `testIgnore` change.
- Create `frontend/e2e/stack-datasets/evaluation-datasets.spec.ts`: one flow per width. (1) Reset: the spec creates its own datasets with unique names through `request` (so it can rerun against a stack that already has the seed), and archives nothing it did not create. (2) Empty state: asserted only when the list is empty (skip with a clear annotation otherwise: do not delete anything; datasets cannot be deleted), else imports the seed through the button, and the second click shows "Already imported". (3) Open the dataset, edit one question, Save as new version with a note, History lists r2, Compare r1 r2 shows a `+` and a `-` marker (assert on the text of the marker cells, not colour), r1 opens read-only (the banner text, editor fields `disabled`). (4) Import a bad CSV (inline buffer, three bad rows): the error table lists Row, Field, Message and is reachable by keyboard (`Tab` focus lands on the container with `aria-label="Import errors"`), the Import button is disabled; fix it, Import enables, importing opens the new dataset. (5) `document.documentElement.scrollWidth <= window.innerWidth` on `/evaluations` and the dataset page. Also a UI check that a CSV cell `=1+1` is shown as text. Tests mock nothing.
- Create `docs/evaluation-datasets.md`: case schema, anchor semantics (coordinate space = unrotated top-left PDF points, `quote` verbatim, `bbox` boxes the quote), CSV columns with an example row, JSON shape, hash rule, how the seed was verified (arXiv stamp line, sha256, command, the unanswerable search terms, who reviewed the answers and when), how to re-run `verify_dataset.py`.
- Modify `docs/decisions.md` (section "T16: evaluation datasets (2026-12-01)": identical-hash no-op across the dataset, stale-parent 409 with latest id, the trigger trio and why REPLACE needs its own, seed path under `app/`, limit/offset, archive route, manifest `format`, one diff renderer), `docs/limitations.md` (spec section 10 list), `docs/implementation-plan.md` (add `archive` to T16's entry in the "Extra routes beyond spec" line at line 119, and the seed path to the T16 row if the table names it), `README.md` only if it lists screens (grep `Evaluations`).
- Final verification (evidence recorded in the PR notes, not in a new file): `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/unit -q`; worker `docker compose exec -T worker uv run pytest tests/integration -m integration -k "dataset or migrations" -q`; `cd backend && uv run pytest -m slow -k verify_dataset -q`; `cd frontend && npm run lint && npm run typecheck && npx vitest run && npm run build`; Playwright `--project=stack-datasets`, `-tablet`, `-mobile` and the existing `desktop`, `tablet`, `mobile` and `stack-prompts` projects (the diff extraction touched the Prompt Studio); `git status` shows no `.env`, no PDF, nothing under `examples/data/`.

Steps:

- [ ] Write the e2e spec and the three projects; run them and see them fail on a stack built before the UI exists, or pass after tasks 5-6 (the e2e is the closing check).
- [ ] Write the docs.
- [ ] Run the final verification list above; fix what fails at the root (no flags, no sleeps, no special cases).

Done when: every command in the final verification passes, the three Playwright widths pass, docs are updated, and the remaining limitations are written in `docs/limitations.md`.

## Self-review against the ticket

- AC1 task 1; AC2-AC4, AC6-AC10 tasks 2-3; AC5 task 1 (8 probes) and task 3; AC11-AC12 task 4; AC13-AC16 tasks 5-7 (AC16 asserted in task 7 at 390 and 1024 px).
- Ticket verification step `curl` commands map to the manual smoke in tasks 3 and 4.
- Out of scope respected: no experiments, metrics, export route, LLM, chunk-anchor matching.
