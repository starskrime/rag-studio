# Scratchpad: Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name)

## Card
Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name). User words (verbatim, they win): "user can hist open ai supportted local inference. And provide url, token, embedding name. So idea is a user can host embedding model [...] or user can just host it in somewhere and just provide a URL, that embedding model name, a secret key, and that platform will connect there."
Whole idea (same message, 2026-12-08): three ways to embed — OpenAI directly, a user-hosted OpenAI-compatible server (this card), or a model downloaded from Hugging Face and hosted in the app (llama.cpp card); the ingestion drop-down card picks among them. User: "be smart and drive the process and i need ro make this done".
Prompt: Let a user connect an embedding model they host elsewhere through an OpenAI-compatible API by entering its URL, model name and secret key on the Embeddings page, so the platform embeds with it; keep the key server-side and out of responses, logs and snapshots; done when a connected server shows up as an embedding model the app can index and search with.

## Branch

## Worktree

## Head

## Step
pick

## Steps
size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

## In flight

## Next action
Read how card 3 wired local hf: models (embedding_model(), catalog merge, runtime, snapshot) with grep; size; write Accept; pass the Ready gate.

## Decisions

## Open findings

## Tests

## External state
- Card "Local embeddings 4" runs in parallel (experiment cost fix in backend run.py + docs). Avoid editing the same lines; rebase before ship.

## Notes

## Release

## Ledger
