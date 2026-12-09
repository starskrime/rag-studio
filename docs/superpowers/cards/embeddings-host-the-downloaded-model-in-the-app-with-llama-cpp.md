# Scratchpad: Embeddings: host the downloaded model in the app with llama.cpp

## Card line

- **Embeddings: host the downloaded model in the app with llama.cpp** (asked 2026-12-08) — user: "we can provide 2 solution:  host embedding here using llamacpp [...] like directly downloading from Hugging Face in an app and serve it from there". Size: project. Phase: qa. Spec: `docs/superpowers/specs/2026-12-09-llama-cpp-host-design.md`. Plan: `docs/superpowers/plans/2026-12-09-llama-cpp-host.md`. Branch: `feat/embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp`. Scratchpad: `docs/superpowers/scratchpads/embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp.md`. After: ingestion-choose-the-embedding-model-from-a-drop-down-openai-own-server-in-app-model.
  Prompt: Host the embedding model the user downloads from Hugging Face inside the app with llama.cpp and serve it from there; done when a model downloaded in the app is served by llama.cpp and the app embeds with it.
  Accept: (my call) A GGUF embedding model downloaded from the Local models page (preview picks Q8_0/F16/smallest, size and license checks, architecture allowlist) appears in the drop-down and is served by the compose `embeddings` service running llama.cpp server, with no manual command; An ingestion run on that model indexes and a chat retrieves with it, tested end to end on the stack (integration test against a real llama-server plus a Playwright run); A legacy safetensors `hf:` model shows "needs GGUF re-download" instead of failing at run time, and docs/decisions.md, docs/limitations.md record the TEI to llama.cpp switch

## Card

Embeddings: host the downloaded model in the app with llama.cpp. User words (verbatim, they win): "we can provide 2 solution:  host embedding here using llamacpp [...] like directly downloading from Hugging Face in an app and serve it from there".
Context: same message as v0.38.0 (connect an OpenAI-compatible server) and v0.39.0 (ingestion embedding drop-down). Today the in-app host is HF TEI (v0.34.0-v0.36.0, compose profile local-embeddings). User: "be smart and drive the process and i need ro make this done"; earlier: "use economic", "do it small chunks".
Prompt: Host the embedding model the user downloads from Hugging Face inside the app with llama.cpp and serve it from there; done when a model downloaded in the app is served by llama.cpp and the app embeds with it.

## Steps

size, spike, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

- Spike S15 (docs/spike.md): bge-small q8_0 384 dims, cosine vs native 1.0, 50.4 docs/s, RSS ~92 MiB peak; router mode confirmed; new dir needs restart; over-context = HTTP 500.
- Size project, Accept in backlog.md; spec docs/superpowers/specs/2026-12-09-llama-cpp-host-design.md; plan docs/superpowers/plans/2026-12-09-llama-cpp-host.md (4 tasks); committed on the branch (e26f76d).

- Task 1: preview/download one GGUF (commit 19e0628; 33 passed in test_local_models, 588 unit passed, ruff clean). Open check: hub 2.5.0 model_info(files_metadata=True) returns ModelInfo.gguf (architecture, context_length) by default; expand cannot combine with files_metadata; arch allowlist runs at preview. No slow download test exists; tiny repo for QA: CompendiumLabs/bge-small-en-v1.5-gguf. dimensions=0 until task 3 reads n_embd. Host uv: use ~/.local/bin/uv (arm64), /usr/local/bin/uv is x86_64.
- Task 2: compose llama.cpp router + in-container restart loop, TEI removed from compose/.env.example (commit acac935). Verified on worktree stack 8100/3200: bge-small downloaded via app API, router listed `CompendiumLabs--bge-small-en-v1.5-gguf@d32f8c0`, /v1/embeddings 384 dims from worker; second model (all-MiniLM Q8_0) restarted the loop, both listed and embed 384, old child gone, healthy; S15 addendum in docs/spike.md. Stack left up (both models in the worktree hf_models volume).

