# Scratchpad: UI restructure: KB documents, phased pipeline, tabbed configuration

## Card line

- ~~**UI restructure: KB documents, phased pipeline, tabbed configuration**~~ (asked 2026-11-30) — user: "Okay, so several things. I'm testing UI right now. I see menu documents and menu knowledge bases. So first of all, we don't need menu documents. That view of the documents should be on knowledge base when after I'm clicking to the knowledge base name. So basically when I will click knowledge base name, inside it should open what documents inside of this. That's the first thing. And in Pipeline Explorer, I see drop down documents. That is wrong. In Pipeline Explorer, it should be, instead of document, it should be like a big box of, like a select files or drop files, where user can upload multiple files through, that box. It's a normal regular box which is everybody uses in web to upload. And we don't need a document version also, because we're just uploading document and that's it. So basically the idea is we have knowledge base. Inside knowledge base we have documents in UI representation. And in pipeline I will select multiple files. Then I will select to which knowledge base to upload. First of all, I don't like that knowledge base drop down on top right. That we don't need. Instead of top right, we can move it to the top left, basically the right side of menu. It will be there. And that's how it will be. Third thing, in Pipeline Explorer, I see so many menus, all same color, same thing. We should have a section. The pipeline should be like a phase. Like a first phase, I'm selecting files, uploading. Second phase, I'm configuring chunking. I don't know, and I'm third phase, I'm configuring profile, prompts, blah blah, which is good. So basically I wanted to review this Pipeline Explorer, the menus at the Explorer screen, which opens a lot of menus. It's not like that. It's a pipeline. It should be like a phase. So user select one thing, opens another group of page, and configures that another group of things. So that's how it should be. And I'm expecting same thing in all environment. Not like, for example, if I go to, configuration, click to, for example, default, I see long, configuration. Instead of long configuration, that should be had tabs on top, like a partitioning, chunking, multimodal summarization. So user know what is there and where to click to know, not just a long list. So have a ticket for this and work on it.". Size: project. Phase: qa. Branch: `feat/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration`. Spec: `docs/superpowers/specs/2026-11-30-ui-restructure-design.md`. Plan: `docs/superpowers/plans/2026-11-30-ui-restructure.md`. Scratchpad: `docs/superpowers/scratchpads/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration.md`.
  Accept: No Documents nav item, clicking a KB name opens its documents, KB selector sits top left beside the menu not top right; Pipeline phase 1 is a select-or-drop multi-file upload box plus target KB, no document or version dropdown, then chunking, then profile and prompts phases; Configuration profile edit shows tabs (partitioning, chunking, multimodal summarization) not one long list, and the updated Playwright specs pass

## Card

user: "Okay, so several things. I'm testing UI right now. I see menu documents and menu knowledge bases. So first of all, we don't need menu documents. That view of the documents should be on knowledge base when after I'm clicking to the knowledge base name. So basically when I will click knowledge base name, inside it should open what documents inside of this. That's the first thing. And in Pipeline Explorer, I see drop down documents. That is wrong. In Pipeline Explorer, it should be, instead of document, it should be like a big box of, like a select files or drop files, where user can upload multiple files through, that box. It's a normal regular box which is everybody uses in web to upload. And we don't need a document version also, because we're just uploading document and that's it. So basically the idea is we have knowledge base. Inside knowledge base we have documents in UI representation. And in pipeline I will select multiple files. Then I will select to which knowledge base to upload. First of all, I don't like that knowledge base drop down on top right. That we don't need. Instead of top right, we can move it to the top left, basically the right side of menu. It will be there. And that's how it will be. Third thing, in Pipeline Explorer, I see so many menus, all same color, same thing. We should have a section. The pipeline should be like a phase. Like a first phase, I'm selecting files, uploading. Second phase, I'm configuring chunking. I don't know, and I'm third phase, I'm configuring profile, prompts, blah blah, which is good. So basically I wanted to review this Pipeline Explorer, the menus at the Explorer screen, which opens a lot of menus. It's not like that. It's a pipeline. It should be like a phase. So user select one thing, opens another group of page, and configures that another group of things. So that's how it should be. And I'm expecting same thing in all environment. Not like, for example, if I go to, configuration, click to, for example, default, I see long, configuration. Instead of long configuration, that should be had tabs on top, like a partitioning, chunking, multimodal summarization. So user know what is there and where to click to know, not just a long list. So have a ticket for this and work on it."
Asked 2026-11-30. Size: project. Spec/plan: docs/superpowers/specs/2026-11-30-ui-restructure-design.md, docs/superpowers/plans/2026-11-30-ui-restructure.md  No ticket file: the user's words are the spec source. User pressed Start on this card on the web board.

