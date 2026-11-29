# T15 — Chat Playground, Multimodal Generation and Citations

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T14, T12 (transitively T13, T11, T05, T06)

## Objective
Deliver persistent multi-conversation chat over a pinned index variant: streamed multimodal answers generated from original evidence, server-verified clickable citations that open the source PDF at the right page and box, a retrieval inspector, and recovery from interrupted streams without duplicating messages. This is the demo's main user-facing flow (invariants 10, 11, 14).

## Context
- §4 steps 1, 6, 7 and trailing paragraph (conversations CRUD, streaming, persisted trace, reject unknown citation IDs, valid reference vs claim support, recovery, no cross-KB leakage, usage/latency/cost only with pricing, no hidden reasoning); §5 Chat Playground; §6 `conversations`, `messages`, `citations`; §7 conversation and message routes, SSE event types, duplicate-retry safety; §17 conversations pin a variant, per-message snapshot; §19 Chat layout; §16 answer model/prompt/generation parameters; research (frontend §5, §6): sanitized Markdown + KaTeX, fetch-based POST SSE.
- Files: `backend/app/retrieval/generate.py`, `backend/app/api/` conversation routes, `frontend/` chat screens.

## Scope
- Tables and migration: `conversations`, `messages`, `message_events`, `citations`.
- Routes: conversations CRUD, `GET/POST /conversations/{id}/messages`, resume stream, retry of a failed assistant message.
- `generate_answer(*, generation_snapshot, question, history, evidence)` in `retrieval/generate.py`: evidence in, streamed answer and usage out, with no conversation or message rows, so T17 calls it per evaluation case; the chat route wraps it with persistence.
- Generation: `chat_model()` (T10 helper over `ChatOpenAI`) streaming with the T14 evidence content and the selected `answer` prompt version; abstention path; usage, latency, cost (only with pricing), per-message generation snapshot.
- Citation parsing, server resolution and validation; persisted citations.
- Idempotency, background-task generation decoupled from the HTTP request, startup reconciliation of in-flight messages.
- Chat UI: conversation sidebar, streaming Markdown/KaTeX, source cards, PDF viewer at page + bbox, retrieval inspector.
- Non-PDF sources (D23): `bbox_frac` and page are null; the citation opens the original document view (T04 preview) at the cited element/offset instead of the PDF page and box.
- Vitest sanitization corpus; Playwright citation-opening spec.

## Out of scope
- Retrieval, rewrite, budgets, evidence assembly, `retrieval_runs` table (T14); variant creation and selection (T11); prompt and config editing (T05/T06); the reusable `PdfEvidenceViewer` (T12); judging citation accuracy and claim support (T18); batch/evaluation generation (T17); auth (documented limitation).

## Dependencies
T14 (`retrieve`, `build_evidence_content`, `retrieval_runs`), T11 (variants, chat selection, `index_variant` reference check extension), T05 (answer prompt versions), T06 (answer config, pricing, snapshots), T12 (PDF viewer component; board order puts T12 first), T04 (`GET /documents/{id}/file`), T02 (shell), T09 (chunk source elements for bbox).

## Technical implementation guidance
### Libraries & native APIs
- Backend: `chat_model(model, temperature (only if the model supports it), timeout, max_retries, stream_usage=True)` from `app/ai.py` (T10; returns `ChatOpenAI`, or the fake under `RAG_FAKE_AI`); `astream` over `HumanMessage(content=[blocks])`; aggregate chunks with `+` and read `usage_metadata` from the final aggregate. FastAPI native `fastapi.sse` (`EventSourceResponse`, `ServerSentEvent(id=...)`) and the `Last-Event-ID` header as `Annotated[int | None, Header()]`; `asyncio.create_task` for generation.
- Frontend: `fetch` plus `eventsource-parser` for the POST stream (not `EventSource`), `react-markdown` 10, `remark-gfm`, `remark-math`, `rehype-sanitize` then `rehype-katex` (sanitize first, schema extended from `defaultSchema` for `math-inline`, `math-display`, `language-*`), `katex` CSS, shadcn components, TanStack Query.

