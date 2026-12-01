# UI restructure implementation plan

Spec: `docs/superpowers/specs/2026-11-30-ui-restructure-design.md` (read it first; it holds the "my call" decisions and the SVG mapping). Frontend plus one backend flag (Task 4). Rules: `AGENTS.md` section 4 (real data, all states, 1280/768/390, a11y), clean-code showcase (no duplication: grep before writing a helper, reuse `FieldRow`, `uploadDocument`, `checkFile`, `StatusAnnouncer`, `statuses`). No live OpenAI calls of any kind; e2e uses the stack's fake AI. A one-shot paid live test (none planned here) must create its output folder and write results before asserting.

Every task: work in a worktree stack; open the changed screen at 1440 and 390 and compare with the spec section 8 elements:
`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`, then run Playwright with `WEB_PORT=3200 API_PORT=8100` (keep WEB_PORT off 3100) and `--workers=1`. Stack-runs needs `APP_ENV=test RAG_TEST_STAGES=true`; stack-partition projects need test stages off (see AGENTS.md section 6). Common checks:
`cd frontend && npm run lint && npm run typecheck && npm run build`. Backend is touched only in Task 4: run `cd backend && uv run pytest -q && uv run ruff check . && uv run ruff format --check .` there.

## Task 1 Shell: nav, KB selector left, KB name opens documents

Asks (a), (c). Accept 1.

Files: `frontend/src/lib/nav.ts`, `components/app-shell.tsx`, `components/kb-selector.tsx`, `components/nav-list.tsx`, `app/knowledge-bases/page.tsx`, `app/documents/page.tsx`.

Steps:
1. `nav.ts`: delete the `Documents` item and the unused `FileText` import; add optional `alsoActive?: string` to `NavItem`; set `alsoActive: "/documents"` on Knowledge Bases. `nav-list.tsx`: `active` also true when `pathname.startsWith(alsoActive)`.
2. `app-shell.tsx`: remove `ml-auto` wrapper; render `{selector}` right after the two toggle buttons in the same flex row (`gap-3`, `min-w-0`). `kb-selector.tsx`: `PopoverContent align="start"`.
3. `knowledge-bases/page.tsx`: the KB name cell is `<Link href={hrefWithKb("/documents", kb.id)}>{kb.name}</Link>` (underline on hover, visible focus, `max-md:min-h-10`). Keep the Select button (not asked to remove).
4. `documents/page.tsx`: header trail "Knowledge Bases / {KB name}" (name links back to the KB list); empty copy "Documents belong to a knowledge base..." unchanged. Keep every other behaviour.
5. SVG to match: header and selector use existing tokens only; nothing new (spec section 8, KB selector row).

E2E to update (replace, never drop):
- `e2e/ui/navigation.spec.ts`: remove `["Documents", null]` from `items`; fix any count/order assertions to 10 items.
- `e2e/stack/knowledge-bases.spec.ts`: selector tests keep the `Knowledge base` button locator; add one test "clicking a KB name opens its documents" (`getByRole("link", { name: kb.name })` -> URL `/documents?kb=<id>` and heading with the KB name) and one assert that the selector's `boundingBox().x` is less than half the viewport width and greater than the sidebar toggle's x (1440 and 390, projects `stack-kb`, `stack-mobile`).
- `e2e/stack/documents.spec.ts` and `run-view.spec.ts` use `/documents?kb=` directly: confirm they still pass, change nothing unless a nav click is found.

Verify: common checks; `npx playwright test --project=desktop --project=tablet --project=mobile e2e/ui/navigation.spec.ts --workers=1`; `WEB_PORT=3200 API_PORT=8100 npx playwright test --project=stack-kb --project=stack-mobile --project=stack-documents --project=stack-documents-mobile --workers=1`. Open `/knowledge-bases` and `/documents?kb=...` at 1440 and 390.

## Task 2 Configuration profile as tabs

Ask (d, configuration part). Accept 3.

