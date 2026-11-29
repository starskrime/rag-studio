# T04 Document upload and source management: design

Date 2026-11-29. Ticket: `docs/tickets/T04-document-upload-sources.md` (its AC numbers are used below). The kanban card is autonomous and the questions are opted out, so every choice the owner did not state is marked "my call: ... why: ...".

## 1. Intent

T04 creates the immutable source of truth for the whole product: a validated original file per document, its sha256, a `documents` row, and a `document_versions` row. Every later stage (T07 ingest, T08 partition, T12 viewer, T15 citations) points at this file and these ids. The owner wants a safe upload, honest metadata, a visible lifecycle (upload, preview, new version, delete) in the UI, and the Transformer paper as a reproducible example that is downloaded at runtime and never committed.

## 2. Goals, non-goals, anti-goals

Goals
- Upload PDF, DOCX, HTML, TXT (D23) with per-format validation, streaming hash, per-KB dedupe, atomic storage.
- Documents screen at `/documents`: upload dialog with real byte progress, table, detail with preview, new version, delete, "Load sample paper".
- Delete removes rows and files now; KB delete removes its files too.
- Reuse T02/T03 components and the T01 error envelope; no new layer of abstraction.

Non-goals (owned elsewhere, do not build): runs, `run_id`, 202, auto-ingest, status beyond `uploaded` (T07); `artifacts` table, partition limits, DOCX element text (T08); vector cleanup on delete (T11); bbox overlays (T12/T15); isolation of PyMuPDF, rate limits, upload concurrency bound (T19); dataset import (T16).

Anti-goals (a failure even if it works)
- Any fake status, percentage or placeholder ingestion action; "Ingestion" says "Not started" because no run exists.
- A committed PDF, `.env`, or secret. Fixtures are generated in tests; the paper is fetched at runtime.
- Helpers used once, wrappers, managers, per-format classes, a validator registry, try/except band-aids, sleeps.

## 3. Constraints

- Functions first; classes only for ORM models and Pydantic schemas (AGENTS.md section 3). A helper used once stays inline; grep `def ` before adding one.
- SQLite writes go through `write_with_retry` (`BEGIN IMMEDIATE`); no network, PyMuPDF or file copy while a transaction is open.
- Plan contracts win: upload and sample routes answer 201 `{document, version}` now (T07 makes it 202 + `run_id`); the original is `documents.file_path`, not an `artifacts` row (D14); delete handler is extended by T11.
- Defaults `MAX_UPLOAD_MB=50`, `MAX_PDF_PAGES=200` are proposals; the builder checks them against the paper's measured open time and records the reason in `docs/decisions.md`.

## 4. Approaches

Upload pipeline
- A. Read the whole body in memory (`await file.read()`), hash, validate, write. Simplest, but 50 MB per request in RAM, blocks the loop on PyMuPDF, ticket forbids it.
- B. Copy Starlette's spooled `UploadFile.file` in 1 MiB chunks to `STORAGE_ROOT/tmp/<uuid>.part` while hashing and counting, validate the file on disk, `os.replace` into place, then one short write transaction. No new dependency.
- C. Parse `request.stream()` with `streaming-form-data` so a body is never spooled twice. Best memory profile, a new dependency, and a hand-fed multipart parser to maintain.
- my call: B, in sync `def` routes (FastAPI runs them in the threadpool, so hashing and PyMuPDF never touch the event loop) — why: B meets "stream, never read whole" with stdlib only; the double write (spool then tmp) is bounded by the 50 MB cap. C is the upgrade if T19 measures a problem. Honest limit, recorded in `docs/limitations.md`: Starlette spools the body before the handler runs, so the cap is enforced early only through the `Content-Length` pre-check; a chunked body without a length is capped by the counter after spooling.

Per-format validation (no new heavy deps)
- A. `python-magic`/`libmagic`. Heavy, string-matching on mime names, unstructured already pulls it in the worker only.
- B. One small function per format in `app/validation.py`, dispatched through a plain dict `{format: fn}`; PyMuPDF (already pinned, api image) for PDF, `zipfile` for DOCX, `codecs`/`str.decode` for HTML and TXT.
- my call: B — why: each rule is five to fifteen lines of stdlib; no object hierarchy is justified for four functions.

