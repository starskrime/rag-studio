# T16 — Evaluation dataset management

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T04 (documents, checksums, PDF file route), T02 (shell, components)

## Objective
Deliver versioned, immutable evaluation datasets whose ground truth is anchored to the source PDF (not to chunk IDs), plus the editor UI, CSV/JSON import, version history and diff, and a verified seed dataset for the Transformer paper (≥20 cases). Every later comparison (T17, T18) depends on questions and evidence labels that do not change after the fact and that stay valid when chunk boundaries differ between index variants.

## Context
- Spec §10: use *Attention Is All You Need*, verify ground truth against the downloaded edition, include the 10 listed questions, expand to ≥20 covering modalities and follow-ups.
- Spec §17: tables `evaluation_datasets`, `dataset_versions` (immutable questions, expected evidence, rubric, source manifest, hash), `evaluation_cases` (stable case ID, question, answer criteria, evidence anchors, answerable flag, modality).
- Spec §18 step 4: CSV or JSON import with question, expected answer/criteria, expected evidence (document hash, page, section, figure/table or bounding region), modality, answerable flag; validate and version; anchors independent of chunk IDs. UI: dataset list, editor, import, version history.
- Spec §19 Evaluations screen; §20 routes `GET/POST /evaluation-datasets`, `GET/POST /evaluation-datasets/{id}/versions`; mandatory test "dataset edits do not mutate historical results".
- Plan D4 (own migration), D11 (no OpenAI key needed here), risk "ground-truth anchors must be verified against the actual arXiv edition".

## Scope
- Alembic migration, SQLAlchemy models and `backend/app/evaluation/datasets.py` (functions: validate, canonical-hash, create version, diff, import parse) and `backend/app/api/evaluation_datasets.py`.
- Routes below, including import with per-row errors and version diff.
- Frontend `/evaluations` (dataset list), `/evaluations/[datasetId]` (cases table, editor, version history, diff, import dialog). URL-addressable dataset, version and case selection.
- `evaluations/transformer-v1.json` (≥20 cases) and `backend/scripts/verify_dataset.py`, which checks every anchor against the downloaded PDF.
- Non-PDF sources (D23): the seed dataset and `verify_dataset.py` stay PDF; for a DOCX, HTML or TXT document an anchor has no `page` or `bbox` and uses `element` plus a text offset or quote (anchor `page` becomes optional for those sources).
- Docs: `docs/evaluation-datasets.md` (case schema, anchor semantics, CSV columns, how the seed was verified); decision and limitation entries.

## Out of scope
- Running questions against variants, experiments, results tables (T17); metrics, anchor-to-chunk matching, judge, rubric use (T18). T16 only stores anchors and rubric text.
- Upload and storage of the PDF (T04); the download script (T01); PDF viewer component reuse beyond a page preview (T12 owns `PdfEvidenceViewer`). Dataset file export (removed as speculative, plan D20: no UI requirement needs it; `GET .../versions/{version_id}` returns the importable JSON).
- Chat, retrieval (T14, T15). Auto-generating questions with an LLM (not in spec).

## Dependencies
- T04: `documents.checksum` (sha256) and `GET /documents/{id}/file` so the editor can offer documents and show a page preview. T02: AppShell, PageHeader, EmptyState, ErrorState, ConfirmDialog, skeletons.
- Technical: network access to arXiv to download the PDF for seed verification (no OpenAI key needed). If the PDF cannot be downloaded, the seed-verification AC goes to Blocked: waits on network or owner-provided PDF.

## Technical implementation guidance

### Libraries & native APIs
- Backend: SQLAlchemy 2.x models, Alembic batch mode with named constraints (research §7), stdlib `csv`, `json`, `hashlib`, `difflib`. Pydantic v2 models for the case and anchor schemas (also used to emit field-level import errors).
- PDF verification script: `pymupdf` (import name `pymupdf`): `pymupdf.open(path)`, `page.get_text("text")`, `page.search_for(quote)` returning `Rect` list (confirm, see Research first). Rect coordinates are PDF points, origin top-left on the unrotated page, which is the coordinate space anchors use.
- Frontend: TanStack Query, shadcn Table/Dialog/Tabs, `diff` (`diffLines`, `diffWordsWithSpace`) with a custom accessible render (research frontend §8); no `react-diff-viewer`.

