# Scratchpad: Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model)

## Card
Ingestion: choose the embedding model from a drop-down (OpenAI, own server, in-app model). User words (verbatim, they win): "And when we will have this, when we will do that ingestion pipeline, we will have ability to choose that embedding model from the drop-down list. That way, we will have like 3 solutions: using OpenAI directly, or using local OpenAI supported inference, or download it from Hugging Face and host it in our app directly."
Context: same message as the shipped v0.38.0 card (connect an OpenAI-compatible server) and the queued llama.cpp card. User: "be smart and drive the process and i need ro make this done".
Prompt: In the ingestion pipeline setup, let the user pick the embedding model from a drop-down that lists all three kinds: OpenAI directly, a connected OpenAI-compatible server, and a model downloaded from Hugging Face and hosted in the app; done when a run started with each kind uses the chosen model.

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
Chunk 1: size, Accept, short spec + plan (3-4 tasks).

## Decisions

## Open findings

## Tests

## External state

## Notes

## Release

## Ledger
