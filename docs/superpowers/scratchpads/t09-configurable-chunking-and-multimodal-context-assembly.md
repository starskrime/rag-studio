# Scratchpad: T09 Configurable chunking and multimodal context assembly

## Card
user: "Implement all chunking strategies required by the specification: Title-based chunking; Element-count-based chunking; Token-count-based chunking; Recursive character chunking; Basic character chunking. Expose strategy selection and strategy-specific parameters through the UI. Preserve source element relationships, original content, page numbers, coordinates, titles, and citation metadata across all strategies. Associate relevant images, tables, diagrams, and equations with their logical text context. Ensure no visual or mathematical content is silently discarded during chunking."
Asked 2026-11-29. Size: project. Ticket: docs/tickets/T09-chunking-context-assembly.md (AC1..AC12). Depends on T08 (shipped v0.8.0).
Spec: docs/superpowers/specs/2026-11-30-t09-chunking-design.md
Plan: docs/superpowers/plans/2026-11-30-t09-chunking.md

## Branch
feat/t09-configurable-chunking-and-multimodal-context-assembly

## Worktree
.claude/worktrees/t09-configurable-chunking-and-multimodal-context-assembly

## Head
none

## Step
6 Build, task 1 of 8

## Steps
none

## Done
- [x] Size: project
- [x] Spec + plan + drift check — eaf6363
- [x] Isolate worktree
- [ ] Task 1 deps, tokenizer warm-up, research S13
- [ ] Task 2 five strategy functions with offsets
- [ ] Task 3 association, tables, empty chunks, coverage, parametrised preservation test
- [ ] Task 4 chunks table (0007) + chunk stage
- [ ] Task 5 classify stage
- [ ] Task 6 POST /chunk-preview
- [ ] Task 7 wizard chunking fields, preview panel, overrides on ingest + snapshot preview
- [ ] Task 8 real-paper validation, Playwright, docs
- [ ] Final whole-branch review (opus) + at most one fix round
- [ ] QA tests on rebased tip (stack: worker integration, slow chunk on the paper, wizard e2e)
- [ ] Ship

## Plan
- Spec+plan: 1 research agent (sonnet): 110-line ticket, 5 strategies (unstructured chunk_by_title/basic, element/token count, recursive), visual association, preview API, wizard UI; APIs to verify against pinned versions.
- Build: subagent-driven, 1 implement agent (sonnet) per plan task, no per-task review.
- Review: 1 final_review agent (opus), whole branch: risk triggers = data-loss invariant (no visual/math content silently dropped), migration, change well over 300 lines.
- Lead: drift check, diff checks, QA on the worktree stack, ship (release finished by hand: tag).

## In flight
none

## Next action
Dispatch implementer for plan Task 1.

## Decisions
- my call (accepting spec): base `unstructured==0.27.38` (no extras) + langchain-text-splitters move to main deps so /chunk-preview calls the same function as the stage (no Celery result backend); hi_res extras stay in the worker-only pdf group — why: preview parity (AC9) without adding a result backend; tension with AGENTS.md pdf-group line -> tell the user at ship, do not edit AGENTS.md.
- my call: Size project — why: new chunk + classify stages, chunks table, preview API, five strategies, wizard UI.
- my call: Accept line condensed from ticket AC1-AC12 (see card).

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Spec my-calls: optional `overrides` (chunking, visual_association only) on ingest + /snapshots/preview so the wizard can change chunking; T06 policy names win (section_proximity, none); tables/images removed from text flow before strategies, only tables end a segment; count strategy explicit in both units; chunks get `chunked` status, element_id in bboxes, doc_char_* offsets for non-PDF; one transaction for chunk write; no preview timeout (deviation, limitations.md); e2e in e2e/stack-partition/. Unverified -> Task 1: keep_separator=True, decode_with_offsets slice, elements_from_dicts coverage on paper, API image build after dep move.
- Board set to pause after T09 (user /kanban pause, 2026-11-30): ship T09, then stop.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done". Finish by hand: git tag -a vX.Y.Z, board.py archive, Shipped line, commit, push main + tag, cleanup (done for v0.6.0-v0.8.0).
- Release notes: no "Version: ..." line in ## Release (ship copies every line into CHANGELOG).
- Stack: stack-runs / stack-runs-mobile need APP_ENV=test RAG_TEST_STAGES=true and must run sequentially; stack-partition projects need test stages OFF. Slow tests on the paper run in the worker via backend/spikes/compose.spikes.yaml (repo at /repo). Worktree compose is its own project; never -p openrag.
- T08 facts: enriched elements carry ids, category, text, page_number, coordinates {points, system PixelSpace, layout_width/height}, parent_id (category_depth absent), modality and uncertainty flags; artifacts table immutable (no UPDATE/REPLACE, DELETE ok); StageError cause+fix; StageContext.write ownership-guarded; partition child in subprocess. Paper: 246 elements, 7 images, 4 tables, 7 equations in 5 Formula elements; captions: Fig1/Table2/Table4 FigureCaption, Fig2/Table1/Table3 NarrativeText.
- Lessons proposed (none accepted): INSERT OR REPLACE blocked by immutability triggers; worktree compose own project; concurrency tests use real processes; UI briefs name the exact SVG element; spike numbers written to JSON by the measuring script; snapshot hash fields derive from the stored resolved config.

## Release
none

## Ledger
none
