# T04 Document Upload and Source Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upload PDF, DOCX, HTML and TXT with per-format validation, streaming sha256, per-KB dedupe, atomic original-file storage, a visible document lifecycle (list, preview, new version, delete) in the UI, and the Transformer paper as a runtime-downloaded sample.

**Architecture:** `storage.py` (functions) owns paths, the streamed temp copy, delete staging and the startup sweep. `validation.py` is one function per format behind a dict. `api/documents.py` has one `add_document` core used by upload, sample and (via the stored file) versions. Dedupe is a DB unique constraint. The UI is one `/documents` page (list + detail), an XHR upload dialog and a format-switched preview.

**Tech Stack:** FastAPI sync handlers, SQLAlchemy 2, Alembic, PyMuPDF, zipfile; Next.js 16, react-query, react-pdf 11, dompurify, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-t04-document-upload-design.md` (including "Builder check: settled calls", which wins over the ticket's AC21/AC22 wording). Ticket: `docs/tickets/T04-document-upload-sources.md` (AC1-23). Rules: `AGENTS.md`, `docs/tickets/README.md`.

## Global Constraints

- Clean-code showcase (binding): no method sprawl (a helper used once stays inline), no duplication (`grep -n "def "` and reuse before writing a helper), no patches (no band-aid try/except, flags, sleeps), delete what is unused. Classes only for ORM models and Pydantic schemas.
- Backend commands on this Mac: `arch -arm64 ~/.local/bin/uv run ...`. Python 3.12.
- Formats (D23): pdf, docx, html, txt. Format selection: declared MIME (or the extension when MIME is empty or `application/octet-stream`) selects the format; extension must agree else 415 `unsupported_media_type`; bytes are validated for that format (422 `invalid_<format>`); zero bytes is 422 `empty_file` first. Text formats whose bytes start with PDF/ZIP/OLE signatures are 415.
- Defaults `MAX_UPLOAD_MB=50`, `MAX_PDF_PAGES=200` (settings + `.env.example`); DOCX caps are module constants: 2000 members, 200 MiB total `file_size`.
- Error codes (T01 envelope): 404 `knowledge_base_not_found`, `document_not_found`, `document_file_missing`; 409 `duplicate_document` (`details.existing_document_id`); 413 `file_too_large` (`details {size_bytes|null, max}`); 415 `unsupported_media_type`; 422 `empty_file`, `invalid_pdf`, `encrypted_pdf`, `too_many_pages` (`details {page_count, max}`), `invalid_docx`, `encrypted_docx`, `invalid_html`, `invalid_txt`; 500 `storage_unavailable` (any `OSError` creating dirs, writing the temp file or `os.replace`); 502 `sample_download_failed`, `sample_checksum_mismatch`; 503 `database_busy`.
- Storage: `STORAGE_ROOT/documents/<id>/original.<ext>`, `tmp/<uuid>.part`, `trash/<id>/`. Only the relative `file_path` is stored and never exposed. Client filename is display only.
- SQLite writes only via `write_with_retry`; no file copy, PyMuPDF or network inside a transaction. Routes are sync `def`.
- Upload and sample answer 201 `{document, version}` (T07 makes it 202). Original file is `documents.file_path`, not an `artifacts` row. Status written is only `uploaded`; UI shows "Not started" for ingestion, never a percentage.
- Frontend: reuse `PageHeader`, `EmptyState`, `ErrorState`, `ConfirmDialog`, `StatusBadge`, `SplitPane`, `Skeleton`, `Tabs`, `Dialog`, `StatusAnnouncer`, `useSelectedKb`, `useMediaQuery`; real data only; no horizontal overflow at 390 px. Flip `Documents` `enabled: true` in `src/lib/nav.ts`.
- Never commit a PDF, a `.env` or a secret. Fixtures are generated in tests (PyMuPDF, zipfile, strings); the arXiv paper is never committed (`examples/data/` stays git-ignored). Each implementer makes one commit per task, adding only the files that task touched.
- Every test has a one-line docstring stating its purpose. Unit tests in `backend/tests/unit` (tmp dirs, no services); integration tests in `backend/tests/integration` (file DB, TestClient, tmp `STORAGE_ROOT`).
- Backend check (end of every backend task): `cd backend && arch -arm64 ~/.local/bin/uv run ruff check . && arch -arm64 ~/.local/bin/uv run ruff format --check . && arch -arm64 ~/.local/bin/uv run pytest -q`. Integration check (tasks that add or change integration tests): create a temp `.env` from `.env.example`, `docker compose up -d --wait`, `docker compose exec -T worker uv run pytest tests/integration -m integration -q`, then `docker compose down` (no `-v`) and delete the `.env`.
- Frontend check (end of every frontend task): `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`.

## Review Focus

Inputs the spec implies but its own tests would not catch; each is pinned in the owning task.
1. Unicode, backslash, control-character and 300-character filenames (`..\\evil.pdf`, NUL, RTL marks) store under a generated path and display sanitized, never 500 (Task 1, Task 3).
2. A browser sending DOCX as `application/octet-stream`, or a `.htm` file, must upload; a PDF renamed `.txt` with `text/plain` must not (Task 2).
3. A 0-page PDF, a PDF with trailing garbage but valid header, and a PDF whose header is fine but body truncated give 422 `invalid_pdf`, not 500 (Task 2).
4. Deleting a document while a preview request is in flight, and deleting a KB whose files are already missing from disk, succeed (204) without error (Task 3).
5. Uploading after the volume is read-only or the temp dir is missing gives `storage_unavailable`, leaves no row, no `.part` (Task 3).

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/migrations/versions/0002_documents.py` | `documents`, `document_versions`, named constraints |
| `backend/app/models.py` | add `Document`, `DocumentVersion` |
| `backend/app/storage.py` | `safe_path`, `sanitize_filename`, `save_stream`, `remove_documents`, `sweep` |
| `backend/app/validation.py` | `resolve_format`, `validate`, per-format functions, dict dispatch |
| `backend/app/api/documents.py` | schemas, `add_document`, 7 routes, `get_document_or_404` |
| `backend/app/api/knowledge_bases.py` | `document_count`; delete via `remove_documents` |
| `backend/app/{config,main}.py`, `.env.example`, `compose.yaml`, `backend/Dockerfile`, `backend/pyproject.toml` | settings, lifespan sweep, router, pymupdf into main deps, `examples/` into the api image |
| `backend/tests/conftest.py` | generated fixtures: `make_pdf`, `make_docx`, `html_bytes`, `txt_bytes` |
| `frontend/src/lib/api.ts` | export `toApiError` (envelope to `ApiError`) used by `apiFetch` and XHR upload |
| `frontend/src/lib/documents.ts` | types, queries, `uploadDocument` (XHR) |
| `frontend/src/app/documents/{page,upload-dialog,document-detail,document-preview,pdf-viewer}.tsx` | screen |
| `frontend/e2e/stack/documents.spec.ts` | Playwright on the real stack |
| `docs/{decisions,limitations,architecture,spike}.md`, `README.md` | docs |