- Task 3: llama.cpp router client (commit 4f648b2): model = router id, reachability/model list via /v1/models, dims = n_embd and max tokens = n_ctx_train read at download (via a /tokenize load), token counting via /tokenize, TEI code and RunModelDialog removed, tokenizers dep dropped; 589 unit passed, ruff clean, frontend lint+typecheck pass. QA on worktree stack 8100: deleted + re-downloaded both models -> bge-small and MiniLM ready with dimensions 384 / max_input_tokens 512; /embeddings/runtime reachable with both catalog ids; embedding_model(hf:...).embed_query in the worker -> 384 dims, norm 1.0 for both; count_tokens('hello world') = 4. Stack left up.

- Task 4 (commit c7b7685): needs_gguf() flags legacy safetensors rows (API needs_gguf, Embeddings alert, drop-down reason), slow download test on CompendiumLabs/bge-small-en-v1.5-gguf (1 passed), GGUF copy + e2e specs, README/limitations/decisions; 591 unit passed, ruff clean, frontend lint+typecheck pass. E2E on worktree stack 8100: KB 8dd9a137, doc c590a5ef (tiny.txt), ingest run 3f2ce9de completed (snapshot a19f04cd), variant f6142b99 hf:CompendiumLabs/bge-small-en-v1.5-gguf@d32f8c0 384 dims cosine, 1 record, cost 0; raw search 'Who approved the proposal?' rank 1 chunk dd9f905d distance 0.462. Chat: one call, conversation 4e0753df, assistant failed openai_not_configured -> Blocked (no OPENAI_API_KEY on the worktree stack). Stack left up.

- Review (commit 24375d5): one Important finding F1 (prepare_documents tokenized before the local router check) fixed test-first, local_problem check now in prepare's hf: branch; 12 passed in test_prepare_embed_stages (integration, worker), ruff clean. Rest OK: compose restart loop, no dead TEI code, key never logged, needs_gguf notice, docstrings. QA chat on worktree stack 8100 (OPENAI_API_KEY set in worktree .env, not printed): conversation 4e0753df, variant f6142b99 hf:CompendiumLabs/bge-small-en-v1.5-gguf@d32f8c0, 'Who approved the proposal?' -> completed 'The committee approved the proposal. [S1]', citation chunk dd9f905d-8ca3-5f04-a47e-9e6427a58f29. Stack left up.

- Final review + QA (commit 01314b8): F2 fixed test-first (compose profile dropped, router starts with the stack, not-running message `docker compose up -d embeddings`, docs/decisions entry). 591 unit passed, ruff clean, frontend lint+typecheck rc=0. Playwright on worktree stack 8100/3200 (keyless api/worker, APP_ENV=test RAG_TEST_STAGES=true): embeddings.spec 1 passed, run-embedding-model.spec 1 passed (run alone after re-downloading bge-small via API: embeddings.spec deletes its model at the end). Stack cleanup before green: purged QA variant f6142b99 (held model 692a0da4, 409 model_in_use), deleted leftover MiniLM 0589767c. Stack left up with bge-small e8448bef ready.

## Decisions

- llama.cpp server-b13043 router mode (`--models-dir /data --embeddings`) replaces TEI in the compose `embeddings` service; sh watch-and-restart entrypoint (no docker socket).
- Download one .gguf via hf_hub_download into hf_models/<repo--name>@<sha7>/; router id = dir name; catalog id hf:{repo}@{sha7} unchanged.
- GGUF pick Q8_0 > F16 > smallest; size, license, architecture allowlists stay (arch from GGUF metadata; verify hub 2.5.0 ModelInfo.gguf in task 1).
- /tokenize replaces tokenizer.json; dims = n_embd, max tokens = n_ctx_train.
- Legacy safetensors hf: models shown as "needs GGUF re-download".
- my call: monkeypatch local_models.httpx.get/post in unit tests — why: module-level httpx, as existing tests do.
- my call: delete RunModelDialog / "Set as running model" — why: the router serves every downloaded model.
- my call: download waits up to 60 s for the router to list the model, then reads n_embd/n_ctx_train via a /tokenize load — why: dims must be real before ready; meta is None until loaded.
- my call: token counting via one /tokenize call per chunk, tokenizers dep dropped — why: the router's tokenizer is the truth; GGUF has no tokenizer.json.
- my call: integration tests stub count_tokens with a whitespace count — why: no router in the fixture.
- my call: stack e2e derives the router id from the catalog id — why: runtime returns catalog_ids only.