### Constraints
- Versions are immutable. There is no PATCH or DELETE for versions or cases. Editing means creating a new version with `parent_version_id`. Enforce at database level too: SQLite triggers `BEFORE UPDATE`/`BEFORE DELETE` on `dataset_versions` and `evaluation_cases` that `RAISE(ABORT, 'immutable')` (create them with `op.execute`). Datasets are archived (`archived_at`), never hard-deleted.
- Anchors never contain chunk IDs, element IDs or Chroma IDs.
- No LLM calls anywhere in this ticket.
- Functions only: no `DatasetManager`/repository classes.

### Data contracts
Tables (all ids UUID4 strings unless noted, timestamps UTC):
- `evaluation_datasets`: `id`, `name` UNIQUE, `description`, `created_at`, `archived_at` NULL.
- `dataset_versions`: `id`, `dataset_id` FK, `revision` int, `parent_version_id` NULL FK, `content_hash` (sha256 hex), `source_manifest` JSON, `rubric` JSON, `note`, `created_at`; UNIQUE(`dataset_id`,`revision`); UNIQUE(`dataset_id`,`content_hash`).
- `evaluation_cases`: `id`, `version_id` FK, `case_id` TEXT (stable across versions, e.g. `tf-001`), `position` int, `question`, `expected_answer`, `answer_criteria` JSON list[str], `evidence_anchors` JSON list, `modality` (`text|diagram|formula|table|cross_section|mixed|none`), `category` text, `difficulty` (`easy|medium|hard`), `answerable` bool, `parent_case_id` NULL (stable id of the case this follows up); UNIQUE(`version_id`,`case_id`).

Anchor object: `{document_sha256: str(64 hex), page: int>=1, section: str|null, element: {kind: "figure"|"table"|"equation"|"text", label: str|null}|null, bbox: {x0,y0,x1,y1}|null (PDF points, origin top-left, unrotated page), quote: str|null (verbatim text from the PDF at that location, for verification)}`. Rules: `answerable=true` needs ≥1 anchor; `answerable=false` needs 0 anchors; every anchor needs `document_sha256` and `page`; `bbox` requires x0<x1 and y0<y1; `parent_case_id` must exist in the same version, not equal itself, no cycles.
`source_manifest`: `[{document_sha256, filename, source_uri, arxiv_id?, arxiv_version?}]`; every anchor sha must appear in it. `rubric`: `{correctness: str, faithfulness: str, abstention: str}` free-text guidance consumed later by T18.
`content_hash` = sha256 of canonical JSON (`sort_keys=True`, `separators=(",",":")`, UTF-8) of `{cases (ordered by position, without row ids), source_manifest, rubric}`. `note` and timestamps are excluded.

Routes (`/api/v1`, error envelope and pagination per T03):
- `GET /evaluation-datasets?page&page_size` → 200 `{items:[{id,name,description,latest_version:{id,revision,content_hash,case_count},archived_at}],total}`.
- `POST /evaluation-datasets` body `{name, description?, cases?, source_manifest?, rubric?, note?}` → 201 `{dataset, version|null}` (version 1 only when `cases` is present). 409 `dataset_name_taken`.
- `GET /evaluation-datasets/{id}/versions` → 200 list of version summaries; `?include=cases` returns cases. `GET /evaluation-datasets/{id}/versions/{version_id}` → 200 with cases (added; needed by the editor).
- `POST /evaluation-datasets/{id}/versions` body `{parent_version_id, cases, source_manifest, rubric, note}` → 201. 409 `stale_parent` when `parent_version_id` is not the latest. Identical `content_hash` returns 200 with the existing version (no new revision). Invalid cases → 422 `invalid_cases` in the T01 envelope with `details:[{path:"cases[3].evidence_anchors[0].page",case_id,code,message}]`.
- `GET /evaluation-datasets/{id}/versions/{version_id}/diff?against={other_version_id}` → `{added:[case_id], removed:[case_id], changed:[{case_id, fields:{name:{before,after}}}], unchanged_count}` (keyed by stable `case_id`).
- `POST /evaluation-datasets/import` multipart (`file`, `format=csv|json`, `dataset_id?`, `name?`, `note?`, `dry_run=true|false`, `seed=transformer-v1?`) → `dry_run`: 200 `{valid, case_count, errors:[{row,field,code,message}], preview}`; real import: 201 as above, or 422 `invalid_import` (T01 envelope, the same errors in `details`, each with `row`) and nothing persisted. The JSON import format is exactly the body of `GET .../versions/{version_id}`, so a version can be re-imported without an export route. `seed=transformer-v1` loads `evaluations/transformer-v1.json` (idempotent through the content-hash rule).
CSV columns: `case_id,question,expected_answer,answer_criteria` (criteria separated by `|`), `modality,category,difficulty,answerable` (`true|false`), `parent_case_id`, one anchor in flat columns `evidence_document_sha256,evidence_page,evidence_section,evidence_kind,evidence_label,evidence_bbox` (`x0,y0,x1,y1`), `evidence_quote`; or `evidence_json` for several anchors. `row` in errors is the 1-based spreadsheet row (header = row 1). All rows are validated and all errors returned together.