---

### Task 1: Migration, models, settings, storage helpers

**Files:**
- Create: `backend/migrations/versions/0002_documents.py`, `backend/app/storage.py`, `backend/tests/unit/test_storage.py`
- Modify: `backend/app/models.py`, `backend/app/config.py`, `backend/app/main.py` (lifespan calls `sweep()`), `backend/pyproject.toml` (move `pymupdf` from group `pdf` to `dependencies`; run `uv lock`), `.env.example`, `backend/tests/integration/test_migrations.py`

**Interfaces:**
- Consumes: `_new_id`, `UTCDateTime`, `Base` (`models.py`); `write_with_retry`, `session_scope` (`db.py`); `ApiError`.
- Produces:
  - `Settings.max_upload_mb: int = 50`, `Settings.max_pdf_pages: int = 200`
  - `Document` (columns as spec section 6, `active_version` relationship `post_update=True`), `DocumentVersion`; constraints `ck_documents_format`, `ck_documents_status`, `ck_documents_page_count_pdf_only`, `uq_documents_knowledge_base_id` renamed explicitly `uq_documents_kb_checksum`, `uq_document_versions_doc_number`, `ck_document_versions_status`
  - `storage.safe_path(rel: str) -> Path`, `storage.sanitize_filename(name: str, ext: str) -> str`
  - `storage.save_stream(upload: UploadFile, max_bytes: int) -> tuple[Path, str, int]` (tmp path, sha256 hex, size)
  - `storage.remove_documents(ids: list[str], db_delete: Callable[[], T]) -> T`
  - `storage.sweep() -> None` (creates `tmp`, `documents`, `trash`; removes `tmp/*.part` older than 1 h, `trash/*`, and `documents/<id>` dirs older than 10 min with no row)

