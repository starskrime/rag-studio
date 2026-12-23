# T20 portfolio docs, reproducible demo and release: design

Ticket: docs/tickets/T20-portfolio-docs-release.md. The user's words on the card win over it. Every number and screenshot comes from a real run; docs describe only what exists in v0.41.0 or later.

## What the user asked for, and where it lands

| Words | Result |
|---|---|
| professional GitHub README, setup instructions | `README.md` rewritten: purpose, screenshots, quick start, features with links, results, trade-offs, limits, testing, licence status |
| architecture diagrams | `docs/architecture.md`: three mermaid diagrams (system, ingestion with the text-only branch, retrieval and chat); the README embeds the system one |
| API documentation, configuration snapshots | `docs/api.md` (every route) and `docs/configuration.md` (every config field), both generated from the code by one script, with a test that fails on drift |
| technical decisions, architectural trade-offs, conditional summarization, searchable representations, original evidence retrieval, prompt versioning, evaluation methodology | short README sections that link to `docs/decisions.md`, `docs/architecture.md` and `docs/evaluation.md`, which already hold the detail |
| actual benchmark and evaluation results from the Transformer paper | `docs/results.md` and the app's own JSON export in `docs/results/`; a test compares the two |
| screenshots, demonstration workflow | a Playwright `docs-capture` project against the real stack: `docs/screenshots/*.png`, `docs/demo/prompt-to-evaluation.webm` (under 10 MB) |
| reproducible examples | the sample paper script, the `transformer-v1` seed dataset and the exact steps of the measured run |
| verify installation from a clean environment | a fresh clone, `--no-cache` build and `./start.sh`, timed, on a named machine |
| limitations | `docs/limitations.md` brought up to date, summarised in the README |
| initial release through OpenKanban | `board.py ship` |

## Where the ticket is out of date (against v0.41.0)

- "Five services": there are six long-running ones (redis, chroma, api, worker, frontend, embeddings) and a one-shot migrate. The current README has the same error.
- "The provider must be OpenAI": embeddings come from OpenAI, an own OpenAI-compatible server, or a downloaded model served by llama.cpp in the stack. Chat, summaries and the judge still use OpenAI.
- T19 left out backup and restore, `docs/operations.md` and `evaluations/results/live-smoke-*`. Nothing may link to them.
- D12 (no remote) is gone: `origin` is a public GitHub repository with tags up to v0.41.0 and no licence.
- `docs/evaluation.md` and `docs/experiments.md` say "Live run: Blocked (D11)"; task 4 replaces that with the real run.
- v1.0.0: see Release.

## Cuts (my call: the user's words do not need them)

- `scripts/readme_results.py`: the app already exports results with hashes and denominators.
- Committed `docs/openapi.json`: the running API serves `/openapi.json` and `/docs`; `docs/api.md` is the readable form.
- `experiments-howto.md`: the demo steps go in the README, the reference is `docs/experiments.md`.
- `clean_clone_check.sh`: the clean install uses the README's own commands, so a wrong README fails the check.
- `mmdc` as a dependency: diagrams are rendered once with `npx`, nothing is added to the project.
- Claims-audit file: each README feature line links to its evidence.
- `THIRD_PARTY_NOTICES.md` and `LICENSE`: they wait for the owner's licence choice.
- Bumping 0.1.0 in `pyproject.toml` and `package.json`: the git tag is the version; `board.py ship` does not touch them.

## The measured run

One knowledge base, one ingestion of the paper with default title chunking (36 chunks, 12 need a summary, docs/spike.md), model `gpt-6-luna` for summaries, answers and judge, `text-embedding-3-small`. One experiment on the 24 cases of `transformer-v1` with two variants that differ only in the answer prompt version. Both use the same index, so ingestion is paid once and any difference comes from the prompt. The results state n, denominators, hashes, model ids and date, and make no superiority claim: 24 cases and one run cannot support one.

## Release

`board.py ship` bumps the minor version of the latest tag, so this ships as v0.42.0. It has no way to make v1.0.0; that would need the owner's word and a hand-made tag. Recommended: v0.42.0.
