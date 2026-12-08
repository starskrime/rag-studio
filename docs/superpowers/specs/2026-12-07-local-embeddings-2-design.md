# Local embeddings 2: model download and the Embeddings page (design)

Source: `docs/superpowers/plans/local-embeddings-plan.md` sections 3 and 5 (card 2). Card 3 owns "Set as running model", the `hf:` embedding branch and `/embeddings/active|runtime`.

## What ships
- Table `local_embedding_models` (migration 0016): id, repo_id, revision (40-char sha), catalog_id (`hf:org/name@sha7`), dimensions, max_input_tokens, license, size_bytes, status (`queued|downloading|ready|failed|deleting`), error (JSON: message, correlation_id), progress_bytes, created_at, updated_at. Unique (repo_id, revision).
- `backend/app/local_models.py`: functions for repo_id validation, hub preview, allowlist, size and disk checks, the download task body and file removal.
- API `backend/app/api/local_models.py` under `/api/v1/embeddings/models`:
  - `GET` list; `POST {repo_id, revision?}` preview only (no files, no row); `POST /download {repo_id, revision, accept_license}` creates the row and queues the task (202); `DELETE /{id}` removes files and row.
  - Refusals return 422/409/507 with a message and the correlation id.
- Celery task `app.download_local_model`: `snapshot_download(repo_id, revision=sha, local_dir=/hf_models/<org>--<name>/<sha>, allow_patterns=[...], token=hf_token)`, progress via `tqdm_class` into `progress_bytes`, failure removes the partial folder and stores the error.
- `hf_token: SecretStr` (env `HF_TOKEN`), passed only to hub calls; `redact` also masks `hf_...`; Settings status shows `hf_token.configured` only.
- UI `/embeddings` page and an enabled "Embeddings" nav item.
- Compose: `hf_models` mounted at `/hf_models` in api (rw, for delete and disk checks) and worker; `embeddings` gets `mem_limit: 2g`.

## Rules (from plan 3.6, 3.7)
- repo_id must match `^[\w.-]+/[\w.-]+$` (no `..`); revision, when given, must be a 40-hex sha or a branch name resolved by the hub to a sha.
- Allowlist: `config.json` `architectures` (or `model_type`) in {BertModel, XLMRobertaModel, RobertaModel, MPNetModel, NomicBertModel, DistilBertModel, ModernBertModel}; must have `*.safetensors`; refused when `*.py` files or `auto_map` exist (remote code).
- allow_patterns: `*.safetensors`, `*.json`, `tokenizer*`, `*.txt`, `1_Pooling/*`, `modules.json`; never `*.bin`/`*.pt`. Size = sum of allowed files from `model_info(files_metadata=True)`.
- Size cap: existing rows + new <= `LOCAL_MODELS_MAX_GB` (10). Disk: new size <= free - `LOCAL_MODELS_MIN_FREE_GB` (5).
- License outside {apache-2.0, mit, bsd-3-clause, cc-by-4.0} needs `accept_license: true`. Gated repos need a token.
- Delete is refused (409) while status is `queued|downloading`; card 3 adds the "in use" refusal.
- No DB transaction spans a hub call (preview reads first, then a short write).

## My calls (assumptions)
- Preview is a POST that writes nothing; the row appears on Download. Simpler than a "previewed" status.
- The failed download state is covered by a route-mocked UI spec; a real failed download needs a hub outage. The stack spec covers empty, add, preview, downloading/ready and delete against the real API with paraphrase-MiniLM-L3-v2.
- `huggingface-hub` becomes a direct dependency at the locked 2.5.0 (already installed transitively via tokenizers): no lock change.
- Polling every 2 s while any row is queued or downloading; no SSE.
