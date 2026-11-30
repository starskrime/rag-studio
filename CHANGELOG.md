# Changelog

## [0.6.0] - 2026-11-29

### Added
- Version: set by board.py ship (feature). Date: 2026-11-29. Commits d65c8f3..c32be16.
- Configuration Studio at /configuration: profiles, every pipeline setting group (partitioning, chunking, models, summarization, embedding, vector index, retrieval, generation, evaluation) with effective values, prompt-version selectors per purpose, version history, compare, clone and reset.
- Immutable, hashed, schema-validated config versions (SQLite triggers block UPDATE, DELETE and INSERT OR REPLACE); concurrent saves get a 409 revision_conflict.
- Execution snapshots: create_snapshot, POST /snapshots/preview and GET /snapshots/{id} record resolved settings, exact prompt text, model ids, document version, git revision and dependency versions, with no secrets.
- Settings page: credentials (configured or not, never the value), model availability, limits and storage via GET /settings/status.

## [0.5.0] - 2026-11-29

### Added
- Prompt Studio: manage every LLM prompt in the UI at /prompts, with create, edit, live preview with a token estimate, version history, side-by-side diff, restore, clone, archive and per-purpose defaults.
- Every edit saves a new immutable version. Database triggers enforce this, including against `INSERT OR REPLACE`.
- Four prompt purposes are seeded once: multimodal search text (verbatim from the spec), query rewrite, answer and evaluation judge.

## [0.4.1] - 2026-11-29

### Fixed
- `./start.sh` failed with "Can't locate revision". Agent worktree test runs no longer share the main checkout's Docker volumes: the Compose project name now follows the directory.
- Host ports are configurable (`API_PORT`, `WEB_PORT`).

## [0.4.0] - 2026-11-29

### Added
- Upload PDF, DOCX, HTML and TXT files. The upload page has a file-select block with real progress.
- Each format is validated, and uploads are deduplicated by checksum, with versions.
- Files are stored safely and can be deleted.
- Previews, plus the Transformer paper as a one-click sample.

## [0.3.0] - 2026-11-29

### Added
- SQLite with WAL and `BEGIN IMMEDIATE` writes. Alembic migrations run before the API starts.
- Create, rename and delete knowledge bases in the UI, with a header selector.

## [0.2.0] - 2026-11-29

### Added
- The dark RAG Studio app shell, matching the design SVG and tokens:
  - a responsive sidebar, rail and drawer;
  - shared state and layout components;
  - a typed API client;
  - a Settings page showing live readiness.

## [0.1.1] - 2026-11-29

### Added
- GitHub repository wired up, with CI running the backend and frontend jobs.

## [0.1.0] - 2026-11-29

### Added
- The foundation: FastAPI, Celery and Next.js in Docker Compose behind `./start.sh`, plus CI and AGENTS.md.
- A measured technical spike on the Transformer paper (`docs/spike.md`).
