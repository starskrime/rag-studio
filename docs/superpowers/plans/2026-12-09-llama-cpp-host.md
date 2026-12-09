# llama.cpp host: plan

Spec: docs/superpowers/specs/2026-12-09-llama-cpp-host-design.md. Branch: feat/embeddings-host-the-downloaded-model-in-the-app-with-llama-cpp.

## Task 1: preview and download switch to GGUF
- backend/app/local_models.py: `preview` lists the repo's .gguf files, picks Q8_0 > F16 > smallest, reads `general.architecture` (verify `model_info(..., expand=["gguf"])` on the pinned huggingface_hub 2.5.0; fall back to the GGUF header after download) against ARCHITECTURES; license and size checks stay.
- `download_model` uses `hf_hub_download` for the one file into `hf_models/<repo--name>@<sha7>/`; `model_dir` and `tei_model_id` become one `router_id`.
- Unit tests (no network, mocked HfApi): pick order, no-GGUF refusal, architecture refusal, target directory name.

## Task 2: compose `embeddings` service on llama.cpp
- compose.yaml: image `ghcr.io/ggml-org/llama.cpp:server-b13043`, entrypoint is an inline sh loop (start `llama-server --models-dir /data --embeddings --host 0.0.0.0 --port 80`, poll `ls /data`, restart on change); healthcheck on `/health`; volume `hf_models:/data:ro` unchanged.
- `tei_problem` and `runtime()` (backend/app/api/local_models.py L116) report llama.cpp state from `/v1/models`; drop the manual compose command text.
- Integration test (marker integration): a tiny GGUF fixture is not committable, so the test runs against the compose service with a downloaded model and skips when none is present.

## Task 3: client and token counting
- backend/app/ai.py `embedding_model`: the `hf:` branch passes `model=<router id>`.
- backend/app/ingestion/index.py L104-110: token counts from `POST /tokenize` instead of tokenizer.json; dimensions and max tokens from `/v1/models` meta (pipeline_config.py L386, L557; retrieval/search.py L172-176 use the same).
- Unit tests with httpx MockTransport for `/tokenize` and `/v1/models`.

## Task 4: legacy models, docs, end to end
- Catalog marks safetensors-only `hf:` rows as "needs GGUF re-download" (API field + disabled drop-down option with the reason).
- docs/decisions.md (TEI to llama.cpp, why), docs/limitations.md (restart loop, over-context 500, CPU only).
- QA: `API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`, download bge-small GGUF in the UI, ingest the sample paper, chat; Playwright spec in frontend/e2e/.
