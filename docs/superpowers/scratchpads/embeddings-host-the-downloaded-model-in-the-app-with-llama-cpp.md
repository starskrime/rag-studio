# Scratchpad: Embeddings: host the downloaded model in the app with llama.cpp

## Card
Embeddings: host the downloaded model in the app with llama.cpp. User words (verbatim, they win): "we can provide 2 solution:  host embedding here using llamacpp [...] like directly downloading from Hugging Face in an app and serve it from there".
Context: same message as v0.38.0 (connect an OpenAI-compatible server) and v0.39.0 (ingestion embedding drop-down). Today the in-app host is HF TEI (v0.34.0-v0.36.0, compose profile local-embeddings). User: "be smart and drive the process and i need ro make this done"; earlier: "use economic", "do it small chunks".
Prompt: Host the embedding model the user downloads from Hugging Face inside the app with llama.cpp and serve it from there; done when a model downloaded in the app is served by llama.cpp and the app embeds with it.

## Branch
feat/embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp

## Worktree
.claude/worktrees/embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp

## Head
acac935

## Step
build

## Steps
size, spike, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done
- Spike S15 (docs/spike.md): bge-small q8_0 384 dims, cosine vs native 1.0, 50.4 docs/s, RSS ~92 MiB peak; router mode confirmed; new dir needs restart; over-context = HTTP 500.
- Size project, Accept in backlog.md; spec docs/superpowers/specs/2026-12-09-llama-cpp-host-design.md; plan docs/superpowers/plans/2026-12-09-llama-cpp-host.md (4 tasks); committed on the branch (e26f76d).

- Task 1: preview/download one GGUF (commit 19e0628; 33 passed in test_local_models, 588 unit passed, ruff clean). Open check: hub 2.5.0 model_info(files_metadata=True) returns ModelInfo.gguf (architecture, context_length) by default; expand cannot combine with files_metadata; arch allowlist runs at preview. No slow download test exists; tiny repo for QA: CompendiumLabs/bge-small-en-v1.5-gguf. dimensions=0 until task 3 reads n_embd. Host uv: use ~/.local/bin/uv (arm64), /usr/local/bin/uv is x86_64.
- Task 2: compose llama.cpp router + in-container restart loop, TEI removed from compose/.env.example (commit acac935). Verified on worktree stack 8100/3200: bge-small downloaded via app API, router listed `CompendiumLabs--bge-small-en-v1.5-gguf@d32f8c0`, /v1/embeddings 384 dims from worker; second model (all-MiniLM Q8_0) restarted the loop, both listed and embed 384, old child gone, healthy; S15 addendum in docs/spike.md. Stack left up (both models in the worktree hf_models volume).

## In flight

## Next action
Build task 3 (client: router id + /tokenize + runtime endpoint). TEI references left in app code:
- backend/app/ai.py ~L177/L197: hf: branch comment "TEI serves..." and model = router id (folder name <org>--<name>@<sha7>).
- backend/app/local_models.py L71-91: tei_model_id() reads /info (llama.cpp has none: use /v1/models); tei_problem() prints the LOCAL_EMBEDDINGS_MODEL=... compose command (now: profile up only).
- backend/app/pipeline_config.py L395 "runtime": "tei".
- backend/app/ingestion/index.py L106 (tokenizer.json -> /tokenize), L307, L324.
- backend/app/retrieval/search.py L175.
- backend/app/api/local_models.py L115-117 runtime(); backend/app/api/settings.py L46 local_embeddings reachable/model_id.
- backend/app/config.py L44 LOCAL_EMBEDDINGS_URL stays http://embeddings:80.
- dims = n_embd / max tokens = n_ctx_train from /v1/models meta (task 1 left dimensions=0).

## Decisions
- llama.cpp server-b13043 router mode (`--models-dir /data --embeddings`) replaces TEI in the compose `embeddings` service; sh watch-and-restart entrypoint (no docker socket).
- Download one .gguf via hf_hub_download into hf_models/<repo--name>@<sha7>/; router id = dir name; catalog id hf:{repo}@{sha7} unchanged.
- GGUF pick Q8_0 > F16 > smallest; size, license, architecture allowlists stay (arch from GGUF metadata; verify hub 2.5.0 ModelInfo.gguf in task 1).
- /tokenize replaces tokenizer.json; dims = n_embd, max tokens = n_ctx_train.
- Legacy safetensors hf: models shown as "needs GGUF re-download".

## Open findings

## Tests

## External state

## Notes

## Release

## Ledger