Files: `frontend/src/app/configuration/config-form.tsx` (and `page.tsx` only if it depends on the fieldset markup), uses `components/ui/tabs.tsx`.

Steps:
1. In `ConfigForm` replace the stacked `<fieldset>`s with `<Tabs>`: one `TabsTrigger` per `schema.groups` entry in `order` (value = `group.key`, label = `group.title`), one `TabsContent` per group holding that group's `FieldRow`s (same props as now). Default tab = first group; controlled by local state so a validation error can be revealed: tab with `errors`/`warnings` (use `messagesByPath` and `ui_fields[].group`) shows a count `Badge` in the trigger.
2. Keep the top-level `errors[""]` alert above the tabs. Panel wrapper: `rounded-md border border-line bg-panel p-4` (SVG panel `rect #182231 stroke #344153 rx6`); `TabsList` `overflow-x-auto` and `max-w-full`; active trigger fill `#28465b`, text `#e0f2fe`, rx5, inactive `#b6c2d1` (spec section 8).
3. Keep the group title as the tab panel `aria-label` and keep a `role="group"` with the group title name on each panel so assertions on groups still have a handle. The draft is owned by the page, so switching tabs keeps edits.
4. Chunking group only shows the selected strategy's fields (existing `visibleFields`); unchanged.

E2E to update (`e2e/stack/configuration.spec.ts`, projects `stack-config`, `stack-config-mobile`):
- "schema form shows effective defaults for every group": for each group click `getByRole("tab", { name: group.title })` then assert the panel is visible (replaces the group-visible loop).
- Fields are found by `[id="cfg-<path>"]`; every test that edits or reads a field first selects its group's tab (add a `showGroup(page, title)` helper next to `show`). The Generation prompt test: click tab "Generation" then the existing select.
- Add one test: edit a Chunking field, switch to Embedding and back, value persists; and one that a validation error puts a count badge on its tab (reuse an existing invalid-value case from the file).
- The existing narrow-layout `show(page, "Form")` helper is unrelated (page-level tabs) and stays.

Verify: common checks; `WEB_PORT=3200 API_PORT=8100 npx playwright test --project=stack-config --project=stack-config-mobile --workers=1`. Open `/configuration` (default profile) at 1440 and 390: tab strip scrolls, no page overflow.

## Task 3 Pipeline wizard as phases (chunking, profile and prompts)

Ask (d, pipeline part). Accept 2 (phases 2 and 3). Existing documents only; the upload box comes in Task 4.

Files: new `frontend/src/components/stepper.tsx`; `app/pipeline/run-wizard.tsx`; `app/pipeline/chunking-fields.tsx`; `app/pipeline/page.tsx`.

Steps:
1. `stepper.tsx`: `Stepper({ steps: {key,label}[], current: number, onSelect })` rendering `<ol aria-label="Pipeline phases">` of tiles matching the SVG timeline tiles (spec section 8: done `#163c33`/`#347b64` `✓ #6ee7b7`; current `#173a53`/`#38bdf8` `◉ #7dd3fc`; upcoming `#202b3a`/`#344153` `○ #64748b`; label size10 `#dbe5ef`, mark size12). Reuse the tile classes/`statuses` from `components/stage-timeline.tsx` rather than copying colours; extract a shared tile class there if needed (no duplication). Done steps are buttons; `aria-current="step"`; row scrolls inside itself below 1280.
2. `run-wizard.tsx`: remove the `Document` and `Document version` selects and the `documents` list query. The document comes from `?document=`, version from `?version=` (default latest, as today). Split the single form into three phase components in the same file (functions, no new abstractions): phase 1 "Files" (read-only row "Reprocessing <filename>, version N"; Task 4 replaces this with the drop box), phase 2 "Chunking" (`ChunkingFields` + `ChunkPreview`), phase 3 "Profile and prompts" (profile, configuration version, search-text prompt, resolved snapshot, Start run, run-conflict alert). Back and Next buttons; Start run only in phase 3. One phase visible at a time inside the phase panel; the previews pane (`SplitPane` right) shows what belongs to the current phase.
3. `chunking-fields.tsx`: fieldset becomes a plain `div` (the phase panel supplies the border); keep the heading text "Chunking" as a visible `h3` and `role="group"` named "Chunking".
4. Focus the phase heading on change and announce "Step N of 3: <label>" with `StatusAnnouncer`. Changing profile or version resets overrides and says so when overrides exist.
5. `page.tsx`: unchanged until Task 4 (no params still shows the empty state; its action stays "Go to Documents" for now).