- [ ] **Step 1: Write failing unit tests in `test_storage.py`**: `test_safe_path_rejects_escapes` (`..`, absolute, symlink component), `test_sanitize_filename_cases` (`../../evil.pdf` -> `evil.pdf`, `..\\x\\a.pdf` -> `a.pdf`, control chars dropped, 300 chars cut to 255, empty -> `document.pdf`, NFC), `test_save_stream_hashes_and_counts` (hash equals `hashlib.sha256`, size right), `test_save_stream_over_cap_removes_part` (413 `file_too_large`, `size_bytes` null, no `.part`), `test_save_stream_content_length_precheck` (413 with `size_bytes`), `test_remove_documents_restores_on_db_failure`, `test_remove_documents_missing_dir_ok` (Review Focus 4), `test_sweep_removes_old_parts_trash_orphans_keeps_referenced_and_young` (rows seeded in a temp SQLite via `sqlite_env`).
- [ ] **Step 2: Extend `test_migrations.py`** (integration): `test_documents_constraints` asserts the CHECKs reject a bad format/status/page_count on a non-PDF, the unique `(knowledge_base_id, checksum)`, CASCADE on KB delete, SET NULL on `active_version_id`, and `alembic check` is clean.
- [ ] **Step 3: Run** `pytest tests/unit/test_storage.py -q`; expected FAIL (module missing).
- [ ] **Step 4: Implement** models, the migration (hand-reviewed; generate with `alembic revision --autogenerate` then edit; `active_version_id` FK declared inline), settings and `.env.example` lines, and `storage.py`. `save_stream` copies in 1 MiB chunks into `tmp/<uuid>.part`, unlinks it on every failure, and maps `OSError` to 500 `storage_unavailable`. `remove_documents` renames `documents/<id>` to `trash/<id>`, runs `db_delete`, renames back on exception, else `rmtree` (log, do not raise, on failure). `sweep` logs each removal by id. Wire `sweep()` into `lifespan` before `yield`. `uv lock`; confirm `uv sync --frozen` and the worker `--group pdf` still resolve.
- [ ] **Step 5: Run the backend check and the integration check**; expected all green.
- [ ] **Step 6: Commit** `feat(t04): documents schema and storage helpers`.

---

### Task 2: Per-format validation

**Files:**
- Create: `backend/app/validation.py`, `backend/tests/unit/test_validation.py`
- Modify: `backend/tests/conftest.py` (fixture builders)

**Interfaces:**
- Consumes: `Settings.max_pdf_pages`, `ApiError`.
- Produces:
  - `validation.resolve_format(content_type: str | None, filename: str) -> str` (one of `pdf|docx|html|txt`; raises 415), also returns nothing about bytes
  - `validation.validate(path: Path, fmt: str) -> int | None` (page count for PDF else None; raises `ApiError`)
  - conftest fixtures: `make_pdf(pages=3, password=None) -> bytes`, `make_docx(extra=None) -> bytes`, `html_bytes`, `txt_bytes` (callables returning bytes; no file committed)

