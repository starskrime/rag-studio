# Scratchpad: T04 Document upload and source management

## Card
user: "Implement PDF upload, file validation, checksum calculation, duplicate detection, document metadata, original file storage, and document preview. Support document lifecycle management through the UI. Add the Transformer research paper as a reproducible example document." (asked 2026-11-29). Ticket: `docs/tickets/T04-document-upload-sources.md` (widened by plan D23 to PDF, DOCX, HTML, TXT per the owner's T08 rename). Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Branch
none

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
none

## In flight
none

## Next action
brainstorming (questions opted out): write docs/superpowers/specs/2026-11-29-t04-document-upload-design.md.

## Decisions
- my call: Size project — why: per-format upload validation, storage, dedupe/versions, file serving, delete, a Documents screen with upload progress and preview, sample paper flow.
- Upload returns 201 (no enqueue yet); T07 changes it to 202 + run_id. Delete removes DB rows + files; T11 adds vector cleanup (plan contracts).

## Open findings
none

## Tests
none

## External state
origin/main = 1a8b0cc pushed.

## Notes
- Owner rules: clean-code showcase (no sprawl/duplication/patches); functions first; unit/integration clearly separated; polished frontend reusing T02/T03 components.
- T03 facts: db.session_scope(write), write_with_retry, DatabaseBusy→503; UTC column type in models.py; KB API + selector (useSelectedKb by id); every FK ondelete explicit (docs/architecture.md); /ready includes storage + sqlite.
- Sample paper: examples/download_transformer_paper.py (arXiv v7, sha256 bdfaa68d…df697); the PDF is never committed.
- Host shell under Rosetta: backend uv via `arch -arm64 ~/.local/bin/uv`; integration tests run inside the compose worker (redis/chroma not published).

## Release
none

## Ledger
none
