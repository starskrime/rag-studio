# Pipeline setup redesign: implementation plan

Spec: `docs/superpowers/specs/2026-11-30-pipeline-setup-redesign-design.md` (read it first; section numbers below refer to it). Rules: `AGENTS.md` (functions first, no wrappers, no duplication, partitioning only in the worker, `BEGIN IMMEDIATE` writes via `write_with_retry`, real data only, every UI state, accessible, responsive). No live OpenAI calls anywhere; the sample partition needs no key. Do not commit unless the lead says so.

Worktree stack for every integration or Playwright run: `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (never `-p openrag`). Host `uv` may be x86_64 and fail on onnxruntime: run backend tests in the worker: `docker compose exec -T worker uv run pytest tests/integration -m integration -k <name>`; unit tests on the host: `cd backend && uv run pytest tests/unit -k <name>`. Playwright: `cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=<name> --workers=1`. Projects needing test stages: start the stack with `APP_ENV=test RAG_TEST_STAGES=true` (`stack-runs`, `stack-runs-mobile`). Projects needing test stages OFF and real partition: `stack-partition`, `stack-partition-mobile`. Fake AI projects: `RAG_FAKE_AI=true` (`stack-explorer`). `ui` projects (desktop, tablet, mobile) need no stack.

Order: Task 1 (backend) -> 2 -> 3 (needs 1 and 2) -> 4 (independent of 1-3 except shared `Toasts`-free code, can run after 2) -> 5.

---

## Task 1: Sample partition in the worker, preview fallback, partition overrides

Vertical slice: model, migration, worker task, API, preview, tests. No UI.

Files (line ranges are today's):
- `backend/app/models.py`: add `PartitionSample` next to `Artifact` (~386-420): columns per spec section 4(c); unique `(document_version_id, inputs_hash)`; FK cascade to `document_versions`. Follow the style of `Outbox` (`models.py:346-359`).
- `backend/migrations/versions/0010_partition_samples.py` (new): copy the shape of `0009_index_variants.py`, `down_revision = "0009_index_variants"`. Run `tests/integration/test_migrations.py` (it checks head and models parity).
- `backend/app/ingestion/partition.py`:
  - `run_child` (`:100-150`): replace the `ctx` parameter with `check_cancelled: Callable[[], None]`; update its one caller in `partition_stage` (`:~236`).
  - Extract from `partition_stage` (`:~262-276`: `page_infos`, layout widths, `enrich(...)`) a function `enriched_elements(raw, doc, fmt, heuristics) -> tuple[list[dict], list[dict]]` (pages, enriched) and call it from the stage; no behaviour change (the existing stage tests prove it).
  - Add `SAMPLE_PAGES = 2` and `sample_partition(sample_id: str) -> None`: load row/document/config (snapshot-free: the row stores nothing but the version and hash, so the task re-reads the resolved partition settings from `PartitionSample.settings` JSON column, add it: the `partition` and `visual_association` partition inputs the API resolved), for PDF `pymupdf.open(path)`, `doc.select(range(min(SAMPLE_PAGES, len(doc))))`, `doc.save(work/"sample.pdf")`, record `page_count` of the original; params as in the stage but `extract_image_block_types=[]`; `run_child(lambda: None, spec)`; `enriched_elements(...)` on the sliced doc; write `{storage_root}/samples/{version_id}/{hash}/elements.json` with the `.part` + `os.replace` pattern (see `_store`, `:153-181`, reuse its atomic write idea; do not copy it); update the row to `completed` with `counts(enriched)` (`elements.py:144`) or `failed` with `{code, message, correlation_id}` (catch `StageError`/`TransientStageError`/`Exception` only to record the error, then return; the message of `StageError` is already user-facing). Verify `pymupdf.Document.select` and `.save` against the pinned pymupdf in the worker (`docker compose exec -T worker python -c "import pymupdf; help(pymupdf.Document.select)"`).
- `backend/app/worker.py:62-67`: add `@celery_app.task(name="app.sample_partition") def sample_partition(sample_id)` mirroring `run_pipeline` (lazy import).
- `backend/app/api/partition_samples.py` (new) + include router in `backend/app/main.py`: `POST /partition-samples` and `GET /partition-samples/{id}` as spec section 4(c). Reuse `check_config`/`overlay`/`default_config`/`not_found` from `pipeline_config` and the config resolution already in `chunk_preview` (`chunk_preview.py:83-104`): move that block into one function `resolve_effective(session, config_version_id, groups) -> dict` in `pipeline_config.py` used by both endpoints (no duplicate). Enqueue via `celery_app.send_task("app.sample_partition", args=[row.id])` outside the transaction; `OperationalError` -> `ApiError("broker_unavailable", ..., 503)`.
- `backend/app/api/chunk_preview.py:83-146`: add `partition: dict | None` to `PreviewIn`; after the run lookup, fall back to a completed `PartitionSample` with equal `inputs_hash`; load via one helper `load_elements(run_id | sample) -> (artifacts_map, elements)` shared with the run path (`chunk.py:506-541`); response `source`. Keep the 409 when neither exists.
- `backend/app/snapshots.py:100-113`: rename `ChunkingOverrides` to `SetupOverrides`, add `partition: dict | None = None`; update `backend/app/api/runs.py:38,142` and every import (`grep -rn ChunkingOverrides backend`).
- Storage cleanup: find where a document version's files are removed (`grep -rn "rmtree\|remove_tree" backend/app/storage.py backend/app/api/documents.py`) and remove `samples/{version_id}` there; add to `tests/integration/test_artifact_cleanup.py` or a new assertion.
- Tests: `backend/tests/unit/test_partition_sample.py` (hash, slicing helper if split out; keep it a unit only if a pure function exists; do not invent one just to test it), `backend/tests/integration/test_partition_sample.py` (task completes on `tests/fixtures/tiny.pdf`; 5-page PDF generated with pymupdf in `tmp_path` is cut to 2 pages; child failure gives `failed`; POST twice enqueues once, patch `celery_app.send_task`; changed `render_dpi` gives a second row; DELETE of the document removes row and file), and update `backend/tests/integration/test_chunk_preview.py:44-60` (409 only without sample; add 200 with `source.kind == "sample"`; a finished run beats a sample). One-line docstring on every test.

Steps:
1. Verify APIs in the worker (pymupdf `select/save`, `partition_pdf` signature) and write the results in the task note.
2. Write failing integration tests for POST/GET, the task and the preview fallback.
3. Implement model + migration, refactors (`run_child`, `enriched_elements`, `resolve_effective`), task, API, preview.
4. Run: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/unit`, then `docker compose exec -T worker uv run pytest tests/integration -m integration -k "sample or chunk_preview or partition_stage or migrations or snapshot or runs_api"`.
5. Real smoke on the stack: upload a TXT and a PDF with `start_run=false` through `curl`, POST a sample, GET until `completed`, POST `/chunk-preview`. Record counts as observed (no estimates).

