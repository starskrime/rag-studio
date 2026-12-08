# Scratchpad: Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name)

## Card line

- **Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name)** (asked 2026-12-08) — user: "user can hist open ai supportted local inference. And provide url, token, embedding name. So idea is a user can host embedding model [...] or user can just host it in somewhere and just provide a URL, that embedding model name, a secret key, and that platform will connect there." Size: project. Phase: size. Scratchpad: `docs/superpowers/scratchpads/embeddings-connect-an-openai-compatible-embedding-server-url-key-model-name.md`. Branch: `feat/embeddings-connect-an-openai-compatible-embedding-server-url-key-model-name`.
  Prompt: Let a user connect an embedding model they host elsewhere through an OpenAI-compatible API by entering its URL, model name and secret key on the Embeddings page, so the platform embeds with it; keep the key server-side and out of responses, logs and snapshots; done when a connected server shows up as an embedding model the app can index and search with.
  Accept: on the Embeddings page a user adds a connection (name, URL, model, secret key), Test connection embeds one string and shows the vector size or an actionable error (unreachable, key rejected), deleting is refused while an index uses it, and the connection appears as an embedding model in the configuration catalog (Playwright add, test, delete); an integration test points a connection at TEI /v1 and indexes and searches with it, the snapshot recording base_url and model and the collection isolated per model and size; a canary key appears in no API response, log or snapshot (unit grep test) (my call).

## Card

Embeddings: connect an OpenAI-compatible embedding server (URL, key, model name). User words (verbatim, they win): "user can hist open ai supportted local inference. And provide url, token, embedding name. So idea is a user can host embedding model [...] or user can just host it in somewhere and just provide a URL, that embedding model name, a secret key, and that platform will connect there."
Whole idea (same message, 2026-12-08): three ways to embed — OpenAI directly, a user-hosted OpenAI-compatible server (this card), or a model downloaded from Hugging Face and hosted in the app (llama.cpp card); the ingestion drop-down card picks among them. User: "be smart and drive the process and i need ro make this done".
Prompt: Let a user connect an embedding model they host elsewhere through an OpenAI-compatible API by entering its URL, model name and secret key on the Embeddings page, so the platform embeds with it; keep the key server-side and out of responses, logs and snapshots; done when a connected server shows up as an embedding model the app can index and search with.

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

- size
- spec and plan (plan docs/superpowers/plans/2026-12-08-embedding-connections.md)
- isolate
- build task 1 (7e391be: migration 0018, ORM, catalog conn:, cost 0, embedding_model conn:, connection_error; 74 unit tests green)
- build task 2 (740c0d4: connection API GET/POST/test/DELETE, embed_stage + search conn: paths; 586 unit tests green, ruff clean)
- build task 3 (949459f: integration test_embedding_connection via TEI /v1 — index, oversize skip, search hits, no key in snapshot/responses/logs; conn: oversize skip, embed StageError, search 502; 25 integration (touched files) + 588 unit green, ruff clean)
- build task 4 (8d829aa: Connections section + add dialog on /embeddings, config form treats openai-compatible like TEI, stack e2e embedding-connections, README/decisions/limitations; keyless fix: key placeholder "none". 589 unit, 146 vitest, lint/typecheck/build green; pw conn spec 1 passed, nav 35 passed/19 skipped, embeddings-states 12 passed)
- review (rebased on main df9f0cc; 04dca08: whole-diff review; finding fixed: actionable 401/403 and HTTP connection messages; 21 unit (touched file) green, ruff clean; 507 disk_full e2e stays open, environmental)
- final review (2eebeb6: final-reviewer pass; Minor fixed: conn: counts as $0 cost, limitations.md line)
- QA (stack API 8100/WEB 3200, --profile local-embeddings, rebuilt rc=0 healthy): `npx playwright test` all projects 176 passed/51 skipped, incl. stack embedding-connections.spec.ts:6 and embeddings.spec.ts:7 (HF download, now green), embeddings-states, navigation; backend `uv run pytest -q` 589 passed; ruff check+format clean; worker `pytest tests/integration/test_embedding_connection.py -m integration -q` 1 passed; frontend lint, typecheck, vitest 146 passed (23 files), build green

## Decisions

