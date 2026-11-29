# T04 — Document Upload and Source Management

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T03

## Objective
Let a user put a validated PDF, DOCX, HTML or TXT file (plan D23) into a knowledge base safely, see it, preview the original, create new versions for reprocessing, and delete it cleanly. This ticket produces the immutable source of truth (original file, checksum, document and version rows) that every ingestion stage and every citation later points at. It also provides the reproducible "load sample paper" path for the Transformer paper (this flow stays PDF).

## Context
- §3 Upload (signature, MIME, size, page limits; encrypted rejected; safe server-side paths; checksum; document ID; dedupe by checksum per KB with explicit reprocessing; original persisted; never block on ingestion), §6 (documents, document_versions, versioned relative artifact paths), §7 (`/knowledge-bases/{id}/documents`, `/documents/{id}`, `/documents/{id}/file`), §9 (limit upload size/pages; path traversal; isolation where feasible), §10 (sample paper script, attribution, checksum), §5 and §19 (Documents screen: upload progress, status, PDF preview, reprocess, delete; document detail with PDF and metadata), §18 step 1 (upload the paper once, freeze checksum).
- Plan: D4, D10, D11 (no OpenAI here), D23 (formats: PDF, DOCX, HTML, TXT; overrides spec §13), T07 owns auto-ingest and the run/202 response.
- Research: `backend-libraries.md` sections 2 (PyMuPDF), 8 (FastAPI upload limits); `frontend-infra.md` section 4 (react-pdf).

## Scope
1. Migration `documents` and `document_versions`; ORM models in `models.py`.
2. `backend/app/storage.py` (spec §8): path helpers, streaming save with hashing, safe-path check, trash-based deletion, startup sweep.
3. Routes: upload, list, get, file, new version, delete, sample paper; KB responses gain `document_count`; KB delete (T03) also removes its documents' files.
4. Frontend: Documents screen (`/documents`), upload dialog with real progress, document detail with PDF preview, new-version, delete, "Load sample paper"; KB table shows document counts; nav item Documents enabled.
5. Config keys, `.env.example`, `docs/decisions.md` and `docs/limitations.md` entries.

## Out of scope
- Enqueue, runs, run IDs, `202`, auto-ingest, status transitions beyond `uploaded`, the `/documents/{id}/ingest` route: T07. Partition/page-image limits and image pixel caps: T08. Vector cleanup on delete: T11 (it extends the delete handler). Bounding-box overlays and citation page jumps: T12/T15 (the viewer built here only shows pages). `snapshot_id`, `index_version` columns: added by T07/T11 migrations. Hardened PDF isolation, rate limits, full security tests: T19. Dataset import and the evaluation use of the paper: T16.

## Dependencies
T03 (engine, `write_with_retry`, migrations, KB API and screen, selector and `?kb=` handling, `/ready`), T02 (components, `apiFetch`, Playwright), T01 (`examples/download_transformer_paper.py`, `STORAGE_ROOT`, error envelope, PyMuPDF pin, shared `/data` volume).

## Technical implementation guidance

### Libraries & native APIs
FastAPI `UploadFile` + `python-multipart` (stream `file.file` in 1 MiB chunks; do not call `await file.read()`), `hashlib.sha256`, `os.replace` (atomic on one filesystem, so tmp lives inside `STORAGE_ROOT/tmp`), `pymupdf.open(path)` with `Document.page_count`, `.needs_pass`, `.is_encrypted` and `pymupdf.FileDataError`, `fastapi.responses.FileResponse` (Starlette adds ETag/Last-Modified and Range support; verify on the pinned version), SQLAlchemy via `write_with_retry` (T03). Frontend: `react-pdf@11` (`Document`, `Page`, `pdfjs.GlobalWorkerOptions.workerSrc` set in the same module, loaded with `next/dynamic({ssr:false})`, import AnnotationLayer/TextLayer CSS; do not use `customTextRenderer`), `XMLHttpRequest` for upload (fetch exposes no upload progress), shadcn `Dialog`.

