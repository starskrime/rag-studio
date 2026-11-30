# Scratchpad: T08 High-resolution TXT, DOCX, HTML, PDF partitioning and visual extraction

## Card
user: "Implement Unstructured-based PDF partitioning. Preserve element categories, original text, titles, page numbers, coordinates, hierarchy, images, table HTML, captions, and original metadata. Implement mathematical equation detection and PDF region rendering where native extraction is insufficient. Expose actual partitioning outputs and artifacts for inspection. Validate the implementation against the Transformer paper."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T08-pdf-partitioning-visual-extraction.md (AC1..AC15). Depends on T07 (shipped v0.7.0).
Spec: docs/superpowers/specs/2026-11-29-t08-partitioning-design.md
Plan: docs/superpowers/plans/2026-11-29-t08-partitioning.md

## Branch
feat/t08-high-resolution-txt-docx-html-pdf-partitioning-and-visual-extraction

## Worktree
.claude/worktrees/t08-high-resolution-txt-docx-html-pdf-partitioning-and-visual-extraction

## Head
none

## Step
6 Build, task 1 of 9

## Steps
none

## Done
- [x] Size: project
- [x] Spec + plan — 79bb4b4; lead drift check added caption/title checks to Task 9
- [x] Isolate worktree
- [ ] Task 1 verify UNVERIFIED APIs, docx extra, settings, fixtures
- [ ] Task 2 pure elements.py + render.py (geometry, modality, formula heuristics)
- [ ] Task 3 artifacts table 0006, ctx.write, StageError, safe paths, delete+sweep
- [ ] Task 4 PDF stage (child process, raw+enriched JSON, crops, counts, rerun)
- [ ] Task 5 DOCX, HTML, TXT through the same stage
- [ ] Task 6 /artifacts/{id} + elements list/detail API
- [ ] Task 7 actionable failures + kill-child-and-retry recovery
- [ ] Task 8 run-view counts + elements link + Playwright project
- [ ] Task 9 validate on the Transformer paper + docs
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
Dispatch implementer for plan Task 1.

## Decisions
- my call (drift check): captions and titles were only in the quote; added explicit caption/title assertions to plan Task 9 — why: user asked to preserve captions and titles.
- my call: Size project — why: new stage, artifacts table + migration, file-serving API, coordinate math, four formats, UI counts.
- my call: Accept line condensed from ticket AC1-AC15 (see card).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Board set to pause after T08 (user /kanban pause, 2026-11-29): ship T08, then stop.
- Spec my-calls: StageError carries cause+fix text (changes T07 rule that errors never carry str(exc), for these types only); StageContext.write so stale attempts can't write artifact rows; explicit per-format dispatch dict (not auto.partition); artifact ids seeded with element order; Unstructured crops JPEG, formula crops PyMuPDF PNG; event type partition.phase; real partition overridden by fake stage under RAG_TEST_STAGES so UI test needs a stack with test stages off. Existing bug: stage-detail.tsx renders count values as {value} -> object by_category crashes (Task 8 fixes). Verified in worker: python-docx missing -> need unstructured[pdf,docx]; partition_pdf has password param. Unmeasured ceilings: partition_timeout_s=1800, max_crop_pixels=25M. DOCX/HTML images deferred (documented limitation).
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
