# Known limitations

## Read this first

- **Refusing unanswerable questions is measured on a small sample only.** One run on 2026-12-25 with `gpt-6-luna` refused all 8 unanswerable questions and answered the other 23 ([`spike.md`](spike.md#real-refusal-check)). That is one paper, one model and one repetition, and nobody checked whether the answers are correct. The published run in [`results.md`](results.md) is older than the refusal: there both prompt versions scored 0 of 3, because the answers decline in words but also cite sources.
- **The evidence is small.** One paper, 24 evaluation cases, two prompt versions, one run. The numbers describe that run; they do not show that one version is better, or how the app does on other documents.
- **Your content goes to OpenAI.** Document text and images (for summaries), text to embed when an OpenAI embedding model is selected, questions, retrieved evidence and judged answers are sent to the configured provider. Do not upload documents you may not share with it.
- **One user, no login.** Anyone who can reach the ports can read, change and delete everything. Do not expose the app publicly.
- **A few formulas in chat still show as LaTeX code.** `\(..\)`, `\[..\]` and `$$..$$` are typeset. A `\[` block that starts in the middle of a line of text, or has text after its closing `\]`, is not. `$x$` stays plain text on purpose, so prices are not read as formulas. In a table, a `|` inside a formula splits the cell; `\|` or `\vert` works.
- **Truncated model calls are missing from the recorded cost.** When a call stops at its output limit, its token usage is not stored, so the shown cost is lower than the bill. Automatic client retries are not counted either.

## Foundations and spikes

Measurements are in [`spike.md`](spike.md).

- **Unreproduced hi_res run.** One earlier cold run returned 186 elements in 86.9 s with a different category mix; four later runs from an empty cache or fresh container returned 264 elements in about 38 s. The raw JSON of the odd run was overwritten, so there is no evidence of the cause. hi_res output may be nondeterministic; do not assume identical element counts between runs. A token-mode chunking run also returned one table as `TableChunk` (S3), not investigated.
- **Formula heuristic is tuned on n=7.** The S2 rule and its thresholds were written after reading this one partition of one paper (7 equation lines). Its 6 true positives, 0 false positives and 0 misses are an upper bound, not a measured precision. Native `Formula` detection also misses multi-line and multi-head equations, and the text is garbled linearisation, not LaTeX.
- **Rotated pages.** The rotation rule (S4) was checked on synthetic PyMuPDF-generated PDFs (rotate 90 plus CropBox), not on real scanned or rotated documents. The paper itself is unrotated and uncropped. hi_res ignores `/Rotate`, so every consumer of coordinates must apply the rule.
- **Chroma list-metadata leak.** In 1.5.9, deleting a collection that held list metadata leaks that key into records of collections created before the delete (S6). Its exact scope was not characterised. The mitigation is a rule (no list metadata), not a fix.
- **Whole-worker death waits for `visibility_timeout`.** If the whole worker (main process and child) dies, for example an OOM kill, the task stays in Redis `unacked` and was not redelivered within 20 s; it returns only after 4 h (S8, not waited out). Pool-child death is covered. The pipeline does not wait for that: a reconciler finds runs whose heartbeat is stale (60 s by default) and retries them, or marks them failed after the last allowed attempt.
- **Worker image is 8.33 GB** (api 1.35 GB, frontend 215 MB). First build is long and needs disk; the image carries torch, onnxruntime, opencv and the dev group. Models (317 MiB) download on first use into the `hf_cache` volume, so the first ingestion needs network.
- **Containers run as root.** `backend/Dockerfile` has no `USER`, so the api and worker processes run as root (the frontend runs as `node`). Acceptable for the local single-user MVP, not for a public deployment.
- **Oversized-table split not exercised.** The S3 paper has no table above the chunk limit, so the path that splits an oversized table (and the one `TableChunk` seen in token mode) was not tested (Task 8).
- **hi_res memory.** One partition process peaked at about 2.2 GiB RSS on a 7.65 GiB Docker VM. Concurrent partitions were not measured; keep worker concurrency low.
- **`gpt-6.2-astra` is unmeasured.** It is the fallback default model, but the real runs used `gpt-6-luna` (`spike.md`, `results.md`). Its `temperature` acceptance and tiktoken behaviour are unknown. A refusal by the provider itself (its safety refusal, not the app's `[NO_ANSWER]`) was never seen either: that handling is tested with fakes only.
- **CI does not boot the full stack.** GitHub Actions runs only `backend` (ruff, unit, integration against service containers plus a worker) and `frontend` (lint, typecheck, unit tests, build). The full Compose stack (`./start.sh`, `/ready`, the integration tests inside the worker) is verified locally in each card's QA step, not in CI.
- **Licences were not fully reviewed.** The project is AGPL-3.0-only (`decisions.md`). `THIRD_PARTY_NOTICES.md` covers direct dependencies; transitive ones and model weights were not all reviewed.
- **Spike scope.** One machine (Apple M5 Max host, Docker VM 7.65 GiB, aarch64 containers), one paper, mostly one run per setting; the SQLite bind-mount leg ran through Docker Desktop file sharing, not natively on macOS. The S7 tables use tiny rows and `time.sleep` for lock hold time.
- **Local single-user only.** No authentication; `/ready` returns exception text in its detail. Do not expose publicly.
- **SQLite is a single-writer store (T03).** Writes from the API and the worker queue on one file lock. Throughput is bound by the lock, not by the number of writers (S7: short transactions 311 to 964 rows/s, long ones about 76 to 91 rows/s), and the queue is not fair (the slowest short transaction waited 3.1 to 3.3 s behind a worker holding the lock for 3 x 1 s). A writer that waits past `SQLITE_BUSY_TIMEOUT_MS` (30 s) plus `DB_WRITE_RETRIES` (5) gets 503 `database_busy`. Keep write transactions to database work only, and keep worker write concurrency low.
- **The database file must stay on a local volume.** WAL needs shared memory and working file locks, so network filesystems (NFS, SMB) are unsupported; the S7 runs covered a Docker named volume and a Docker Desktop bind mount only.
- **Copying the database means copying `-wal` and `-shm` with it.** `app.db-wal` can hold committed data that is not yet in `app.db`. A plain file copy of `app.db` alone, taken while the stack runs, can be stale or inconsistent.
- **No backup or restore tooling.** Copy the volumes yourself while the stack is stopped.
- **The header KB selector lists at most 200 knowledge bases.** Beyond that it says so and points to the Knowledge Bases screen, which searches and pages. There is no searchable combobox.
- **Knowledge base deletion is immediate and irreversible.** There is no soft delete or undo; later tables are removed by `ondelete=CASCADE`.

## Documents (T04)

- **DOCX has no preview.** The detail pane shows the name and size, and the original can be downloaded.
- **HTML previews drop external links and remote images.** The sanitizer allows only `#` anchors and inline `data:image`, so the preview is not a faithful rendering; an `<img>` whose remote `src` was removed stays as an empty element. Open the original download to see the real page.
- **PyMuPDF opens untrusted PDFs in the API process.** A crafted PDF can use CPU or memory in the process that also serves requests. `MAX_PDF_PAGES` and `MAX_UPLOAD_MB` bound the common cases; requests are rate limited, but there is no process isolation and no bound on concurrent uploads.
- **The body is spooled before the handler runs.** Starlette writes the multipart body to a spooled temp file before our code starts. `CappedRequest` (`app/api/documents.py`) cuts the stream off at `MAX_UPLOAD_MB` plus 1 MiB of framing, so at most that much is spooled, and `save_stream` then applies the exact file limit. The bytes are written twice (spool, then `tmp/*.part`). An upload far over the limit that goes through the Next proxy is truncated there at 64 MB; the API still answers 413 because the declared `Content-Length` is already over the cap.
- **The sample PDF is not committed.** `examples/download_transformer_paper.py` downloads it from arXiv and checks the committed SHA-256; the sample button therefore needs network, and the Playwright test for it runs only with `E2E_NETWORK=1`.
- **DOCX bomb guard trusts the headers.** It sums the declared `file_size` of members and never extracts, so a file that lies about its sizes is not caught; the app does not cap the bytes actually decompressed.
- **Previews load the whole text file.** HTML and TXT are fetched in full by the browser (TXT shows the first 20,000 characters with "Show more"); at the upload cap that is a heavy fetch.

## Prompt Studio (T05)

- **Token counts are approximate and text-only.** `o200k_base` over the rendered system and user text; it ignores image parts, message framing and the chosen model's own tokenizer, so a real call can differ.
- **No unarchive, no delete, no import or export.** Prompts and versions are permanent by design (history must stay replayable). A wrongly named variant can only be archived. There is no way to move prompts between installs.
- **Below 768 px the prompt select is locked while the draft is dirty.** The tree's confirm-on-switch is not offered on a native select, so the select is disabled and the editor's "Discard changes" is the way out. Clone is disabled while dirty on every width.
- **Archived variants stay in the tree and select**, marked "Archived"; there is no filter to hide them.
- **One editor, last save loses to a conflict.** Two people editing one prompt get a 409 on the second save and must re-apply their edit by hand; there is no merge.
- **Seeded defaults cannot be reset from the UI.** Once a seed is edited or re-defaulted, restoring the original means restoring revision 1 and setting it as default yourself.
- **The page lists up to 200 prompts and 200 versions per prompt** (fixed `limit`); there is no paging in the tree or History.

## T06: configuration and snapshots

- **Model availability is not probed.** Settings lists the catalog models with availability "Unknown" and the text "not probed"; no provider call checks that a model id exists for the key.
- **Chat models in the catalog are `verified: false`.** Selecting one shows a warning; embedding entries follow their own `verified` flag.
- **Unstructured parameters were not checked against the installed source on the host.** The `pdf` group is container-only, so the partition option names are not validated by a host run.
- **No prices are seeded.** `pricing.models` starts empty, so cost is "unavailable" (badge in Compare, warning in validation) until a price is entered.
- **Lists and objects are edited as JSON text.** Invalid text stays in the field and is not applied until it parses.
- **A retrieval snapshot records the `query_rewrite` prompt even when rewrite is off.**
- **`Document.checksum` is the source hash** in an ingestion snapshot; there is no separate content hash.
- **`git_revision` is `"unknown"` outside the compose build** (it comes from the `GIT_REVISION` build arg that `start.sh` sets).
- **No catalog chat model lacks temperature support**, so the disabled-temperature rule is covered by tests with a patched catalog (`test_config_api.py`, `test_config_store.py`) but not end to end with real catalog data.
- **Profiles and versions cannot be deleted or renamed**, and the page lists up to 200 of each.
- **T07, unverified:** redelivery by Redis `visibility_timeout` with a short timeout (the default is 15000 s); engine disposal in `worker_process_init` with the prefork pool; the enqueue time when Redis is black-holed rather than refusing connections.
- **The wizard exposes only the `search_text` prompt.** Other purposes use the configuration's selection.
- **Run view metric cards show "-"** until a stage reports `elements`, `chunks`, `images` or `tables` in its `counts`; nothing is estimated.
- **DOCX and HTML images are not extracted.** Unstructured 0.27.38 yields no `Image` element for a DOCX, and an HTML data-URI `<img>` becomes an `Image` element with its alt text but no payload (spike S12). The partition stage makes no image artifact for DOCX, HTML or TXT, and never renders a region or formula crop for them (those need PDF coordinates).
- **Partition failures are mapped, not exhaustive.** A corrupt or password-protected PDF, missing `pdftoppm` or `tesseract`, an unreachable model hub (`LocalEntryNotFoundError`, retried, then `retries_exhausted`), a child killed by a signal and a timeout each store a fixed cause and fix. Any other child exception stores only its class name and points to the worker log, whose traceback still holds Unstructured's own message (it can include file paths). The first hi_res run downloads about 317 MiB of models (332,122,538 bytes in 9.07 s, spike S1) and fails with the hub message when the worker has no network and an empty `hf_cache` volume.

## T08: partitioning

- **Everything below was measured on one paper.** hi_res output, the heuristic and the caption categories come from `1706.03762v7` only (`examples/data/spike-results/t08-paper.json`); no other PDF was run end to end through hi_res. `strategy` values other than `hi_res` were checked on the paper only through `fast` in S12, not through the stage.
- **Equations on the paper:** 7 display-equation lines are covered by 5 native `Formula` elements (Unstructured merges MultiHead with `head_i`, and the two positional-encoding lines, into one element each). Found 7 of 7, missed 0, formula-flagged elements that are not equations 0, heuristic-only candidates 0. The formula heuristic therefore has no evidence on this paper (its constants come from S2) and is untested on documents where Unstructured misses an equation. Formula text is garbled linearisation, not LaTeX; the PyMuPDF crop is the faithful form.
- **Captions are not reliably `FigureCaption`.** Observed on the paper: Figure 1, Table 2 and Table 4 captions are `FigureCaption`; Figure 2, Table 1 and Table 3 captions are `NarrativeText` (the fixture `observed` block). The text and page are preserved; code must not rely on the category to find a caption. No caption is linked to its figure or table in this ticket.
- **`category_depth` is absent** for hi_res PDF output (S12); hierarchy is only `parent_id` (Title elements, 25 on the paper).
- **CropBox pages.** For a PDF whose CropBox is smaller than the MediaBox, some Unstructured crops are wrong (they can show table text instead of an embedded picture, S12 item 4). Formula crops from PyMuPDF are not affected. Only a synthetic PDF showed this, not the paper.
- **Worker logs may hold paths.** A traceback from the partition child can contain the stored file path and a temporary directory in the worker log; stage errors stored for the UI are written without paths by design but were not audited against every exception.
- **Memory.** The child peaked at 2203 MB RSS in the measured run (`t08-paper.json`, `ru_maxrss` of children); with `WORKER_CONCURRENCY=2` two partitions can need about twice that. Concurrent partitions were not measured.
- **Duration.** The same paper took 40701 ms in the last slow run and 30,705 ms in the one before: hi_res time varies by run and by machine.
- **DOCX, HTML, TXT.** No page numbers or coordinates, so no region crops and no formula detection; DOCX and HTML images produce no image artifact (see the T07 entry above).
- **PyMuPDF is AGPL-3.0 or commercial.** A closed-source deployment needs an Artifex licence.
- **Duplicate `element_id` values** were 0 on the paper; the artifact id includes the element order, but the element detail route looks an element up by `element_id` and was not tested with a duplicate.

## T09: chunking

- **Chunk preview has no timeout.** `POST /chunk-preview` runs `build_chunks` on the API process in the request; on the paper it takes milliseconds (stage `chunk` 8 to 70 ms), but a very large document or a token window over a huge element is not bounded.
- **Preview comes from a run's partition when one matches, else from a 2-page sample.** The run's partition is a completed run whose partition inputs equal the chosen configuration; otherwise the sample is used (`POST /partition-samples`), and with neither the wizard shows a waiting state (409 `partition_required` from the API). A sample has no image or table crops and covers the first 2 pages only, so its chunk counts describe the sample, not the whole file. A sample and a full run can both hold the worker's memory at once. Samples are not cleaned until their document version is deleted. Sample time on the paper: not measured.
- **Caption detection is by category and text.** An element counts as a caption if its category is `Caption` or `FigureCaption`, or its text starts with `Figure`, `Fig.` or `Table` followed by a number. On the paper three of six captions are `NarrativeText` and are found only by the text rule (T08 measured the categories). A caption with another label (for example "Algorithm 1" or an unlabelled one) is not a caption and the figure falls back to the nearest text on the page.
- **Association is order-based and has no distance cap.** The nearest caption by element order on the same page is used; a page with two figures and one caption attaches both to it. On the paper Figure 1 and Figure 2 each got their own caption in all five strategies; the four other images (pages 13 to 15) were attached by `caption` but their captions were not compared individually. There were 0 association misses (no standalone visuals) on the paper.
- **Flat sections without `category_depth`.** Hi_res PDF output has none (S12), so every Title is depth 0: a section path has one entry, the latest Title, and heading numbering (3.2.1) is not used for nesting.
- **Formula and OCR text are as good as the partition.** A formula chunk holds the text Unstructured read (`QK^T` may be garbled); the crop in `elements.json` and the artifact is the original. The attached visual's own text lives in `elements.json`, not in the chunk text.
- **Form validation shows group-level errors under the fieldset.** A rule across two fields (for example `new_after_n_chars` above `max_characters`) is returned with a group path such as `chunking.basic` and shown under the Chunking fieldset, not next to one input.
- **`doc_char_*` offsets depend on T08's `char_offset`.** A chunk reference carries document-level character offsets only when the element has a `char_offset`; when an element's text cannot be matched to its slice, `offsets_verified` is false and no offsets are stored for that reference.


## T10: summarize

- **Image token cost is not estimated before a call.** Image input is billed by the provider's own tile rules and no pinned library exposes them; the stage records tokens and cost only after the call, from `usage`. `cost` is null when the snapshot has no price for the model.
- **Hosted models are not deterministic.** The same chunk can yield different search text on a rerun; only a cache hit (same key) repeats an earlier result exactly. Temperature null uses the model default.
- **Invalid-JSON replies carry no usage.** The SDK raises before returning the message, so such a call was billed but shows no tokens. A reply cut by the output limit (`output_truncated`) or the content filter (`content_filter`) also stores no tokens, though it was billed: the failing real run spent 1024 output tokens, all on reasoning.
- **`ai_input` is stored.** Each completed row keeps the rendered prompts and the image labels (document text, table HTML, section path) in the local SQLite database until the run is deleted; retention is the owner's. The same content, plus the chunk images, is sent to OpenAI on every uncached call.
- **The fake model proves the stage, not the wire format.** It answers through a tool call; only the live test exercises strict `json_schema` with images.
- **`duration_ms` is the last attempt's latency**, not the sum over retries.
- **Live summaries were run on one paper with one model** (`docs/results.md`): with `gpt-6-luna`, 5 of 12 hit the old limit of 1024 output tokens, and 12 of 12 completed at 4096. No claim is made about other models or other documents.

## T11: embeddings and index variants

- **Token counts and cost are tiktoken estimates, not provider usage.** The embeddings API usage is not exposed through the LangChain call; `usage.estimated` is always true. The estimate's error is measured once by the opt-in live test, and a variant built entirely from reused vectors shows 0 tokens.
- **A `ready` variant can be empty.** Deleting the last document of a variant leaves it `ready` with zero records.
- **A `validate` failure needs reprocessing.** The variant stays failed; there is no re-validate action.
- **`variant_busy` is bounded.** Two runs building the same index collide for about 6 s (stage retries); large knowledge bases may need a higher `PIPELINE_STAGE_MAX_ATTEMPTS`.
- **Cleanup cadence.** Vector removal after a document delete retries every 15 s; during a long Chroma outage deleted documents' vectors remain searchable-by-id in older variants until it recovers.
- **Configuration read-back is Chroma's shape** and may gain keys in other versions; validation compares only the keys it set.
- **Vectors are stored twice.** Once in Chroma and once as float32 BLOBs in `index_records` (about 6 KB per 1536-dim chunk), which is what makes carry-forward and reuse free of API calls.
- **A `building` variant cannot be purged.** Only `ready` and `failed` variants can; a stuck `building` one becomes `failed` through reconciliation first.
- **A purge racing a run retry can leave a `building` variant without its collection.** The purge re-checks status in its write and answers 409, but the Chroma delete already ran; the retry then re-creates and refills the collection, or reconciliation marks the variant `failed`.
- **The live embedding check is one small run** (`docs/spike.md`, "T11 live embedding run"): five short sentences on `text-embedding-3-small`; the estimate matched provider usage there, other texts and models are unverified.

## T12: pipeline explorer and chunk inspector

- **Rotated pages have no boxes.** `bbox_frac` is null for a page with `/Rotate`, so the PDF pane shows the page and says boxes are unavailable. Only the unrotated `tiny.pdf` and the paper were checked.
- **Non-PDF originals cannot scroll to the range.** DOCX, HTML and TXT previews are sandboxed (D23) and show the selected element's text and character offsets beside the preview, not a highlight in it.
- **A `variant_id` of the same knowledge base that does not hold the chunk's run shows the Chroma section as `record_missing`.** The variant is looked up by id, not matched to the run.
- **The Chunk Inspector snapshot link opens the run in the explorer, not the snapshot sheet directly.** The sheet is opened from the explorer header.
- **Embedding tokens are estimates** (tiktoken), labelled "(estimated)".
- **"Indexed records" in the run summary can be too high.** The index stage reports only the whole index, so the card shows the records this document prepared. In an index with several documents, records the embed stage skipped as too long for a local or connection model are still counted.
- **Formulas are shown as text,** not typeset, in the explorer and the Chunk Inspector.
- **Run history is per document.** The history select lists runs of the run's document, not of the whole knowledge base; the Overview lists the knowledge base's recent runs.
- **Offline detection depends on the browser.** The Reconnecting badge appeared within about 20 s of `setOffline(true)` in Chromium (not measured in other browsers); native `EventSource` retries by itself and the page polls meanwhile.
- **The modality filter's `LIKE` on a JSON column** raises a SQLAlchemy deprecation warning; it is not covered by a future-proof operator.

## T13: vector explorer

- **The scatter is illustrative.** 2D PCA distances are not retrieval distances; only the Chroma distance in the search results is the real high-dimensional calculation.
- **A filtered list has an unknown total** (`total: null`): Chroma `get` with a `where` has no count, so the pager only knows whether another page exists.
- **The search rate limit is per API process;** several API workers multiply it.
- **Large-offset listing performance is unverified.**
- **Render time of a 2000-point scatter was not measured.**
- **The `document_version_id` filter** resolves to `document_id` plus the version number through SQLite, so it needs the document row to exist.
- **Live check AC12** (real query embedding) is an opt-in test and needs `OPENAI_API_KEY`. It was not run for the release; the real run went through the app instead (`docs/results.md`).

## T14: retrieval

- **Image token cost is not estimated.** The image budget is a count of images; the provider's image token rules are UNVERIFIED here.
- **The text token budget is an o200k_base estimate,** not the provider's count.
- **A failed attempt leaves no run row;** only `completed` retrievals are stored.
- **Sources carry `bbox_pts` only.** `GET /chunks/{id}` gives page fractions.
- **The query rewrite output is checked only for emptiness and length** (`rewrite_query_max_chars`); a fluent but wrong rewrite is not detected.
- **`evidence_available` reflects the chunk row, not the asset file** on disk.
- **The search rate limit is per API process,** so several workers multiply it.
- **An unknown rewrite prompt version id returns 422 `validation_error`,** not `invalid_prompt_version`: `check_config` rejects it before the resolver runs.
- **`score_threshold` had a misleading "minimum score" description;** fixed in T14. It is a maximum distance.
- **The live evidence search test** (`tests/integration/test_retrieval_live.py`) needs `OPENAI_API_KEY` and was not run for the release.

## UI restructure (2026-11-30)

- **Wizard previews use the first uploaded file only;** the chosen settings apply to every file.
- **A file uploaded in phase 1 stays in the knowledge base with no run if the wizard is abandoned.** Reprocess on its detail page runs it.
- **Uploads are sequential, one request per file;** there is no batch endpoint.

## Redis snapshot log noise (2026-12-01)

- **An idle stack still snapshots Redis once an hour.** The default `3600 1` rule saves after any change in an hour, and the 60 s worker healthcheck makes a few changes a minute. The 5-minute saves are gone.
- **A hung worker shows as unhealthy only after about 12 minutes** (60 s interval x 12 retries). Nothing in the stack acts on the worker's health after startup.

## T15: chat (2026-12-01)

- **Claim support is unverified.** A chip only proves the source id was one of the sources sent to the model and resolves to its original page; nothing checks that the cited source supports the sentence. The Sources pane says so.
- **Generation tasks run in the API process** and are lost when it restarts; on startup the reconciler marks such messages `interrupted` and the user can Retry. Several API processes are unsupported for chat (a task and its events live in one process).
- **The message list returns the newest 200 messages** (`limit`, max 500); there is no older-page cursor.
- **`rehype-katex` shows an invalid formula as KaTeX's red error text** (`throwOnError` cannot be set).
- **Images written by the model are not rendered** (`img` is disallowed); only the original assets in Sources are shown.
- **Image-token cost is not estimated, and an answer's cost covers tokens only.** With no price configured the cost reads "unavailable".
- **Citation boxes are null on rotated pages,** and a cited element without a stored fraction shows the page without a box.
- **The live answer test** (`tests/integration/test_chat_live.py`) needs `OPENAI_API_KEY` and was not run for the release; real answers were checked through the app (`docs/results.md`).

## T16: evaluation datasets

- **Anchors reference one PDF edition.** The seed's pages, quotes and boxes hold for arXiv v7 (sha256 in `docs/evaluation-datasets.md`); another edition of the paper needs a new dataset.
- **Boxes of figures and tables cover their caption or a row label,** not the drawing.
- **Saving content identical to an existing version creates nothing,** also when it reverts to old content; the UI says "Identical to revision N".
- **CSV row numbers are record numbers** (a quoted newline does not add one); the CSV carries no manifest, so it is derived from the anchor hashes.
- **There is no export, so no CSV-injection escaping on the way out.** Cells starting with `=`, `+`, `-` or `@` are stored as given and rendered as text only; an export route would have to escape them.
- **Non-PDF anchors use quotes or elements only;** there is no page preview or box for them.
- **The editor's knowledge-base document picker and the PDF page preview are not exercised by the Playwright spec** (they need an uploaded PDF); the box is not drawn when the page size is unknown.
- **There is no single-dataset GET,** so an archived dataset's own page does not show an "Archived" pill (the list does).
- **A dataset cannot be deleted or renamed;** it can only be archived.
- **The seed's answers were reviewed by one person (the implementer)** on 2026-12-01; an independent review is not recorded.


## T17: experiments

- **Hosted models are nondeterministic.** Repetitions exist to show the spread; T18 reports it. Fake-model runs are deterministic and prove the plumbing only.
- **The worker is the single write path** (SQLite, short transactions, rows written one by one); several experiments share one worker.
- **A lost enqueue is recovered by pressing Run again.** There is no outbox and no reconciler pass for experiments.
- **Budget overshoot:** in-flight units finish after the limit is reached, so a run can exceed `max_llm_calls` by up to `case_concurrency x longest chain x 2` calls.
- **A `budget_stopped` experiment cannot be resumed:** the ceiling is frozen for the whole experiment.
- **Two loops on one experiment are not prevented,** only made safe: rows are claimed once and the last loop to finish ends the experiment once. A duplicate loop can run a follow-up before its parent finishes, which stores a failed `parent_failed` row; Retry failed reruns it.
- **Estimates exclude image tokens and the judge.** They are an upper-bound planning figure, not a result; cost so far sums succeeded rows only.
- **A failed matrix run keeps its idempotency key,** so relaunching that pair reports `reuse_in_progress` until the run is retried from the pipeline page.
- **`trace_ref` holds prompt version hashes,** not hashes of the rendered prompt text (`generate_answer` returns no rendered prompt).
- **The experiment path is not counted per call by the request limiter (only the `run` request is);** only the experiment's own budget bounds it.
- **One live experiment has been run** (`docs/results.md`).
- **No clone, edit or delete of an experiment, no per-row retry, no cross-knowledge-base picker in the builder** (the API accepts variants of other knowledge bases when their `source_manifest_hash` is equal).

## T18: evaluation metrics

- **A judge is a model.** Scores are subjective, not reproducible across models or runs, and the judge can share biases with the answer model. They are labelled `judge` and never merged with deterministic metrics.
- **A purged chunk** removes its row from Recall, MRR and evidence accuracy (`chunk_unavailable`) and makes judging that row fail with `evidence_unavailable`; the metrics row stored earlier keeps the old result.
- **The judge does not see images,** so the faithfulness of image-only evidence is not assessed.
- **Ingestion cost is an estimate** (embedding tokens are tiktoken estimates); carry-forward members are attributed to the variant that holds them. It is never added to query cost.
- **Percentiles averaged across repetitions summarise a small sample;** `low_n` is flagged under 20 rows. There is no significance test and the spread describes one run.
- **Two judge tasks can still overlap when a second request lands before the first task has claimed a row** (the start refuses only while a row is running); guarded writes keep the data right but a call can be paid twice. A worker killed hard leaves running rows until its delivery is redelivered.
- **Judge cost is unavailable without pricing** (`rows_missing_cost`), never 0.
- **Metrics rows are recomputed lazily when `METRICS_VERSION` changes,** on the next aggregate read, not by a migration.
- **The diagnostic baseline cannot find image-only chunks** by construction.
- **The anchor-convention check on two real chunks of the paper was not run**.
- **The automated judge tests use the fake provider.** One live judge pass was made (`docs/results.md`): 48 of 48 judgments completed, with one model that also wrote the answers.
- **Structural abstention misses answers that decline in words but cite sources.** In the live run (v0.42.0) it counted 0 of 6 answers to unanswerable questions; the judge flagged 1 of 6. Later runs also count an explicit refusal, but a model that declines without the token is still missed.
- **Review walks the first page of questions (up to 200) and ignores the filters.**
- **The Overview shows an experiment's headline metrics only when it has one variant.** With two or more variants they read "unavailable"; the experiment's results page has them per variant.
- **The Overview recent-experiments section renders only once a knowledge base is selected.**
- **Sorting is client-side** (the leaderboard and the questions table sort what the page already holds).
- **The drilldown shows the match basis only on the first candidate that covers each anchor.**

## UI default selections

- **Pages open on the first item in API list order** (knowledge base, prompt, profile, dataset), which may differ from the order a tree or table shows.
- **Deleting the selected knowledge base reselects the first remaining one** instead of leaving the page empty.

## Material Design 3

- **Icons are Lucide, not Material Symbols**: same outlined style, no icon swap.
- **Light theme only**: there is no dark scheme or theme switch.
- **M3 is approximated on shadcn/radix**: state layers are a CSS overlay, there is no ripple, and text fields keep the compact 32px height instead of M3's 56px.

## Local model download

- **Downloads need the Hugging Face Hub on the network.** There is no offline import of model files; a download that loses the network fails and can be retried.
- **Gated repos need `HF_TOKEN` in `.env`.** Without it the add dialog shows why Download is disabled.
- **Deleting a model leaves its empty `hf_models/<org>--<name>/` folder.** Only the revision folder is removed; the empty parent is harmless and is reused by the next download of that repo.
- **The embeddings container's memory cap of 2 GiB may be too small for large models or many loaded models**; raise `mem_limit` in `compose.yaml` for those.
- **Only one GGUF file per model is downloaded** (Q8_0, else F16, else the smallest); a repo with no `.gguf` file cannot be added.

## Local embedding models in use

- **hf: models depend on the `embeddings` container.** It starts with the stack; if it is stopped, hf: models show as "not served" and search and chat on them answer `local_embeddings_unavailable` until `docker compose up -d embeddings`.
- **A new download restarts the llama.cpp router.** The router reads its model folder only at start, so the container's loop restarts it when a folder appears; requests to local models fail for those few seconds.
- **Models downloaded before llama.cpp (safetensors for TEI) need a GGUF re-download.** They show "Needs GGUF re-download" on the Embeddings page and are disabled in the ingestion drop-down; delete them and download a GGUF build.
- **Chunks longer than the model's `max_input_tokens` are skipped, not split or truncated.** The run reports them as `exceeds_embedding_context`; pick a smaller chunk size for short-context models. llama.cpp answers an over-context input with HTTP 500, so the check runs before embedding.
- **Local embeddings run on the CPU only.** Docker Desktop has no GPU or Metal passthrough on macOS and the compose service uses the CPU image; a GPU build is not built or tested.
- **Model weights live on the Docker VM's disk, not the Mac's.** The `hf_models` volume grows inside Docker Desktop's virtual disk, whose size is set in Docker Desktop; the free-disk check before a download sees that disk, and deleting models or the volume is what frees it.
- **A model used by an index cannot be deleted** (409 `model_in_use`) until those index variants are purged.
- **The OpenAI against local comparison covers 4 cases on one paper.** Both variants scored 1.0, so it shows parity on these questions, not which model retrieves better in general.
- **Ingestion cost is missing for the compared runs** (`rows_missing_cost` in the experiment's cost block), so the table compares query and judge cost only.
- **An exhausted OpenAI quota shows as `rate_limited`.** `summarize.py` maps every `openai.RateLimitError`, including `insufficient_quota`, to `rate_limited`, so a chunk that failed for missing credits reads like a temporary limit and a retry fails the same way until credits are added.


## Embedding connections (2026-12-08)

- **A connection's secret key is plain text in the server-only SQLite database.** It is the same trust boundary as `.env`: anyone who can read the data volume can read the key. It is never sent to the browser, logged or written to a snapshot.
- **There is no URL allow-list.** The API calls whatever base URL the user enters, so on a shared deployment a user could point it at internal hosts. The app is single-user and local-first; add an allow-list before exposing it.
- **Connections saved before T19 are not re-validated.** A `base_url` with credentials, a query string or a fragment is refused on save, but a row stored earlier keeps its value: delete it and add it again.
- **The vector size is read once, at save time.** The stored dimensions are not re-checked; if the server later swaps the model behind the same name, delete the connection and add it again (what indexing does on a mismatch is not tested).
- **A connection counts as free.** Cost estimates and run costs show $0 for a `conn:` model, and the rate check skips it: the app has no price for a server it does not run. A hosted server that bills per token is not counted.

## Choosing the embedding model per run (2026-12-08)

- **Availability is checked once, when the profile step opens.** The OpenAI key status, the in-app runtime state and each connection test are read at that moment and not refreshed. A model that goes down afterwards stays selectable, and the run then fails at the embed step with the model's error.

## T19 reliability and security

- **Not built:** backup and restore; an automated live smoke test and a live prompt-injection variant; slow compose-restart tests; a `Math.random` lint ban; a per-spec-item matrix (`docs/test-matrix.md` maps the card's twenty properties, not every spec line); a guard on `evaluations/results/`; a non-root backend container; a worker memory limit; a `docker compose config` secret check; a loading-state sweep (the route sweep covers populated, empty and error).
- **The upload pixel check rejects any page larger than `max_crop_pixels` at `max_render_dpi`** (25M pixels at 300 dpi, about 278 square inches). A3 and Tabloid pass; A2 and larger posters are rejected at upload with `page_too_large`.
- **All browser traffic through the Next proxy shares one limiter bucket per route class,** because the key is the client host the API sees (the web container IP). The limiter ignores `X-Forwarded-For` on purpose (a client could forge it), so one noisy browser can exhaust the bucket for every other. The bucket dict lives in each API process and has no eviction; two API processes would each allow the full rate.
- **Some settings in `.env.example` do not reach the containers:** `compose.yaml` does not pass `MAX_CONCURRENCY`, `MAX_RENDER_DPI`, `VECTOR_LIST_MAX_LIMIT`, `SEARCH_TOP_K_MAX`, `CHAT_DELTA_FLUSH_MS`, `CHAT_MAX_MESSAGE_CHARS`, `CHAT_MAX_CONCURRENT_GENERATIONS`, `REWRITE_TIMEOUT_S`, `REWRITE_QUERY_MAX_CHARS`, `DATASET_MAX_CASES`, `DATASET_IMPORT_MAX_BYTES`, `INGESTION_MATRIX_MAX_RUNS`, `EXPERIMENT_MAX_VARIANTS`, `EXPERIMENT_MAX_RESULT_ROWS`, `EXPERIMENT_MAX_CONCURRENCY`, `EXPERIMENT_CASE_TIMEOUT_S`, `EVIDENCE_MIN_BBOX_OVERLAP`, `PROJECTION_MAX_POINTS`, `PIPELINE_STAGE_MAX_ATTEMPTS`, `PIPELINE_HEARTBEAT_INTERVAL_S`, `PIPELINE_STALE_RUN_S`. Under Compose they keep the defaults in `app/config.py`, whatever `.env` says.
- **The KB isolation sweep classifies experiments as `no_kb`:** their scope is the variants' source manifest (a mixed manifest is refused with `source_manifest_mismatch`), not a KB column. Elements, artifacts, files and retrieval runs are exempt from seeding, each with its reason in `test_kb_isolation_sweep.py`.
- **The experiment reconciler:** if Redis is down when a stale pass writes `requeued`, the retry waits one more window.
- **An unknown citation id in an answer is a warning, not a rejection:** it renders as an inert chip and creates no citation row.
- **The route sweep leaves out two routes:** `/` (a redirect) and `/dev/components` (404 unless `ENABLE_DEV_GALLERY=1`).
- **The axe sweep has no exceptions:** zero serious or critical violations on every swept route in three states at three widths (no rule is disabled). Minor and moderate findings are not asserted.
- **Not run in the closing full run:** the five live integration tests (they need a real `OPENAI_API_KEY`), the two that need the sample paper (`test_chunk_paper`, `test_partition_paper`), and the upload spec that needs `E2E_NETWORK=1`. The run used raised `RATE_LIMIT_*` values and, for most projects, fake AI.

## Refusing unanswerable questions (2026-12-24)

The reasons are in [decisions.md](decisions.md#refusing-unanswerable-questions-2026-12-24).

- **It depends on the model following the prompt.** If it declines in its own words, the reply is shown as a normal answer with any citations it wrote. This did not happen in the one small real run ([`spike.md`](spike.md#real-refusal-check)), but it can. The automated tests use a fake model.
- **Follow-up questions with query rewriting on are not measured.** The real run and the real chat had rewriting off.
- **Customised prompts do not get the refusal text.** Add this to the system text of the answer prompt and save a new version: "If the evidence does not contain the answer, reply with exactly [NO_ANSWER] and nothing else."
- **Saved configurations and experiments keep the prompt version they name.** Select the new version in them to use it.
- **A reply that starts with the token is always a refusal,** also when a document contains that text and the model begins its answer by repeating it. A token later in the reply is removed, so an answer cannot quote it.
- **A prompt version that a user saved with the note "Seeded default" counts as untouched,** so an upgrade can add a newer seeded version after it and move the default.
