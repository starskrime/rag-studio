# Scratchpad: Local embeddings 2: model download and the Embeddings page

## Card line

- **Local embeddings 2: model download and the Embeddings page** (asked 2026-12-07) — user: "go ahead. full forward". Size: project. Phase: spec and plan. Scratchpad: `docs/superpowers/scratchpads/local-embeddings-2-model-download-and-the-embeddings-page.md`. Spec: `docs/superpowers/specs/2026-12-07-local-embeddings-2-design.md`. Plan: `docs/superpowers/plans/2026-12-07-local-embeddings-2.md`. After: local-embeddings-1-tei-spike-on-this-stack. Branch: `feat/local-embeddings-2-model-download-and-the-embeddings-page`.
  Prompt: Build card 2 of the local embeddings plan (section 5): the model registry, Hugging Face download in the background, and the Embeddings menu page, as the plan describes; done when the section 5 card 2 checks pass.
  Accept: repo_id validation, the size and disk refusals and the architecture allowlist have unit tests, and a slow integration test downloads sentence-transformers/paraphrase-MiniLM-L3-v2 into the hf_models volume; the Embeddings page (nav enabled) shows the empty, add, preview, downloading, failed and delete states from the real API, covered by Playwright; HF_TOKEN never appears in API responses or logs (grep test) and the compose embeddings service has a 2g mem_limit

## Card

Local embeddings 2: model download and the Embeddings page. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards).
Prompt: Build card 2 of the local embeddings plan (section 5): the model registry, Hugging Face download in the background, and the Embeddings menu page, as the plan describes; done when the section 5 card 2 checks pass.

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro
- 1 brainstorming — 2026-12-07T21:13:53
- 2 builder-check — 2026-12-07T21:13:53
- 3 writing-plans — 2026-12-07T21:13:53
- 4 using-git-worktrees — 2026-12-07T21:13:53
- 5 subagent-driven-development — 2026-12-07T21:13:53
- 6 requesting-code-review — 2026-12-07T21:36:02 — review + final review pass at b835981

## Done

- Spec and plan written (54 lines); drift check: every Accept item maps to a plan task.
- [x] Task 1 table, migration, validation and API (db471de; 548 unit pass)
- [x] Task 2 download task, token handling, slow integration test (62a9388; 551 unit pass; slow MiniLM-L3 pass vs temp Chroma)
- [x] Task 3 UI page and nav (e814997; vitest 146 pass, lint and typecheck clean)
- [x] Task 4 Playwright, docs, compose limit (d731923; ui embeddings-states 6 pass desktop+mobile; navigation 45 pass; stack spec runs at QA)

## Decisions

- my call: uv.lock kept at revision 3 (container uv wrote 5) — why: smallest lock diff, `uv lock --check` passes.
- Preview POST writes nothing; the row appears on Download (my call).
- Failed state covered by a route-mocked UI spec; the rest by a real-stack spec.
- huggingface-hub 2.5.0 made a direct dependency (already locked transitively): needs the dependency gate.
- my call: Retry on a failed row sends accept_license true — why: the row exists only after an accepted download.
- my call: suggested models are static repo ids that prefill the add dialog — why: no Hub search call needed.
- hf_models mounted in api (delete, disk check) and worker.

## Open findings

Review (inline, 2026-12-07) verdict: fix then ship.
- [x] (b835981) Important: backend/app/local_models.py:118 hf_hub_download of config.json runs outside the hub try; a gated repo with no token (metadata public, files 401) or a network drop gives a bare 500, not the gated_repo/hub_unreachable refusal. Fix: one try around both hub calls; test with hf_hub_download raising GatedRepoError.
- [x] (b835981) Important: backend/app/local_models.py:145 config["hidden_size"] KeyErrors (500) on allowlisted DistilBertModel (its config uses "dim"); missing max_position_embeddings same. Fix: hidden_size or dim, refuse 422 when absent; test.
Final review (b835981, 2026-12-07) verdict: pass, no findings. Card 2 checks: repo_id/size/disk/allowlist unit tests, slow MiniLM-L3 integration, Playwright empty/add/preview/failed (ui) + real stack spec, token grep test (test_hf_token_never_leaves_the_server); token only as a configured flag in the browser; compose hf_models rw in api+worker, TEI mem_limit 2g.
- Not a finding: httpx2 import (hub 2.x errors subclass httpx2.HTTPError by design); API delete/upsert/stale logic correct.

## Tests

- QA 9db5c9c: stack e2e/stack/embeddings.spec.ts 1 pass on 8100/3200 (first run failed: test matched the empty-state suggestion text after delete; fixed the assertion). API delete 204, no errors in api/worker logs. Stack torn down.
- fix round b835981: unit 553 pass, ruff clean
- unit 551 pass; slow tests/integration/test_local_model_download.py 1 pass (docker, temp chroma on network le2net)

