# Embedding connections: use an OpenAI-compatible embedding server (design)

Source: board card "Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name)". The user's words win: a user hosts an embedding model anywhere and gives the platform "a URL, that embedding model name, a secret key", and the platform connects there. Out of scope: the ingestion drop-down card and the in-app llama.cpp host card; this design keeps both cheap to add (the drop-down reads the same catalog, the host can register itself as a connection).

## What ships
- Table: migration 0018 adds `embedding_connections` (ORM `EmbeddingConnection`): `name` (primary key, `[a-z0-9-]{1,40}`), `base_url`, `model`, `api_key` (may be empty), `dimensions` (measured when the connection is added), `max_input_tokens` (default 8191), `created_at`. Rows are immutable: no edit endpoint, change = delete and add again, so a snapshot's base_url and model always match a row that existed.
- Catalog: `load_catalog()` merges every connection as `{id: "conn:<name>", kind: "embedding", runtime: "openai-compatible", base_url, model, dimensions, max_input_tokens, supports_dimensions: false, verified: true}`. The entry never carries the key. `estimate_cost` returns 0 for `conn:` ids (the user pays their own server).
- Seam: `embedding_model()` uses the one `OpenAIEmbeddings` client for all three sources. For a `conn:` id it reads the row and passes `base_url`, `model`, `api_key`, `dimensions=None`; `hf:` keeps TEI, OpenAI is unchanged. A probe passes an unsaved `EmbeddingConnection` so the client code is shared. No registry, no factory.
- Ingestion: for `conn:` the prepare stage counts tokens with tiktoken (`cl100k_base`, a guess for a foreign model, so the limit is a guard, not exact) against `max_input_tokens`; no prefix, no TEI check, no `openai_not_configured`. Over-limit texts fail the run as for OpenAI.
- Errors: a non-transient provider error from a `conn:` server becomes a fixed message (`embedding connection rejected the key` for 401/403, `embedding connection returned HTTP <code>` otherwise), never the exception text, because an OpenAI-style 401 body echoes part of the key. Transient errors (connection, 5xx, rate limit) keep the existing retry path. Search already maps provider errors to a fixed `embedding_failed` 502; `check_search_rate` treats `conn:` like `hf:` (no OpenAI key needed).
- API, on the existing `/api/v1/embeddings` router:
  - `GET /embeddings/connections` -> each connection with `key_set: bool` (never the key) and the index variants using it.
  - `POST /embeddings/connections` `{name, base_url, model, api_key}` validates the name and an `http(s)` URL, embeds "ping" outside any transaction, stores the measured dimension, 201. 409 when the name exists; 422 with the actionable error when the probe fails.
  - `POST /embeddings/connections/{name}/test` -> `{dimensions}` or 422 `connection_unreachable` / `connection_key_rejected` / `connection_failed` (with the HTTP status).
  - `DELETE /embeddings/connections/{name}` -> 204, or 409 `model_in_use` while a non-purged index variant uses it (the existing `in_use` query generalised from `hf:` to the catalog id).
- Snapshot: the embedding model's `capabilities` is its catalog entry, so a run records base_url and model, never the key. Collections are per index variant (`idx_<variant id>`), so each connection, model and size is isolated.
- UI: a "Connections" section on `/embeddings`: a list (name, model, URL, dimensions, "key set", variants using it), an "Add connection" dialog (name, URL, model, key as a password field, the probe result shown on failure), a "Test" button showing the vector size or the error, and "Delete" behind a confirm dialog that shows the 409 message. Loading skeleton, empty state with the add action, error state with retry. Configuration Studio shows read-only dimensions for `openai-compatible` models, as for `tei`.

## Rules
- The key stays server-side: never in an API response, a log line, an error message or a snapshot. A canary-key unit test greps all three.
- No DB transaction spans a probe or an embed call.
- The OpenAI and TEI paths keep their behaviour; existing tests stay green.
- Key stored plain in the server-only SQLite file, the same trust boundary as `.env`; written down in `docs/limitations.md` with a `ponytail:` note naming the upgrade (encrypt with a server key).

## Tests
- Unit: name and URL validation, error-to-message mapping, catalog merge, canary key absent from every connections response, captured logs and the run snapshot.
- Integration: a connection pointed at TEI `/v1` indexes a fixture and searches it; the snapshot records base_url and model; skipped when TEI is not reachable.
- Playwright: add, test and delete a connection on `/embeddings` (route-mocked, like `embeddings-states.spec.ts`).

## My calls (assumptions)
- Name is the id (`conn:<name>`), immutable rows; editing a URL or key means delete and re-add (no edit endpoint, no stale snapshots).
- Dimensions are measured by the probe, never typed; `max_input_tokens` defaults to 8191 and is optional in the add form.
- Token counting uses tiktoken for every `conn:` model; a mismatch with the server's tokenizer shows up as the server's own 4xx, mapped to a fixed message.
- An empty key is allowed (many self-hosted servers need none); the client sends a placeholder.
- No URL allow-list: the operator runs the app locally and chooses the server. Written down in limitations (SSRF is out of scope for a local-first app).