### Constraints
- Functions, no classes beyond ORM/Pydantic. The shared core `add_pdf(session, kb_id, tmp_path, filename, sha256, size, source_uri)` is used by upload and by the sample route.
- Never trust the client filename for paths. Storage layout: `STORAGE_ROOT/documents/<document_id>/original.<ext>` (`<ext>` from the validated format: pdf, docx, html, txt) (one stored file per document; versions share it because identical bytes are the dedupe key). DB stores only the relative path.
- No network or PyMuPDF work while a DB transaction is open: stream, hash and validate first, then one short write transaction.
- Upload answers `201` (no job exists yet). T07 changes this route and the sample route to `202 {"document","version","run_id"}` (same body plus `run_id`); clients must read the body, not rely on the status code.
- The original PDF is **not** an `artifacts` row (plan D14): it is `documents.file_path`, served only by `GET /documents/{id}/file`. T08's `artifacts` table holds derived, run-scoped outputs only.

### Data contracts
`documents`: `id TEXT PK`, `knowledge_base_id FK→knowledge_bases ondelete CASCADE (indexed)`, `filename TEXT` (sanitized display name), `checksum TEXT` (sha256 hex), `size_bytes INT`, `page_count INT`, `source_uri TEXT NULL` (e.g. `https://arxiv.org/abs/1706.03762v<N>` for the sample), `file_path TEXT` (relative), `status TEXT` (named CHECK: `uploaded|processing|ready|failed`; T04 only writes `uploaded`), `active_version_id TEXT NULL FK→document_versions ondelete SET NULL` (NULL until T11 validates a version), `created_at`, `updated_at`; `UNIQUE (knowledge_base_id, checksum)` named `uq_documents_kb_checksum`.
`document_versions`: `id`, `document_id FK CASCADE (indexed)`, `version_number INT`, `status` (same CHECK), `created_at`, `UNIQUE (document_id, version_number)`. Upload creates version 1. The circular FK is declared inline in the migration (SQLite accepts forward references); see Research first.
Schemas: `DocumentOut {id, knowledge_base_id, filename, checksum, size_bytes, page_count, source_uri, status, active_version_id, version_count, latest_version{id, version_number, status}, created_at, updated_at}`; `DocumentDetail` adds `versions[]`.
Routes (all `/api/v1`, errors in the T01 envelope):
- `POST /knowledge-bases/{id}/documents` multipart field `file` → 201 `{"document":DocumentOut,"version":{id,version_number,status}}`. Errors: 404 `knowledge_base_not_found`; 413 `file_too_large` with `details:{size_bytes|null,max}` (streaming counter, also checks `Content-Length`); 415 `unsupported_media_type` (declared type not one of the four formats' MIME types, e.g. `application/pdf`/`application/x-pdf` for PDF); 422 `invalid_pdf` (`%PDF-` not at offset 0 or PyMuPDF cannot open) and the other per-format codes under "Supported formats", `encrypted_pdf`, `too_many_pages` (`details:{page_count,max}`), `empty_file`; 409 `duplicate_document` with `details:{existing_document_id}`.
- `GET /knowledge-bases/{id}/documents?limit=50&offset=0&q=&status=` → `{items,total,limit,offset}`.
- `GET /documents/{id}` → `DocumentDetail`; 404 `document_not_found`.
- `GET /documents/{id}/file` → the PDF with `Content-Type: application/pdf`, `Content-Disposition: inline; filename*=UTF-8''<sanitized>`, `X-Content-Type-Options: nosniff`; Range supported (206). Missing file on disk → 404 `document_file_missing` and an error log.
- `POST /documents/{id}/versions` → 201 `{id, version_number, status:"uploaded"}`: explicit reprocess; reuses the stored file, increments `version_number`, does not change `active_version_id`.
- `DELETE /documents/{id}` → 204.
- `POST /knowledge-bases/{id}/sample-document` (no body) → 201 same shape as upload, `source_uri` set; 409 `duplicate_document`; 502 `sample_download_failed` or `sample_checksum_mismatch`. The server downloads only the fixed URL from the T01 script (imported function `download(out)`, no user-supplied URL, so no SSRF). Copy `examples/` into the api image.
- No separate upload-limits route: the dialog states the limits from the server's 413/422 `details` (`{size_bytes,max}`, `{page_count,max}`); T06 later shows the ceilings on Settings via `GET /settings/status`.
- `KnowledgeBaseOut` gains `document_count` (computed by a grouped count, not stored).

### Persistence
Upload order: stream to `STORAGE_ROOT/tmp/<uuid>.part` while hashing → validate (MIME, signature, PyMuPDF open, pages) → `os.replace` to `documents/<new_id>/original.pdf` → one write transaction inserting document + version → on `IntegrityError` or any failure remove the new directory and the tmp file. Delete: in the handler rename `documents/<id>` to `STORAGE_ROOT/trash/<id>`, delete rows, commit (rename back if the commit fails), then `shutil.rmtree` the trash entry; a failed rmtree is retried by the startup sweep. Startup sweep (`storage.sweep()` called from app lifespan): remove `tmp/*` older than 1 hour, remove everything in `trash/`, remove `documents/<id>` directories that have no row. KB delete (T03 handler) trashes all of its documents' directories the same way.

### Configuration options
`MAX_UPLOAD_MB=50`, `MAX_PDF_PAGES=200` (PDF only; defaults are proposals; adjust against spike S1 timings and record the reason in `docs/decisions.md`), `STORAGE_ROOT` (T01). Values are deployment configuration, enforced server-side.

### Supported formats and per-format validation (D23)
Validation dispatches on the sniffed format, never on the extension; `documents` gains `format TEXT` (`pdf|docx|html|txt`, named CHECK) and the stored file is `original.<ext>`; `page_count` is NULL for non-PDF.
- PDF: signature `%PDF-` at offset 0, PyMuPDF opens it, page limit, encrypted rejected (as above).
- DOCX: ZIP signature (`PK\x03\x04`) containing `[Content_Types].xml` and `word/document.xml`; MIME `application/vnd.openxmlformats-officedocument.wordprocessingml.document`; zip-bomb guard (member count and uncompressed size caps); encrypted DOCX (OLE compound file, no ZIP signature) and ZIPs without those parts rejected as `invalid_docx` / `encrypted_docx`.
- HTML: MIME `text/html`; sniff that the bytes decode (BOM, `<meta charset>`, else UTF-8) and contain an HTML tag (`<html`, `<!doctype html`, `<body` or similar in the first 4 KiB); binary or undecodable content rejected as `invalid_html`.
- TXT: MIME `text/plain`; valid UTF-8 and no NUL bytes; otherwise `invalid_txt`.
- All formats: size limit, safe storage, sha256 checksum and per-KB dedupe unchanged. `GET /documents/{id}/file` serves the original with its own content type and `nosniff`; HTML is served as an attachment, never rendered from this route.
- Preview: PDF viewer for PDF; sanitized HTML (scripts and remote resources removed) or plain-text rendering for HTML and TXT; DOCX shows a text preview built from the partition elements, or "Preview available after ingestion" until a run exists.

### Edge cases
Filename with path parts (`../../x.pdf`), control characters, 500 characters, Unicode normalization, no extension: only a display name, normalized NFC, basename only, ≤255 chars, fallback `document.pdf`. PDF with leading garbage before `%PDF-`; `.pdf` extension but HTML content; MIME says pdf but bytes are not; password-protected (needs_pass) and encrypted-without-password files; 0 pages; zero bytes; truncated upload (client aborts: tmp removed); two simultaneous identical uploads (one 201, one 409, one directory); same bytes to a different KB (allowed); delete during preview (404 on next page load, UI shows state); storage volume read-only (500 `storage_unavailable` with envelope, no row); KB deleted during upload (FK failure → 404); filename collisions (allowed, checksum decides).

### Research first
- Does the pinned FastAPI have `max_body_size` / `form_limits` as the new docs show (UNVERIFIED on the lock)? If not, use the `Content-Length` pre-check plus the streaming counter and record it.
- PyMuPDF 2.2: confirm `pymupdf.open`, `needs_pass`, `is_encrypted`, `page_count`, `FileDataError` names and that opening a corrupt file does not hang; measure open time on the sample paper.
- Does a ~40 MB upload pass through the Next proxy path chosen in T02 (body-size limits or buffering on rewrites or the Route Handler are UNVERIFIED)? If not, upload goes direct to the API origin (CORS from T01) and the decision is recorded.
- `react-pdf@11` in Next 16 + Turbopack + standalone image: worker URL, exact pdfjs-dist coupling, Node ≥22.13 (T01 pins Node 24). If it cannot be made reliable, fall back to server-rendered page PNGs (`pymupdf` `get_pixmap(dpi=...)` behind a cached route) and record it.
- Declaring the circular FK in the Alembic migration and ORM (`use_alter` is a no-op on SQLite); fall back to deriving the active version without a column only if the inline forward FK fails.
- Starlette `FileResponse` Range behavior and `Content-Disposition` with non-ASCII filenames.
- arXiv version and the redistribution position from T01 S11 (the PDF is never committed); attribution text shown in the UI and README later.

### Security & reliability
Path built only from UUIDs; `safe_path()` resolves and asserts the result is inside `STORAGE_ROOT` (rejects `..`, absolute paths and symlinks). Served filename is sanitized (no header injection). PDF bytes are served with `nosniff` and never rendered as HTML. PyMuPDF opens untrusted bytes in the API process: bounded by the size cap and page cap here, flagged as a limitation (full isolation is T19). Logs contain document and KB IDs, never file contents. The sample route downloads only the fixed arXiv URL and verifies sha256 before storing. Bounded concurrency on uploads is T19.

## Acceptance criteria
1. Given a valid 3-page PDF, when it is uploaded with `curl -F file=@x.pdf;type=application/pdf`, then 201, `status:"uploaded"`, `page_count:3`, `checksum` equals `shasum -a 256`, a `document_versions` row has `version_number:1`, and `documents/<id>/original.pdf` exists byte-identical.
2. Given the same bytes uploaded again to the same KB, then 409 `duplicate_document` with `existing_document_id`, and no new row or directory; the same bytes to a different KB return 201.
3. Given two parallel uploads of identical bytes, then exactly one 201 and one 409, one document directory, no leftover tmp file.
4. Given a text file named `a.pdf` with type `application/pdf`, then 422 `invalid_pdf`; given `type=text/plain`, then 415; given a 0-byte file, then 422 `empty_file`; none leave rows or files.
5. Given a password-protected PDF, then 422 `encrypted_pdf` with a message telling the user to remove the password.
6. Given `MAX_PDF_PAGES=2` and a 3-page PDF, then 422 `too_many_pages` with `page_count` and `max`; given `MAX_UPLOAD_MB=1` and a 2 MB file, then 413 `file_too_large` and the tmp file is gone.
7. Given a multipart filename `../../evil.pdf`, then the stored path is `documents/<uuid>/original.pdf`, `filename` is `evil.pdf`, and no file appears outside `STORAGE_ROOT`; `safe_path` rejects `..`, absolute and symlink escapes.
8. Given a stored document, when `GET /documents/{id}/file` is called, then the response body hash equals the stored checksum with `application/pdf` and `nosniff`; with `Range: bytes=0-99` it returns 206 with 100 bytes; with the file removed from disk it returns 404 `document_file_missing`.
9. Given a document, when `POST /documents/{id}/versions` is called twice, then versions 2 and 3 exist, the stored file is unchanged, `active_version_id` stays NULL, and `version_count` is 3.
10. Given a document, when it is deleted, then 204, rows (document and versions) and `documents/<id>` and trash entry are gone, a later `GET` is 404; given trash cleanup failing once, then the next API start removes it.
11. Given a KB with two documents, when the KB is deleted via T03's route, then both document rows and directories are gone.
12. Given a crash simulated by leaving `tmp/old.part` (older than 1 hour) and an unreferenced `documents/<uuid>/` directory, when the API starts, then both are removed and the log lists them.
13. Given network access, when `POST /knowledge-bases/{id}/sample-document` runs, then the Transformer paper is stored with its `source_uri` and sha256 verified against `examples/transformer-paper.sha256`; a second call returns 409; with the checksum file altered it returns 502 `sample_checksum_mismatch` and stores nothing.
14. UI: Given a selected KB with no documents, when `/documents` loads, then an `EmptyState` offers Upload and Load sample paper; without `?kb=` it asks the user to select a KB.
15. UI: Given the upload dialog, when a 30 MB PDF is sent, then a progress bar shows real bytes transferred (from `xhr.upload.onprogress`), then a "Validating" state, then the row appears; Cancel aborts the request and the server leaves no tmp file; a rejected file shows the server `message` and can be retried or removed; Upload is disabled while in flight.
16. UI: Given a 409 duplicate, then the dialog says the document exists and offers "Create new version" (calls `/versions`); Documents table columns show Upload as completed with size and pages, and Ingestion as "Not started" text (no run exists), never a fake status or percentage.
17. UI: Given a document row, when the user opens it (`?doc=<id>`), then at ≥1280 a `SplitPane` shows list and detail with metadata and the PDF rendering page 1 with next/prev, page input and zoom controls; at 1024 the detail is a tab; at 390 it is stacked; reload keeps the selection; no horizontal overflow.
18. UI: Given Delete, then `ConfirmDialog` names the file and warns that the original and later artifacts are removed; the KB table shows the updated `document_count`.
19. Per format (D23): given a valid small PDF, DOCX, HTML and TXT, then each uploads with 201, correct `format`, checksum equal to `shasum -a 256`, and `original.<ext>` stored byte-identical; `page_count` is set for PDF only.
20. Given a `.docx` that is not a ZIP, a ZIP lacking `word/document.xml`, a zip-bomb, or an encrypted DOCX, then 422 (`invalid_docx` or `encrypted_docx`) and nothing is stored.
21. Given an HTML file with undecodable bytes or no HTML markup, and a TXT with invalid UTF-8 or NUL bytes, then 422 `invalid_html` / `invalid_txt`; a MIME not matching the sniffed format gives 415.
22. Given a file whose extension and MIME claim one format but whose bytes are another, then it is rejected (sniffed format wins); the page limit never applies to non-PDF formats.
23. UI: Given a stored HTML, TXT and DOCX, then the detail pane shows sanitized HTML (no script execution, no remote loads), plain text, and the DOCX text preview or "available after ingestion"; PDF still uses the PDF viewer; "Load sample paper" still adds the PDF.

## Testing requirements
- Unit `test_storage.py`: `safe_path` traversal/symlink/absolute rejection and filename sanitization (protects §9 path traversal), sweep rules (protects crash cleanup).
- Unit `test_pdf_validation.py` with PDFs generated by PyMuPDF in `conftest` (valid, encrypted via `doc.save(encryption=..., user_pw=...)`, fake `.pdf`, empty, oversized, too many pages): proves each rejection code and that valid files pass.
- API integration `test_documents_api.py` (TestClient, file DB, tmp storage): AC1–AC13 incl. dedupe per KB, parallel duplicate threads, Range, version creation, delete, KB delete cascade with files, error envelope; asserts no tmp files remain after every failure path.
- Integration `test_upload_atomicity.py`: forced failure after `os.replace` but before commit removes the directory; forced `IntegrityError` removes it; write-lock contention returns 503 `database_busy` with no file left (proves file/DB consistency).
- Failure recovery: restart (new app instance on same storage/DB) keeps documents and files; sweep run at startup cleans seeded debris.
- Sample route test with the download function monkeypatched to a local fixture PDF and a wrong checksum (the real download is a manual/network step).
- Unit `test_format_validation.py` with tiny generated fixtures per format (valid and each rejection: fake extension, truncated or encrypted DOCX, zip-bomb, bad-charset HTML, invalid-UTF-8 and NUL TXT, MIME mismatch); API tests for AC19-AC22 per format; Vitest/Playwright sanitisation payloads (`<script>`, `onerror`, remote `<img>`) for AC23.
- Playwright `e2e/documents.spec.ts` (1440 and 390): upload fixture, progress UI, duplicate then new version, preview renders a canvas, delete with confirmation, no overflow; the "Load sample paper" test runs only with `E2E_NETWORK=1`. Fixture: a small synthetic PDF in `backend/tests/fixtures/`.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Migration reviewed by hand; `alembic check` clean; named constraints.
- `docs/decisions.md`: storage layout, one-file-per-document rule, 201-now/202-later, limits defaults and rationale, viewer choice and proxy decision; `docs/limitations.md`: PyMuPDF opens untrusted PDFs in the API process, sample PDF not committed.
- `nav.ts` Documents enabled; KB table shows `document_count`; no placeholder ingestion actions.
- Spike S11 attribution text reused in the UI source line.

## Verification steps
```bash
./start.sh                                      # other shell; wait for healthy
python3 examples/download_transformer_paper.py   # sample for manual upload
KB=$(curl -s -X POST localhost:8000/api/v1/knowledge-bases -H 'Content-Type: application/json' -d '{"name":"Papers"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -i -F 'file=@examples/data/attention-is-all-you-need.pdf;type=application/pdf' localhost:8000/api/v1/knowledge-bases/$KB/documents   # 201, page_count > 0
curl -s -i -F 'file=@examples/data/attention-is-all-you-need.pdf;type=application/pdf' localhost:8000/api/v1/knowledge-bases/$KB/documents   # 409 duplicate_document
printf 'hello' > /tmp/fake.pdf && curl -s -i -F 'file=@/tmp/fake.pdf;type=application/pdf' localhost:8000/api/v1/knowledge-bases/$KB/documents  # 422 invalid_pdf
curl -s -i -F 'file=@/tmp/fake.pdf;type=text/plain' localhost:8000/api/v1/knowledge-bases/$KB/documents    # 415
curl -s -o /tmp/out.pdf localhost:8000/api/v1/documents/<id>/file && shasum -a 256 /tmp/out.pdf   # equals checksum
curl -s -i -H 'Range: bytes=0-99' localhost:8000/api/v1/documents/<id>/file | head -5            # 206
curl -s -X POST localhost:8000/api/v1/documents/<id>/versions                                     # version 2
docker compose exec api ls /data/storage/documents                                                # one dir per document
curl -s -i -X DELETE localhost:8000/api/v1/documents/<id> && docker compose exec api ls /data/storage/documents /data/storage/trash
curl -s -X POST localhost:8000/api/v1/knowledge-bases/$KB/sample-document                         # 201 (network)
cd backend && uv run pytest tests/unit tests/integration -q && uv run alembic check
cd ../frontend && npx playwright test e2e/documents.spec.ts
```
UI click path: Knowledge Bases → select Papers → Documents → Upload (choose the PDF, watch real progress) → upload again (duplicate dialog → Create new version) → click the row (PDF opens, change page and zoom) → resize to 1024 and 390 → Delete (confirm) → Load sample paper from the empty state.
