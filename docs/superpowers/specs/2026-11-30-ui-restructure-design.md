# UI restructure: KB documents, phased pipeline, tabbed configuration (design)

Card: `docs/superpowers/scratchpads/ui-restructure-kb-documents-phased-pipeline-tabbed-configuration.md` (user feedback 2026-11-30). No ticket file: the user's words are the spec source. Frontend plus one optional upload flag (section 6).

## 1. Goal

Make the studio read as one flow: a knowledge base contains its documents; the pipeline is a short sequence of phases; every dense screen uses tabs instead of one long list. Four asks, nothing else.

## 2. The four asks mapped to UI changes

| Ask (user's words) | Change |
|---|---|
| (a) "we don't need menu documents... when I click the knowledge base name, inside it should open what documents inside" | Remove the `Documents` item from `navItems` (`frontend/src/lib/nav.ts`). In `knowledge-bases/page.tsx` the KB name cell becomes a `Link` to `/documents?kb=<id>` (the documents view). The Documents view keeps its route (section 4). |
| (b) "instead of document, a big box of select files or drop files... multiple files... no document version... then select to which knowledge base" | Pipeline phase 1 = a multi-file select-or-drop box plus a target-KB select. The `Document` and `Document version` dropdowns are deleted from the wizard. |
| (c) "remove KB dropdown top right... move it to the top left, right side of the menu" | In `AppShell` the header's `ml-auto` selector slot moves directly after the sidebar toggle buttons (left); popover `align="start"`. |
| (d) "pipeline should be like a phase... one thing, opens another group... same thing in all environment... configuration > default shows tabs" | `/pipeline` setup becomes a 3-step stepper (Files, Chunking, Profile and prompts), one group per step. `ConfigForm` shows one tab per backend group instead of stacked fieldsets. |

## 3. Interpretations ("my call")

- **"Pipeline Explorer" = the nav item at `/pipeline`** (T07 run setup wizard at `/pipeline?document=` plus T12 run view at `/pipeline?run=`). The "dropdown documents" and "many same-colour menus" are the wizard's selects and fieldset; the run view (`?run=`) is unchanged. my call: the nav item now opens the wizard at phase 1 (it used to show "No run selected").
- **my call: no Documents route in the nav, but the route `/documents` stays as the KB documents view** (query `?kb=&doc=`), so index variants (`/documents/index-variants`), document detail, Overview links and the documents, run-view and index specs keep working. Only the nav entry and the entry path change. Why: user feedback 2026-11-30 asks for the entry change, not a URL migration; a move to `/knowledge-bases/[id]` would break links for no visible gain.
- **my call: no document version picker in the wizard** — why: user feedback 2026-11-30. Document versions stay in the data model. Phase 1 uses the version the upload just created. Reprocess (document detail) still creates a version and opens `/pipeline?document=&version=`: phase 1 then shows that one document as a read-only row ("Reprocessing <filename>, version N") instead of a drop box.
- **my call: files are uploaded when the user leaves phase 1** (button "Upload and continue"), not at the end. Why: the snapshot preview and chunk preview endpoints need a real document version id. Uploading uses the existing `POST /knowledge-bases/{kb}/documents` once per file, sequentially, with real byte progress (`uploadDocument` in `lib/documents.ts`). After a successful upload phase 1 is locked to the uploaded documents; "Start over" resets.
- **my call: duplicates (HTTP 409 `duplicate_document`) are reused**: the existing document's latest version is used and the row says "Already in this knowledge base".
- **my call (lead, drift check): the wizard upload starts no run.** `POST /knowledge-bases/{kb}/documents` gains an optional query flag `start_run: bool = True`; the wizard sends `start_run=false`, so each file gets exactly one run, the one the user configures. `DocumentCreated.run_id` becomes `str | None`. Why: otherwise every file would get a default-config run plus the user's run (two runs, double paid AI calls, and a `run_in_progress` conflict). The documents-view upload dialog and the sample button keep the default (`true`). A file abandoned after phase 1 stays `uploaded` with no run; Reprocess on its detail page runs it.
- **my call: previews use the first file** when several are uploaded; the chosen settings apply to every file. Start run launches one `POST /documents/{id}/ingest` per document, each with its own Idempotency-Key.
- **my call: after Start run** one file navigates to `/pipeline?run=<id>` (as today); several files show a result list (file, status, link to its run) on the same screen, since the run view is per run.
- **my call: phase order follows the user's words** (files, chunking, profile and prompts) although chunking edits overrides on top of a config version. The default profile and its latest version are preselected from phase 1; changing profile or version in phase 3 resets chunking overrides, and phase 3 says so when overrides exist.
- **my call: configuration tabs = the backend `schema.groups`** (10: Partitioning, Chunking, Visual association, Multimodal summarization, Embedding, Vector index, Retrieval, Generation, Evaluation, Pricing), in server order. No new grouping is invented. A tab with a validation error or warning shows a count badge so a problem in a hidden tab is not missed.
- **my call: the tabbed pattern is applied to Configuration (profile edit) and the wizard** ("same thing in all environment" read as the two screens that are long forms). Prompt Studio, Settings and the run view already use short or split layouts and are not touched.

## 4. Screens and files touched

| Area | Files |
|---|---|
| Nav, shell | `lib/nav.ts`, `components/app-shell.tsx`, `components/kb-selector.tsx` (popover alignment), `components/nav-list.tsx` plus an optional `alsoActive` prefix on `NavItem` (Knowledge Bases stays highlighted under `/documents`) |
| KB to documents | `app/knowledge-bases/page.tsx` (name link), `app/documents/page.tsx` (breadcrumb: Knowledge Bases / KB name; copy), `app/overview/overview.tsx` (links unchanged) |
| Configuration tabs | `app/configuration/config-form.tsx` (tabs by group), `app/configuration/page.tsx` only if it relies on the fieldsets |
| Wizard phases | `app/pipeline/page.tsx` (no params opens the wizard), `app/pipeline/run-wizard.tsx` (split into phases), new `components/stepper.tsx`, new `components/file-drop-zone.tsx`, `app/pipeline/chunking-fields.tsx` (fieldset becomes a plain section), `lib/runs.ts` (key per document) |
| Unchanged | Backend, run view (`explorer.tsx`), document detail, upload dialog on the documents view, `lib/documents.ts` helpers (reused) |

## 5. States (AGENTS.md section 4)

- **Phase 1:** empty (box, "PDF, DOCX, HTML or TXT", KB select; Continue disabled until at least one valid file and a KB), no KB exists (empty state: "Create a knowledge base" link to `/knowledge-bases`), selected files list with per-file validation error (`checkFile`), uploading (per-file progress bar from real bytes, announced), partial failure (failed row shows the `ApiError` with correlation id and Retry for that file; succeeded files stay uploaded), success (rows with filename, size, "Uploaded" or "Already in this knowledge base").
- **Phases 2 and 3:** loading (skeleton while config schema/profiles/versions load), error (`ErrorState` with retry), preview pending (existing `aria-busy`), 422 field errors under the field (existing), run conflict (existing alert).
- **Start run:** pending ("Starting run", button disabled, same idempotency key on double click), success (navigate or result list), error (`ErrorState` with retry).
- **Configuration tabs:** loading skeleton (existing), error, tab with errors shows a badge; unsaved-changes guard (`DiscardGuard`) unchanged; switching tabs never drops the draft (draft lives in the page, not in the tab).
- **KB documents view:** existing loading/empty/error states unchanged.

## 6. Backend

One change: `start_run` query flag on upload (section 3), with a unit or integration test. Reused: `POST /knowledge-bases/{kb}/documents` (creates document + version 1, plus a default run unless `start_run=false`; N files = N calls, no batch endpoint exists and none is added: sequential calls give per-file progress and errors), `GET /documents/{id}` (latest version after a duplicate), `POST /documents/{id}/ingest` (one run per document version; N documents = N runs, no multi-document run exists), snapshot and chunk preview endpoints, `GET /config-schema` (groups).

## 7. Responsive and accessibility

- 1280+: stepper in one row above a two-pane `SplitPane` (form left, previews right, as today). 768-1279: stepper row stays; panes in tabs ("Setup", "Previews"). Below 768: stepper tiles scroll horizontally inside their own container (`overflow-x-auto`), panes stacked, controls `max-md:h-10`; no horizontal page overflow (existing `noHorizontalOverflow` helper at 1440 and 390).
- Configuration tabs: `TabsList` scrolls horizontally on its own (`overflow-x-auto`) below 1280; the panel never overflows the page.
- Stepper: `<ol aria-label="Pipeline phases">`, current step `aria-current="step"`, completed steps are buttons (go back), upcoming steps are not focusable targets; state is text plus icon, not colour alone; phase change moves focus to the phase heading and announces "Step 2 of 3: Chunking" through `StatusAnnouncer`.
- Drop zone: real `<input type="file" multiple accept={ACCEPT}>` (keyboard and screen reader path; the visible label is the target), drag state announced by style plus text, visible focus ring (`peer-focus-visible:ring-2`), `prefers-reduced-motion` respected (no animation).
- Tabs: Radix `ui/tabs.tsx` (arrow keys, `role=tab`), visible focus.
- KB selector at top left: same Popover button, `aria-label="Knowledge base"` unchanged; at 390 the header is toggle plus selector (`max-w-56` truncates), no overflow.

## 8. Mockup mapping (`docs/mockups/pipeline-original.svg`, viewBox 760x435)

The SVG has no stepper, tabs or drop box. New elements reuse these exact SVG elements (my call: reuse, nothing invented). Tokens are the spec section 19 tokens already in `globals.css`.

| New element | SVG element to match | Fills, borders, marks |
|---|---|---|
| Stepper tile (same size as timeline tile) | Timeline tiles `rect y188 88x48 rx5` (pitch 96); label `text size10 #dbe5ef` at y223; mark `size12` at y205 | Done: fill `#163c33`, stroke `#347b64`, mark `✓` `#6ee7b7`. Current: fill `#173a53`, stroke `#38bdf8`, mark `◉` `#7dd3fc`. Upcoming: fill `#202b3a`, stroke `#344153`, mark `○` `#64748b`. Implement by reusing the `statuses` map and tile classes of `components/stage-timeline.tsx`; tile may be wider than 88 (min-w) to hold "Profile and prompts". Heading above it: `text size12 bold #e2e8f0` ("Pipeline execution" style). |
| Phase panel (the group under the stepper) | Panel `rect x175 y252 274x164 rx6 fill #182231 stroke #344153`; title `size12 bold #e2e8f0` | `rounded-md border border-line bg-panel p-4`, title `h2` bold. Replaces the stacked `fieldset` borders. |
| Drop zone | No SVG element. Derived from the panel rect and the row rect `x187 w250 h25 rx3 #222f40` | `rounded-md` (rx6) fill `#182231` (`bg-panel`) with a 1px dashed `#344153` border; drag-over: stroke `#38bdf8`, fill `#173a53` (current-tile colours); text `size11 #a3b3c7`, hint `size10 #8193a8`. File rows: `rx3 #222f40` rows, filename `#cbd5e1`, size `#9aaec2`, status mark as tile marks. |
| Configuration tabs | No SVG element. Derived from the nav active item `rect x8 y168 140x29 rx5 #28465b` and the panel rect | `TabsList` bottom border `#344153`; active trigger fill `#28465b`, text `#e0f2fe`, rx5; inactive text `#b6c2d1`; content in the phase panel (`#182231`, stroke `#344153`, rx6). Error badge: tile "current" colours are not used; use `text-error` count in `Badge`. |
| KB selector | Breadcrumb `text size10 #8193a8` line stays under the header | Existing outline `Button size="sm"`; only its position changes. |

Any value not in the SVG is marked above as derived; the reviewer checks colours by token, not by eye.

## 9. Accept checks (card)

1. `navItems` has no `Documents`; `ui/navigation.spec.ts` lists 10 items; clicking a KB name on `/knowledge-bases` lands on `/documents?kb=<id>` showing that KB's documents; at 1440 and 390 the KB selector's bounding box starts left of the header's centre and right of the sidebar toggle (not at the right edge).
2. `/pipeline` shows stepper step 1 "Files" with a drop box (`input[type=file][multiple]`) and a KB select; no `Document` or `Document version` label exists on the page (`getByLabel` count 0); after upload step 2 is Chunking, step 3 is Profile and prompts with Start run.
3. `/configuration` profile edit shows tabs named after the backend groups (Partitioning, Chunking, Multimodal summarization, ...); one group's fields visible at a time; changing a field, switching tab and back keeps the value; updated Playwright specs pass.

## 10. Out of scope (not asked)

Run view (`?run=`) layout; document detail redesign; Prompt Studio and Settings layouts; a batch upload endpoint or multi-document run; removing the upload dialog on the documents view; URL migration of `/documents`; deleting or hiding document versions in the data model or on the document detail page; new design tokens; theming; new config fields; changing the auto-run default of the documents-view upload; keyboard shortcuts; localisation.