- [ ] **Step 1: Write failing tests**, parametrized per format, each with a one-line purpose docstring: `test_resolve_format_by_mime`, `test_resolve_format_octet_stream_uses_extension` (DOCX as octet-stream, `.htm`), `test_resolve_format_extension_mismatch_is_415`, `test_resolve_format_missing_extension_is_415`, `test_pdf_valid_returns_page_count`, `test_pdf_rejections` (text named pdf, truncated, 0 pages, encrypted -> `encrypted_pdf`, over cap -> `too_many_pages` with details), `test_docx_valid`, `test_docx_rejections` (not a zip, no `word/document.xml`, OLE header -> `encrypted_docx`, crafted `infolist` bomb by member count and by total size), `test_html_valid_and_rejections` (BOM, `<meta charset>`, no markup, NUL, undecodable), `test_txt_valid_and_rejections` (invalid UTF-8, NUL, PDF/ZIP/OLE signature -> 415), `test_page_cap_never_applies_to_non_pdf`, `test_empty_file_is_422_for_every_format`.
- [ ] **Step 2: Run** `pytest tests/unit/test_validation.py -q`; expected FAIL.
- [ ] **Step 3: Implement** `validation.py` per spec section 5: one function per format, a plain dict `{fmt: fn}`, PyMuPDF opened in a `with`; any open error is `invalid_pdf`. The empty-file check lives in `validate` once, not per format.
- [ ] **Step 4: Run** the backend check; expected PASS.
- [ ] **Step 5: Commit** `feat(t04): per-format file validation`.

---

### Task 3: Documents API (upload, list, get, file, versions, delete) and KB integration

**Files:**
- Create: `backend/app/api/documents.py`, `backend/tests/integration/test_documents_api.py`, `backend/tests/integration/test_upload_atomicity.py`
- Modify: `backend/app/main.py` (include router), `backend/app/api/knowledge_bases.py` (`document_count` in `KnowledgeBaseOut` through one grouped count in the list/read queries; `delete_knowledge_base` calls `remove_documents` with its document ids collected in a read first)

**Interfaces:**
- Consumes: Task 1 (`Document`, `DocumentVersion`, `save_stream`, `safe_path`, `sanitize_filename`, `remove_documents`) and Task 2 (`resolve_format`, `validate`); `get_kb_or_404`.
- Produces (all under `/api/v1`):
  - `add_document(kb_id: str, tmp_path: Path, fmt: str, filename: str, checksum: str, size: int, page_count: int | None, source_uri: str | None) -> DocumentCreated` (single `try/finally` cleanup; `IntegrityError` on the unique constraint -> 409 with `existing_document_id`; other `IntegrityError` -> 404 KB)
  - `POST /knowledge-bases/{id}/documents` (multipart `file`) 201 `DocumentCreated {document: DocumentOut, version: VersionOut}`
  - `GET /knowledge-bases/{id}/documents?limit&offset&q&status` -> `DocumentPage {items, total, limit, offset}`
  - `GET /documents/{id}` -> `DocumentDetail` (`DocumentOut` + `versions[]`); `GET /documents/{id}/file`; `POST /documents/{id}/versions` 201; `DELETE /documents/{id}` 204
  - `DocumentOut` fields per spec section 9; `KnowledgeBaseOut.document_count: int`