## Open findings

- Resolved in 01314b8: Final review F2 (Important, Accept 1 "with no manual command"; user "serve it from there"): compose.yaml:147-152 keeps `profiles: [local-embeddings]`, so ./start.sh never starts the llama.cpp router and a downloaded model stays "not served" until a manual `docker compose --profile local-embeddings up -d embeddings` (backend/app/local_models.py:96-99, docs/limitations.md, README, .env.example say so). The profile's reason (TEI image, ~0.6 GiB RAM, decisions.md:336) no longer holds: S15 measured ~92 MiB peak. Smallest fix: drop the profile (service starts with the stack), reword the not-running message, comments and docs, decisions entry supersedes the profile note; unit test asserting the message first.
- Final review rest OK: security (no Docker socket, hf_models mounted :ro, key never logged or snapshotted), no guard/test removed while its rule holds (TEI tests replaced by router ones), nothing added beyond the card, legacy needs-GGUF path, decisions/limitations record the switch.
- my call: skipped invoking superpowers:requesting-code-review — why: brief allows one role skill once (final-reviewer), Agent tools off.
- Resolved in 24375d5: Review F1 (Important, Accept 3): backend/app/ingestion/index.py:100-110 prepare_documents_stage calls count_tokens (raise_for_status) before any local_problem check, so a down router or legacy safetensors row fails ingestion at prepare with a raw httpx error, not the actionable needs-GGUF / not-running message (embed_stage:321 check never reached). Fix: local_problem check in prepare's hf: branch; test at prepare.
- graphify graph is stale (still names tei_model_id); refresh with `graphify update .` after merge.

## Tests



## External state



## Notes



## Evidence

- Tests: `cd backend && uv run pytest -q; cd frontend && npm run lint && npm run typecheck; API_PORT=8100 WEB_PORT=3200 npx playwright test e2e/stack/embeddings.spec.ts --project=stack --no-deps; ... e2e/stack/run-embedding-model.spec.ts --project=stack-runs --no-deps` -> 591 unit passed; lint+typecheck rc=0; embeddings.spec 1 passed; run-embedding-model.spec 1 passed (worktree stack 8100, keyless, test stages) (on 01314b8)
- Diff: 38 files changed, 622 insertions(+), 527 deletions(-)
- Commits: 01314b8 fix(embeddings): start the llama.cpp router with the stack (final review F2); 24375d5 fix(embeddings): check the local router before prepare tokenizes; 84858d2 feat(embeddings): flag legacy safetensors models, GGUF copy, docs and e2e; 7c99595 feat(embeddings): llama.cpp router client (router id, /v1/models, /tokenize); f3083e7 feat(compose): llama.cpp router replaces TEI in the embeddings service; b974d77 feat(embeddings): preview and download one GGUF file per model (task 1); fe62857 docs: S15 llama.cpp spike, spec and plan for the llama.cpp embeddings host
- Open findings: - Final review F2 (Important, Accept 1 "with no manual command"; user "serve it from there"): compose.yaml:147-152 keeps `profiles: [local-embeddings]`, so ./start.sh never starts the llama.cpp router and a downloaded model stays "not served" until a manual `docker compose --profile local-embeddings up -d embeddings` (backend/app/local_models.py:96-99, docs/limitations.md, README, .env.example say so). The profile's reason (TEI image, ~0.6 GiB RAM, decisions.md:336) no longer holds: S15 measured ~92 MiB peak. Smallest fix: drop the profile (service starts with the stack), reword the not-running message, comments and docs, decisions entry supersedes the profile note; unit test asserting the message first. - Final review rest OK: security (no Docker socket, hf_models mounted :ro, key never logged or snapshotted), no guard/test removed while its rule holds (TEI tests replaced by router ones), nothing added beyond the card, legacy needs-GGUF path, decisions/limitations record the switch. - my call: skipped invoking superpowers:requesting-code-review — why: brief allows one role skill once (final-reviewer), Agent tools off. - Resolved in 24375d5: Review F1 (Important, Accept 3): backend/app/ingestion/index.py:100-110 prepare_documents_stage calls count_tokens (raise_for_status) before any local_problem check, so a down router or legacy safetensors row fails ingestion at prepare with a raw httpx error, not the actionable needs-GGUF / not-running message (embed_stage:321 check never reached). Fix: local_problem check in prepare's hf: branch; test at prepare. - graphify graph is stale (still names tei_model_id); refresh with `graphify update .` after merge.
- Note: branch not rebased on main
- [x] A GGUF downloaded from the Local models page appears in the drop-down and is served by the compose llama.cpp embeddings service with no manual command — 01314b8 drops the compose profile so the router starts with the stack; download via app API -> router lists CompendiumLabs--bge-small-en-v1.5-gguf@d32f8c0, 384 dims; embeddings.spec (add, preview, download to ready, delete) and run-embedding-model.spec (in-app model in drop-down, frozen in snapshot, Rerun) pass
- [x] An ingestion run on that model indexes and a chat retrieves with it, tested end to end — test_download_one_gguf (slow, real download) passed; ingest run 3f2ce9de -> variant f6142b99 hf:CompendiumLabs/bge-small-en-v1.5-gguf@d32f8c0 1 record; search rank 1 chunk dd9f905d; chat conversation 4e0753df 'The committee approved the proposal. [S1]' cites dd9f905d; run-embedding-model.spec ingests on the router model
- [x] A legacy safetensors hf: model shows needs GGUF re-download; decisions.md and limitations.md record the TEI to llama.cpp switch — needs_gguf() in API, Embeddings alert and drop-down reason (c7b7685, unit tests); docs/decisions.md and docs/limitations.md entries for the llama.cpp router and dropped profile

