# Scratchpad: T15 Chat Playground, multimodal generation and citations

## Card line

- ~~**T15 Chat Playground, multimodal generation and citations**~~ (asked 2026-11-29) — user: "Implement multiple persistent conversations, streaming chat, knowledge base and index selection, and configurable answer generation. Use selected prompt versions and original source evidence to generate answers. Implement clickable citations referencing verified document pages, sections, and source elements. Support Markdown, mathematical equations, tables, and relevant visual evidence. Implement retrieval debugging, including retrieved candidates, similarity scores, selected context, prompt version, model, latency, and token usage. Persist a complete execution snapshot for each generated answer.". Size: project. Phase: qa. Branch: `feat/t15-chat-playground-multimodal-generation-and-citations`. Scratchpad: `docs/superpowers/scratchpads/t15-chat-playground-multimodal-generation-and-citations.md`. Spec: `docs/superpowers/specs/2026-12-01-t15-chat-playground-design.md`. Plan: `docs/superpowers/plans/2026-12-01-t15-chat-playground.md`. Ticket: `docs/tickets/T15-chat-playground-citations.md`. Depends on: T14, T12.
  Accept: Chat streams answers over SSE from original evidence with the chosen prompt version and persists conversations, messages, citations and a generation snapshot per answer; Unknown citation IDs are rejected and valid chips open the PDF at the cited page with a box, and Markdown, tables and KaTeX render sanitized; The retrieval inspector shows candidates with distance, selected context, prompt version, model, latency, token usage and cost or unavailable

## Card

user: "Implement multiple persistent conversations, streaming chat, knowledge base and index selection, and configurable answer generation. Use selected prompt versions and original source evidence to generate answers. Implement clickable citations referencing verified document pages, sections, and source elements. Support Markdown, mathematical equations, tables, and relevant visual evidence. Implement retrieval debugging, including retrieved candidates, similarity scores, selected context, prompt version, model, latency, and token usage. Persist a complete execution snapshot for each generated answer."
Asked 2026-11-29. Size: project. Spec: docs/superpowers/specs/2026-12-01-t15-chat-playground-design.md. Plan: docs/superpowers/plans/2026-12-01-t15-chat-playground.md. Ticket: docs/tickets/T15-chat-playground-citations.md. Depends on T14 (shipped v0.16.0).

## Steps

none

## Done

- [x] Size + Accept — (card edit)
- [x] Spec + plan + drift check
- [x] Task 1 Data model, settings, fake streaming — 1dcf943
- [x] Task 2 Pure generation: citation parser, cost, generate_answer — 5e2f5e4
- [x] Task 3 Generation task, reconciliation, idempotent start — 92a1977
- [x] Task 4 Routes and the shared SSE tail — 4251fa8
- [x] Task 5 Frontend foundation: dependencies, Markdown, citations, stream state — e0c9995
- [x] Task 6 Chat Playground screen (/chat) — df3824b
- [x] Task 7 E2E, live test and docs — c9a3e14
- [x] Isolate worktree
- [x] Final whole-branch review — opus, no Critical, 1 Important
- [x] Fix round — ee8de6a (rebased 1f8e054), lead checked diff
- [x] QA tests on rebased tip — 4670491 (+ dfbcba5 live run docs)
- [ ] Ship

## Decisions