- [ ] **Step 1: Write failing integration tests** in `test_documents_api.py` (docstring per test): `test_upload_each_format` (AC1, AC19: 201, checksum vs hashlib, stored bytes identical, page_count only for PDF), `test_duplicate_same_kb_409_other_kb_201` (AC2), `test_parallel_identical_uploads_one_201_one_409` (AC3; one directory, no `.part`), `test_rejections_leave_nothing` (AC4, AC5, AC6, AC20-22 per spec precedence; asserts no rows, dirs or parts), `test_hostile_filenames_stored_safely` (AC7, Review Focus 1: `../../evil.pdf`, backslash, 300 chars, control chars), `test_file_route_headers_and_range` (AC8: hash, `nosniff`, inline pdf/txt, attachment html with CSP sandbox and docx, 206 for `bytes=0-99`, 404 `document_file_missing`), `test_versions_increment_and_keep_active_null` (AC9), `test_delete_document` (AC10, 404 after), `test_delete_kb_removes_files` (AC11, plus missing files tolerated), `test_list_filter_search_paging` (`q` with `%`, `_` literal; `status` invalid -> 422; offset past total), `test_document_count_on_kb_routes`, `test_unknown_kb_and_document_404`.
- [ ] **Step 2: Write failing `test_upload_atomicity.py`**: `test_failure_after_replace_leaves_no_dir` (patch the insert to raise), `test_forced_integrity_error_cleans_up`, `test_storage_oserror_is_storage_unavailable` (Review Focus 5), `test_held_write_lock_is_503_with_no_file`, `test_restart_keeps_documents_and_sweeps_debris` (AC12 via new app lifespan on the same storage).
- [ ] **Step 3: Run** the new tests (`-m integration` on the host with a temp file DB, no services needed); expected FAIL.
- [ ] **Step 4: Implement** `documents.py` and the KB changes. Route order: KB read (404), `resolve_format`, `save_stream` (cap from settings), `validate` (sync routes already run in the thread pool), `add_document`. `get_document_or_404` mirrors `get_kb_or_404`. File route uses `FileResponse(safe_path(...), media_type=..., filename=..., content_disposition_type=...)`; verify Range and `content_disposition_type` against the pinned Starlette first and record any fallback in `docs/decisions.md` (done in Task 7). Reuse the escaped-LIKE expression from `knowledge_bases.py` by moving it to one shared function if it is not already importable (no copy).
- [ ] **Step 5: Run** the backend check, then the integration check; expected all green.
- [ ] **Step 6: Commit** `feat(t04): documents API with dedupe, versions and delete`.

---

### Task 4: Sample paper route and api image wiring

**Files:**
- Modify: `backend/app/api/documents.py` (route), `backend/Dockerfile` (api target gets `examples/`), `compose.yaml` (api build `additional_contexts: {examples: ./examples}`), `backend/tests/integration/test_documents_api.py`

**Interfaces:**
- Consumes: `add_document`, `validate` (Task 3/2); `examples.download_transformer_paper.main(argv) -> int` (0 ok, 1 checksum mismatch, 2 download failed), constant `LISTING`.
- Produces: `POST /knowledge-bases/{id}/sample-document` -> 201 `DocumentCreated` (filename `attention-is-all-you-need.pdf`, `source_uri` = `LISTING`).

- [ ] **Step 1: Write failing tests** with `main` monkeypatched (to write a generated PDF, to return 1, to return 2): `test_sample_adds_document_with_source_uri` (AC13), `test_sample_second_call_409`, `test_sample_checksum_mismatch_502_leaves_nothing`, `test_sample_download_failed_502`, `test_sample_unknown_kb_404`.
- [ ] **Step 2: Run**; expected FAIL.
- [ ] **Step 3: Implement** the route with `main(["--out", str(tmp)])` through `asyncio.to_thread` (this one route is `async def`; everything after the thread call goes through the shared `add_document`). Add `COPY --from=examples . ./examples` to the api target and the `additional_contexts` entry; verify `import examples.download_transformer_paper` inside the built api container (`docker compose exec -T api python -c ...`) and, only if it fails, load it with `importlib` in this one place.
- [ ] **Step 4: Run** the backend check and the integration check; also, with network, `curl -X POST .../sample-document` twice (201 then 409) and `shasum -a 256` of the stored file against `examples/transformer-paper.sha256`; record the open time and chosen `MAX_PDF_PAGES` reason for Task 7.
- [ ] **Step 5: Commit** `feat(t04): sample paper route`.

---

### Task 5: Documents screen, upload dialog, lifecycle actions

**Files:**
- Create: `frontend/src/lib/documents.ts`, `frontend/src/lib/documents.test.ts`, `frontend/src/app/documents/page.tsx`, `upload-dialog.tsx`, `document-detail.tsx`
- Modify: `frontend/src/lib/api.ts` (export `toApiError(status, body, headers, clientId): ApiError`, used by `apiFetch`; existing `api.test.ts` stays green), `frontend/src/lib/nav.ts` (Documents `enabled: true`), `frontend/src/lib/nav.test.ts`, `frontend/src/app/knowledge-bases/page.tsx` (show `document_count`; add `document_count` to `Kb` type)