## External state



## Notes

- 2026-12-07: second card agent died of context overflow at the start of Task 3 (while looking at frontend patterns); Tasks 1-2 are committed on the branch.
- 2026-12-07: first card agent died of context overflow (autocompact thrashing) right after sizing; nothing built yet.

## Evidence

- Tests: `backend: uv run ruff check . && uv run ruff format --check . && uv run pytest; frontend: npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build` -> rebased 3cf045f: backend 553 passed, ruff clean; frontend lint 0 errors, typecheck clean, vitest 146 passed, build ok (on 3cf045f)
- Diff: 29 files changed, 1290 insertions(+), 9 deletions(-)
- Commits: 3cf045f test(embeddings): stack spec checks the row control after delete; 3e30244 fix(local models): refuse hub errors on config download and read DistilBERT dim; 6abf76e feat(embeddings): Playwright specs, hf_models/HF_TOKEN in compose, TEI memory cap, docs; 6527c67 feat: Embeddings page, model client and nav item; c845a3d feat: model download task and HF token handling; 0ec5dd2 feat: local embedding model registry, preview and download API
- Open findings: Review (inline, 2026-12-07) verdict: fix then ship. - [x] (b835981) Important: backend/app/local_models.py:118 hf_hub_download of config.json runs outside the hub try; a gated repo with no token (metadata public, files 401) or a network drop gives a bare 500, not the gated_repo/hub_unreachable refusal. Fix: one try around both hub calls; test with hf_hub_download raising GatedRepoError. - [x] (b835981) Important: backend/app/local_models.py:145 config["hidden_size"] KeyErrors (500) on allowlisted DistilBertModel (its config uses "dim"); missing max_position_embeddings same. Fix: hidden_size or dim, refuse 422 when absent; test. Final review (b835981, 2026-12-07) verdict: pass, no findings. Card 2 checks: repo_id/size/disk/allowlist unit tests, slow MiniLM-L3 integration, Playwright empty/add/preview/failed (ui) + real stack spec, token grep test (test_hf_token_never_leaves_the_server); token only as a configured flag in the browser; compose hf_models rw in api+worker, TEI mem_limit 2g. - Not a finding: httpx2 import (hub 2.x errors subclass httpx2.HTTPError by design); API delete/upsert/stale logic correct.
- [x] repo_id, size, disk and allowlist validation — backend/tests/unit/test_local_models.py (553 unit pass)
- [x] slow real download — tests/integration/test_local_model_download.py 1 pass (MiniLM-L3)
- [x] Playwright empty, add, preview, failed — e2e/ui/embeddings-states.spec.ts 6 pass + e2e/stack/embeddings.spec.ts 1 pass on real stack
- [x] HF token never reaches the browser — test_hf_token_never_leaves_the_server

## Retro

- Slowed us: Two card agents died of context overflow before Task 3; a stack e2e delete check first matched empty-state text.
- Fix waves: 0
- Open findings at ship: Review (inline, 2026-12-07) verdict: fix then ship. - [x] (b835981) Important: backend/app/local_models.py:118 hf_hub_download of config.json runs outside the hub try; a gated repo with no token (metadata public, files 401) or a network drop gives a bare 500, not the gated_repo/hub_unreachable refusal. Fix: one try around both hub calls; test with hf_hub_download raising GatedRepoError. - [x] (b835981) Important: backend/app/local_models.py:145 config["hidden_size"] KeyErrors (500) on allowlisted DistilBertModel (its config uses "dim"); missing max_position_embeddings same. Fix: hidden_size or dim, refuse 422 when absent; test. Final review (b835981, 2026-12-07) verdict: pass, no findings. Card 2 checks: repo_id/size/disk/allowlist unit tests, slow MiniLM-L3 integration, Playwright empty/add/preview/failed (ui) + real stack spec, token grep test (test_hf_token_never_leaves_the_server); token only as a configured flag in the browser; compose hf_models rw in api+worker, TEI mem_limit 2g. - Not a finding: httpx2 import (hub 2.x errors subclass httpx2.HTTPError by design); API delete/upsert/stale logic correct.
Lesson candidate: A stack e2e check that a row is gone asserts the row control, not text the empty state may repeat.
Lesson candidate: Card agents read files in sed ranges only; whole-file reads overflowed context twice on one card.

## Release

Embeddings menu page and local model registry: add a Hugging Face sentence-transformers repo, preview it (dimensions, max tokens, license, size, gated/allowlist/disk checks), download it in the background on the worker into hf_models, see progress/ready/failed (with correlation id and Retry) and delete it. HF_TOKEN stays server-side (only a configured flag reaches the browser). TEI capped at 2g. Proven by 553 unit tests, a slow real MiniLM-L3 download, UI-state and real-stack Playwright specs.
