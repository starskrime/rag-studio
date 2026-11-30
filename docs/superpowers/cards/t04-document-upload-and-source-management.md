# Scratchpad: T04 Document upload and source management

## Card line

- ~~**T04 Document upload and source management**~~ (asked 2026-11-29) — user: "Implement PDF upload, file validation, checksum calculation, duplicate detection, document metadata, original file storage, and document preview. Support document lifecycle management through the UI. Add the Transformer research paper as a reproducible example document.". Size: project. Phase: qa. Spec: `docs/superpowers/specs/2026-11-29-t04-document-upload-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t04-document-upload.md`. Branch: feat/t04-document-upload-and-source-management. Scratchpad: `docs/superpowers/scratchpads/t04-document-upload-and-source-management.md`. Ticket: `docs/tickets/T04-document-upload-sources.md`. Depends on: T03.

## Card

user: "Implement PDF upload, file validation, checksum calculation, duplicate detection, document metadata, original file storage, and document preview. Support document lifecycle management through the UI. Add the Transformer research paper as a reproducible example document." (asked 2026-11-29). Ticket: `docs/tickets/T04-document-upload-sources.md` (widened by plan D23 to PDF, DOCX, HTML, TXT per the owner's T08 rename). Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Steps

none

## Done

- Plan tasks 1-7 — f1ae145..840b536 — why: T04 plan (see ledger)

## Decisions

- my call: owner asked mid-build for an explicit file-select block → added to Task 5 (drop zone + Choose file + inspect + client reject).
- my call: worktree compose runs use COMPOSE_PROJECT_NAME=t04 (shared openrag volume broke the owner's start.sh; root fix = owner's bug card next).
- my call: Size project — why: per-format upload validation, storage, dedupe/versions, file serving, delete, a Documents screen with upload progress and preview, sample paper flow.
- Upload returns 201 (no enqueue yet); T07 changes it to 202 + run_id. Delete removes DB rows + files; T11 adds vector cleanup (plan contracts).

## Open findings

- Skipped minors from final-fix-report (M2,M3,M5,M6,M8,M9,M10,M12; M7→T11; M14 owner call).
- Owner's openrag_app_data volume was migrated by worktree runs (bug card next).

## Tests

Lead on a877556 (COMPOSE_PROJECT_NAME=t04qa): unit 87, integration 68, vitest 41, build ok, playwright 90 passed/0 failed.

## External state

origin/main = 1a8b0cc pushed.

## Notes

- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration clearly separated; polished frontend reusing T02/T03 components.
- T03 facts: db.session_scope(write), write_with_retry, DatabaseBusy→503; UTC column type in models.py; KB API + selector (useSelectedKb by id); every FK ondelete explicit (docs/architecture.md); /ready includes storage + sqlite.
- Sample paper: examples/download_transformer_paper.py (arXiv v7, sha256 bdfaa68d…df697); the PDF is never committed.
- Host shell under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`; integration tests run inside the compose worker (redis/chroma not published).

## Evidence

- Tests: `ruff+pytest; compose worker pytest -m integration; npm lint/typecheck/test/build; ./start.sh + playwright all projects` -> unit 87; integration 68; vitest 41; build ok; playwright 90 passed, 53 skipped, 0 failed on a877556 (on a877556)
- Diff: 51 files changed, 4111 insertions(+), 77 deletions(-)
- Commits: a877556 fix(t04): one upload limit, one JSON parse helper, preview state per document; 2ebecb2 fix(t04): delete by stored path, stream-capped uploads, crash-safe trash, single storage module; 5d7d556 test(t04): documents e2e and docs; 7dab34a feat(t04): document previews; f824635 feat(t04): documents screen and upload dialog; e67ebf6 feat(t04): sample paper route; 6baae19 feat(t04): documents API with dedupe, versions and delete; 3b318fe feat(t04): per-format file validation; +1 more
- Open findings: - Skipped minors from final-fix-report (M2,M3,M5,M6,M8,M9,M10,M12; M7→T11; M14 owner call). - Owner's openrag_app_data volume was migrated by worktree runs (bug card next).
- [x] C1 delete cannot touch paths from the URL — DocId UUID guard + row-first delete; DELETE /documents/%2E regression test
- [x] C2 size cap while streaming — CappedRequest; 120 MiB stream test reads only a prefix; 70 MB e2e shows server limit
- [x] File-select block (owner) — drop zone + Choose file + inspect; documents.spec.ts
- [x] Sample paper reproducible — sha256 verified at runtime; PDF never committed

## Retro

- Slowed us: The whole-branch review found two Critical security bugs (a delete path from the URL; no streaming size cap) that no per-task review saw; worktree runs shared the owner's volumes and broke their start.sh.
- Fix waves: 0
- Open findings at ship: - Skipped minors from final-fix-report (M2,M3,M5,M6,M8,M9,M10,M12; M7→T11; M14 owner call). - Owner's openrag_app_data volume was migrated by worktree runs (bug card next).
Lesson candidate: Every compose command in a worktree uses its own COMPOSE_PROJECT_NAME so test runs never touch the owner's volumes.

## Release

v0.4.0, 2026-11-29, commits f1ae145..a877556 (fast-forward onto main), pushed.