- my call: the one live run uses backend/tests/fixtures/tiny.pdf (text-only, 1 page) on the worktree stack, not the paper — why: the owner stack paper document failed (only gravity-flip doc is indexed), indexing the paper costs many summary and embedding calls; tiny.pdf needs 1 ingestion embedding + 1 query embedding + 1 answer (gpt-6-luna, max_output_tokens 4000, max_retries 0). test_chat_live.py stays for a paper run later.
- my call: Size project — why: 4 tables + migration, SSE generation tasks, citations, chat UI with Markdown/KaTeX, inspector; far beyond a few files.
- my call: Accept = 3 items (SSE+persistence+snapshot, citations+viewer+sanitized render, inspector) — why: covers the verbatim words, each under 200 chars.
- my call: POST /conversations/{id}/messages returns 202 JSON (200 on replay), stream is GET .../events via native EventSource — why: one stream path, built-in Last-Event-ID resume, no eventsource-parser dependency (research agent).
- my call: new frontend deps react-markdown 10.1.0, remark-gfm 4.0.1, remark-math 6.0.0, rehype-sanitize 6.0.0, rehype-katex 7.0.1, katex 0.16.47 — why: ticket names them, Markdown+math+tables required by the user words, katex 0.16 line required by rehype-katex.
- my call: images inside answer Markdown not rendered — why: prompt-injected image URLs could exfiltrate, visual evidence is shown as original asset thumbnails on source cards.
- my call: Plan = 1 research agent writes spec+plan, 1 sonnet implementer per plan task, 1 opus whole-branch review (risk: >300 lines, security/XSS, concurrency), 1 fix round, lead runs QA on worktree stack.

## Open findings

none. Red run root cause: chat.py run_generation start() set streaming unconditionally, a cancelled task thread could resurrect an interrupted row; fixed 77fe9a4 (conditional UPDATE WHERE status pending). No deterministic regression test for the race (my call accept, 40/40 runs green).

## Tests

4670491 QA: Playwright stack-chat(-tablet,-mobile) --workers=1 21 passed (1.1m); desktop 27 passed 8 skipped.
77fe9a4: worker integration full 528 passed, 7 skipped (318s), unit 414 passed, ruff clean.
28f800c QA: unit 414 passed, ruff clean, vitest 113 passed, lint 0 errors, typecheck ok; worker integration 1 failed 527 passed 7 skipped.
c9a3e14: Playwright stack-chat + stack-chat-tablet + stack-chat-mobile --workers=1: 21 passed (54.5s). vitest 113 passed. backend unit 414 passed (4251fa8). worker integration -k conversation|message|stream|chat|run|sse|tail: 133 passed (4251fa8).

## External state

- LIVE RUN DONE 2026-12-01 (one shot, never repeat): 3 OpenAI calls: 1 ingestion embedding (text-embedding-3-small, tiny.pdf), 1 query embedding (10 tokens est.), 1 answer gpt-6-luna 187 in / 23 out / 0 reasoning. Cost null (no pricing configured). Recorded in docs/spike.md (dfbcba5).
- Docker removed: only this worktree compose project (containers, network, volumes chroma_data and the others of project t15-chat-playground-multimodal-generation-and-citations) via docker compose down -v. Owner openrag untouched.

## Notes