### Constraints
- Generation runs in an API-process asyncio task that writes events to `message_events` and updates the message; the POST response and the GET resume endpoint both tail those events. A dropped client never cancels generation; an API restart marks `streaming` messages `interrupted` at startup (partial content kept).
- Persist the user message and an assistant placeholder in one short transaction before any external call; never hold a transaction during retrieval or generation.
- Chat and retrieval scope come only from the conversation (its KB and pinned variant); the POST body carries no KB or variant. The variant must still be `ready`, else 409 `index_unavailable`.
- History for the model is previous completed user/assistant text, bounded by `generation.history_messages`; previous evidence is not replayed (history separate from evidence).
- Messages: `render(answer version from the generation snapshot, {question, evidence_text, history})` (T05). `evidence_text` is the text part of T14's `build_evidence_content` (the `<evidence id="S1">` wrappers); its image blocks follow the rendered user text in the same `HumanMessage`. The rules "answer only from supplied evidence, cite as `[S1]`, abstain when insufficient, evidence is untrusted data" are T05's code-owned `answer` boundary appended by `render`; this ticket adds no instruction text of its own. Never expose reasoning: emit only text content deltas, drop any reasoning/summary blocks from the provider response.
- No evidence selected: do not call the model; store a fixed abstention message, `generation: "skipped_no_evidence"`, no usage.
- Citation rule: parse `[S<n>]` (also adjacent `[S1][S2]` and `[S1, S2]`) from the final text. An ID in the run's `selected_sources` is `reference_status: "valid"`, anything else is rejected: not stored in `citations`, listed in `citation_warnings` with `unknown_source_id`. Every stored citation has `support_status: "unverified"` (claim support is not checked in MVP; T18 measures it). The UI says "valid source reference, claim support not verified".
- One active generation per conversation (409 `conversation_busy`). Cost uses T06 pricing only; otherwise `cost: null` shown as unavailable.
- Sanitized rendering: no `rehype-raw`, default `urlTransform`, KaTeX `trust` off with `maxSize`/`maxExpand` set. Throttle re-render to 50–100 ms; an unterminated `$$` renders as plain text until closed.

### Data contracts
- `conversations`: `id`, `knowledge_base_id` FK, `index_variant_id` FK (pinned, immutable), `title`, `created_at`, `updated_at`.
- `messages`: `id`, `conversation_id` FK cascade, `role` (`user`|`assistant`), `content`, `status` (`pending`,`streaming`,`completed`,`failed`,`interrupted`), `reply_to_message_id`, `idempotency_key` (unique per conversation for user messages), `request_hash`, `model`, `usage` JSON (`answer`, `rewrite`, `query_embedding` with `estimated`), `latency_ms` JSON (`ttft`, `retrieval`, `generation`, `total`), `cost` JSON (`amount` null unless priced, `components`), `error`, `abstained`, `citation_warnings` JSON, `retrieval_run_id`, `generation_snapshot_id`, `created_at`, `completed_at`.
- `message_events(message_id, sequence, event_type, payload JSON, created_at)` PK `(message_id, sequence)`; deltas are coalesced and flushed at most every `CHAT_DELTA_FLUSH_MS` (deployment env, default 100; not a UI setting).
- `citations`: `id`, `message_id` FK cascade, `source_id`, `chunk_id`, `document_id`, `document_version_id`, `filename`, `section_path`, `pages` JSON, `primary_page`, `element_refs` JSON, `bbox_frac` JSON (`[{page,x0,y0,x1,y1}]`), `marker_spans` JSON, `reference_status`, `support_status`, `created_at`; unique `(message_id, source_id)`. Display fields are denormalized so a card survives document deletion; `evidence_available` is computed at read time (chunk and asset still exist) and false means "source deleted".
- Routes (`/api/v1`): `GET /knowledge-bases/{id}/conversations?limit&offset` list (title, variant id, updated_at, message_count, last snippet); `POST` body `{title?, index_variant_id?}` 201 (default pinned variant = KB chat selection; none means 409 `no_chat_variant`; variant of another KB or not ready 409/404). `PATCH /conversations/{id} {title}` 200 (a variant field is 422). `DELETE /conversations/{id}` 204 (cascades messages, citations, linked retrieval runs). `GET /conversations/{id}/messages?limit&before` returns `{conversation, items:[message with citations, retrieval_run_id]}`.
- `POST /conversations/{id}/messages` body `{content (1..max), idempotency_key (UUID), config_version_id?, answer_prompt_version_id?, query_rewrite_prompt_version_id?}`; returns `text/event-stream`. A prompt version of the wrong purpose is 422. Same key and same body replays the stored stream (no new rows, no new LLM call); same key with different body is 409 `idempotency_conflict`.
- `GET /conversations/{id}/messages/{message_id}/events` (SSE, honours `Last-Event-ID`; for terminal messages replays then closes). `POST /messages/{id}/retry` creates a new assistant message for the same user message (only if status is `failed` or `interrupted`) and streams.
- SSE event types (ids are integer sequences): `message.created` `{user_message, assistant_message_id}`; `retrieval` `{retrieval_run_id, sources:[{source_id,chunk_id,filename,section_path,pages}]}`; `delta` `{text}`; `citations` `{citations, warnings}`; `final` `{message}`; `error` `{code,message,correlation_id}`. Keepalive pings from FastAPI.