**Interfaces:**
- Consumes: Task 3/4 routes; `apiFetch`, `ApiError`; T02/T03 components.
- Produces:
  - `type Doc`, `DocPage`, `DocVersion` mirroring `DocumentOut`/`DocumentDetail`
  - `listDocuments(kb, {q, status, limit, offset})`, `getDocument(id)`, `deleteDocument(id)`, `createVersion(id)`, `loadSample(kb)`
  - `uploadDocument(kb: string, file: File, on: {progress(loaded: number, total: number): void; sent(): void}): {promise: Promise<DocCreated>; abort(): void}` (XHR; `upload.onprogress`, `upload.onload` -> `sent`, errors through `toApiError`)
  - `documentFileUrl(id: string): string` (`/api/v1/documents/{id}/file`)
  - `DocumentPreview({doc}: {doc: Doc})` is declared here as a placeholder-free import from Task 6, so this task renders the detail pane with metadata, versions and actions and mounts `<DocumentPreview>` only after Task 6; in this task the pane shows metadata and a download link (real, not fake)

- [ ] **Step 1: Write failing Vitest tests** (`documents.test.ts`): `test_upload_progress_maps_bytes` (fake XHR emits progress, then load -> `sent`, then 201 resolves), `test_upload_abort_rejects_and_calls_xhr_abort`, `test_upload_error_envelope_becomes_api_error` (409 carries `details.existing_document_id`), `test_toApiError_shared_by_apiFetch` (existing envelope tests still pass).
- [ ] **Step 2: Run** `npm test`; expected FAIL.
- [ ] **Step 3: Implement** `lib/documents.ts` and the `toApiError` extraction. Build the page: `?kb=` missing -> select-KB `EmptyState`; no documents -> `EmptyState` with Upload and Load sample paper; list table columns Name, Format badge, Size, Pages (dash non-PDF), Upload ("Completed" with size and pages), Ingestion ("Not started" plain text), Versions, Created; skeleton rows; `ErrorState` with retry; `SplitPane` at 1280+, `Tabs` at 1024, stacked at 390; open document via `?doc=`. Upload dialog: determinate bar from real bytes, "Validating" after `sent`, Cancel aborts, rejection shows the server message with Retry and Remove, 409 offers "Create new version" calling `createVersion(existing_document_id)`. Detail: metadata, versions list with "New version", Delete through `ConfirmDialog` naming the file. Mutations invalidate `["documents", kb]` and `["kbs"]`; announce via `StatusAnnouncer`. Source line for the sample (title, authors, arXiv link, sha256).
- [ ] **Step 4: Run** the frontend check; start the stack and click through upload, duplicate, version, delete once by hand against the real API.
- [ ] **Step 5: Commit** `feat(t04): documents screen and upload dialog`.

---

### Task 6: Previews (PDF, HTML, TXT, DOCX)

**Files:**
- Create: `frontend/src/app/documents/document-preview.tsx`, `pdf-viewer.tsx`, `frontend/src/lib/sanitize-html.ts`, `frontend/src/lib/sanitize-html.test.ts`
- Modify: `frontend/package.json` and lockfile (`react-pdf@11`, `dompurify`), `frontend/src/app/documents/document-detail.tsx` (mount the preview), `frontend/next.config.ts` only if the worker or proxy needs it

**Interfaces:**
- Consumes: `documentFileUrl`, `Doc` (Task 5).
- Produces:
  - `sanitizeHtml(html: string): string` (DOMPurify, scripts, event handlers, `javascript:` links and remote resource URLs removed)
  - `previewSrcDoc(clean: string): string` (wraps with the `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">`)
  - `DocumentPreview({doc})` switching on `doc.format`; `PdfViewer({url})` loaded with `next/dynamic({ssr:false})`, `pdfjs.GlobalWorkerOptions.workerSrc` set in the same module

