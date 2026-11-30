# Scratchpad: T08 High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction

## Card
user: "Implement Unstructured-based PDF partitioning. Preserve element categories, original text, titles, page numbers, coordinates, hierarchy, images, table HTML, captions, and original metadata. Implement mathematical equation detection and PDF region rendering where native extraction is insufficient. Expose actual partitioning outputs and artifacts for inspection. Validate the implementation against the Transformer paper."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T08-pdf-partitioning-visual-extraction.md (AC1..AC15). Depends on T07 (shipped v0.7.0).
Spec: docs/superpowers/specs/2026-11-29-t08-partitioning-design.md (to write)
Plan: docs/superpowers/plans/2026-11-29-t08-partitioning.md (to write)

## Branch
none (feat/t08-high-resolution-txt-docx-html-pdf-partitioning-and-visual-extraction at step 5)

## Worktree
none

## Head
none

## Step
4 Spec and plan

## Steps
none

## Done
- [x] Size: project
- [ ] Spec + plan (research agent, sonnet) + lead drift check
- [ ] Isolate worktree
- [ ] Build plan tasks (1 sonnet implementer per task)
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip (stack: worker integration, slow hi_res on the paper, run e2e)
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): 116-line ticket, unstructured/pymupdf APIs to verify inside the worker image (pdf group is container-only), 15 ACs.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = file serving (path traversal, nosniff, 410), user file deletion (AC12), migration, change well over 300 lines.
- Lead: drift check, diff checks, QA on the worktree stack, ship (release finished by hand: tag).

## In flight
none

## Next action
Dispatch research agent to write spec + plan.

## Decisions
- my call: Size project — why: new stage, artifacts table + migration, file-serving API, coordinate math, four formats, UI counts.
- my call: Accept line condensed from ticket AC1-AC15 (see card).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done". Finish by hand: `git tag -a vX.Y.Z`, `board.py archive`, Shipped line, commit, push main + tag, cleanup. Done for v0.6.0 and v0.7.0.
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG).
- Stack Playwright run projects (stack-runs, stack-runs-mobile) must run sequentially (one restarts the worker); stack needs APP_ENV=test RAG_TEST_STAGES=true for fake stages.
- pdf dependency group is container-only (unstructured, hi_res models): verify unstructured 0.27.38 / pymupdf APIs inside the worker image; spikes run via backend/spikes/compose.spikes.yaml. Sample paper: python3 examples/download_transformer_paper.py (git-ignored; never commit PDFs or full-page crops).
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config.
- Worktree QA: API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; `docker compose exec -T worker uv run pytest tests/integration -m integration`; `docker compose down -v`, rm worktree .env after.

## Release
none

## Ledger
none
