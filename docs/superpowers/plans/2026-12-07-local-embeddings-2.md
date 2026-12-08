# Plan: Local embeddings 2 (spec `docs/superpowers/specs/2026-12-07-local-embeddings-2-design.md`)

Tests run in the worker container (host uv is x86_64, no onnxruntime): `docker compose exec worker uv run pytest ...`.

## Task 1: table, migration, validation and API
- Model `LocalEmbeddingModel` in `app/models.py`; migration `0016_local_embedding_models.py` (pattern 0010).
- `app/local_models.py`: `validate_repo_id`, `preview(repo_id, revision)` (one `HfApi(token).model_info(files_metadata=True)` + `hf_hub_download` of `config.json` and `sentence_bert_config.json`), `check_limits(size, used)`.
- Router `app/api/local_models.py`, registered in `main.py`; settings `hf_token`, `local_models_max_gb`, `local_models_min_free_gb`.
- Unit tests (hub mocked): repo_id regex, allowlist (arch, remote code, no safetensors), size cap and disk refusal, license confirmation, delete refused while downloading.

## Task 2: download task, token handling, slow integration test
- `download_model(model_id)` in `app/local_models.py`, Celery task `app.download_local_model` in `worker.py`; progress via a `tqdm` subclass writing `progress_bytes` (throttled); failure removes the folder, sets status failed with message.
- `redact` masks `hf_[A-Za-z0-9]+`; `settings_status` reports `hf_token.configured`.
- Grep test: with `HF_TOKEN=hf_testtoken123`, list/preview/download responses and captured logs never contain it.
- Slow integration test (`-m "integration and slow"`): downloads sentence-transformers/paraphrase-MiniLM-L3-v2 into the hf_models path, asserts ready, dimensions 384 and no `*.bin`.

## Task 3: UI page and nav
- `frontend/src/lib/api.ts` types/calls; `frontend/src/app/embeddings/page.tsx` with PageHeader, EmptyState ("No local models yet", suggested models), add Dialog (repo_id input, Preview, preview card, license checkbox, Download disabled with reason), rows with Status/Badge and progress, failed row (error, correlation id, Retry), delete ConfirmDialog, Skeleton, StatusAnnouncer.
- Nav item "Embeddings" (`/embeddings`, enabled) in `nav.ts`.

## Task 4: Playwright, docs, compose limit
- `frontend/e2e/ui/embeddings-states.spec.ts` (route-mocked: empty, preview refusal reason, failed + retry).
- `frontend/e2e/stack/embeddings.spec.ts` (real API: add, preview, download to ready, delete).
- compose: `hf_models:/hf_models` on api and worker, `HF_TOKEN` env, `mem_limit: 2g` on embeddings; `.env.example` `HF_TOKEN=`.
- docs: decisions.md (preview-only POST, allowlist), limitations.md (no resume of partial downloads, failed state UI-mocked), README/spec note if they list pages.