## Steps

none

## Done

- [x] Size + Accept — project, 3 Accept items (my call)
- [x] Spec + plan + drift check
- [x] Isolate worktree — a3c62d8
- [x] Task 1 Shell: nav, KB selector left, KB name opens documents — 62e4d05
- [x] Task 2 Configuration profile as tabs — dce970d
- [x] Task 3 Pipeline wizard as phases — 45d8189, fix c272d61 (Next/Start shared DOM button, keys)
- [x] Task 4 Phase 1: multi-file upload box and target KB — 1c0816b
- [x] Task 5 Docs: spec, decisions, limitations — 5e1632d
- [x] Final whole-branch review + at most one fix round — fixes 6e617e3 (rebased)
- [x] QA tests on rebased tip — 3b92c76
- [ ] Ship

## Decisions

- my call: Size project — why: four asks across shell, KB, documents, pipeline wizard, config screens and e2e specs.
- my call: Accept = 3 items (shell/KB docs; phased pipeline with upload box; tabbed config + e2e green) — why: one per ask group, under 200 chars.

- my call (drift check): Pipeline Explorer = nav item /pipeline (T07 wizard); /documents route stays as KB documents view, only nav entry removed; config tabs = backend schema groups; tabs/phases applied to Configuration + wizard only.
- my call (drift check): upload gets start_run flag (default true); wizard sends false so each file gets exactly one run, the user's — why: research plan kept the upload auto-run, which doubles runs and paid AI calls.

## Open findings

Final review (opus): Accept 1-3 met in code. Fixed in 6e617e3 (lead checked diff):
- I1 run-wizard.tsx:127 start.isSuccess in blocked: partial multi-file start cannot retry; drop isSuccess.
- I2 run-wizard.tsx:154 Start over leaves start state; also start.reset().
- I3 files-phase.tsx:169 KB select changeable after partial upload; disable once any row uploaded.
- M1 files-phase.tsx:157 Remove clickable during upload; disabled={busy}.
- M2 config-form.tsx:189 tab unmount loses invalid JSON text; forceMount + hidden inactive; drop the limitations.md entry.
- M3 stepper.tsx:16 SR text Running/Completed/Pending; step-specific text.
- M4 e2e: no Retry after failed upload test; add to run-upload.spec.ts.
- Not fixed (pre-existing on main, explorer.tsx:112-116): Run history label stale status; out of scope.

## Tests

- QA on rebased tip 3b92c76 (worktree stack): fe lint+typecheck ok; Playwright one project at a time --no-deps --workers=1: desktop 27, tablet 14, mobile 13, stack 10, stack-kb 9, stack-mobile 9, stack-documents 9+9, stack-prompts 11+10, stack-runs 20+20 (test stages); stack-config 10+10 (after 3b92c76 tab-name fix; first run failed exact tab name with issue badge), stack-partition 4+4, stack-summarize 1+1, stack-index 1+1, stack-explorer 8+8+8 (fake AI). Worker integration 433 passed 4 skipped. Worker unit 342 passed (stack env vars unset; with RAG_FAKE_AI/CORS_ORIGINS set 3 env-only failures). ruff check ok, format 130 files ok. Screenshots 1440/1024/390 of kbs/docs/pipeline/config, no overflow: session scratchpad shots/qa/.
- T1 62e4d05: lint/typecheck/build green; ui nav desktop/tablet/mobile 35 passed; stack-kb/mobile/documents/documents-mobile 95 passed. Worktree stack up on 8100/3200.
- T3 45d8189: stack-runs(+mobile) 166 passed. stack-partition needs APP_ENV=test RAG_FAKE_AI=true (fake AI, real stages): lead run 3 passed, chunk-preview.spec.ts:11 times out at 90s deterministically (run shown running after Start run; worker task succeeded).
- c272d61: Next click submitted the form (React reused button, type flipped to submit); keys fix. stack-partition(+mobile) 8 passed with APP_ENV=test RAG_FAKE_AI=true.
- T4 1c0816b: lint/typecheck/build green; worker integration -k upload 15 passed; stack-runs(+mobile) 38 passed; stack-partition(+mobile) 8 passed. Host uv is x86_64 (onnxruntime) so unit ran in worker: 336 passed, 2 failed (test_errors CORS, test_prompt_hash spec path) - check on main at QA. playwright.config stack-runs testMatch now run-(setup|view|upload).
- T2 dce970d: lint/typecheck/build green; stack-config + stack-config-mobile 136 passed.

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

## Evidence

