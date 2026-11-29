# openRag

A local-first RAG studio: upload PDFs, run an inspectable ingestion pipeline (partition, chunk, summarize, index) and chat with citations. Everything runs in Docker Compose.

## Run

```bash
./start.sh
```

This creates `.env` from `.env.example` on first run (add `OPENAI_API_KEY` to enable live AI), then builds and starts redis, chroma, api, worker and frontend. API: http://localhost:8000/api/v1/ready, UI: http://localhost:3000.

For scripts and CI: `docker compose up -d --build --wait`.

## Docs

- Spec: `docs/superpowers/specs/2026-11-29-t01-foundation-design.md`
- Tickets: `docs/tickets/`
- Engineering instructions: `AGENTS.md`
- Measured results: `docs/spike.md`; decisions: `docs/decisions.md`; known limits: `docs/limitations.md`