E2E to update:
- `e2e/stack/run-setup.spec.ts` (project `stack-runs`, `-mobile`): "wizard preview shows the resolved snapshot...": goto `/pipeline?kb=&document=`, click Next twice (phase 3), then the heading "Resolved snapshot", Index variant text, Start run, URL `/pipeline?run=`. "double click on Start run": same two Next clicks. "Reprocess opens the wizard on the new version": assert the phase-1 row text matches "version 2" instead of the `Document`/`Document version` selects (add an assert that `getByLabel("Document version")` count is 0). "layout at 1440 and 390": keep the overflow check on every phase (click through).
- `e2e/stack-partition/chunk-preview.spec.ts` (`stack-partition`, `-mobile`; test stages OFF): after `goto`, click Next once so phase 2 "Chunking" is shown, then the existing assertions on the `Chunking` group unchanged; before `Start run` click Next to phase 3. The profile test at line ~80 (`getByLabel("Configuration profile")`) goes to phase 3 first.
- `e2e/stack-summarize/summarize-stage.spec.ts`, `stack-explorer/*`, `stack-index/*`, `stack/pipeline-live.spec.ts`: read for `pipeline?document` or `Start run`; they use `?run=` and API uploads, so expect no change; list any that fail.

Verify: common checks; `APP_ENV=test RAG_TEST_STAGES=true` stack: `npx playwright test --project=stack-runs --project=stack-runs-mobile --workers=1`; test stages off: `--project=stack-partition --project=stack-partition-mobile --workers=1`. Open `/pipeline?kb=...&document=...` at 1440 and 390 in each phase.

## Task 4 Phase 1: multi-file upload box and target knowledge base

Ask (b). Accept 2 (phase 1).

Files: `backend/app/api/documents.py` (upload `start_run` flag), a backend test; new `frontend/src/components/file-drop-zone.tsx`; `app/pipeline/run-wizard.tsx`, `app/pipeline/page.tsx`; `lib/runs.ts` (idempotency key per document); reuse `lib/documents.ts` (`uploadDocument`, `checkFile`, `ACCEPT`, `formatBytes`, `getDocument`, `invalidateDocuments`).

