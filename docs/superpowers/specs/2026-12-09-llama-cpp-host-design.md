# llama.cpp host for downloaded embedding models: design

Card: embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp. Evidence: docs/spike.md S15 (real runs, server-b13043).

## Goal
A GGUF embedding model downloaded from the Local models page is served by llama.cpp inside the stack, with no manual command, and ingestion and chat embed with it.

## Decision
- The compose `embeddings` service switches from TEI to the llama.cpp server image (pinned tag b13043), router mode: `llama-server --models-dir /data --embeddings`. Router ids are the directory names one level under /data (S15: router confirmed).
- A new directory is only discovered at start (S15: `/models/load` returns 404), so the service entrypoint is a small sh loop: start llama-server, poll `ls /data` every few seconds, restart on a change. No docker socket in the worker.
- Downloads switch from `snapshot_download` (safetensors) to `hf_hub_download` of one `.gguf` file into `hf_models/<repo--name>@<sha7>/`. The catalog id stays `hf:{repo_id}@{sha7}`; its router id is the directory name.
- GGUF pick in preview: Q8_0, else F16, else the smallest .gguf. Size limits, the license allowlist and the architecture allowlist stay; the architecture comes from the GGUF metadata (`general.architecture`, verified against the pinned huggingface_hub in task 1, else read from the file header after download).
- Dimensions come from `/v1/models` `meta.n_embd`, max tokens from `meta.n_ctx_train`; `/tokenize` replaces tokenizer.json for token counts. Over-context input returns HTTP 500 with no truncation (S15), so chunk limits must stay under n_ctx_train.
- Legacy safetensors `hf:` downloads are kept on disk but shown as "needs GGUF re-download" and cannot be selected, instead of failing at run time.

## Out of scope
GPU builds, Metal, rerankers, GGUF chat models, quantizing safetensors in the app.

## Risks
- The restart loop drops in-flight requests during a restart; the embedding client already retries (max_retries).
- Pooling comes from GGUF metadata; a model with wrong metadata embeds badly. S15 showed cosine 1.0 against the native route for bge-small.

## Accept (backlog.md, my call)
1. A GGUF model downloaded on the Local models page appears in the drop-down and is served by the compose `embeddings` service running llama.cpp, no manual command.
2. An ingestion run on it indexes and a chat retrieves with it, tested end to end (integration test on a real llama-server plus a Playwright run).
3. A legacy safetensors `hf:` model shows "needs GGUF re-download"; docs/decisions.md and docs/limitations.md record the TEI to llama.cpp switch.