- Live test written not run: backend/tests/integration/test_chat_live.py, model gpt-6-luna, max_output_tokens 4000, max_retries 0, writes examples/data/spike-results/t15-live.json before asserting. Playwright webServer rebuilds Next if nothing on :3100 (~10 min); Task 7 put a dummy http.server on 3100.
- Worktree stack with fake AI: APP_ENV=test RAG_FAKE_AI=true API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait (compose reads these env vars). Worker does not bind-mount tests/: docker compose cp new test files in, and pass -e APP_ENV=test to exec.
- Task 3: chat.py exposes message_out, launch, delete_conversation, cancel_generation, start_message -> (user, assistant, replayed) ORM rows, retry_message; on_delta async; shared locate_elements in api/elements.py used by chunk_detail; integration in worker: 42 passed (-k conversation or message or stream or chat or chunks_api).
- Task 5: remark-math 6 classes language-math + math-inline/math-display, schema extends code className. KaTeX trust false maxSize 20 maxExpand 1000. Invalid chip uses text-fg-muted (mockup #64748b fails AA, my call) and bg-raised. Task 6 must recheck KaTeX CSS/fonts bundle (Markdown not imported yet). useMessageStream invalidates [conversations] prefix.
- Task 2 contracts: usage {answer:{input_tokens,output_tokens}, rewrite:same, query_embedding:{tokens,estimated}}; message_cost -> {currency, components:{name:{model,amount}}, amount} decimal strings, amount null if any used component unpriced or no usage; generate_answer reads config.effective.retrieval.image_detail, config.effective.generation timeout/retries, models.generation.
- Research risks: FakeChatModel had only _generate (Task 1 adds _stream); integration tests need `with TestClient(app)` so the background task survives; remark-math class names unverified; element_boxes extraction from api/chunks.py:243-251 must not change T12.
- Board: user ran /kanban resume 2 (2026-12-01): T15 then T16, then the board pauses.
- PAID: the user paid for that failing call. Reproduce with a recorded/fake response (unit/integration with a stubbed transport returning the same kind of body), never by calling OpenAI again. At most one live verification call at the very end, only if nothing else can prove the fix, run once.
- Accepted lessons (paste into every brief): (1) A one-shot paid live test must create its output folder and write results before asserting, so a run is never lost or repeated. (2) Give every UI task brief the exact SVG element to match (fills, borders, marks), not just the token names.
- PAID OPENAI (user, binding): the user pays for OpenAI; keep live calls to the bare minimum. All dev/unit/integration/e2e use mocked/fake AI and fake embeddings (no key). At most ONE final live verification run with a handful of calls (embedding a few chunks with the cheapest embedding model the config allows), run once, never repeated on retries/QA reruns, never inside other subagents; every subagent brief says "no live OpenAI calls". Create any output folder BEFORE the paid run. Record real token usage/cost of those calls from the responses. A real OPENAI_API_KEY is in the main checkout .env (git-ignored): never print, log, commit or snapshot it; copy .env into the worktree only for the run, delete after.
- DOCKER DISK: Docker VM disk is limited (was 100% full in T10). Never prune or delete anything of the owner's openrag compose project (containers; volumes openrag_app_data, openrag_chroma_data, openrag_hf_cache) or other projects (stackowl). If space is needed, only this worktree's compose project (docker compose down -v from the worktree) and Total:	0B. Report exactly what was removed.
- Ship on this project: no scripts/release.sh and kanban.json release is [] (only the user sets it). board.py ship merges + writes CHANGELOG, then stops "half-done ... run scripts/release.sh X". Finish by hand: git tag -a vX.Y.Z, board.py archive (card still in QA), Shipped line at top of ## Shipped, commit, push main + tag, board.py cleanup, notify (done for v0.6.0-v0.10.0). Pass --tests to ship (config tests empty), e.g. "cd backend && uv run pytest -q -p no:warnings && uv run ruff check . && uv run ruff format --check . && cd ../frontend && npm run lint && npm run typecheck".
- Release notes: no "Version: ..." line in ## Release. Accept items each under 200 characters, no double quotes. The scratchpads/ dir is removed by archive; recreate it before writing a new scratchpad.
- Worktree QA: own compose project (never -p openrag): API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait; worker integration via docker compose exec -T worker uv run pytest tests/integration -m integration; stack-runs needs APP_ENV=test RAG_TEST_STAGES=true; stack-partition projects need test stages OFF; Playwright runs with workers: 1. Slow paper tests in the worker via backend/spikes/compose.spikes.yaml (repo at /repo); paper via python3 examples/download_transformer_paper.py. docker compose down -v and delete the worktree .env after.
- UI layout since v0.13.0-v0.15.0: no Documents nav item (KB name opens its documents), KB selector at top left, /pipeline is a five-step stepper (Files, Partitioning, Chunking, Profile and prompts, Review and run), Configuration profiles are tabbed, run view shows per-stage running/done/waiting. New UI follows tabs/phases, not long lists.
- Accept items: no semicolons inside an item (the board splits Accept on semicolons; T14 got counted as 8).
- Prior: T14 POST /retrieval/search evidence mode (one KB + one index version, query embedded with that version's model), sources S1..Sn with original chunk text/images, distance threshold, dedupe, token/image limits that keep ranking, GET /retrieval-runs/{id}, evidence text only neutralises <evidence tags; T05 answer prompt purpose + resolve_prompt_version; T06 generation config group + snapshot; T10 ChatOpenAI with structured output and LengthFinishReasonError/ContentFilter handling (v0.15.2) — reasoning models need output limits well above 1024; T11 index variant selected for chat; T13 in-memory 429 per API process. Answer generation is a paid chat call: fake AI in all tests and dev.

## Evidence

- Tests: `worker: pytest tests/integration -m integration; host: uv run pytest -q, ruff check, ruff format --check, vitest, lint, typecheck; playwright stack-chat(-tablet,-mobile) and desktop --workers=1` -> integration 528 passed, 7 skipped; unit 414 passed; vitest 113 passed; playwright 21 passed and 27 passed 8 skipped (on f2f1aa9)
- Diff: 52 files changed, 5671 insertions(+), 93 deletions(-)
- Commits: f2f1aa9 docs/spike.md: T15 live chat run; 90fa704 T15: a cancelled generation's late start write no longer resurrects an interrupted answer; 2d703a9 T15: review fixes (no_chat_variant on empty selection, clean stream close on deleted message, seeded source elements, fail-write logging, docs); 9476e60 T15 task 7: chat e2e (3 widths), live test (not run), docs; f0f9b48 T15 task 6: Chat Playground screen (/chat); 0522dd3 T15 task 4: conversation and message routes, shared SSE tail; abc0b93 T15 task 3: chat generation task, reconciliation, idempotent start; ca33b24 T15: chat frontend foundation (sanitized Markdown, KaTeX, citation chips, stream state); +2 more
- Open findings: none. Red run root cause: chat.py run_generation start() set streaming unconditionally, a cancelled task thread could resurrect an interrupted row; fixed 77fe9a4 (conditional UPDATE WHERE status pending). No deterministic regression test for the race (my call accept, 40/40 runs green).
- [x] Chat streams answers over SSE from original evidence with the chosen prompt version and persists conversations, messages, citations and a generation snapshot per answer — test_chat_flow.py full flow (events in order, run.message_id, snapshot with prompt version id and hash) in 528 passed, plus live run dfbcba5 streamed 3 deltas before final
- [x] Unknown citation IDs are rejected and valid chips open the PDF at the cited page with a box, and Markdown, tables and KaTeX render sanitized — test_citations.py and [fake-cite-unknown] flow, citation-opening.spec.ts S1 page and overlay box and inert invalid chip at 3 widths, markdown.test.tsx XSS corpus
- [x] The retrieval inspector shows candidates with distance, selected context, prompt version, model, latency, token usage and cost or unavailable — inspector-pane.tsx, citation-opening.spec.ts inspector case at 1440, 1024 and 390, opus review verdict pass

## Retro

- Slowed us: A cancelled generation's late status write raced the interrupt and failed only in the full integration suite, which cost one QA round.
- Fix waves: 1
- Open findings at ship: none. Red run root cause: chat.py run_generation start() set streaming unconditionally, a cancelled task thread could resurrect an interrupted row; fixed 77fe9a4 (conditional UPDATE WHERE status pending). No deterministic regression test for the race (my call accept, 40/40 runs green).
Lesson candidate: Run the full integration suite once before review, since order and timing races do not show in the per-task subsets.

## Release

Chat Playground (/chat): multiple persistent conversations per knowledge base, each pinned to a chosen index variant, with streamed answers over SSE.
- Answers are generated from the original evidence (text and images) with the selected answer prompt version and generation profile; every answer stores a generation snapshot.
- Citations [S1] are checked against the sources actually supplied: unknown IDs are rejected and shown as invalid, valid chips open the PDF at the cited page with element boxes.
- Sanitized Markdown with tables and KaTeX math; retrieval inspector with candidates and distance, selected context, prompt and config versions, model, latency, token usage and cost or unavailable.
- Idempotent sends, resume with Last-Event-ID, retry of failed or interrupted answers, startup recovery of interrupted streams.
- New migration 0012 (conversations, messages, message_events, citations). New frontend dependencies: react-markdown, remark-gfm, remark-math, rehype-sanitize, rehype-katex, katex.
