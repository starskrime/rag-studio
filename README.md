# RAG Studio

A local-first RAG studio: upload PDFs, run an inspectable ingestion pipeline (partition, chunk, summarize, index) and chat with citations. Everything runs in Docker Compose.

## Run

```bash
./start.sh
```

This creates `.env` from `.env.example` on first run (add `OPENAI_API_KEY` to enable live AI), then builds and starts redis, chroma, api, worker and frontend. API: http://localhost:8000/api/v1/ready, UI: http://localhost:3000 (override with `API_PORT` and `WEB_PORT`, see `.env.example`).

For scripts and CI: `docker compose up -d --build --wait`.

Time until all five services are healthy (`./start.sh -d --wait`, Apple M5 Max, Docker 29.9.3): 44 s after a change to the backend code (images already built, so the app layers rebuild), 18 s with nothing changed. A build from an empty Docker cache was not measured: the worker image is 8.31 GB and CI allows 10 minutes.

## Documents

Open **Documents** with a knowledge base selected. **Upload** takes PDF, DOCX, HTML or TXT (up to the server's `MAX_UPLOAD_MB` limit; choose or drop a file, see its name, size and format, then upload with a progress bar). Identical bytes are detected by checksum and offer **Create new version**. Click a row to see its metadata, versions, a preview (PDF canvas with page controls, sanitized HTML, text; DOCX preview comes with ingestion), **Download original** and **Delete**. **Load sample paper** downloads the "Attention Is All You Need" PDF from arXiv and checks its SHA-256 (needs network).

## Prompt Studio

Open **Prompt Studio** (`/prompts`). The tree lists the four prompt purposes (search text, query rewrite, answer, judge) and their variants; the seeded "Default" of each is the default. Editing a template and saving creates a new immutable revision (with an optional note); History lists revisions, compares any two (side by side or as plain text), restores an old one as a new revision and sets the default per purpose. A live preview shows the variables, the rendered messages and approximate token counts. Variants can be cloned or archived; nothing is deleted.

## Local embeddings

Open **Embeddings** to download a Hugging Face sentence-transformers model (pinned by commit, safetensors only; gated repos need `HF_TOKEN` in `.env`). Local models run in Hugging Face text-embeddings-inference (TEI) under the Compose profile `local-embeddings`, one model at a time; **Set as running model** copies the start command, for example:

```bash
TEI_TAG=cpu-arm64-1.10 LOCAL_EMBEDDINGS_MODEL=BAAI--bge-small-en-v1.5/<sha> docker compose --profile local-embeddings up -d embeddings
```

(`TEI_TAG=cpu-1.10` on x86_64.) An ingestion profile that picks the local model builds its own index variant, and search, chat and experiments use it while that model runs. Limits: `docs/limitations.md` (Local embedding models in use).

## Docs

- Spec: `RAG_STUDIO_SPEC.md` (T01 design: `docs/superpowers/specs/2026-11-29-t01-foundation-design.md`)
- Tickets: `docs/tickets/`
- Engineering instructions: `AGENTS.md`
- Measured results: `docs/spike.md`; decisions: `docs/decisions.md`; known limits: `docs/limitations.md`
