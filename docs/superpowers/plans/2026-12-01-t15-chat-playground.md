# T15 Chat Playground, multimodal generation and citations Implementation Plan

> **For agentic workers:** use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax. Work in a git worktree; do not commit unless the owner asks.

**Goal:** persistent conversations pinned to a ready index variant, answers streamed over SSE from original evidence with the chosen answer prompt version, server-verified clickable citations that open the PDF at page and box, sanitized Markdown, tables and KaTeX, a retrieval inspector, and a generation snapshot per answer.

**Spec:** `docs/superpowers/specs/2026-12-01-t15-chat-playground-design.md` (section numbers below refer to it). Ticket: `docs/tickets/T15-chat-playground-citations.md`. The contracts table of `docs/implementation-plan.md` wins over ticket text. The spec's "my call" list (POST returns JSON and the stream is the GET events route; no `eventsource-parser`; no `before` cursor; images in answers not rendered) is binding for this plan.

**Binding rules (AGENTS.md):** functions first; classes only for Pydantic schemas and ORM models; no factories, registries or wrappers; a helper used once stays inline; grep `def ` before writing a helper; no try/except band-aids; SQLite writes via `write_with_retry` (BEGIN IMMEDIATE); no transaction open across a model, Chroma, network or file call; every test has a one-line docstring; ruff and format pass; secrets never in snapshots, events or logs; do not log message text, evidence or image data.

**PAID OPENAI:** no step below calls OpenAI. Tests use `APP_ENV=test RAG_FAKE_AI=1`. The only paid test is `backend/tests/integration/test_chat_live.py` (`live`), which task 7 writes and the implementer does NOT run. Never print `.env`.

**Test commands**

```bash
cd backend && uv run pytest tests/unit -q -k "<expr>"                       # unit (arm64 uv on Apple silicon)
cd backend && uv run ruff check . && uv run ruff format --check .
API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_FAKE_AI=1 docker compose up -d --build --wait   # worktree stack; never pass -p openrag
docker compose exec -T worker uv run pytest tests/integration -m integration -k "<expr>" -q
cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run <file>
cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=stack-chat
```

Checklist of tasks: [ ] 1 Data model and fake streaming, [ ] 2 Pure generation, [ ] 3 Generation task, [ ] 4 Routes and SSE tail, [ ] 5 Markdown and stream library, [ ] 6 Chat Playground screen, [ ] 7 E2E and docs.

---

### Task 1 Data model, settings, fake streaming

Vertical slice: everything later tasks import. Files:

