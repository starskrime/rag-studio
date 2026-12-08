# Plan: Embeddings menu with local Hugging Face embedding models

Status: plan only, no code. Written 2026-12-06 against `main` at f1198d6.
Notation: `file:line` points at `main`; **[guess]** marks a claim not yet verified against the pinned library or a real run. Every guess becomes a check in the slice that depends on it (section 5).

## 0. What the user asked for

A new **Embeddings** menu where the user configures local embedding models: download a model from Hugging Face, start it, and then use it in the pipeline, knowledge bases and chat next to OpenAI.

## 1. How the platform embeds today (facts the plan builds on)

| Fact | Where |
|---|---|
| One function builds every embedder: `FakeEmbeddings` in tests, otherwise `OpenAIEmbeddings` | `backend/app/ai.py:160`, `backend/app/ai.py:166-176` |
| The embedding group holds `model` and `dimensions`. Both are index-defining, so a change creates a new index variant | `backend/app/pipeline_config.py:209`, `index_variant_key` at `:479` |
| Model ids must be in a static catalog read once (`@lru_cache`), otherwise `check_config` reports `unknown_model` | `pipeline_config.py:372-373`, `:557`, `backend/app/model_catalog.json` |
| Cost estimates return None for a model without a price | `pipeline_config.py:505` |
| Snapshots record `models[role] = {id, applied_params, capabilities}` for the embedding role in ingestion and retrieval | `backend/app/snapshots.py:57-70` |
| Ingestion embeds in the **worker**. The token limit and batch cap are OpenAI numbers, counted with tiktoken | `backend/app/ingestion/index.py:44-45`, `:217`, `:249-253`, `:302` |
| A missing OpenAI key fails the embed stage with `openai_not_configured` | `ingestion/index.py:261` |
| Each variant gets its own Chroma collection `idx_{variant.id}` (isolation per model and dimension) | `ingestion/index.py:579` |
| Queries are embedded in the **API process** (`embed_query`), called from chat, the retrieval API and experiments | `backend/app/retrieval/search.py:162-175`; callers `backend/app/chat.py:356`, `backend/app/api/retrieval.py:104`, `backend/app/experiments/run.py:377` |
| The worker image has torch, transformers and huggingface-hub (pdf group). The api image does not | `backend/Dockerfile`, `backend/pyproject.toml`, `uv.lock` (huggingface-hub 2.5.0, torch 2.15.0, transformers 5.24.1) |
| The worker already has a Hugging Face cache volume and runs Celery with concurrency 2 and a 1.5 GB per-child memory cap | `compose.yaml:99-106`, `:142` |
| Credential status is reported without exposing secrets; the OpenAI key is a `SecretStr` | `backend/app/api/settings.py:21`, `backend/app/config.py:16` |

**Consequence:** a local model must be reachable from **both** the api (queries) and the worker (ingestion), and the same weights must produce both vectors. Loading the model in the worker alone cannot serve chat queries.

## 2. Hosting and inference options

### Option A: sentence-transformers inside the processes
- Load `SentenceTransformer(repo, revision=...)` in the worker and in the api.
- Against: it adds torch to the api image (about 1 GB or more **[guess]**) and loads the model in every Celery child (concurrency 2 means two copies, against a 1.5 GB per-child cap at `compose.yaml:100`). Load time lands on the first request. sentence-transformers is not in `uv.lock`.
- Verdict: rejected. It duplicates memory and breaks the api image boundary (AGENTS.md section 3: the pdf group is worker-only).

