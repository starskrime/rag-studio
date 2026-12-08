# Scratchpad: Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name)

## Card
Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name). User words (verbatim, they win): "user can hist open ai supportted local inference. And provide url, token, embedding name. So idea is a user can host embedding model [...] or user can just host it in somewhere and just provide a URL, that embedding model name, a secret key, and that platform will connect there."
Whole idea (same message, 2026-12-08): three ways to embed — OpenAI directly, a user-hosted OpenAI-compatible server (this card), or a model downloaded from Hugging Face and hosted in the app (llama.cpp card); the ingestion drop-down card picks among them. User: "be smart and drive the process and i need ro make this done".
Prompt: Let a user connect an embedding model they host elsewhere through an OpenAI-compatible API by entering its URL, model name and secret key on the Embeddings page, so the platform embeds with it; keep the key server-side and out of responses, logs and snapshots; done when a connected server shows up as an embedding model the app can index and search with.

## Branch

## Worktree

## Head

## Step
spec and plan (spec written: docs/superpowers/specs/2026-12-08-embedding-connections-design.md)

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

## In flight

## Next action
Write spec (superpowers brainstorming) and plan (3-4 tasks), commit both, run approval spec + migration.

## Decisions
- Size: project (migration, API, worker, UI). Accept written in backlog.md (my call).
- Generalise card 3's hf: path: a stored connection row `embedding_connections` (migration 0018); catalog id `conn:<name>`, runtime "openai-compatible", entry carries base_url, model, dimensions, max_input_tokens, never the key.
- Same OpenAIEmbeddings client: embedding_model() takes base_url/key/model from the row. No registry, no factory.
- Key plain in server-only SQLite (same trust boundary as .env); never returned (key_set bool), logged or snapshotted. ponytail note + limitations.md.
- Hooks for later cards: drop-down reads the same catalog; llama.cpp host can register itself as a connection.

## Open findings

## Tests

## External state
- Card "Local embeddings 4" runs in parallel (experiment cost fix in backend run.py + docs). Avoid editing the same lines; rebase before ship.

## Notes
- 2026-12-08: first card agent died of context overflow while starting writing-plans; spec was written (uncommitted, now committed by the Lead).
- Drift check (sizing): Prompt adds page placement, key redaction, index+search done-line; Accept adds name, Test connection, delete refusal (Lead brief). Nothing dropped.

## Release

## Ledger