Done when: both endpoints work, preview returns 200 from a sample, the old stage tests still pass.

---

## Task 2: Stepper redesign, step order, stage copy, Review and run

Files:
- `frontend/src/lib/stages.ts` (new): `STAGE_INFO: Record<string, {label: string; does: string}>` for the 9 stages from spec section 3 plus `stageLabel` moved out of `app/pipeline/stage-detail.tsx:10` (keep the old export as a re-export only if other files import it; prefer updating the imports, `grep -rn stageLabel frontend/src`).
- `frontend/src/components/stage-timeline.tsx:6` and `stepper.tsx`: one shared tile class constant; redesign per spec section 4(a) and the mockup elements: tile rect 88x48 rx5; done fill `#163c33` stroke `#347b64` mark `✓` `#6ee7b7`; current fill `#173a53` stroke `#38bdf8` mark `◉` `#7dd3fc`; upcoming fill `#202b3a` stroke `#344153` mark `○` `#64748b`; label 10px (use `text-meta` 12px) `#dbe5ef`; connector line `bg-line`/`bg-success-line`; `rounded-[5px]`. Tokens already exist in `globals.css:9-27`; do not add hex literals, use the token classes (`bg-success-bg border-success-line text-success`, `bg-running-bg border-brand text-brand`, `bg-raised border-line text-fg-muted`). Keyboard: done tiles are buttons with visible focus ring; `aria-current="step"`; `<ol aria-label="Pipeline phases">` kept (existing e2e relies on it, `grep -rn "Pipeline phases" frontend/e2e`). Mobile (390): row scrolls inside the `ol`, current step scrolled into view, no page overflow.
- `frontend/src/app/pipeline/run-wizard.tsx`: `STEPS` (`:29-33`) = Files, Partitioning, Chunking, Profile and prompts, Review and run; `goTo(1)` after upload (`:149`) now lands on Partitioning (a placeholder `PartitionStep` is wired in Task 3; for this task render the existing partition fields via `visibleFields(schema.ui_fields, draft, "partition")` in a minimal `PartitionFields` modelled on `chunking-fields.tsx`, so the app is never half-working); move Start run and the `Runs` result list to step 5 (`step === STEPS.length - 1` logic at `:229-264` adapts automatically); step 4 gets the reset note (spec 4(b)); `resolved` pane (`:268-296`) switches on the step index (preview of chunking at step 2 (index 2), snapshot at step 4).
- New `frontend/src/app/pipeline/review-step.tsx`: list of `plan` stages (use the snapshot preview's `canonical`; stage keys come from one TypeScript list mirroring `PIPELINE_ORDER` in `lib/stages.ts`, with one Playwright assertion that a real run's stage rows follow that order) with `STAGE_INFO.does` and the key setting (summarization model, embedding model and dimensions, vector metric) read from `preview.data.canonical` (inspect the real JSON in a browser first, do not guess paths).
- New `frontend/src/app/pipeline/step-status.tsx`: the two lines "What this step does" / "Waiting for" under the `h2` (spec 4(c)); props are plain strings computed in `run-wizard.tsx` from existing query state (no new component for strings that appear once: inline them if used once).
- `frontend/src/lib/runs.ts:55`: `Overrides` gets `partition?: Effective`; `LaunchInput` unchanged; `lib/chunk-preview.ts:38` sends `partition` through `...input.overrides`.
- Update `RAG_STUDIO_SPEC.md:382` (Pipeline Explorer row: five steps).
- Tests: Playwright `frontend/e2e/ui/` is mock-free and cannot reach the wizard without the API, so put the order test in `frontend/e2e/stack/run-setup.spec.ts` (project `stack-runs`, needs `APP_ENV=test RAG_TEST_STAGES=true`): upload via UI, assert stepper items `Files, Partitioning, Chunking, Profile and prompts, Review and run` in order, `aria-current` follows Next/Back, done tiles clickable, Start run only on the last step. Adapt every existing assertion in `run-setup.spec.ts`, `stack-partition/chunk-preview.spec.ts:21-23` (it clicks Next once to reach Chunking: now twice) and any `Pipeline phases` step count.

