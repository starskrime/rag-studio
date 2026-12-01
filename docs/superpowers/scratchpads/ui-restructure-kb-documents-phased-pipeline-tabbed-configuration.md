# Scratchpad: UI restructure: KB documents, phased pipeline, tabbed configuration

## Card
user: "Okay, so several things. I'm testing UI right now. I see menu documents and menu knowledge bases. So first of all, we don't need menu documents. That view of the documents should be on knowledge base when after I'm clicking to the knowledge base name. So basically when I will click knowledge base name, inside it should open what documents inside of this. That's the first thing. And in Pipeline Explorer, I see drop down documents. That is wrong. In Pipeline Explorer, it should be, instead of document, it should be like a big box of, like a select files or drop files, where user can upload multiple files through, that box. It's a normal regular box which is everybody uses in web to upload. And we don't need a document version also, because we're just uploading document and that's it. So basically the idea is we have knowledge base. Inside knowledge base we have documents in UI representation. And in pipeline I will select multiple files. Then I will select to which knowledge base to upload. First of all, I don't like that knowledge base drop down on top right. That we don't need. Instead of top right, we can move it to the top left, basically the right side of menu. It will be there. And that's how it will be. Third thing, in Pipeline Explorer, I see so many menus, all same color, same thing. We should have a section. The pipeline should be like a phase. Like a first phase, I'm selecting files, uploading. Second phase, I'm configuring chunking. I don't know, and I'm third phase, I'm configuring profile, prompts, blah blah, which is good. So basically I wanted to review this Pipeline Explorer, the menus at the Explorer screen, which opens a lot of menus. It's not like that. It's a pipeline. It should be like a phase. So user select one thing, opens another group of page, and configures that another group of things. So that's how it should be. And I'm expecting same thing in all environment. Not like, for example, if I go to, configuration, click to, for example, default, I see long, configuration. Instead of long configuration, that should be had tabs on top, like a partitioning, chunking, multimodal summarization. So user know what is there and where to click to know, not just a long list. So have a ticket for this and work on it."
Asked 2026-11-30. Size: project. Spec/plan: docs/superpowers/specs/2026-11-30-ui-restructure-design.md, docs/superpowers/plans/2026-11-30-ui-restructure.md  No ticket file: the user's words are the spec source. User pressed Start on this card on the web board.

## Branch
feat/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration

## Worktree
/Users/bakirtalibov/Desktop/projects_for_github_ai/openRag/.claude/worktrees/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration

## Head
none

## Step
6 Build, task 1 of 5

## Steps
none

## Done
- [x] Size + Accept — project, 3 Accept items (my call)
- [x] Spec + plan + drift check
- [x] Isolate worktree — a3c62d8
- [ ] Task 1 Shell: nav, KB selector left, KB name opens documents
- [ ] Task 2 Configuration profile as tabs
- [ ] Task 3 Pipeline wizard as phases
- [ ] Task 4 Phase 1: multi-file upload box and target KB
- [ ] Task 5 Docs: spec, decisions, limitations
- [ ] Final whole-branch review + at most one fix round
- [ ] QA tests on rebased tip
- [ ] Ship

## In flight
none

## Next action
Task 1 implementer (sonnet).

## Decisions
- my call: Size project — why: four asks across shell, KB, documents, pipeline wizard, config screens and e2e specs.
- my call: Accept = 3 items (shell/KB docs; phased pipeline with upload box; tabbed config + e2e green) — why: one per ask group, under 200 chars.

- my call (drift check): Pipeline Explorer = nav item /pipeline (T07 wizard); /documents route stays as KB documents view, only nav entry removed; config tabs = backend schema groups; tabs/phases applied to Configuration + wizard only.
- my call (drift check): upload gets start_run flag (default true); wizard sends false so each file gets exactly one run, the user's — why: research plan kept the upload auto-run, which doubles runs and paid AI calls.

## Plan (who does what)
- Spec + plan: 1 research agent (sonnet) from card words + current UI code.
- Drift check: lead.
- Build: 1 implementer (sonnet) per plan task, each opens its screen at 1440 and 390 on the worktree stack.
- Review: 1 final_review (opus) whole-branch against Accept; at most one fix round.
- QA: lead on worktree compose stack, Playwright projects one at a time, screenshots 1440/1024/390.

## Open findings
none

## Tests
none yet

## External state
none

## Notes
- Board: user pressed Start on this card and ran /kanban resume 1 (2026-11-30): this card only, then the board pauses.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- The user's four asks (all must be covered, nothing added): (a) remove the Documents nav item; clicking a knowledge base name opens that KB's documents; (b) Pipeline Explorer: replace the documents dropdown with a standard select-or-drop multi-file upload box, no document version picker, then pick the target knowledge base; (c) remove the knowledge-base dropdown at top right; put the KB selector at top left, right of the menu; (d) pipeline as phases (1 select/upload files, 2 chunking, 3 profile/prompts...), one group per step instead of many same-looking sections, and the same tabbed approach everywhere, e.g. Configuration profile edit shows tabs (partitioning, chunking, multimodal summarization, ...) instead of one long list.
- Shipped screens touched: T02 app shell (nav, KB selector, AppShell, NavList, nav.ts), T03 knowledge bases page, T04 documents page + upload, T06 configuration screen (config-form, ui_fields groups), T07 run wizard at /pipeline, T09 chunking fields + chunk preview, T12 Pipeline Explorer + Chunk Inspector, T11 index variants page. Existing e2e specs under frontend/e2e/ will need updating (documents nav, KB selector placement). Playwright runs with workers: 1.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.

## Release
none

## Ledger
none