- Tests: `Playwright 23 projects one at a time --workers=1 on the worktree stack; worker pytest integration + unit; ruff; npm lint/typecheck` -> Playwright all green (stack-config 10+10, stack-runs 20+20, stack-partition 4+4, stack-explorer 8x3); integration 433 passed; unit 342 passed (on 3b92c76)
- Diff: 27 files changed, 705 insertions(+), 148 deletions(-)
- Commits: 3b92c76 test(e2e): match a configuration tab by its title prefix, its name carries the issue count; 6e617e3 fix(pipeline): retry after partial start, lock KB after upload, keep config tab text, step labels; 1d3107b docs: UI restructure in spec, decisions and limitations; c9f3bb2 feat(pipeline): multi-file upload box and target knowledge base in phase 1; 03fc269 fix(pipeline): Next no longer submits the run wizard form; 46d2901 feat(frontend): pipeline wizard as three phases with a stepper; f194e76 feat(ui): configuration profile as tabs per schema group; c884ec3 feat(ui): drop Documents nav, KB name opens documents, KB selector top left
- Open findings: Final review (opus): Accept 1-3 met in code. Fixed in 6e617e3 (lead checked diff): - I1 run-wizard.tsx:127 start.isSuccess in blocked: partial multi-file start cannot retry; drop isSuccess. - I2 run-wizard.tsx:154 Start over leaves start state; also start.reset(). - I3 files-phase.tsx:169 KB select changeable after partial upload; disable once any row uploaded. - M1 files-phase.tsx:157 Remove clickable during upload; disabled={busy}. - M2 config-form.tsx:189 tab unmount loses invalid JSON text; forceMount + hidden inactive; drop the limitations.md entry. - M3 stepper.tsx:16 SR text Running/Completed/Pending; step-specific text. - M4 e2e: no Retry after failed upload test; add to run-upload.spec.ts. - Not fixed (pre-existing on main, explorer.tsx:112-116): Run history label stale status; out of scope.
- Note: branch not rebased on main
- [x] No Documents nav item, clicking a KB name opens its documents, KB selector sits top left beside the menu not top right — nav.ts no Documents; knowledge-bases.spec KB-name link + selector x-position tests pass (stack-kb 9, stack-mobile 9); ui nav 10 items; screenshots 1440/1024/390
- [x] Pipeline phase 1 is a select-or-drop multi-file upload box plus target KB, no document or version dropdown, then chunking, then profile and prompts phases — run-upload.spec (two files, one run each, duplicate, invalid, retry) + run-setup.spec pass in stack-runs 20+20; chunk-preview 4+4
- [x] Configuration profile edit shows tabs (partitioning, chunking, multimodal summarization) not one long list, and the updated Playwright specs pass — configuration.spec tabs per backend group, edit survives tab switch, issue badge; stack-config 10 + mobile 10; all 23 projects green

## Retro

- Slowed us: The phase split reused one DOM button for Next and Start run, so Next launched a run; only the partition e2e caught it and a debug agent was needed.
- Fix waves: 1
- Open findings at ship: Final review (opus): Accept 1-3 met in code. Fixed in 6e617e3 (lead checked diff): - I1 run-wizard.tsx:127 start.isSuccess in blocked: partial multi-file start cannot retry; drop isSuccess. - I2 run-wizard.tsx:154 Start over leaves start state; also start.reset(). - I3 files-phase.tsx:169 KB select changeable after partial upload; disable once any row uploaded. - M1 files-phase.tsx:157 Remove clickable during upload; disabled={busy}. - M2 config-form.tsx:189 tab unmount loses invalid JSON text; forceMount + hidden inactive; drop the limitations.md entry. - M3 stepper.tsx:16 SR text Running/Completed/Pending; step-specific text. - M4 e2e: no Retry after failed upload test; add to run-upload.spec.ts. - Not fixed (pre-existing on main, explorer.tsx:112-116): Run history label stale status; out of scope.
Lesson candidate: Tests that depend on an env switch set it themselves (monkeypatch), never inherit the stack env.
Lesson candidate: Buttons of different type rendered in the same slot get distinct React keys, so a click never flips Next into submit.

## Release

- Navigation: the Documents menu item is gone; clicking a knowledge base name opens its documents. The knowledge base selector moved from the top right to the top left, next to the menu.
- Pipeline Explorer is now a three-phase setup with a stepper: 1 Files (drag-and-drop or choose several files, pick the target knowledge base, upload), 2 Chunking, 3 Profile and prompts. No document or document-version dropdowns. Each uploaded file gets exactly one run, the one you configure (upload API: optional start_run flag).
- Configuration: a profile shows one tab per settings group (Partitioning, Chunking, Multimodal summarization, ...) instead of one long list; a tab with problems shows a count.
- Fixes found in review: retry after a partial multi-file start, KB locked after upload, unapplied JSON text kept across tab switches.