Steps:
0. Backend (spec section 3, lead's call): `upload_document` takes `start_run: bool = True` (query); `add_document` skips `create_run` and `dispatch_new` when false; `DocumentCreated.run_id: str | None`. Test: upload with `start_run=false` creates document + version 1 and no run (integration test next to the existing upload tests, mocked AI). Frontend `uploadDocument` gets an optional flag; check every `run_id` consumer still type-checks.
1. `file-drop-zone.tsx`: `FileDropZone({ onFiles, disabled })`: `<input type="file" multiple accept={ACCEPT} className="peer sr-only">` plus a `<label>` drop target (pattern of `documents/upload-dialog.tsx` lines for dragging/`peer-focus-visible`; do not copy its single-file code, give it `multiple` and an array callback). Look: spec section 8 drop zone row (fill `#182231`, dashed `#344153`, drag-over `#38bdf8`/`#173a53`, text `#a3b3c7`, hint `#8193a8`). Text: "Drag files here, or Choose files", hint "PDF, DOCX, HTML or TXT".
2. `run-wizard.tsx` phase 1: drop box, file list (name, size, per-file `checkFile` error, remove button), target KB `<select>` (list from `listKbs`, preselected from `?kb=`, writes `?kb=` through `useSelectedKb().select`), button "Upload and continue" (disabled until a valid file and a KB). On click upload sequentially with `uploadDocument(..., start_run=false)` (per-file progress bar, failed row with `ApiError` and Retry, duplicates 409 use `existing_document_id` and the document's latest version via `getDocument`), then keep `{documentId, versionId, filename}[]` in state and go to phase 2. After upload phase 1 is locked (list shown with "Uploaded"), "Start over" resets.
3. Previews and snapshot use the first uploaded version; Start run launches one `launchRun` per document with its own Idempotency-Key (extend `keyFor` use: one ref per version id). One file: `router.push('/pipeline?run=<id>')`. Several: a result list (file, link `Open run`) with `StatusAnnouncer` "N runs started"; a `run_in_progress` conflict row links to the running run.
4. `?document=` entry (Reprocess) still works: phase 1 is then the read-only row from Task 3 and the drop box is not shown.
5. `page.tsx`: no params renders `RunWizard` (phase 1); `?run=` still the Explorer. Remove the obsolete "No run selected" empty state and its "Go to Documents" link.
6. No KB at all: `EmptyState` "Create a knowledge base" with a link to `/knowledge-bases`.

E2E to update or add (project `stack-runs` and `-mobile`, new file `e2e/stack/pipeline-upload.spec.ts` matched by the existing `run-(setup|view)|pipeline-live` regexp only if renamed `run-upload.spec.ts`; use that name so no config change is needed):
- New "upload two files through the phases": create a KB by API, goto `/pipeline?kb=`, `setInputFiles` on the file input with two small generated files (`.txt`/`.html`, as other specs do), assert no `Document`/`Document version` labels, choose KB, Upload and continue, Next to phase 3, Start run, assert exactly one run per uploaded document via `GET /documents/{id}/runs` (no upload auto-run) and the result list has two links.
- New "duplicate file is reused": upload the same file twice, second shows "Already in this knowledge base", still one document in the KB.
- New "invalid file shows its error and blocks Continue".
- Keep the overflow test at 390 on phase 1.
- Clean up created KBs in `afterEach` (`cleanUp` in `e2e/stack/runs.ts`).

Verify: common checks; stack-runs projects as in Task 3 with `--workers=1`. Open `/pipeline` at 1440 and 390 and drop two files.

## Task 5 Docs: spec, decisions, limitations

Files: `RAG_STUDIO_SPEC.md`, `docs/decisions.md`, `docs/limitations.md`, this card's spec if numbers changed.

Steps:
1. `RAG_STUDIO_SPEC.md` section 19 (navigation list ~line 376) loses `Documents`; the KB selector is at the top left of the header; the screen table row "Knowledge Bases / Documents" (line ~381) and the `Documents` row of the section 8 screens table (~line 142) say that a knowledge base opens its documents view; the Pipeline Explorer entry describes the 3-phase setup (Files with multi-file upload and target KB, Chunking, Profile and prompts) with no document or version picker; the Configuration entry says tabs per group. Do not edit the embedded mockup SVG.
2. `docs/decisions.md`: new section "UI restructure (2026-11-30)" with each of: "my call: no Documents nav item; `/documents` stays as the KB documents route — why: user feedback 2026-11-30"; "my call: no document version picker in the wizard (versions stay in the data model; Reprocess opens the wizard on its new version) — why: user feedback 2026-11-30"; KB selector at top left; upload at the end of phase 1 because previews need a version; duplicates reuse the existing document; N files = N uploads and N runs, only a `start_run` flag added; tabs are the backend groups.
3. `docs/decisions.md` also gets the `start_run=false` call. `docs/limitations.md`: previews use the first file only; a file uploaded in phase 1 stays in the KB with no run if the user abandons the wizard; no batch upload endpoint (sequential calls).
4. Verify evidence: record the Playwright projects run per task and the viewport checks in the card notes (not in repo docs).

Verify: `cd frontend && npm run lint && npm run typecheck && npm run build`; grep `RAG_STUDIO_SPEC.md` for "Documents," in the nav line to confirm it is gone.
