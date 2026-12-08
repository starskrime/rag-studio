# Plan: embedding connections (OpenAI-compatible server)

Spec: `docs/superpowers/specs/2026-12-08-embedding-connections-design.md`. Card: Embeddings: connect an OpenAI-compatible embedding server.
Test first per task; commit on `feat/<slug>` after each green task.

## 1. Storage, catalog and client (backend core)
- `backend/migrations/versions/0018_embedding_connections.py`: table `embedding_connections` (name PK, base_url, model, api_key, dimensions, max_input_tokens default 8191, created_at).
- `backend/app/models.py`: ORM `EmbeddingConnection`.
- `backend/app/pipeline_config.py`: `load_catalog()` merges `conn:<name>` entries (runtime "openai-compatible", base_url, model, dimensions, max_input_tokens, supports_dimensions false, never the key); `estimate_cost` returns 0 for `conn:`.
- `backend/app/ai.py`: `embedding_model(..., connection=None)` handles `conn:` (row lookup when not passed, dimensions None); one helper `connection_error(exc) -> str | None` mapping 401/403 to "embedding connection rejected the key", other status to "embedding connection returned HTTP <code>".
- Tests: `backend/tests/unit/test_embedding_connections.py` (catalog merge has no key, cost 0, client built from the row, error mapping).

## 2. API, ingestion and search paths
- `backend/app/api/local_models.py`: `GET/POST /embeddings/connections`, `POST /embeddings/connections/{name}/test`, `DELETE /embeddings/connections/{name}`; name `[a-z0-9-]{1,40}` and http(s) URL validated; probe "ping" outside any transaction (409 name exists, 422 `connection_unreachable` / `connection_key_rejected` / `connection_failed`); `in_use` takes a catalog id and covers `conn:` (409 `model_in_use`). Responses carry `key_set`, never the key.
- `backend/app/ingestion/index.py`: prepare counts `conn:` with tiktoken against `max_input_tokens`; embed takes caps from the snapshot for `conn:`, skips TEI check, maps non-transient connection errors to `StageError`.
- `backend/app/retrieval/search.py` + `backend/app/api/retrieval.py`: `conn:` counts as local for `check_search_rate`; no prefix, no TEI check.
- Tests (same unit file): validation, 409/422 paths with a mocked probe, delete refused while a variant uses it, canary key absent from every response, captured logs and a snapshot.

## 3. Integration: index and search through a connection
- `backend/tests/integration/test_embedding_connection.py` (`integration`): connection at the stack's TEI `/v1` (skip when unreachable), index a fixture, search returns hits, snapshot capabilities carry base_url and model, no key. No paid calls.

## 4. UI, Playwright and docs
- `frontend/src/lib/embeddings.ts`: `EmbeddingConnection` type and list/add/test/delete calls.
- `frontend/src/app/embeddings/connections.tsx` (section on `/embeddings`: list with name, model, URL, dimensions, "key set", variants; skeleton, empty, error states; Test button; Delete behind `ConfirmDialog` showing the 409 message) and `add-connection-dialog.tsx` (password-type key field).
- `frontend/src/app/configuration/config-form.tsx`: read-only dimensions for runtime "openai-compatible" too; `frontend/src/lib/config.ts` runtime type.
- `frontend/e2e/ui/embedding-connections.spec.ts`: route-mocked add, test, delete (and 409) like `embeddings-states.spec.ts`.
- `docs/limitations.md` (plain key in SQLite, no URL allow-list), `docs/decisions.md` (one client for OpenAI, TEI and connections).