## Retro

- Slowed us: QA e2e failures were stack state, not code (QA variant held the model with 409, leftover model, worktree .env key); the TEI-era compose profile survived step reviews until final review F2.
- Fix waves: 0
- Open findings at ship: - Resolved in 01314b8: Final review F2 (Important, Accept 1 "with no manual command"; user "serve it from there"): compose.yaml:147-152 keeps `profiles: [local-embeddings]`, so ./start.sh never starts the llama.cpp router and a downloaded model stays "not served" until a manual `docker compose --profile local-embeddings up -d embeddings` (backend/app/local_models.py:96-99, docs/limitations.md, README, .env.example say so). The profile's reason (TEI image, ~0.6 GiB RAM, decisions.md:336) no longer holds: S15 measured ~92 MiB peak. Smallest fix: drop the profile (service starts with the stack), reword the not-running message, comments and docs, decisions entry supersedes the profile note; unit test asserting the message first. - Final review rest OK: security (no Docker socket, hf_models mounted :ro, key never logged or snapshotted), no guard/test removed while its rule holds (TEI tests replaced by router ones), nothing added beyond the card, legacy needs-GGUF path, decisions/limitations record the switch. - my call: skipped invoking superpowers:requesting-code-review — why: brief allows one role skill once (final-reviewer), Agent tools off. - Resolved in 24375d5: Review F1 (Important, Accept 3): backend/app/ingestion/index.py:100-110 prepare_documents_stage calls count_tokens (raise_for_status) before any local_problem check, so a down router or legacy safetensors row fails ingestion at prepare with a raw httpx error, not the actionable needs-GGUF / not-running message (embed_stage:321 check never reached). Fix: local_problem check in prepare's hf: branch; test at prepare. - graphify graph is stale (still names tei_model_id); refresh with `graphify update .` after merge.
Lesson candidate: Stack e2e QA: seed one local model via the API first and run api/worker keyless (APP_ENV=test RAG_TEST_STAGES=true) before embeddings specs.

## Release

Embeddings: the app hosts downloaded models with llama.cpp. Download a GGUF embedding model from Hugging Face on the Local models page; the compose `embeddings` service (llama.cpp router, starts with the stack) serves it with no manual command and it appears in the ingestion Embedding model drop-down. Replaces HF TEI and its `local-embeddings` profile. Older safetensors downloads show "needs GGUF re-download". Dimensions and max tokens come from the GGUF (n_embd, n_ctx_train); token counting uses the router's /tokenize.