- Modify `backend/app/models.py`: `Conversation`, `Message`, `MessageEvent`, `Citation` (spec section 3; CHECKs on `role`, `status`, `reference_status`, `support_status`; `UNIQUE(conversation_id, idempotency_key)`, `UNIQUE(message_id, source_id)`; indexes `(conversation_id, created_at)`, `(knowledge_base_id, updated_at)`; PK `(message_id, sequence)`).
- Create `backend/migrations/versions/0012_conversations.py` (`down_revision = "0011_retrieval_runs"`, `op.f(...)` names, `downgrade` drops in reverse order).
- Modify `backend/app/config.py` (`chat_delta_flush_ms: int = 100`, `chat_max_message_chars: int = 4000`, `chat_max_concurrent_generations: int = 4`) and `.env.example` (comment style of the vector section).
- Modify `backend/app/ai.py` `FakeChatModel`: `_stream` yielding `ChatGenerationChunk(message=AIMessageChunk(content=word))` per word of the existing deterministic text, the last chunk empty with `usage_metadata=FAKE_USAGE` (usage on one chunk only, like OpenAI); markers `[fake-slow]` (`time.sleep(0.15)` between chunks) and `[fake-fail-once]` (module set `_failed_once` of text hashes; raise the same `openai.BadRequestError` as `[fake-fail]` after two chunks the first time), `[fake-cite-unknown]` (answer text `"Scaled attention is softmax(QK^T/sqrt(d)) V [S1] and also [S9]."`) and `[fake-markdown]` (answer with a GFM table, `$$x^2$$`, inline `$a_i$` and `[S1]`). All markers are test-only, reachable only under `RAG_FAKE_AI` (`APP_ENV=test`). `[fake-fail]` still raises first.
- Modify `backend/app/vector_store.py` `variant_references`: add `"conversations": count of Conversation rows` (informational, spec section 1 my call); update the T11 test that pins the keys (`grep -n chat_selection backend/tests`).
- Tests (write first): `backend/tests/unit/test_ai.py` (add: the fake's `astream` yields more than one chunk; `functools.reduce(add, chunks)` has `usage_metadata == FAKE_USAGE` and text equal to the joined `chunk.text`; `[fake-fail-once]` raises once then succeeds for the same text; `[fake-cite-unknown]` text contains `[S9]`; `[fake-markdown]` text contains `|` table rows and `$$`; a hand-built `AIMessageChunk(content=[{"type":"reasoning","summary":[]},{"type":"text","text":"hi"}]).text == "hi"` documents the reasoning filter); `backend/tests/unit/test_config.py` (the three defaults); `backend/tests/integration/test_migrations.py` (head is `0012_conversations`; four tables exist; downgrade then upgrade works; a duplicate `(conversation_id, idempotency_key)` fails; KB delete cascades conversations, messages, events and citations); `backend/tests/integration/test_index_variants_api.py` (references include `conversations`).

Steps:

- [ ] Write the tests above; run `cd backend && uv run pytest tests/unit -q -k "ai or config"` and see them fail.
- [ ] Implement models, migration, settings, fake streaming, `variant_references`.
- [ ] `cd backend && uv run pytest tests/unit -q -k "ai or config"`, then `docker compose exec -T worker uv run pytest tests/integration -m integration -k "migrations or index_variants" -q`.
- [ ] `cd backend && uv run ruff check . && uv run ruff format --check .`

Done when: migration upgrades and downgrades on a file DB; the fake streams several deltas with usage on the last chunk; unit and the two integration files pass; ruff clean.

### Task 2 Pure generation: citation parser, cost, `generate_answer`

Files: Create `backend/app/retrieval/generate.py` with `parse_citations`, `message_cost`, `generate_answer` and the `Generated` Pydantic model (`text, usage, model, ttft_ms, generation_ms`). No DB access, no rows (T17/T18 reuse it). Spec sections 5 (last paragraph), 6.

- `parse_citations(text, source_ids) -> tuple[dict[str, list[tuple[int, int]]], list[dict]]`: regex `\[(S\d+(?:\s*,\s*S\d+)*)\]`; spans per id; markers inside backtick spans are ignored; unknown ids become `{source_id, code: "unknown_source_id", marker_spans}`.
- `message_cost(pricing, usage, embedding_model, rewrite_model, answer_model) -> dict`: components via `pipeline_config.estimate_cost` (reuse, do not rewrite); `amount` null when any component that has usage is unpriced; strings for decimals; embedding component only from `estimated` tokens.
- `generate_answer(*, generation_snapshot, question, history, evidence, on_delta=None)`: `render({**snapshot["prompts"]["answer"], "purpose": "answer"}, {question, evidence_text, history})`; image and label blocks from `build_evidence_content(evidence, detail)` with the wrapper text blocks removed (their text is `evidence_text`); `chat_model(model, timeout=, max_retries=, stream_usage=True, max_completion_tokens=, **temperature only if not None)` exactly like `rewrite_query` (`search.py:212`) builds its call; `async for chunk in llm.astream([SystemMessage, HumanMessage])` using `chunk.text` and `+` aggregation; a missing key (not fake, empty `OPENAI_API_KEY`) raises `ApiError("openai_not_configured", ..., 503)`; file reads for images in `asyncio.to_thread`.
- Tests (first) `backend/tests/unit/test_citations.py`: `[S1]`, `[S1][S2]`, `[S1, S2]`, `[S9]` unknown, `[S]`, `[s1]`, `[S1`, `[S1; S2]`, marker in a code span, repeated marker gives two spans, empty text. `backend/tests/unit/test_generate.py`: with the fake, `generate_answer` returns the joined deltas, calls `on_delta` more than once, usage equals `FAKE_USAGE`, the rendered system text contains the `answer` boundary (`SECURITY_BOUNDARIES["answer"]`), the user text contains each `<evidence id="S1">` wrapper once, image blocks follow the text block, no `tools` kwarg; `message_cost`: priced gives a string amount equal to tokens times price (hand-computed), unpriced gives `amount None`, any one unpriced component with usage gives `None`, no usage gives `None` not `"0"`; a missing key raises 503 code.

Steps:

- [ ] Tests first, see them fail: `cd backend && uv run pytest tests/unit -q -k "citations or generate"`.
- [ ] Implement `generate.py`.
- [ ] Tests pass; `cd backend && uv run ruff check . && uv run ruff format --check .`

Done when: unit tests pass, `grep -n "def " backend/app/retrieval/generate.py` shows only the three functions plus `Generated`, no helper used once, no import from `app.api`.

### Task 3 Generation task, reconciliation, idempotent start

Files: Create `backend/app/chat.py`; modify `backend/app/api/elements.py` only if a shared `element_boxes(session, run_id, chunk)` is needed (extract it from `chunk_detail.located`, `api/chunks.py:243-251`, and make `chunk_detail` call it; do not duplicate); modify `backend/app/main.py` `lifespan` (call `interrupt_streaming()` after `sweep()`). Spec section 5.

Functions in `chat.py` (no classes except none): `request_hash(body_fields) -> str`; `start_message(conversation_id, body) -> tuple[dict, dict, bool]` (the one write transaction of spec step 1; returns user message, assistant message, `replayed`); `append_event(session, message_id, event_type, payload)` (next sequence = max + 1, same transaction as the caller's other writes); `run_generation(assistant_id)` (spec step 3.1 to 3.7); `interrupt_streaming()`; `cancel_generation(conversation_id)`; module dict `tasks`. `retry_message` reuses `start_message`'s insert part (one shared inner function; no copy). Imports `retrieve`, `HistoryMessage`, `parse_citations`, `generate_answer`, `message_cost`, `failure_values`, `read_json`, `bbox_frac`. The delta buffer is a local closure in `run_generation`.

Tests (first), `backend/tests/integration/test_chat_flow.py` (fixtures `variant`, `embedder` imported from `tests.integration.test_retrieval_evidence`, as `test_retrieval_evidence_api.py` does; `with TestClient(app) as client` is not needed here: call `start_message` then `asyncio.run(run_generation(id))`, which keeps these tests free of event-loop plumbing; routes are tested in task 4):

- full flow: events in order `message.created, retrieval, delta+, citations, final`, increasing sequences; stored content equals the concatenated delta text; the retrieval run has `message_id == assistant id`; `usage.answer == FAKE_USAGE`; `latency_ms` has `ttft, retrieval, generation, total`; `generation_snapshot_id` set; citation row has `reference_status "valid"`, `support_status "unverified"`, `primary_page`, section path, boxes (fixture with a located element; one with none gives empty boxes).
- unknown id: a question containing `[fake-cite-unknown]`: one citation row for S1, `citation_warnings` has S9 `unknown_source_id`, no S9 row.
- abstention: variant with no selectable evidence (threshold 0): no `generate_answer` call (monkeypatch to raise), `abstained true`, fixed text, `usage.answer is None`, `generation.mode == "skipped_no_evidence"`.
- idempotency: same key and body twice returns the same ids and `replayed True`, one user and one assistant row, `run_generation` not called twice; same key, different content: 409 `idempotency_conflict`; busy: a `pending` assistant row makes a second key 409 `conversation_busy`.
- delta coalescing: with `chat_delta_flush_ms=0` more than one `delta` event; with `chat_delta_flush_ms=60000` exactly one.
- failure: `[fake-fail-once]` question gives `failed`, `error.code`, partial content kept (fixture text longer than two words), an `error` event; `retry_message` creates a second assistant message for the same user message, completes, original stays `failed`; a request with an unconfigured key (`rag_fake_ai` off, empty key) yields `openai_not_configured` failed message (AC16).
- reconciliation: rows in `pending` and `streaming` become `interrupted` with an `error` event `interrupted` and partial content kept; completed rows untouched.
- snapshots: answer prompt version A then B on consecutive messages give two snapshot ids with their own `version_id` and `hash`; saving a new version of the prompt afterwards does not change the stored snapshot canonical.
- cost: with `pricing.models` set for `fake-chat` in the config version used (use the `other_config` fixture pattern from `tests/integration/conftest.py:173`), `cost.amount` equals tokens times price; without pricing `amount is None`.
- isolation and delete: conversation of KB B never reads KB A's chunks (poisoned-record fixture of T14); deleting a conversation removes its messages, events, citations and `retrieval_runs` rows; `cancel_generation` stops a task blocked by `[fake-slow]` and the delete then succeeds.

Steps:

- [ ] Write `test_chat_flow.py`; run inside the worker, see failures.
- [ ] Implement `chat.py` (+ `element_boxes` extraction, `lifespan` call).
- [ ] `docker compose exec -T worker uv run pytest tests/integration -m integration -k "chat_flow or chunks_api" -q` (`chunks_api` guards the extraction).
- [ ] `cd backend && uv run pytest tests/unit -q && uv run ruff check . && uv run ruff format --check .`

Done when: all cases above pass; no transaction spans `retrieve`, `generate_answer` or file reads (review `write_with_retry` call sites); `grep -rn "app.api" backend/app/retrieval` returns nothing new; every error path ends in `failed` with an `error` event.

### Task 4 Routes and the shared SSE tail

Files: Create `backend/app/api/sse.py` (`tail_events(read_status, read_events, terminal, after, poll_s)`, the loop of `runs.py:192-216` generalized) and `backend/app/api/conversations.py` (routes of spec section 4; Pydantic `ConversationIn`, `ConversationPatch`, `MessageIn` with `ConfigDict(extra="forbid")`, `MessageOut`, `CitationOut`); modify `backend/app/api/runs.py` to call `tail_events` (behaviour unchanged); modify `backend/app/main.py` (`include_router`). Message read assembles `retrieval_run_id` (LEFT JOIN `retrieval_runs.message_id`), citations (`evidence_available` = chunk id still exists, one query per page), and `generation` from the snapshot canonical (join `RunSnapshot`). Delete route: `await cancel_generation(id)` then one write transaction deleting runs then the conversation.

Tests (first), `backend/tests/integration/test_conversations_api.py` and `test_messages_stream_api.py` (`with TestClient(app) as client`; streams read with `client.stream("GET", ...)`):

- conversations: create with and without chat selection (201 pinned id; no selection 409 `no_chat_variant`; other KB variant 404; not ready 409 `index_unavailable`); body with `knowledge_base_id` or `index_variant_id` 422 on create-message and on PATCH; PATCH title 200, PATCH `index_variant_id` 422; list ordered by `updated_at` desc with `message_count` and `last_snippet`; DELETE 204 then GET 404; two KBs never see each other's conversations (AC9, AC10).
- stream: POST returns 202 with both ids; `GET events` yields `message.created, retrieval, delta, citations, final` with ids `1..n`; concatenated delta text equals `final.message.content`; replay POST same key and body returns 200 and the same ids, `GET events` replays, no extra rows, the fake model was called once (count calls with a monkeypatch counter); `Last-Event-ID: 3` returns only events after 3; id beyond last on a completed message returns an empty body and ends; unknown message 404; message of another conversation 404.
- errors: oversized content 422, empty 422, wrong-purpose `answer_prompt_version_id` (a `search_text` version) 422 `invalid_prompt_version`, unknown config version 404, variant purged after creation 409 `index_unavailable`, concurrent second POST 409 `conversation_busy` (hold the first with `[fake-slow]`), 429 when `chat_max_concurrent_generations=1` and a second conversation posts.
- retry: after a `[fake-fail-once]` failure `POST .../retry` 202, new stream completes; retry of a completed message 409 `not_retryable`; after an API restart simulated by `interrupt_streaming()`, Retry works (AC5).
- `backend/tests/integration/test_pipeline_sse.py` stays green (the extraction guard).
- Unit `backend/tests/unit/test_tail_events.py`: ordering, cursor, terminal stop with the status-first rule.

Steps:

- [ ] Tests first; run in the worker, see failures.
- [ ] Implement `sse.py`, `conversations.py`, wire `runs.py` and `main.py`.
- [ ] `docker compose exec -T worker uv run pytest tests/integration -m integration -k "conversations or messages_stream or pipeline_sse" -q`
- [ ] Manual check with the ticket's curl block against `API_PORT=8100`: `curl -sN` the events route and confirm `delta` lines arrive before `final` (first delta before stream end; record the observation in `docs/decisions.md`).
- [ ] `cd backend && uv run pytest tests/unit -q && uv run ruff check . && uv run ruff format --check .`

Done when: every route and failure above behaves as listed; `runs.py` has no loop of its own; ruff clean.

### Task 5 Frontend foundation: dependencies, Markdown, citations, stream state

Dependencies (owner's call, spec section 2): `cd frontend && npm install react-markdown@10.1.0 remark-gfm@4.0.1 remark-math@6.0.0 rehype-sanitize@6.0.0 rehype-katex@7.0.1 katex@0.16.47`. Files: Create `src/lib/citations.ts` (marker regex shared with the backend rule, `remarkCitations` plugin: manual recursion over mdast `text` nodes outside code, replacing markers by `link` nodes with `url: "#cite-S1"`), `src/lib/markdown-schema.ts` (`defaultSchema` extended per spec section 8), `src/components/markdown.tsx` (the renderer: props `text`, `streaming`, `sources: Record<string, ChipInfo>`, `activeSource`, `onOpen(sourceId)`; plugin order remark-gfm, remark-math, remarkCitations, rehype-sanitize, rehype-katex; `disallowedElements=["img"]`; `a` component: chip for `#cite-S<n>`, safe external link otherwise; `import "katex/dist/katex.min.css"`), `src/lib/chat.ts` (types `Conversation`, `Message`, `Citation`, `RetrievalRun`; `apiFetch` wrappers for every route; `holdUnterminatedMath(text)`; pure reducer `applyChatEvent(state, event)` (ignores `sequence <= last`, appends delta text, stores sources, citations, warnings, final message, error); hook `useMessageStream(conversationId, messageId, active)` over native `EventSource` that closes on `final` or `error` and invalidates `["messages", c]` and `["conversations", kb]`).

Tests (first): `src/lib/citations.test.ts` (regex cases from task 2 mirrored; plugin output for `[S1][S2]`, none inside code), `src/components/markdown.test.tsx` (vitest environment jsdom, `renderToStaticMarkup`): the XSS corpus of spec section 8, each asserting the output has no `<script`, no `onerror`, no `href="javascript:`, no `<img`, no `data:` href, `\href` and `\htmlClass` render no `<a>` or `class="x"`; `$x^2$` and `$$\frac{a}{b}$$` render `class="katex"` (sanitize-before-katex works; the stop signal for the remark-math class-name assumption); a GFM table renders `<table>`; unterminated `$$` while `streaming` renders no `katex`; closed `$$` does; `$$\def\a{\a\a}\a$$` does not hang (test timeout 2 s); `[S1]` with a known source renders a `button`, `[S9]` unknown renders text containing "invalid" and no `button`. `src/lib/chat.test.ts`: reducer ignores replayed sequences, builds text from deltas, `final` replaces content, `error` sets status; `holdUnterminatedMath`.

Steps:

- [ ] Install the six packages; confirm `git diff frontend/package.json` shows exactly them.
- [ ] Tests first, see them fail: `cd frontend && npx vitest run src/lib/citations.test.ts src/components/markdown.test.tsx src/lib/chat.test.ts`.
- [ ] Implement the files above.
- [ ] `cd frontend && npx vitest run && npm run lint && npm run typecheck && npm run build` (the build proves KaTeX CSS and fonts bundle in Next 16).

Done when: the corpus passes; no `rehype-raw`, no `dangerouslySetInnerHTML` (`grep -rn dangerouslySetInnerHTML frontend/src` unchanged); lint, typecheck, build green.

### Task 6 Chat Playground screen (`/chat`)

Route `frontend/src/app/chat/page.tsx` (Suspense wrapper as `vectors/page.tsx`) with components in the same folder: `chat-playground.tsx` (URL state `?kb ?c ?m ?source`, layout), `conversation-list.tsx` (list, New, Rename inline, Delete via `ConfirmDialog`), `new-conversation-dialog.tsx` (title, ready-variant select, default `is_chat_selected`; no variant: `EmptyState` linking `hrefWithKb("/documents/index-variants", kb)`), `message-list.tsx` (user and assistant messages, chips, footer, Retry, abstained tag, `StatusAnnouncer`), `composer.tsx` (Textarea, Send disabled while the selected conversation streams, generation settings popover with `listProfiles` and `PromptVersionSelect purpose="answer"` and an optional rewrite one; new `crypto.randomUUID()` per submit, kept for a network retry), `sources-pane.tsx` (source cards, the "valid source reference, claim support not verified" line, thumbnails of original assets, `EvidenceView` keyed by source id), `inspector-pane.tsx` (spec section 7: query, candidates, selected context, versions, model, usage, latency, cost or "unavailable", `JsonViewer` for the snapshot). Modify `frontend/src/lib/nav.ts`: `enabled: true` for Chat Playground and nothing else; update `frontend/e2e/ui/navigation.spec.ts` / `src/lib/nav.test.ts` if they pin the disabled state.

Exact design match (mockup `docs/mockups/pipeline-original.svg`, tokens in `globals.css` lines 9-30, use the existing Tailwind tokens `bg-canvas bg-panel bg-card bg-raised border-line text-fg text-fg-2 text-fg-muted text-brand text-success text-error bg-nav-active text-on-nav-active bg-success-bg bg-running-bg`, never raw hex):

- page background rect `fill #101722`; breadcrumb text 10px `#8193a8`; title 20px bold `#f1f5f9`; subtitle 11px `#a3b3c7`;
- status pill rect rx 5 fill `#173e36`, text `#6ee7b7` 10px "● Streaming" / "● Ready";
- conversation panel rect fill `#182231`; active row rect rx 5 fill `#28465b` with text `#e0f2fe` and dot circle r 3.5 fill `#67e8f9`; inactive text 11px `#b6c2d1`, dot fill `#8294a9`;
- inspector and sources panels: rect rx 6 fill `#182231` stroke `#344153`, title 12px bold `#e2e8f0`;
- candidate rows: rect rx 3 fill `#222f40`, height 25, rank 9px `#7dd3fc`, distance 9px `#cbd5e1`;
- usage, latency and cost tiles: rect rx 6 fill `#1d2939` stroke `#344153`, label 10px `#9aaec2`, value bold `#f1f5f9`;
- citation chip: rect rx 3 fill `#173a53` stroke `#38bdf8` text `#7dd3fc` (the in-flight tile); invalid chip fill `#202b3a` stroke `#344153` text `#64748b` plus the word "invalid";
- user bubble rect rx 6 fill `#222f40`; assistant bubble rect rx 6 fill `#1d2939` stroke `#344153`;
- raw JSON block rect rx 4 fill `#101722`, monospace 10px, keys `#86efac`, punctuation `#cbd5e1`.

Behaviour to implement: AC1 empty state, AC12 sidebar (new, rename, delete confirm), AC13 `?source=S1` reload keeps the open evidence and "source deleted" for `evidence_available: false`, AC15 composer disabled while streaming and announcer text, loading skeletons, `ErrorState` with correlation id and retry, reconnect (stream reopened on load for a `pending|streaming` message), 1440 three panes, 1024 drawer plus tabs, 390 stacked tabs, `min-w-0` and `overflow-x-auto` on tables so there is no page-level horizontal overflow.

Tests: Vitest for any new pure logic only (source-to-box mapping `toBoxes(citation) -> PdfBox[]` in `src/lib/chat.ts`, with a case for null fractions and for non-PDF): add to `src/lib/chat.test.ts`. UI behaviour is covered by task 7's Playwright spec; manual check at the three viewports with the worktree stack, screenshots saved by the spec to `test-results/screenshots/` for T20.

Steps:

- [ ] Add `toBoxes` test first, then the screen; `cd frontend && npx vitest run && npm run lint && npm run typecheck && npm run build`.
- [ ] Run the stack (`APP_ENV=test RAG_FAKE_AI=1`), open `http://localhost:3200/chat?kb=<id>`, create a conversation, ask, click a chip, confirm page and box, open Inspector; compare against the mockup elements above.

Done when: every element above is present; no horizontal overflow at 1440, 1024, 390; lint, typecheck, build green; `nav.ts` diff is the single `enabled` flip.

### Task 7 E2E, live test and docs

Files:

- Create `frontend/e2e/stack-chat/citation-opening.spec.ts` and add two projects `stack-chat` (desktop 1440) and `stack-chat-mobile` (390, plus a 1024 run via `test.use` in a describe) to `frontend/playwright.config.ts` after the last existing stack project, matching `/stack-chat\/.*\.spec\.ts/`, the header comment and seed style of `e2e/stack-vectors/vector-search.spec.ts` (needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`, no OpenAI call). Seed: create a KB, upload `backend/tests/fixtures/tiny.pdf` (as `stack-explorer` does), wait for the run, select it as chat variant (`PUT chat-variant`).
- Spec cases (ticket: "Playwright citation-opening"): create a conversation; ask a question; before the stream ends the first delta text is visible while the status says Streaming (use `[fake-slow]` in the question; this is the "first delta before stream end through Compose" check); chips appear; click S1 and assert the PDF page indicator equals the citation's `primary_page` and an overlay box element exists and `?source=S1` is in the URL and survives `page.reload()`; the invalid chip (question containing `[fake-cite-unknown]`) is inert and labelled "invalid"; abort the stream with `page.route` on the events URL, assert recovery and `GET /conversations/{id}/messages` returns exactly 2 messages; `[fake-fail-once]` question: failed state with partial text, Retry completes; two conversations keep separate histories; Markdown table and KaTeX render in an answer (question containing `[fake-markdown]`); Inspector shows candidates with distance, selected context, prompt version, model, latency, tokens and cost "unavailable"; `noHorizontalOverflow` at 1440, 1024, 390; screenshots chat, citation opened, inspector per viewport.
- Create `backend/tests/integration/test_chat_live.py` (`@pytest.mark.live`, skips without `OPENAI_API_KEY`): asks "What is the scaled dot-product attention equation?" on the sample paper variant and asserts a valid citation whose page contains the equation. Written, not run by the implementer.
- Modify `docs/limitations.md` (new bullets: claim support is unverified in chat; generation tasks are in-process and lost on API restart, recovered as `interrupted`, several API processes unsupported for chat; no older-page cursor on the message list, newest 200 only; `rehype-katex` shows invalid formulas as red text and partial inline math can flash; model-written images are not rendered; image-token cost not estimated; boxes null on rotated pages; the answer's cost covers tokens only).
- Modify `docs/decisions.md` (new section "T15: chat": POST returns JSON and the stream is the GET events route, no `eventsource-parser`; shared `tail_events`; extra column `request_options`; no `retrieval_run_id` column; the six dependency pins and the `katex` 0.16 line choice; `throwOnError` fixed by rehype-katex; reasoning filter is `chunk.text`; observation of first delta before end through Compose with the command and result).
- Modify `docs/tickets/README.md` only if it lists the e2e project names (`grep -n stack-vectors docs`).

Steps:

- [ ] Write the spec and the live test.
- [ ] `API_PORT=8100 WEB_PORT=3200 APP_ENV=test RAG_FAKE_AI=1 ./start.sh -d --wait`, then `cd frontend && API_PORT=8100 WEB_PORT=3200 npx playwright test --project=stack-chat --project=stack-chat-mobile`.
- [ ] Full gates: `cd backend && uv run pytest tests/unit -q && uv run ruff check . && uv run ruff format --check .`; worker integration `-m integration`; `cd frontend && npx vitest run && npm run lint && npm run typecheck && npm run build`.
- [ ] Record the verification evidence (commands and results) in `docs/decisions.md`; the live test is reported "Blocked: not run" unless the lead runs it once with a key.

Done when: the spec passes at the three viewports, screenshots exist, the docs list the limitations above, and the Definition of done of AGENTS.md section 7 is met except the optional live run.