### Persistence
Per-ticket migration (D4). Seed file lives in `evaluations/transformer-v1.json` as `{name, description, source_manifest, rubric, cases}`. `source_manifest` records the arXiv id, the arXiv version string actually downloaded (read from the PDF's arXiv stamp or the download response, not remembered), and the PDF `sha256` as produced by T01's download script. Datasets and versions survive restart; nothing is held in memory.

### Configuration options
Deployment ceilings (env, not UI): `DATASET_MAX_CASES=500`, `DATASET_IMPORT_MAX_BYTES=2097152`. No UI-editable settings. Difficulty and modality vocabularies are code constants, shown in the editor as selects.

### Edge cases
CSV with BOM, CRLF, quoted newlines, UTF-8 only (else 422 `bad_encoding`); duplicate `case_id` in one file; `parent_case_id` pointing forward in the file (allowed, resolved after parse); editing a case's text keeps its `case_id` so T18 can track it across versions; reordering only changes the hash through `position`; concurrent saves race on `stale_parent` (unique revision constraint is the backstop); dataset referencing a document that is not in the KB (allowed, warned in UI because anchors use sha, not KB ids); unanswerable case with `modality=none`.

### Research first
- Confirm `Page.search_for` semantics and return type in the pinned PyMuPDF (spec says 2.2 in research, UNVERIFIED for this call) and its behaviour for hyphenated or ligature text; fall back to `page.get_text("words")` matching if needed.
- Determine the arXiv edition: read the arXiv stamp text on page 1 of the downloaded PDF and the arXiv listing (version number and date). Record it; do not rely on memory of page or figure numbers, because versions differ.
- Re-read T04's final checksum field name and file route before wiring the document selector.
- Check SQLite trigger creation under Alembic batch mode (batch reflects tables and can drop triggers; create triggers in a separate `op.execute` after batch operations).

### Security & reliability
Import is untrusted input: size cap, strict Pydantic validation, CSV parsed with `csv` (never `eval`), question/criteria text rendered as plain text in the UI (no HTML). Import and save run in one short transaction; no external calls.

## Acceptance criteria
1. Given an empty database, when the migration runs and the API starts, then the three tables exist with the unique constraints above and `PRAGMA foreign_key_check` is empty.
2. Given a valid body, when `POST /evaluation-datasets` is called, then 201 returns a dataset and version 1 whose `content_hash` equals the recomputed canonical hash; a second call with the same name returns 409 `dataset_name_taken`.
3. Given version 1 exists, when `POST .../versions` with `parent_version_id` of v1 and one edited case is called, then revision 2 is created, v1's cases and hash are byte-identical to before, and the same `case_id` appears in both.
4. Given v2 is latest, when a save names v1 as parent, then the response is 409 `stale_parent`; when a save has the same content as v2, then the response is 200 and no revision 3 exists.
5. Given a direct SQL `UPDATE` or `DELETE` on a saved version or case, then SQLite aborts with `immutable`.
6. Given an answerable case without anchors, an unanswerable case with anchors, an anchor with `x0>=x1`, a missing `document_sha256`, a `parent_case_id` cycle, or an anchor sha not in the manifest, then the API returns 422 with a per-case, per-field error naming each problem, and nothing is persisted.
7. Given a CSV with 3 bad rows among 10, when `dry_run=true`, then 200 `valid:false` lists all 3 errors with row numbers and no data is written; when `dry_run=false`, then 422 with the same errors and zero new rows.
8. Given a version, when the JSON from `GET .../versions/{version_id}` is imported to a new dataset, then the resulting `content_hash` equals the original; a CSV with the same single-anchor cases yields the same hash, and `evidence_json` covers multi-anchor cases.
9. Given a CSV cell beginning with `=`, `+`, `-` or `@`, when imported, then it is stored as plain text and rendered as text (never evaluated).
10. Given two versions, when the diff route is called, then added, removed and changed case IDs and changed field names match a hand-made expectation.
11. Given the seed file, then it has ≥20 cases containing the 10 questions of spec §10 verbatim, ≥5 follow-up cases with valid `parent_case_id`, ≥2 unanswerable cases (including the GPT-5 question), and ≥2 cases per modality `text`, `diagram`, `formula`, `table`, `cross_section`.
12. Given the downloaded PDF, when `verify_dataset.py` runs, then it exits 0 only if the PDF sha256 equals `source_manifest`, every answerable case has ≥1 anchor, and every anchor `quote` is found on its `page` (and every `bbox` lies inside the page and overlaps the located quote rect); on any mismatch it prints the case id and exits 1.
13. Given a fresh stack, when the user opens `/evaluations`, then the empty state offers "Import bundled Transformer dataset"; clicking it creates the dataset and the list shows real case counts, revision and hash prefix.
14. Given the editor, when the user edits a question and chooses Save as new version with a note, then the history lists revision 2, the diff view highlights the change with +/- markers (not colour alone), and v1 remains viewable read-only.
15. Given the import dialog, when a bad CSV is uploaded, then the error table shows row, field and message, is keyboard reachable, and Import stays disabled until the file is valid.
16. Given 390px and 1024px viewports, then the cases table scrolls inside its container and the page has no horizontal overflow.

## Testing requirements
- Unit: anchor/case validation matrix (protects ground-truth quality); canonical hash stability under key order and across GET-then-import (reproducibility); CSV parse with BOM/quoted newlines and formula-like cells kept as text (import safety); diff by `case_id` (history correctness).
- Integration (file-backed SQLite): create, new version, stale parent, identical-content no-op, trigger immutability, migration up/down (mandatory test: dataset edits do not mutate historical rows); `PRAGMA foreign_keys` on.
- API: every route status code above, pagination, 422 error shape, import dry-run vs real import atomicity.
- Seed: a fast test that the seed validates, meets the coverage counts (AC11) and has unique case ids; a `slow`-marked test running `verify_dataset.py` when the PDF is present (skips with a clear message otherwise, never silently passes in CI that has the PDF).
- Frontend E2E (`frontend/e2e/evaluation-datasets.spec.ts`, 1440 and 390): import seed, edit and save a version, view diff, failed import shows errors, no overflow.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- `verify_dataset.py` passed against the real downloaded PDF, with the printed arXiv version and sha256 copied into the seed manifest and into `docs/evaluation-datasets.md`.
- Triggers verified by a test, not just written.
- Seed ground truth has no value taken from memory: every page, section and quote came from the extracted PDF text.
- `docs/decisions.md` records identical-hash no-op and stale-parent behaviour; `docs/limitations.md` records that anchors reference one PDF edition.

## Verification steps
```bash
cd backend && uv run pytest tests/unit tests/integration -k "dataset" -q
cd .. && python3 examples/download_transformer_paper.py && cd backend   # T01 script; note the sha256 it prints
uv run python scripts/verify_dataset.py ../evaluations/transformer-v1.json <path-to-pdf>; echo "exit=$?"   # expect exit=0
API=http://localhost:8000/api/v1
curl -s -F seed=transformer-v1 -F dry_run=true -F format=json $API/evaluation-datasets/import | jq '.valid,.case_count'   # true, >=20
curl -s -X POST -F seed=transformer-v1 -F format=json $API/evaluation-datasets/import | jq '.dataset.id,.version.revision'
curl -s $API/evaluation-datasets | jq '.items[0].latest_version'
DS=<dataset id>; V1=<version id>
curl -s -X POST $API/evaluation-datasets/$DS/versions -H 'content-type: application/json' -d '{"parent_version_id":"'$V1'","cases":[{"case_id":"x","question":"q","answerable":true,"modality":"text","category":"c","difficulty":"easy","answer_criteria":[],"evidence_anchors":[]}],"source_manifest":[],"rubric":{}}' | jq   # 422, per-field errors
curl -s "$API/evaluation-datasets/$DS/versions/$V1" > /tmp/v1.json && curl -s -F file=@/tmp/v1.json -F format=json -F dry_run=true $API/evaluation-datasets/import | jq .valid   # true
sqlite3 <db> "UPDATE evaluation_cases SET question='x'"   # expect: immutable
```
UI: open `/evaluations` → Import bundled Transformer dataset → open the dataset → edit one question → Save as new version with a note → History → Compare r1 and r2 (change shown with markers) → Import a CSV with one bad row (error table shows row and field) → fix it and import (valid). Resize to 390px: no horizontal page scroll.
