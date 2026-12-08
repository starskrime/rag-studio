# Local embeddings 3: index, search and chat with a local model (design)

Source: `docs/superpowers/plans/local-embeddings-plan.md` sections 3.2-3.7 and 5 (card 3). Card 4 owns the experiment comparison and the README/decisions write-up of the whole feature.

## What ships
- Catalog: `load_catalog()` returns the static JSON (still `lru_cache`d) merged with every `ready` row of `local_embedding_models` as `{id: catalog_id, kind: "embedding", runtime: "tei", repo_id, revision, dimensions, max_input_tokens, query_prefix, document_prefix, supports_dimensions: false, verified: true, source_url: https://huggingface.co/<repo>/tree/<sha>}`. Unpriced, so `estimate_cost` returns None and the UI says "local, no API cost".
- Seam: `embedding_model(id)` returns `OpenAIEmbeddings(base_url=f"{local_embeddings_url}/v1", api_key="local", model=id, check_embedding_ctx_length=False)` for an `hf:` id. Setting `local_embeddings_url` (env `LOCAL_EMBEDDINGS_URL`, default `http://embeddings:80`).
- Running model check: one function asks TEI `/info` and compares `model_id` with `/data/<org>--<name>/<sha>`. Embed stage and `embed_query` call it for `hf:` models; a mismatch or an unreachable TEI raises `local_embeddings_unavailable` (503 in the API, a StageError in the run) with "Start <repo@sha7> to use this index" and the start command.
- Token limits: for `hf:` models the embed stage counts tokens with `tokenizers.Tokenizer.from_file(<model_dir>/tokenizer.json)` against `max_input_tokens`; oversize inputs are reported as `exceeds_embedding_context` and skipped, never truncated (TEI runs with `--auto-truncate false`).
- Prefixes: migration 0017 adds `query_prefix` and `document_prefix` to `local_embedding_models`; preview reads them from `config_sentence_transformers.json` `prompts` (`query`, `document` or `passage`), default empty. Documents are embedded with the document prefix, queries with the query prefix.
- Snapshot: the embedding model's `capabilities` is its catalog entry, so the run snapshot records repo_id, revision, prefixes and max_input_tokens; no token, no URL credentials.
- API: `GET /api/v1/embeddings/runtime` -> `{reachable, model_id, catalog_id}`; `settings_status` adds `local_embeddings: {reachable, model_id}`; delete refuses with 409 `model_in_use` while an index variant uses the model.
- Compose: `embeddings` gets `--auto-truncate false`; api and worker get `LOCAL_EMBEDDINGS_URL`.
- UI: a Ready row on `/embeddings` has "Set as running model", which shows the start command (`LOCAL_EMBEDDINGS_MODEL=<org>--<name>/<sha> docker compose --profile local-embeddings up -d embeddings`) with a copy button and polls the runtime until "Running"; each row lists the index variants that use it. Configuration Studio's embedding picker shows a "local" badge and read-only dimensions for `hf:` models.

## Rules
- The OpenAI path does not change: `openai_not_configured` still applies to OpenAI models only, existing tests stay green.
- No DB transaction spans a TEI call.
- One TEI runs at a time; an index built with another model is gated, not re-embedded.

## My calls (assumptions)
- No `PUT /embeddings/active` and no settings row: TEI `/info` is the only truth for what runs, so it cannot drift from a stored choice. The app has no Docker socket, so it shows the start command instead of starting TEI.
- `tokenizers` becomes a direct dependency at the locked 0.23.3 (already installed via chromadb): no lock change.
- QA model is BAAI/bge-small-en-v1.5 (384 dims, 512 tokens); paraphrase-MiniLM-L3-v2 accepts only 128 tokens, so most chunks would be skipped.