- Size: project (migration, API, worker, UI). Accept written in backlog.md (my call).
- Generalise card 3's hf: path: a stored connection row `embedding_connections` (migration 0018); catalog id `conn:<name>`, runtime "openai-compatible", entry carries base_url, model, dimensions, max_input_tokens, never the key.
- Same OpenAIEmbeddings client: embedding_model() takes base_url/key/model from the row. No registry, no factory.
- Key plain in server-only SQLite (same trust boundary as .env); never returned (key_set bool), logged or snapshotted. ponytail note + limitations.md.
- my call: conn: looks up the row in embedding_model when not passed and raises LookupError if it was deleted — why: the snapshot never carries the key, so the worker must read it from the row at embed time.
- my call: name-taken check inside the write after the probe — why: one check also covers the race; with_variants shared by models and connections.
- my call: conn: skips over-long chunks like hf: — why: a model with a declared catalog max_input_tokens skips what it cannot read whole; only OpenAI's fixed context fails the run (Lead: same rule as hf:).
- my call: connection_error returns (code, message), reused by probe 422, index StageError, search 502 — why: one mapping, one actionable message everywhere.
- my call: snapshot no-key canary and embed_stage conn: indexing are checked in task 3 integration — why: embed_stage/snapshot tests need DB+Chroma; unit covers API, responses and logs.
- my call: real-stack Playwright spec (TEI /v1) instead of a route-mocked one — why: it proves the OpenAI-compatible path end to end.
- my call: keyless connection gets placeholder key "none" — why: the openai SDK rejects an empty key; a keyless server ignores it (unit test).
- Reused ErrorLine from add-model-dialog; add-connection dialog mounts only while open (fresh form state).
- Config form treats openai-compatible like TEI (no OpenAI-only options).
- Hooks for later cards: drop-down reads the same catalog; llama.cpp host can register itself as a connection.

## Open findings



## Tests



## External state

- Card "Local embeddings 4" runs in parallel (experiment cost fix in backend run.py + docs). Avoid editing the same lines; rebase before ship.

## Notes

- 2026-12-08: first card agent died of context overflow while starting writing-plans; spec was written (uncommitted, now committed by the Lead).
- Drift check (sizing): Prompt adds page placement, key redaction, index+search done-line; Accept adds name, Test connection, delete refusal (Lead brief). Nothing dropped.

## Evidence

- Tests: `cd backend && ~/.local/bin/uv run ruff check . && ~/.local/bin/uv run ruff format --check . && ~/.local/bin/uv run pytest -q && cd ../frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build` -> backend 589 passed, ruff clean; frontend lint/typecheck clean, vitest 146 passed, build ok (on 2eebeb6) (on 2eebeb6)
- Diff: 22 files changed, 875 insertions(+), 41 deletions(-)
- Commits: 2eebeb6 docs(limitations): connection models count as free; 04dca08 fix(embeddings): actionable connection error messages; 3e09d88 feat(embeddings): connections UI, stack e2e and docs; keyless connections; 94bf9cb feat(embeddings): index and search through a connection, integration-tested; 172ef62 feat(embeddings): connection API, ingestion and search paths; a6cc548 feat: embedding connections storage, catalog and client
- Open findings: none
- Note: branch not rebased on main
- [x] Embeddings page add/test/delete connection, vector size or actionable error, delete refused while in use, appears in catalog — Playwright e2e/stack/embedding-connections.spec.ts green (176 passed/0 failed on QA stack); unit test_connection_error_messages, test_test_connection, test_delete_connection_refused_while_in_use, test_catalog_lists_connection_without_key
- [x] Integration via TEI /v1 indexes and searches; snapshot records base_url and model; collection isolated per model and size — worker pytest tests/integration/test_embedding_connection.py::test_connection_indexes_and_searches_without_leaking_the_key -m integration 1 passed
- [x] Canary key in no API response, log or snapshot — unit test_add_connection_probes_and_hides_key (responses, caplog, capsys) + integration snapshot/log assertion, 589 unit passed

## Retro

- Slowed us: One card agent per plan task (brief + scratchpad hand-off) stopped the autocompact-thrashing deaths: all 4 build tasks, review, final review and QA finished without a context-overflow loss.
- Fix waves: 0
- Open findings at ship: none

## Release

You can now connect your own OpenAI-compatible embedding server: on the Embeddings page enter a name, its URL, the model name and a secret key. Test connection embeds one sentence and shows the vector size, or a clear error if the server is unreachable or the key is rejected. The key stays on the server: it never appears in responses, logs or run snapshots. A connected server shows up as an embedding model in the configuration, so you can index documents and search through it; a connection an index still uses cannot be deleted.