Steps:
1. `npm run lint && npm run typecheck` baseline.
2. Implement shared tile + stepper; run the app and look at it.
3. Implement order/Review/Step status.
4. Gates: `cd frontend && npm run lint && npm run typecheck && npm test`.
5. Browser walk-through: with the stack up, open `http://localhost:3200/pipeline` at 1440x900 and at 390x844 (Playwright MCP or `npx playwright open`), upload a TXT, go through all five steps with the keyboard (Tab/Enter) and compare each tile with the mockup elements listed above (rect size/radius, fill, stroke, mark colour, label colour). Note anything off and fix it.
6. `npx playwright test --project=stack-runs --project=stack-runs-mobile --workers=1` with test stages on.

---

## Task 3: Partitioning step with the real sample, preview wired to it

Needs Task 1 (API) and Task 2 (steps).

Files:
- `frontend/src/lib/partition-sample.ts` (new): `startSample(input)` -> `POST /partition-samples`, `getSample(id)`, types. Use `apiFetch`/`json` like `lib/chunk-preview.ts:35-44`.
- `frontend/src/app/pipeline/partition-step.tsx` (new, replaces the Task 2 placeholder): left `PartitionFields` (the group "Partitioning" fields, `enabled_when` hiding via `visibleFields`), right pane `SamplePanel`: `useMutation` to POST when the debounced partition inputs (`settled` logic, `run-wizard.tsx:73-79`) change, then `useQuery` on `getSample` with `refetchInterval` 1500 ms until `completed|failed`; states per spec 4(c) table (running: spinner `animate-spin motion-reduce:animate-none` + elapsed seconds + sentence naming the real strategy/model from the draft; completed: category chips, pages sampled "1-2 of N", 8 element rows styled like the mockup `Partition output` rows (`rect 250x25 rx3 #222f40`, category 9px `#7dd3fc`, text 9px `#cbd5e1`; use `bg-raised`, `text-code-key`, `text-fg`); failed: `ErrorState` with retry; empty). `aria-busy` while running; status text in a `StatusAnnouncer`.
- `frontend/src/app/pipeline/chunk-preview.tsx:84-100`: remove the "Preview needs a partition" `EmptyState`; on `partition_required` the component shows the waiting line ("Waiting for the sample partition of pages 1-2", with spinner) and the wizard (single owner of the sample query, passed down as a prop `sample` status) refetches the preview when the sample turns `completed`; header shows `Preview of a sample: pages 1-2 of N` from `source` (type in `lib/chunk-preview.ts`).
- Step status lines for steps 2-3 (`Waiting for`): derived from the sample status.
- Tests: extend `frontend/e2e/stack-partition/chunk-preview.spec.ts` (project `stack-partition` and `-mobile`, stack with test stages OFF; real partition, no AI): TXT upload -> step Partitioning shows running then counts -> Next -> chunk summary appears and says "sample"; new test with a 3-page PDF built in the spec (small, not committed, generate bytes in the test; do not add a PDF to the repo) asserting "pages 1-2 of 3"; the old `partition_required` empty-state assertions (`:~100+`, grep `Preview needs`) are replaced by the waiting-line assertion; change a partition field (render dpi) and assert a new sample starts. `noHorizontalOverflow` on 390.
- Gates and browser walk-through as in Task 2 steps 4 and 5, including failing case: stop the worker (`docker compose stop worker`) and confirm the UI keeps saying "Waiting for the sample partition" with elapsed time and does not claim success; restart it.