### Option B: Hugging Face Text Embeddings Inference (TEI) as a Compose service — **recommended**
- Image: `ghcr.io/huggingface/text-embeddings-inference:cpu-1.10` for x86_64 and `:cpu-arm64-1.10` for Apple silicon and other aarch64 hosts. Source: [TEI supported models and hardware](https://huggingface.co/docs/text-embeddings-inference/supported_models), which states "ARM64 (aarch64) is supported for both CPU-only and CUDA". GPU images need NVIDIA CUDA 12.2 or later. Slice 1 confirmed both tags are single-arch and run TEI 1.10.1; Compose picks one through `TEI_TAG` (`docs/spike.md` S14).
- Run: `--model-id <repo or /data/path>` with a volume on `/data`. The API serves `POST /embed {"inputs": ...}` and an OpenAI-compatible `POST /v1/embeddings`. Source: [TEI quick tour](https://huggingface.co/docs/text-embeddings-inference/quick_tour).
- Supported architectures (from the same page): BERT, XLM-RoBERTa, NomicBERT, JinaBERT, Mistral, GTE, Qwen2 and Qwen3, MPNet, ModernBERT and Gemma3. TEI implements these natively, so it **does not execute repository Python code**, and `trust_remote_code` does not apply.
- For: one process holds the weights; api and worker both call it over HTTP; it does dynamic batching; and it matches the existing "one stateful client" style (`ai.py:166`).
- Against: one container serves one model. Switching the running model restarts the container (section 3.4).

### Option C: Ollama as a Compose service
- `POST /api/embed {model, input, truncate, dimensions, keep_alive}`. It can hold several models and loads them on demand. Source: [Ollama embed API](https://docs.ollama.com/api/embed).
- Against: models come from the Ollama library or GGUF files, not from arbitrary Hugging Face sentence-transformers repos. That misses the user's "download from Hugging Face" point. Quantized GGUF vectors also differ from the reference weights **[guess]**.
- Verdict: a fallback only. The same HTTP seam (section 3.3) would let it be added later as a second runtime.

### Mac CPU and GPU
- Docker Desktop GPU passthrough is "only available on Windows with the WSL 2 backend" (NVIDIA): [Docker Desktop GPU support](https://docs.docker.com/desktop/features/gpu/). Containers on a Mac therefore run **CPU only**, with no Metal access.
- Native Metal would need TEI or Ollama installed on the host, outside Compose, with `LOCAL_EMBEDDINGS_URL=http://host.docker.internal:<port>`. That is an optional advanced setup, documented but not built **[guess: it works with the same client]**.
- Small models (about 100 to 600M parameters, the TEI examples `all-mpnet-base-v2` at 109M, `nomic-embed-text-v1.5` at 137M and `Qwen3-Embedding-0.6B`) are practical on CPU. Measured in slice 1 (`docs/spike.md` S14): `all-mpnet-base-v2` on this Mac's Docker CPU embeds 2.4 docs/s for ~200-word docs, with a peak RSS of 664 MiB.

### Cache and download
- Weights go into a new named volume `hf_models`, mounted read-write in the worker (the downloader) and **read-only** at `/data` in TEI.
- Download uses `huggingface_hub.snapshot_download(repo_id, revision=<commit sha>, local_dir=/hf_models/<org>--<name>/<sha>, allow_patterns=[...], token=...)` ([huggingface_hub download guide](https://huggingface.co/docs/huggingface_hub/guides/download)). It runs in a Celery task in the worker, which already has huggingface-hub 2.5.0. The docs show 2.6.0, so slice 1 re-checks the signature against 2.5.0 (slice 1: confirmed, `dry_run` exists in 2.5.0, `docs/spike.md` S14).
- `allow_patterns`: `*.safetensors`, `*.json`, `tokenizer*`, `*.txt`, `1_Pooling/*`, `modules.json`. Pickle `*.bin` and `*.pt` files are never fetched (they can run code when loaded).
- Progress: `tqdm_class` reports bytes, which the task writes to the model row (polled by the UI, the same way ingestion runs are polled).

### Memory and concurrency
- TEI flags `--max-concurrent-requests`, `--max-batch-tokens` and `--max-client-batch-size` bound the load (slice 1: names confirmed on 1.10 `--help`; there is also `--max-batch-requests`, which TEI's CPU backend forces to 4).
- A Compose `mem_limit` on the TEI service (slice 1 measured a 664 MiB peak for `all-mpnet-base-v2`, so 2g leaves room for a larger model) protects the api and worker.
- Embedding work leaves the Celery children, so `WORKER_MAX_MEMORY_KB` stays as is.
- The worker's ingestion batch size for a local model is capped by TEI's `--max-client-batch-size` (default 32, confirmed in slice 1) instead of `MAX_BATCH_SIZE=2048` (`index.py:45`).

## 3. The design

### 3.1 Data model (one new table, one migration)

`local_embedding_models`:

| Column | Meaning |
|---|---|
| `id` | primary key |
| `repo_id` | `org/name` on the Hub |
| `revision` | 40-char commit sha resolved at add time; never a branch name |
| `catalog_id` | `hf:org/name@<sha7>`, the id used in pipeline configs |
| `dimensions` | read from the model's config after download |
| `max_input_tokens` | from `sentence_bert_config.json` `max_seq_length` (fallback `config.json` `max_position_embeddings`) |
| `license` | from the model card metadata, shown before download |
| `size_bytes` | the sum of the allowed files (pre-download check) |
| `status` | `queued`, `downloading`, `ready`, `failed`, `deleting` |
| `error`, `progress_bytes`, `created_at`, `updated_at` | for the UI |

Rules:
- Writes use `BEGIN IMMEDIATE`. No transaction is held across the download (AGENTS.md section 3).
- The **revision is part of the model id**. The existing `index_variant_key` (`pipeline_config.py:479`) and `embedding_input_hash` (`index.py`, `model|dimensions|search_text`) therefore change automatically when a different revision is used, with no new key logic.
- The active TEI model is the row whose path matches `LOCAL_EMBEDDINGS_MODEL` (section 3.4). Its status is derived from TEI's `/health` and `/info`, not stored.

### 3.2 Catalog

- `load_catalog()` (`pipeline_config.py:373`) returns static entries plus `ready` rows from `local_embedding_models` as `{id: catalog_id, kind: "embedding", supports_dimensions: false, verified: true, source_url: https://huggingface.co/<repo>/tree/<sha>, runtime: "tei", ...}`.
- The cache has to become invalidatable. Call `load_catalog.cache_clear()` after a status change in the same process, and have the other process re-read on a short TTL or on an `updated_at` check. **[decision for slice 2: the simplest correct one, likely to drop the lru_cache for the DB part because the query is tiny]**.
- `check_config` then accepts local ids with no new branch (`pipeline_config.py:557`).
- `dimensions` is fixed by the model. Configuration Studio shows it read-only for local models. Matryoshka truncation is out of scope.
- `estimate_cost` already returns None for unpriced models (`pipeline_config.py:505`). The UI shows "local, no API cost".

### 3.3 Inference seam (the only runtime branch)

- `embedding_model()` (`ai.py:166`) gains one branch: an id starting with `hf:` returns a client for `settings.local_embeddings_url`.
- First choice: reuse `OpenAIEmbeddings(base_url=f"{url}/v1", api_key="local", model=..., check_embedding_ctx_length=False)` against TEI's OpenAI-compatible route, with no new dependency. (slice 1: confirmed; with a dummy key and `check_embedding_ctx_length=False` it returns the same 768-dim vectors as `/embed`, minimum cosine 0.9999999999998, `docs/spike.md` S14)
- Callers do not change: worker `index.py:302`, api `search.py:167`.
- Embed stage changes:
  - Skip the `openai_not_configured` check for `hf:` models (`index.py:261`). Fail instead with `local_embeddings_unavailable` when TEI's `/info` does not report the same model and revision, so vectors from model X are never filed under model Y.
  - Use the model's `max_input_tokens` instead of `EMBEDDING_CONTEXT_TOKENS` (`index.py:44`). The count stays a tiktoken estimate. TEI's tokenizer is authoritative, so oversize inputs come back as a TEI error and are reported per chunk exactly as today (`index.py:354`), or TEI `truncate` is used **[decision in slice 3; default: report, do not silently truncate. Changed in slice 1: TEI 1.10 defaults to `--auto-truncate true`, so slice 3 must pass `--auto-truncate false` to keep this default]**.
  - Query and passage prefixes (e5 `query: ` and `passage: `, nomic `search_query: ` and `search_document: `) are carried in the catalog row (`query_prefix` and `document_prefix`, read from `config_sentence_transformers.json` `prompts` when present), applied in `embed_query` and the embed stage, and recorded in the snapshot.

### 3.4 Hosting: what "Start" means

- Compose service `embeddings` (TEI), behind a Compose **profile** `local-embeddings` so the default `./start.sh` stays unchanged for OpenAI-only users.
- `--model-id /data/${LOCAL_EMBEDDINGS_MODEL}`, with the volume `hf_models:/data:ro`.
- Healthcheck on `/health`.
- api and worker get `LOCAL_EMBEDDINGS_URL=http://embeddings:80`.
- **Start/stop from the UI.** Controlling containers from the API needs the Docker socket inside the api container. That is root-equivalent on the host and is **rejected** (security and simplicity, AGENTS.md section 5 item 16). Instead:
  - **Download** is fully in the UI.
  - **Start** sets the selected model. The page writes the chosen `catalog_id` to a settings row and shows the exact one-line command (`LOCAL_EMBEDDINGS_MODEL=<path> docker compose --profile local-embeddings up -d embeddings`), with a copy button. `start.sh` reads the setting from `.env`. The page then polls `/api/embeddings/runtime` (which proxies TEI `/info`) until it is "Running: <repo>@<sha7>".
  - A future option, if one-click start is required: a tiny sidecar that only restarts the `embeddings` service with a fixed command. Not built now. It is named in `docs/limitations.md`.
- One running local model at a time. Index variants built with another local model stay **inspectable** (their vectors are in Chroma), but querying them needs that model running. Retrieval returns `local_embeddings_unavailable` with "start <model> to query this index". The rule "historical index versions remain available" (AGENTS.md section 5 item 12) holds for inspection, and querying is gated on the runtime. This is written in `docs/limitations.md`.

### 3.5 How each part of the app uses a local model

| Part | Change |
|---|---|
| Configuration Studio and pipeline setup | The Embedding model picker lists local `ready` models with a "local" badge. Dimensions are read-only. No other change, because `Embedding.model` is already a catalog id (`pipeline_config.py:209`). |
| Ingestion (worker) | The embed stage uses the seam (3.3). The index stage is unchanged: `idx_{variant.id}` gives isolation (`index.py:579`), and the existing space and dimension checks validate the vector length against the catalog `dimensions`. |
| Knowledge bases and index variants | No schema change. A KB can hold an OpenAI variant and a local variant side by side, each its own Chroma collection. Moving a KB to a local model means building a new variant (re-index). Old variants stay. |
| Retrieval and chat (api) | `embed_query` (`search.py:162`) goes through the same seam with the variant's snapshot model id, so the query is embedded by the model that built the index. A runtime mismatch returns `local_embeddings_unavailable`. |
| Experiments and evaluations | Compare variants as today. The variant's snapshot records the local model and revision, so comparisons stay controlled (AGENTS.md section 5 item 13). An experiment over a local variant needs that model running. It fails fast with the same error. |
| Snapshots | `models.embedding` adds `runtime: "tei"`, `repo_id`, `revision`, `prefixes` and `max_input_tokens`. **No token and no URL credentials** (AGENTS.md section 5 item 15). |
| Settings status | `settings_status()` (`api/settings.py:21`) adds `hf_token_configured: bool` and `local_embeddings: {reachable, model_id}`. |

### 3.6 API

| Method and path | Purpose |
|---|---|
| `GET /api/embeddings/models` | The list of rows plus the runtime state |
| `POST /api/embeddings/models {repo_id, revision?}` | Resolves the sha; reads the card (license, gated, architectures, `trust_remote_code` hints); returns the preview **without downloading**. Pydantic-validated `repo_id` (`^[\w.-]+/[\w.-]+$`). |
| `POST /api/embeddings/models/{id}/download` | Queues the Celery download task |
| `DELETE /api/embeddings/models/{id}` | Refused while any `ready` index variant uses it or it is the running model. Removes the files. |
| `PUT /api/embeddings/active {model_id}` | Records the chosen model for "Start" |
| `GET /api/embeddings/runtime` | Proxies TEI `/info` and `/health` (server-side, no secrets) |

Errors carry the correlation id like other routes.

### 3.7 UI: `src/app/embeddings/page.tsx`

- The nav item **Embeddings** is flipped on in `frontend/src/lib/nav.ts` (AGENTS.md section 4).
- Built from the existing primitives (`PageHeader`, `EmptyState`, `ErrorState`, `Status`, `Badge`, `Button`, `Dialog`, `Skeleton`, `StatusAnnouncer`).

| State | What the user sees |
|---|---|
| Loading | A skeleton list |
| Empty | "No local models yet". The next action is "Add from Hugging Face", plus suggested small models (the TEI examples above) |
| Add | A `repo_id` input leads to a preview card: license, gated or not, size in bytes, architecture supported by TEI yes or no, dimensions, max tokens. Download is disabled with a reason when the architecture is unsupported, the model is gated with no token, or disk is too small. |
| Downloading | Real `progress_bytes` and `size_bytes`, announced politely |
| Ready | "Set as running model", which then shows the start command and the runtime poll |
| Running | A green status with `repo@sha7` |
| Failed | The error text, a retry button and the correlation id |
| Usage | Each model lists the index variants built with it; delete is blocked while any exist |

## 4. Hugging Face token, licenses, remote code and disk

- **Token.** `HF_TOKEN: SecretStr` in `config.py`, next to `openai_api_key` (`config.py:16`). It is read from `.env` only and never entered in or returned by the UI. It is passed to `snapshot_download(token=...)` in the worker only. The redaction helper `redact` covers it in logs. It is never in snapshots. Gated models (for example `embeddinggemma-300m`, listed as gated on the TEI page) need the token **and** the user's license acceptance on the Hub. A failure surfaces as `RepositoryNotFoundError` or a gated error, and the UI says "accept the license on huggingface.co, then retry".
- **License.** The card's `license` field is shown before download and stored on the row. The app does not judge licenses. It shows them and requires a confirmation click for anything not in an allowlist (apache-2.0, mit, bsd-3-clause, cc-by-4.0). This is UX, not legal advice.
- **trust_remote_code.** TEI implements architectures natively (section 2B), so no repository code runs. The preview rejects models whose `config.json` `architectures` are not in TEI's supported list, and flags repos that ship `*.py` files with `auto_map` as "needs remote code, not supported". Pickle weights are never downloaded (`allow_patterns`).
- **Disk.**
  - Before download: the sum of the allowed file sizes (from `HfApi().model_info(files_metadata=True)` or `dry_run`, confirmed in 2.5.0) is compared with `shutil.disk_usage("/hf_models").free` minus a reserve (`LOCAL_MODELS_MIN_FREE_GB`, default 5). The download is refused if it does not fit.
  - A hard cap `LOCAL_MODELS_MAX_GB` (default 10) on the total across rows.
  - Delete frees the files. Partial downloads are removed on failure.
  - Docker Desktop's VM disk is the real limit on a Mac. That goes into `docs/limitations.md`.

## 5. Recommendation and vertical-slice cards

**Recommended:** TEI CPU service (Option B), one running model, downloads through a worker Celery task into a shared volume, the revision pinned in the model id, and the `hf:` branch in `embedding_model()`.

Each card is a vertical slice with its own checks:

1. **Spike: TEI on this stack.**
   - Add the `embeddings` service under a profile. Run `sentence-transformers/all-mpnet-base-v2` from a pre-downloaded `/data` path on the arm64 image.
   - Checks:
     - `/info` and `/embed` respond.
     - `OpenAIEmbeddings(base_url=.../v1, check_embedding_ctx_length=False)` returns 768-dim vectors equal (cosine > 0.999) to `/embed`.
     - Measured docs per second and RSS on this Mac go into `docs/spike.md`.
     - The `snapshot_download` signature is re-checked on 2.5.0.
     - TEI flag names are confirmed from `--help`.
2. **Download and registry.**
   - Migration and table, the preview, download and delete API, a Celery task, the `HF_TOKEN` setting, disk checks, and the Embeddings page (list, add, preview, progress, failed, delete) with the nav flipped.
   - Checks:
     - Unit tests for `repo_id` validation, size and disk refusal, and the architecture allowlist.
     - An integration test downloads a tiny public model (for example `sentence-transformers/paraphrase-MiniLM-L3-v2`, marked `slow`).
     - Playwright covers empty, add, preview and failed states.
     - The token never appears in responses or logs (grep test).
3. **Run and embed.**
   - The `hf:` branch in `embedding_model`, catalog merge and invalidation, the runtime endpoint, "Set as running model", the embed stage and `embed_query` changes, prefixes, snapshot fields, and `local_embeddings_unavailable`.
   - Checks:
     - Ingest the sample paper into a KB with a local variant.
     - Its Chroma collection has the model's dimension.
     - Chat cites from it.
     - Stopping TEI gives the actionable error.
     - Snapshot has the revision and no token.
     - The OpenAI path is unchanged (existing tests).
4. **Compare and document.**
   - Run an experiment comparing the OpenAI and local variants on the same dataset version.
   - Update `docs/decisions.md` (TEI over in-process, no Docker socket), `docs/limitations.md` (Mac CPU only, one running model, Docker VM disk) and the README.
   - Checks: the experiment results come from a real run; the docs are reviewed.

Out of scope (named, not built): GPU and CUDA images, multiple simultaneous local models, Ollama runtime, one-click container start, matryoshka dimension truncation, local rerankers and local chat LLMs.
