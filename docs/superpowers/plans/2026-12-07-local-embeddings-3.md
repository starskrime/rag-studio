# Plan: Local embeddings 3 (spec `docs/superpowers/specs/2026-12-07-local-embeddings-3-design.md`)

Host tests: `cd backend && arch -arm64 uv run ruff check . && arch -arm64 uv run ruff format --check . && arch -arm64 uv run pytest`.

## Task 1: catalog, seam, prefixes
- Migration `0017` (query_prefix, document_prefix) and model columns; preview reads `config_sentence_transformers.json` prompts; download upsert copies them.
- `local_embeddings_url` setting; `hf:` branch in `embedding_model()`; `load_catalog()` merges ready local rows.
- Unit tests: seam builds the TEI client, catalog lists a ready row and hides a downloading one, prefixes parsed.

## Task 2: embed stage and query
- TEI `/info` running-model check; `local_embeddings_unavailable` in the embed stage and `embed_query`.
- Local token counting with the model's tokenizer and max_input_tokens; prefixes on documents and queries; `openai_not_configured` only for OpenAI models.
- Unit tests: check raises on mismatch/unreachable, token limit skip, prefixes applied, snapshot has revision and no token.

## Task 3: API and compose
- `GET /embeddings/runtime`, `settings_status.local_embeddings`, delete `model_in_use` 409, variants per model in the list.
- compose `--auto-truncate false`, `LOCAL_EMBEDDINGS_URL`; `.env.example` note.
- Unit tests: runtime with TEI mocked, delete refused while in use.

## Task 4: UI and Playwright
- Embeddings page: "Set as running model" dialog with start command, copy, runtime polling; variants per row.
- Configuration Studio: "local" badge, read-only dimensions, "local, no API cost".
- `frontend/e2e/ui/` route-mocked spec for the run flow and the badge.

## Task 5: docs
- decisions.md (TEI /info as truth, no active row), limitations.md (one running model, queries gated on it, oversize chunks skipped).