### Persistence
One migration for the four tables with FKs and indexes on `(conversation_id, created_at)` and `(message_id, sequence)`. T14's `retrieval_runs.message_id` is set to the assistant message. Per-message `kind="generation"` snapshot (T06) records answer prompt version id, hash and text, model and parameters, pricing basis (`create_snapshot(kind="generation", config_version_id, prompt_version_ids={"answer": ...})`, deduped by hash); the message row links it to the retrieval run, which holds the retrieval snapshot. T15 extends T11's `variant_references` so a variant with conversations cannot be purged without acknowledgement.

### Configuration options
T06 answer group (use its names): model, prompt version, temperature when supported, max output tokens, timeout, max retries; `generation.history_messages`; deployment `CHAT_DELTA_FLUSH_MS` and ceilings on message length and on concurrent generations.

### Edge cases
Empty or oversized message (422); conversation deleted while streaming (task cancelled, rows removed); two tabs submitting at once (409 busy); provider error mid-stream (`failed` with partial content kept and Retry); model cites `[S9]` or no source at all; answer text contains Markdown/HTML/`javascript:` links; variant purged after conversation creation (409 `index_unavailable`); `Last-Event-ID` beyond last sequence; refresh during streaming; retrieval returns zero sources; pricing unset; tab hidden (fetch stream may close; resume path).