Steps: write the e2e first (fails), implement, run `npx playwright test --project=stack-partition --project=stack-partition-mobile --workers=1`, then lint/typecheck.

---

## Task 4: Run view progress, notifications, stale history fix

Independent of Task 1; needs the Task 2 tile constant.

Files:
- `frontend/src/components/stage-timeline.tsx`: running tile uses a spinner (`Loader2` + `animate-spin motion-reduce:animate-none`; reduced motion falls back to the static `CircleDot`), waiting tile reads "Waiting" (not "Pending"), done tile shows duration (use `stageLine`, `lib/explorer.ts:25-29`), failed shows `X` + red, retrying shows `RotateCw` and attempt. Keep `data-status` and sr-only text (e2e relies on them: `grep -rn "data-status" frontend/e2e`). Statuses table in `status-badge.tsx:7-15` gets the label "Waiting" for `pending` only if no other screen reads "Pending" text (grep first); otherwise add the label in the timeline only.
- `frontend/src/lib/runs.ts`: add pure `stageChanges(prev: RunStage[] | undefined, next: RunStage[]): {stage; from; to; attempt}[]` and the "Stage N of M" helper `progressLine(rows)`; invalidate `["run-history"]` in `refetch` (`:111-114`).
- `frontend/src/components/toasts.tsx` (new, no dependency): a provider-free list rendered by `explorer.tsx` (fixed bottom-right, `max-w-sm`, max 3, 5 s auto-dismiss, failed ones stay with a Dismiss button; `role="status"`, `aria-live="polite"`; token colours; no slide animation under `motion-reduce`; on 390 px it spans the width above the bottom edge without covering the Cancel/Retry buttons). `frontend/src/app/pipeline/use-stage-notices.ts` (new hook): holds previous rows in a ref, returns `{announcement, toasts}`; the first data never toasts.
- `frontend/src/app/pipeline/explorer.tsx`: replace the announcer at `:147` with the hook's message; add the progress line + `progressbar` above the timeline (`:158-168`); no change to polling/SSE.
- Unit: `frontend/src/lib/runs.test.ts` (Vitest, see existing tests with `ls frontend/src/lib/*.test.ts`): `stageChanges` for running to completed, failed, retry attempt 2, first load, identical rows (empty).
- E2E (`stack-runs`, test stages ON, extend `frontend/e2e/stack/pipeline-live.spec.ts` and `run-view.spec.ts` using `setStage` from `e2e/stack/compose.ts` to hold a stage): while a stage is held: its tile has the running status and a `.animate-spin` icon, the later tiles say Waiting, progress line "Stage k of 9"; release: a toast "<Stage> completed" and the live region text change; a forced failure: failed toast stays, tile failed, Retry works; with `page.emulateMedia({reducedMotion: "reduce"})` no `.animate-spin`; the Run history option text changes from `running` to `completed` without reload (assert on the `select` option). Both desktop and mobile projects; `noHorizontalOverflow`.
- Gates + browser walk-through at 1440 and 390: start a real run on a TXT with `RAG_FAKE_AI=true` stack (`stack-explorer` env) and watch the tiles, toasts and announcer text change; check contrast of toast text (AA).

Steps: unit tests first, then component, e2e, gates, walk-through.

---

## Task 5: Docs

Files:
- `docs/decisions.md`: new section "Pipeline setup redesign": sample partition instead of waiting for a run (amends D16: not a run mode, a worker-side sample on the first 2 pages sliced with pymupdf, stored as a file with a row, keyed by document version and `partition_inputs` hash, crops not produced), `partition` made a run override, five steps, in-house toasts derived from API rows, stale history fix. Add the measured facts only from the Task 1/3 runs (command, observed counts/time), else say not measured.
- `docs/implementation-plan.md` D16 row: append "Amended by the pipeline setup redesign: preview also works from a worker sample partition".
- `docs/limitations.md:83`: replace "Preview needs a matching partition" with: preview comes from a run's partition when one matches, else from a 2-page sample (no image or table crops, first pages only, so chunk counts are for the sample, not the whole file); sample and full run can both hold the worker's memory; samples are not cleaned until their document version is deleted.
- `RAG_STUDIO_SPEC.md:143,382` check that the Pipeline Explorer rows match (Task 2 edited 382).
- `docs/spike.md`: only if Task 1 measured a sample timing; command and verdict.
- Final gates: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest`; worker integration suite `-m integration`; `cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build`; Playwright projects `desktop tablet mobile` then the stack projects touched. At most zero live OpenAI calls; the lead owns the single final paid verification, if any.