- [ ] **Step 1: Write failing Vitest tests**: `test_sanitize_strips_script_and_handlers` (`<script>`, `onerror`), `test_sanitize_drops_remote_img_and_javascript_href`, `test_srcdoc_has_csp_and_iframe_has_no_allow_scripts` (render check on the component), `test_txt_preview_escapes_and_caps` (`<b>` shown literally, "show more" past the cap).
- [ ] **Step 2: Run** `npm test`; expected FAIL.
- [ ] **Step 3: Implement** the components per spec section 12: PDF with prev/next, page input, zoom, page 1 first; HTML in `<iframe sandbox srcdoc>` (no `allow-scripts`); TXT in `<pre>`; DOCX shows "Preview available after ingestion" plus filename, size, checksum and download link. Install `react-pdf` only (not `pdfjs-dist` directly). Verify under `npm run build` and the standalone Docker image; if react-pdf fails under Turbopack, fall back as in spec section 15 and record it.
- [ ] **Step 4: Run** the frontend check; open a generated PDF, HTML (with script and remote img), TXT and DOCX through the running stack and confirm each pane.
- [ ] **Step 5: Commit** `feat(t04): document previews`.

---

### Task 7: Playwright on the stack, docs

**Files:**
- Create: `frontend/e2e/stack/documents.spec.ts`
- Modify: `frontend/playwright.config.ts` (add `stack-documents` and its mobile project depending on `stack-mobile`, `testIgnore` documents in `stack`), `docs/decisions.md`, `docs/limitations.md`, `docs/architecture.md`, `README.md`; `docs/spike.md` only with the measured open time from Task 4

**Interfaces:**
- Consumes: the whole stack at `http://localhost:3000` (`./start.sh`); fixtures generated in the spec itself (a PDF built from a hand-written minimal byte string or via the API's own test helper script is not allowed to be committed as a binary; generate bytes in the test), HTML with `<script>` and a remote `<img>`.
- Produces: nothing consumed later.

- [ ] **Step 1: Write the spec** (desktop 1440 and mobile 390, each test with a purpose comment): `uploads a PDF with progress and shows the row`, `duplicate offers Create new version`, `PDF preview renders a canvas and page controls move`, `HTML preview runs no script and loads nothing remote` (assert request log and a sentinel not set), `TXT and DOCX previews`, `delete confirms and the KB document count drops`, `no horizontal overflow on /documents`, `Load sample paper` (only when `E2E_NETWORK=1`).
- [ ] **Step 2: Run on the stack**: create a temp `.env` from `.env.example`, `./start.sh` (or `docker compose up -d --build --wait`), then `cd frontend && npx playwright test` (all projects). Expected all pass. Then `docker compose down` (no `-v`) and delete the `.env`.
- [ ] **Step 3: Docs.** `decisions.md`: layout and one-file-per-document, 201 now / 202 later, the limit defaults with the measured reason, viewer and proxy decision (including the 40 MB upload through the Next rewrite result), DOMPurify plus sandbox, spec-over-ticket precedence for AC21/22, Starlette Range/disposition findings. `limitations.md`: PyMuPDF opens untrusted PDFs in the API process; body spooled before the handler; sample PDF not committed; HTML preview trust model. `architecture.md`: T04 tables with `format` and CHECKs. `README.md`: Documents screen and the sample button.
- [ ] **Step 4: Run** the backend check, the frontend check and `git status` (no PDF, `.env` or secret staged).
- [ ] **Step 5: Commit** `test(t04): documents e2e and docs`.

---

## Self-Review

- Spec coverage: sections 5 (Task 2), 6 and 7 (Task 1), 8 and 9 and 10 (Task 3), 11 (Task 4), 12 (Tasks 5, 6), 13 (all), 14 (Task 7, config in Task 1). AC1-13, 19-22 backend (Tasks 3, 4); AC14-18, 23 UI (Tasks 5-7).
- Type consistency: `DocumentCreated`, `DocumentOut`, `add_document`, `save_stream`, `remove_documents`, `resolve_format`/`validate` are named identically across tasks; `Doc` on the frontend mirrors `DocumentOut`.
- Proportion: signatures and test names only; bodies left to implementers.