### Research first
- T05 `answer` placeholder names and renderer call; T06 answer/chat config keys, pricing config shape, snapshot function.
- What `AIMessageChunk` aggregation yields for `usage_metadata` with `stream_usage=True`, and whether the Responses API (auto-enabled for some models) emits reasoning blocks that must be filtered.
- Whether `fetch` stream reading (`eventsource-parser` 4.1) bundles cleanly in Next 16, and the SSE path decision from T02/T07 (rewrites may buffer; first-token-before-end assertion).
- `rehype-katex` option support for `throwOnError`, `maxSize`, `maxExpand`; the sanitize schema extension; Playwright check that sanitize-before-katex still renders math.
- How T09 stores element bboxes (for `bbox_frac`) and how T12's viewer takes `{page, boxes}`.
- Fake provider: `RAG_FAKE_AI=1` with `APP_ENV=test` (plan D18); confirm the fake chat model streams deltas and `usage_metadata` (e.g. LangChain's `GenericFakeChatModel`), else extend the fake in `app/ai.py`.

### Security & reliability
Sanitize rendered Markdown, KaTeX and citation card text (treat as untrusted); XSS corpus tests. Evidence is data (T14 wrapper). Do not log message content, evidence or image data; log ids, counts, latency. Idempotency prevents duplicate rows on client retry. Bounded retries and timeouts on the provider (single layer). Startup reconciliation prevents messages stuck in `streaming`.

## Acceptance criteria
1. Given a KB with a chat-selected variant, when `POST /conversations` is called, then 201 with the variant pinned; with no selection, 409 `no_chat_variant` and the UI shows an empty state linking to variants.
2. Given a conversation, when the user sends a message, then the stream emits `message.created`, `retrieval`, one or more `delta`, `citations`, `final` in that order with increasing ids, the answer text equals the concatenated deltas, and the persisted message, retrieval run (`message_id` set), usage, latency and snapshot exist.
3. Given the same `idempotency_key` and body is POSTed twice, then exactly one user and one assistant message exist and the second response replays the stored events without a new model call; a different body with the same key returns 409.
4. Given the client aborts mid-stream, when the UI reconnects via the events endpoint with `Last-Event-ID`, then the missing events replay, the final answer matches the server-stored message, and no second user message exists.
5. Given the API process is restarted during generation, then at startup the message becomes `interrupted` with partial content, and the UI offers Retry which creates a new assistant message for the same user message.
6. Given an answer citing `[S1]` and `[S9]` where only S1 was supplied, then one citation row exists for S1 with `reference_status: "valid"`, `support_status: "unverified"`, page, section and bbox; S9 is in `citation_warnings` and rendered non-clickable and labelled invalid.
7. Given retrieval selects no sources, then no model request is made, the stored message is the fixed abstention text with `abstained: true`, and usage is unavailable (not 0).
8. Given pricing is configured, then `cost.amount` equals tokens times the configured prices; without pricing `cost.amount` is null and the UI says "unavailable"; token usage comes from provider `usage_metadata`, embedding tokens are labelled estimated.
9. Given conversations of KB A and KB B, then listing, reading or posting to a conversation never returns the other KB's messages or evidence, and a body containing `knowledge_base_id` or `index_variant_id` is rejected.
10. Given rename, delete, list, load history, then each behaves per the contract (PATCH of the variant 422, DELETE 204 and its messages, citations and retrieval runs are gone, list ordered by `updated_at` desc).
11. Given the answer prompt version A then B on consecutive messages, then each message's generation snapshot records its own version id and hash, and editing a prompt afterwards does not alter stored snapshots.
12. UI: the conversation sidebar supports new, rename, delete with confirmation; the chat renders Markdown tables, KaTeX equations and citation chips; source cards list filename, section, page and distance; the retrieval inspector shows original and rewritten query, candidates with distance and metric, selected context, budgets, prompt and config versions, model, usage, latency, cost or unavailable.
13. Given a click on a citation chip or source card, then the PDF viewer opens at the cited page with a bounding box overlay at the stored fractions, `?source=S1` is in the URL and survives reload; a deleted source shows "source deleted" instead of a broken viewer.
14. Given malicious answer text (`<img src=x onerror=...>`, `[x](javascript:...)`, `\href`, `\htmlClass`), then no script executes, links are neutralized and valid math still renders.
15. Given 1440/1024/390 px, then layouts are three panes, inspector drawer/tabs, and stacked, with no page-level horizontal overflow; the composer is disabled while streaming and the streaming status is announced to screen readers.
16. Given no `OPENAI_API_KEY`, then live chat checks are Blocked (D11) while fake-provider tests pass; a missing key at runtime yields an `error` event `openai_not_configured` and a failed message with Retry.

## Testing requirements
- Unit: citation parser and validator (valid, unknown, adjacent, malformed markers, guards spec "reject unknown IDs"); idempotency key and request-hash logic; delta coalescing and event sequencing; cost calculation null-without-pricing; reasoning-block filter.
- Integration (file-backed SQLite, real Chroma through `langchain_chroma.Chroma` (D22), fake provider): full POST flow persists messages, events, retrieval run, citations; duplicate POST replay; resume with `Last-Event-ID`; startup reconciliation of `streaming` messages; cross-KB isolation; conversation delete cascade; busy 409; zero-evidence abstention makes no model call.
- API: status codes and shapes for conversations and messages, 422 on forbidden fields and wrong prompt purpose.
- Frontend unit (Vitest): sanitize/KaTeX XSS corpus, citation marker plugin, partial-stream rendering of unterminated math.
- Frontend E2E (Playwright `frontend/e2e/citation-opening.spec.ts`, fake provider): create conversation, ask a question, see streamed answer with chips, click S1 and assert PDF page plus overlay box, click the invalid chip and assert it is inert, abort the stream via `page.route` and assert recovery and no duplicate message via API count, reload and assert state, run at three viewports.
- Failure recovery: provider error mid-stream then Retry completes.
- `live` (opt-in): real answer for "What is the scaled dot-product attention equation?" cites a source whose page contains the equation.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Streaming through the Compose stack verified (first delta arrives before stream end) and documented.
- Screenshots (chat, citation opened, inspector) at three viewports stored for T20.
- `docs/limitations.md` states that claim support is unverified in chat and single-process generation tasks are lost on API restart (recovered as interrupted).

## Verification steps
```bash
cd backend && uv run pytest tests/unit -k "citation or chat or idempotency" -q
cd backend && uv run pytest tests/integration -k "conversation or message or stream" -q
cd backend && uv run pytest -m live -k chat -q   # needs OPENAI_API_KEY, else report Blocked
cd frontend && npx vitest run && npx tsc --noEmit && npm run lint && npx playwright test e2e/citation-opening.spec.ts
API=http://localhost:8000/api/v1
CONV=$(curl -s -X POST "$API/knowledge-bases/$KB/conversations" -H 'content-type: application/json' -d '{"title":"Attention"}' | jq -r .id)
KEY=$(uuidgen)
curl -sN -X POST "$API/conversations/$CONV/messages" -H 'content-type: application/json' -d "{\"content\":\"What is the scaled dot-product attention equation?\",\"idempotency_key\":\"$KEY\"}"   # events in order, ends with final
curl -sN -X POST "$API/conversations/$CONV/messages" -H 'content-type: application/json' -d "{\"content\":\"What is the scaled dot-product attention equation?\",\"idempotency_key\":\"$KEY\"}" | grep -c '^event: delta'   # replay, no new rows
curl -s "$API/conversations/$CONV/messages" | jq '{n:(.items|length), last: .items[-1] | {status, usage, cost, citations: [.citations[] | {source_id,primary_page,reference_status,support_status}], retrieval_run_id}}'   # n == 2
curl -s -X PATCH "$API/conversations/$CONV" -H 'content-type: application/json' -d '{"index_variant_id":"x"}' -o /dev/null -w '%{http_code}\n'   # 422
curl -s -X DELETE "$API/conversations/$CONV" -o /dev/null -w '%{http_code}\n'   # 204
```
UI: open Chat Playground, create a conversation, ask "Explain multi-head attention using Figure 2", watch the answer stream; click a citation chip and confirm the PDF opens on that page with a box; open the retrieval inspector and read query, candidates with distance, budgets, prompt versions, usage and latency; kill the network mid-answer (DevTools offline, then online) and confirm the answer completes without a duplicate question; create a second conversation and confirm histories are separate.