DOCX text preview
- A. Extract `w:t` text in T04 with `zipfile` + `xml.etree`. B. Show "Preview available after ingestion" and a download link, as the ticket says.
- my call: B — why: A is a second DOCX reader that T08 would duplicate and could contradict; the ticket already specifies B. Show the original filename, size and checksum so the pane is not empty.

## 5. Format decision and validation

Decision order (my call: MIME selects the format, extension must agree, bytes must prove it — why: this satisfies AC4's two cases and the verification step where a text file named `fake.pdf` sent as `text/plain` must give 415, which a pure byte sniff would turn into a valid TXT).
1. Declared MIME to format: `application/pdf` and `application/x-pdf` to pdf; `application/vnd.openxmlformats-officedocument.wordprocessingml.document` to docx; `text/html` to html; `text/plain` to txt. Anything else, or a missing type: 415 `unsupported_media_type`.
2. Filename extension must be one of that format's (`.pdf`; `.docx`; `.html`,`.htm`; `.txt`) else 415. A missing extension is 415 too (my call: why: the UI always sends a name, and an ambiguous name should not decide storage).
3. Bytes validated for that format only (below). A mismatch is 422 with the format's code (AC4, AC22). Text formats whose bytes start with the PDF, ZIP or OLE signature are 415 (AC21 wording: the type does not match the content).
4. Zero bytes is 422 `empty_file` before anything else.

`validate(path, fmt) -> int | None` (page count for PDF, None otherwise); it raises `ApiError`.
- pdf: `%PDF-` at offset 0 else `invalid_pdf`; `pymupdf.open(path)` failing (`pymupdf.FileDataError` or any open error) is `invalid_pdf`; `is_encrypted` or `needs_pass` is `encrypted_pdf` ("remove the password and upload again"); `page_count == 0` is `invalid_pdf`; `page_count > MAX_PDF_PAGES` is `too_many_pages` with `details {page_count, max}`. The document is closed in a `with`.
- docx: starts with `PK\x03\x04` and `zipfile.is_zipfile`; the OLE header `D0 CF 11 E0` is `encrypted_docx`; names include `[Content_Types].xml` and `word/document.xml`; bomb guard from `ZipFile.infolist()` without extracting: at most 2000 members and 200 MiB total `file_size` (module constants, not settings); any failure `invalid_docx`.
- html: first 4 KiB decode (BOM, then `<meta charset=...>`, else UTF-8) and contain `<!doctype html`, `<html`, `<head` or `<body` case-insensitively, no NUL bytes; else `invalid_html`.
- txt: whole file decodes as UTF-8 with no NUL byte (read in chunks with an incremental decoder); else `invalid_txt`.

Error table (all in the T01 envelope): 404 `knowledge_base_not_found`, `document_not_found`, `document_file_missing`; 409 `duplicate_document` (`details.existing_document_id`); 413 `file_too_large` (`details {size_bytes|null, max}`); 415 `unsupported_media_type`; 422 `empty_file`, `invalid_pdf`, `encrypted_pdf`, `too_many_pages`, `invalid_docx`, `encrypted_docx`, `invalid_html`, `invalid_txt`; 502 `sample_download_failed`, `sample_checksum_mismatch`; 503 `database_busy` (existing handler).

## 6. Tables and migration

One Alembic revision (`documents`, `document_versions`), reviewed by hand, `alembic check` clean, every constraint named (T03 convention). Models use `UTCDateTime` and `_new_id()` from `models.py`; no new type.

`documents`: `id` PK; `knowledge_base_id` FK `knowledge_bases` ondelete CASCADE; `filename`; `format` (CHECK `ck_documents_format` in pdf, docx, html, txt); `checksum` (sha256 hex); `size_bytes`; `page_count` NULL; `source_uri` NULL; `file_path` (relative, `documents/<id>/original.<ext>`); `status` (CHECK `ck_documents_status` uploaded, processing, ready, failed; T04 writes only `uploaded`); `active_version_id` NULL FK `document_versions` ondelete SET NULL; `created_at`, `updated_at`.
- `uq_documents_kb_checksum UNIQUE (knowledge_base_id, checksum)`: dedupe is enforced by the database, so two parallel identical uploads cannot both commit (AC3).
- `ck_documents_page_count_pdf_only CHECK ((format = 'pdf') = (page_count IS NOT NULL))`: page count exists for PDF only (D23) and is enforced, not just conventional (my call: why: a cheap invariant that stops T08 or a client writing a fake page count).
- my call: no separate index on `knowledge_base_id` — why: the unique index already leads with it; the ticket's "indexed" is met and a second index would be noise.

`document_versions`: `id` PK; `document_id` FK `documents` CASCADE; `version_number`; `status` (same CHECK `ck_document_versions_status`); `created_at`; `uq_document_versions_doc_number UNIQUE (document_id, version_number)` (also serves lookups by document).

Circular FK: `documents.active_version_id` is declared inline in `create_table` with a forward reference (SQLite resolves it at use). ORM: `relationship` with `foreign_keys=` on both sides and `post_update=True` on the `active_version` side. If the migration check fails on the pinned SQLAlchemy, fall back to deriving the active version without a column and record it (ticket "Research first").

Version numbers: assigned `max(version_number) + 1` inside the same `BEGIN IMMEDIATE` transaction that inserts the row, so concurrent `POST .../versions` cannot collide. `KnowledgeBaseOut.document_count` comes from one grouped count joined in the list query (not stored, no N+1).

## 7. Storage layout and path safety (`app/storage.py`)

```
STORAGE_ROOT/documents/<document_id>/original.<ext>   ext = pdf|docx|html|txt, from the validated format
STORAGE_ROOT/tmp/<uuid>.part                          same filesystem, so os.replace is atomic
STORAGE_ROOT/trash/<document_id>/                     delete staging
```
Functions (no classes): `safe_path(rel) -> Path` (resolve, assert inside `STORAGE_ROOT.resolve()`, reject absolute, `..`, and any symlink component); `sanitize_filename(name, ext) -> str` (NFC, basename after splitting on `/` and `\`, drop control characters, at most 255 characters, fallback `document.<ext>`); `save_stream(upload, max_bytes) -> (tmp_path, sha256, size)`; `remove_documents(ids, db_delete)`; `sweep()`.
- Paths are built only from generated ids and the validated extension; the client filename is a display string (AC7). Only `file_path` is stored; the root comes from settings, so a moved volume keeps working.
- `save_stream` checks `Content-Length` first (413 with `size_bytes`), then counts while copying 1 MiB chunks into `hashlib.sha256`; over the cap it deletes the part file and raises 413 with `size_bytes: null`. Every failure path unlinks the part file (AC6, truncated client abort included).
- `sweep()` runs from the app lifespan: create `tmp`, `documents`, `trash`; remove `tmp/*` older than 1 hour; remove `trash/*`; remove `documents/<id>` directories with no `documents` row (one `select id` set difference). Each removal is logged by id. It runs before serving, so it cannot race an in-flight upload of this process (AC12, AC10 retry).

## 8. Upload, dedupe, reprocess semantics

One core, used by upload and sample: `add_document(kb_id, tmp_path, fmt, filename, checksum, size, page_count, source_uri) -> (Document, Version)` in `api/documents.py`. (my call: named `add_document`, not the ticket's `add_pdf` — why: D23 made it format-neutral.)
1. Route: 404 if the KB is missing (read), `save_stream`, `validate` (thread, no transaction).
2. `os.replace(tmp, documents/<new_id>/original.<ext>)` after `mkdir`.
3. One `write_with_retry`: insert document and version 1 (`status` uploaded, `active_version_id` NULL).
4. On `IntegrityError` the unique constraint fired: look up the existing document by `(kb, checksum)` and raise 409 `duplicate_document`; any failure removes the new directory and the part file (a single `try/finally` in `add_document`, not per call site). A different IntegrityError (KB deleted mid-upload, FK) maps to 404 `knowledge_base_not_found`.
5. my call: no pre-check for duplicates before validating — why: the race needs the constraint path anyway, and a second code path would duplicate it. Cost: a duplicate is validated before it is rejected, bounded by the caps.

Dedupe is per KB; the same bytes in another KB succeed. Reprocess is explicit: `POST /documents/{id}/versions` inserts the next `version_number` with status `uploaded`, reuses the stored file, and never touches `active_version_id` (T11 sets it after validation). A version is a lineage marker for T07 runs, not a second copy of the bytes.

## 9. API (all under `/api/v1`)

- `POST /knowledge-bases/{id}/documents` multipart field `file` returns 201 `{document: DocumentOut, version: {id, version_number, status}}`.
- `GET /knowledge-bases/{id}/documents?limit=50&offset=0&q=&status=` returns `{items, total, limit, offset}`; `q` matches the filename (escaped LIKE, as in `knowledge_bases.py`), `status` is validated against the CHECK values; newest first.
- `GET /documents/{id}` returns `DocumentDetail` (`DocumentOut` plus `versions[]`); `GET /documents/{id}/file`; `POST /documents/{id}/versions` returns 201; `DELETE /documents/{id}` returns 204; `POST /knowledge-bases/{id}/sample-document` returns 201 in the upload shape.
- `DocumentOut`: `id, knowledge_base_id, filename, format, checksum, size_bytes, page_count, source_uri, status, active_version_id, version_count, latest_version{id, version_number, status}, created_at, updated_at` (Pydantic, `from_attributes`, counts via grouped subquery). `file_path` is never exposed.
- Shared lookup `get_document_or_404` mirrors `get_kb_or_404`; the list and detail routes use the `get_session` dependency like `knowledge_bases.py`.

File serving: `FileResponse(safe_path(doc.file_path), media_type=<per format>, filename=doc.filename, content_disposition_type=...)` with `X-Content-Type-Options: nosniff`. Starlette's `filename=` emits an RFC 5987 `filename*=utf-8''...` for non-ASCII and escapes quotes, and the stored display name is already sanitized, so there is no header injection. pdf and txt are `inline`; html and docx are `attachment`, html also with `Content-Security-Policy: sandbox`, so the route can never render stored HTML. Missing file returns 404 `document_file_missing` and logs an error with the document id (checked before building the response). Range support (AC8) is verified against the pinned Starlette; if absent, serve with the documented fallback and record it.

## 10. Delete (now)

`storage.remove_documents(ids, db_delete)`: rename each `documents/<id>` to `trash/<id>`; run `write_with_retry(db_delete)`; if it raises, rename the directories back and re-raise; on success `shutil.rmtree` the trash entries, logging (not raising) on failure, since the sweep retries at the next start. `DELETE /documents/{id}` and T03's `delete_knowledge_base` both call it (the KB route collects its document ids in a read first); no second implementation. DB cascade removes versions. T11 extends the `db_delete` callable with vector cleanup. A preview open during delete gets 404 on the next request, and the UI shows the standard error state. A missing directory (never created) is not an error.

## 11. Sample paper flow

- `POST /knowledge-bases/{id}/sample-document`, no body, no user URL (no SSRF). The route runs the T01 script's `main(["--out", <tmp>.pdf])` through `asyncio.to_thread` (`examples/` is copied into the api image; `import examples.download_transformer_paper` works as a namespace package from `/app`; the builder verifies and otherwise loads it with `importlib` in the one place). Exit 1 is 502 `sample_checksum_mismatch`, exit 2 is 502 `sample_download_failed`; the script already deletes a mismatching file. On exit 0 the file enters the normal `validate` and `add_document` path with `source_uri` set to the script's `LISTING` constant (`https://arxiv.org/abs/1706.03762v7`) and filename `attention-is-all-you-need.pdf`. A second call is 409 by the same constraint (AC13).
- my call: reuse `main()` unchanged rather than adding `download(out)` as the ticket wrote — why: the function does not exist in T01, `main(argv)` already takes `--out`, verifies against `transformer-paper.sha256`, and returns the exit codes needed; a new wrapper would be duplicate code.
- UI: the empty state and a header button "Load sample paper" call the route, then show a source line with title, authors, arXiv link and the sha256 (attribution text from the script constants and S11). The PDF lives only in `examples/data/` (git-ignored) and in the storage volume.

## 12. Frontend

Files: `src/app/documents/page.tsx` (list plus detail), `upload-dialog.tsx`, `document-detail.tsx`, `document-preview.tsx` (switch on `format`), `pdf-viewer.tsx`, `src/lib/documents.ts` (types, query functions, `uploadDocument`). `nav.ts`: Documents `enabled: true`; the KB table shows `document_count`. Selection is `?kb=` through `useSelectedKb`; the open document is `?doc=<id>` (reload keeps both); no `?kb=` shows the "select a knowledge base" empty state (AC14).
Reuse: `PageHeader`, `EmptyState` (Upload, Load sample paper), `ErrorState` (correlation id, retry), `ConfirmDialog` (names the file, warns the original and later artifacts go), `StatusBadge`, `SplitPane`, `Skeleton`, `Tabs`, `Dialog`, `useMediaQuery`. React Query invalidates `["documents", kb]` and `["kbs"]` after each mutation.
- Layout: at 1280 and up `SplitPane` list and detail; at 1024 the detail is a tab; at 390 stacked; no horizontal overflow (AC17).
- Table: Name, Format badge, Size, Pages (dash for non-PDF), Upload (completed with size and pages), Ingestion ("Not started", plain text), Versions, Created. Never a percentage.
- Upload dialog: `uploadDocument` uses `XMLHttpRequest` because `fetch` has no upload progress; `upload.onprogress` drives a determinate bar, then a "Validating" state on `upload.onload` until the response; Cancel calls `xhr.abort()`; Upload is disabled while in flight; a rejection shows the server `message` with Retry and Remove; 413/422 `details` supply the limits shown. To avoid duplicating error mapping, extract the envelope-to-`ApiError` step of `apiFetch` into one exported function used by both (my call: why: `apiFetch` has the only copy today and the XHR path needs the same parsing). A 409 shows "already exists" and a "Create new version" action calling `/versions` with `details.existing_document_id` (AC16).
- Detail: metadata (filename, format, sha256, size, pages, source link, dates), versions list with "New version", Delete. Preview by format:
  - pdf: `react-pdf@11` `Document`/`Page` (no text selection overlays yet) with prev/next, page input, zoom; page 1 first. Loaded with `next/dynamic({ ssr: false })`; `pdfjs.GlobalWorkerOptions.workerSrc` set in the same module; pdfjs-dist not installed directly (exact version coupling); the PDF URL is `/api/v1/documents/{id}/file`.
  - html: fetched as text, sanitized with `dompurify` (new dependency, my call: why: hand-rolled sanitizing is the classic failure and `rehype-sanitize` is markdown-only), rendered in `<iframe sandbox srcdoc>` with no `allow-scripts` and a `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">` so remote images and fonts never load even if the sanitizer misses one.
  - txt: fetched as text, rendered in a `<pre>` (React escapes it) with a size cap and "show more".
  - docx: "Preview available after ingestion", filename, size and a download link.
- States: skeleton rows, empty with next action, error with correlation id, status announcements through `StatusAnnouncer`.

## 13. Tests

Purpose is stated in each test's one-line docstring (AGENTS.md section 6). Fixtures are generated at run time (PyMuPDF for PDFs including an encrypted one via `save(encryption=..., user_pw=...)`, `zipfile` for DOCX, strings for HTML and TXT) in `backend/tests/conftest.py`; nothing binary is committed.

Unit (`backend/tests/unit/`, no network, tmp dirs only)
- `test_storage.py`: `safe_path` rejects `..`, absolute and symlink escapes; `sanitize_filename` edge cases; `sweep` removes old parts, trash and unreferenced directories but keeps referenced ones (protects section 9 traversal and crash cleanup).
- `test_validation.py`, parametrized per format: each rejection code and a valid pass for PDF, DOCX, HTML, TXT (zip bomb by crafted `infolist` sizes, truncated and OLE DOCX, bad charset, NUL, MIME and extension mismatch); proves the page cap and that the limit never applies to non-PDF.
- Frontend Vitest: the preview sanitization payloads (`<script>`, `onerror`, remote `<img>`, `javascript:` links) and `uploadDocument` progress mapping with a fake XHR.

Integration (`backend/tests/integration/`, TestClient, file-backed SQLite, tmp `STORAGE_ROOT`)
- `test_documents_api.py`: AC1-AC13, AC19-AC22 end to end, including per-KB dedupe, two parallel identical uploads (one 201, one 409, one directory), Range 206, versions, delete, KB-delete cascade with files, sample route with `main` monkeypatched to a generated PDF and to exit codes 1 and 2; asserts no `.part` remains after every failure path.
- `test_upload_atomicity.py`: failure after `os.replace` and before commit, and a forced `IntegrityError`, both leave no directory; held write lock returns 503 `database_busy` with no file; a restarted app on the same storage keeps documents and sweeps seeded debris.
- Migration: extend `test_migrations.py` for the new constraints (CHECKs, unique, ondelete CASCADE and SET NULL).

Playwright (local, against the running stack, existing `frontend/e2e` suites, 1440 and 390): upload a generated PDF with the progress UI, duplicate then "Create new version", preview renders a canvas and page controls move, HTML preview does not run script or load remote assets, delete with confirmation updates `document_count`, no horizontal overflow. "Load sample paper" runs only with `E2E_NETWORK=1`.

## 14. Docs and config the builder updates

`.env.example` (`MAX_UPLOAD_MB`, `MAX_PDF_PAGES`), `config.py` (two fields), `docs/decisions.md` (layout and one-file-per-document rule, 201-now/202-later, limit defaults with reason, viewer and proxy decision, DOMPurify and sandbox choice), `docs/limitations.md` (PyMuPDF opens untrusted PDFs in the API process; body spooled before the handler; sample PDF not committed; HTML preview trust model), `docs/architecture.md` T04 table to add `format` and the CHECK, `docs/spike.md` only with measured numbers.

## 15. Left to the builder

- Verify against pinned versions: Starlette `FileResponse` Range and `content_disposition_type`; FastAPI body limits (Content-Length check is the fallback); `pymupdf` names and corrupt-file behaviour; open time on the paper (set `MAX_PDF_PAGES` from it).
- A 40 MB upload through the Next `rewrites()` proxy; if it fails, upload goes direct to the API origin and the decision is recorded. `react-pdf@11` under Next 16 Turbopack and the standalone image; fallback is a cached PyMuPDF page-PNG route.
- Circular FK in Alembic and the ORM; `examples` import path inside the image; the exact HTML sanitizer config. Pick the DOCX caps if the constants above prove wrong on a real file.

## 16. Acceptance mapping

| AC | Proven by |
|---|---|
| 1, 2, 3, 19 | `test_documents_api` (checksum vs `hashlib`, byte-identical file, per-KB dedupe, parallel threads, four formats) |
| 4, 5, 6, 20, 21, 22 | `test_validation` plus API rejection cases, assert no rows, files, parts |
| 7 | `test_storage` and API traversal filename |
| 8 | API file route: hash, headers, Range 206, missing file 404 |
| 9, 10, 11, 12 | API versions, delete, KB cascade; `test_upload_atomicity` and sweep |
| 13 | sample route test (monkeypatched) plus manual network step in the ticket's verification |
| 14, 15, 16, 17, 18, 23 | Playwright (documents spec) and Vitest sanitization and progress tests |

## Builder check: settled calls

- my call: when the declared MIME is empty or `application/octet-stream`, the server takes the format from the extension. The bytes are still validated for that format. A specific declared MIME that disagrees with the extension is still 415. The frontend sends files as-is. Why: browsers commonly send DOCX as octet-stream, and the bytes check, not the label, is the safety net.
- my call: `storage_unavailable` (500, envelope, no row) is required. Any `OSError` from creating dirs, writing the temp file or `os.replace` maps to it, after the temp file is cleaned up. It is covered in `test_upload_atomicity`. Why: the ticket's edge case; it must never leave a row without a file.
- my call: `sweep()` deletes only orphan `documents/<id>` dirs older than a grace age (10 minutes), the same as the tmp rule. Why: it's safe whatever the API or worker process count, because the window between `os.replace` and the insert is seconds.
- my call: precedence is: the declared MIME (or the extension, when the MIME is generic) selects the format, and the bytes are validated for it. Wrong bytes give 422 `invalid_<format>`. An extension/MIME disagreement gives 415. This supersedes ticket AC21/AC22's "sniffed format wins" wording, and the tests assert the spec. Why: one deterministic rule, and stdlib/PyMuPDF validation without content sniffing.
