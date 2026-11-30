# Scratchpad: T04 Document upload and source management

## Card
user: "Implement PDF upload, file validation, checksum calculation, duplicate detection, document metadata, original file storage, and document preview. Support document lifecycle management through the UI. Add the Transformer research paper as a reproducible example document." (asked 2026-11-29). Ticket: `docs/tickets/T04-document-upload-sources.md` (widened by plan D23 to PDF, DOCX, HTML, TXT per the owner's T08 rename). Shared rules: `docs/tickets/README.md`, AGENTS.md. Size: project.

## Branch
feat/t04-document-upload-and-source-management

## Worktree
.claude/worktrees/t04-document-upload-and-source-management

## Head
840b5366bc55fce8fa0f18f0c577cd24baf19984

## Step
7 Review done → QA

## Steps
none

## Done
- Plan tasks 1-7 — f1ae145..840b536 — why: T04 plan (see ledger)

## In flight
none

## Next action
Dispatch final_review (opus) on the whole branch.

## Decisions
- my call: owner asked mid-build for an explicit file-select block → added to Task 5 (drop zone + Choose file + inspect + client reject).
- my call: worktree compose runs use COMPOSE_PROJECT_NAME=t04 (shared openrag volume broke the owner's start.sh; root fix = owner's bug card next).
- my call: Size project — why: per-format upload validation, storage, dedupe/versions, file serving, delete, a Documents screen with upload progress and preview, sample paper flow.
- Upload returns 201 (no enqueue yet); T07 changes it to 202 + run_id. Delete removes DB rows + files; T11 adds vector cleanup (plan contracts).

## Open findings
- Skipped minors from final-fix-report (M2,M3,M5,M6,M8,M9,M10,M12; M7→T11; M14 owner call).
- Owner's openrag_app_data volume was migrated by worktree runs (bug card next).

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
# SDD ledger — plan: /Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/t04-document-upload-and-source-management/docs/superpowers/plans/2026-11-29-t04-document-upload.md
Task 1: complete f1ae145 (unit 47, integration 36; implementer ran 'docker builder prune -af' when the Docker VM disk was full — global build cache cleared)
Task 2: complete 9f062de (validate() table-driven; generic MIME → extension per settled call; 84 unit)
Task 3: complete ce3fe67 (unit 84, compose integration 61). Open finding: host-run cross-process test fails because lifespan sweep writes /data/storage (introduced by T04 sweep) — fix in final round: the test sets STORAGE_ROOT to a tmp dir.
Task 4: complete 9d6d7da (sample route reuses add_document; examples via additional_contexts on api/worker/migrate; live: 201 then 409, sha matches, 15 pages; integration 66)
Ruling: worktree compose runs use COMPOSE_PROJECT_NAME=t04 from Task 5 on (owner's start.sh broke: shared openrag_app_data at 0002 while main has 0001) — root fix is the owner's bug card, next after T04.
Task 5: complete 371f7d5 (file-select block per owner: drop zone + Choose file + inspect + client reject; vitest 37, e2e 55 incl documents stack spec on t04 project; shared pager; client 50MB mirrors backend default)
Task 6: complete aee1821 (react-pdf 11.1.0 worker via import.meta.url, dynamic ssr:false; DOMPurify sandboxed iframe; vitest 43; previews stack spec green)
Task 7: complete 840b536 (found+fixed: Next proxy truncated bodies >10MB → proxyClientMaxBodySize 64mb, 12MB e2e guard; host cross-process test env fixed; e2e 88 pass/53 skip; integration 66; vitest 43)
ALL TASKS COMPLETE — head 840b536
Final review (opus): NOT READY; 2 Critical (C1 delete moves files before row lookup → '.' id renames documents/; C2 no early size check), 8 Important, M1 page-state bug. Rebased → 14089b0
Fix round: 7f5a9d1 519b669 (C1: DocId UUID guard + row-first delete + remove_documents refuses non documents/<id>; C2: CappedRequest stream cap with envelope 413 details.max — lead read both; I1-I8 fixed; I4: frontend has no size constant, shows server's limit). Skipped minors listed in final-fix-report.
