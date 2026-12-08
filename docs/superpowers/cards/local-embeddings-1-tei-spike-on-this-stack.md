# Scratchpad: Local embeddings 1: TEI spike on this stack

## Card line

- **Local embeddings 1: TEI spike on this stack** (asked 2026-12-07) — user: "go ahead. full forward". Size: small. Phase: size. Scratchpad: `docs/superpowers/scratchpads/local-embeddings-1-tei-spike-on-this-stack.md`. Branch: `feat/local-embeddings-1-tei-spike-on-this-stack`.
  Prompt: Build card 1 of the local embeddings plan (docs/superpowers/plans/local-embeddings-plan.md section 5): add the TEI embeddings service under a Compose profile and prove it on this Mac; done when the section 5 card 1 checks pass and the measured results are in docs/spike.md.
  Accept: An embeddings TEI service under the Compose profile local-embeddings (arch image, /data model volume, healthcheck) serves sentence-transformers/all-mpnet-base-v2 from a pre-downloaded path while the default stack config stays unchanged; /info and /embed respond and OpenAIEmbeddings with a dummy key against TEI /v1 returns 768-dim vectors with cosine > 0.999 to /embed; docs/spike.md records measured docs/sec and RSS on this Mac, the TEI flag names from --help and the snapshot_download signature with command and verdict, and any wrong plan assumption is corrected in the plan

## Card

Local embeddings 1: TEI spike on this stack. User words (verbatim, they win): "go ahead. full forward" (reply to the shipped plan docs/superpowers/plans/local-embeddings-plan.md, approving its section 5 cards).
Prompt: Build card 1 of the local embeddings plan (docs/superpowers/plans/local-embeddings-plan.md section 5): add the TEI embeddings service under a Compose profile and prove it on this Mac; done when the section 5 card 1 checks pass and the measured results are in docs/spike.md.

## Steps

size, spec and plan, isolate, build, review, final review, QA, ship, retro

## Done

- final review: approve
- QA: full backend checks green; worktree stack torn down (down -v, own project only)
- review: approve, no blocking findings
- size (Accept written, e57118e)
- facts: TEI 1.10 --help flags, auto-truncate default true (changed), single-arch tags, snapshot_download 2.5.0 has dry_run
- build (d37c3b6): compose embeddings service + hf_models, s14_tei.py, spike.md S14 (2.4 docs/s, peak 664 MiB, cosine 0.9999999999998), decisions, plan corrections

## Decisions



## Open findings

- final review (inline, my call): approve; Accept items all met, nothing extra, no secrets in diff, default compose services unchanged. No findings.
- review (inline; Agent tool off, my call): approve, no blocking findings. Minor, kept: no mem_limit on embeddings (not in Accept; plan suggests 2g for card 2).

## Tests

- QA: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest` -> 529 passed, 667 deselected (exit 0)
- review: `uv run ruff check spikes` All checks passed; `ruff format --check spikes` 12 files already formatted; `docker compose config --services` (no profile) = chroma migrate redis api frontend worker (default unchanged)

## External state

None: worktree compose project torn down after QA (container, hf_models volume, network removed).

## Notes



## Evidence

- Tests: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest` -> 529 passed, 667 deselected (on d37c3b6)
- Diff: 6 files changed, 169 insertions(+), 9 deletions(-)
- Commits: d37c3b6 Local embeddings 1: TEI service under the local-embeddings profile, S14 spike
- Open findings: - final review (inline, my call): approve; Accept items all met, nothing extra, no secrets in diff, default compose services unchanged. No findings. - review (inline; Agent tool off, my call): approve, no blocking findings. Minor, kept: no mem_limit on embeddings (not in Accept; plan suggests 2g for card 2).
- Note: branch not rebased on main
- [x] embeddings TEI service under profile local-embeddings (arch image, /data volume, healthcheck), default config unchanged — compose.yaml embeddings service; docker compose config --services without profile = chroma migrate redis api frontend worker
- [x] served from pre-downloaded all-mpnet-base-v2 path — s14_tei.py download to hf_models; command --model-id /data/$LOCAL_EMBEDDINGS_MODEL; spike.md S14 Download confirmed
- [x] /info and /embed respond; OpenAIEmbeddings dummy key vs /v1 gives 768-dim, cosine > 0.999 — s14_tei.py check asserts; spike.md S14 dims 768/768, cosine_min 0.999999999999829
- [x] spike.md records docs/sec, RSS, TEI flags, snapshot_download signature with command and verdict — docs/spike.md S14 (2.4 docs/s, peak 663.8 MiB, flags from --help, signature confirmed)
- [x] wrong plan assumptions corrected — docs/superpowers/plans/local-embeddings-plan.md auto-truncate and single-arch corrections; docs/decisions.md

## Retro

- Slowed us: Rosetta host shell needed arch -arm64 uv and single-arch TEI tags needed an explicit TEI_TAG; both cost a retry.
- Fix waves: 0
- Open findings at ship: - final review (inline, my call): approve; Accept items all met, nothing extra, no secrets in diff, default compose services unchanged. No findings. - review (inline; Agent tool off, my call): approve, no blocking findings. Minor, kept: no mem_limit on embeddings (not in Accept; plan suggests 2g for card 2).
Lesson candidate: On this Mac run uv as arch -arm64 and check a container image's platforms before pulling.

## Release

Opt-in TEI `embeddings` service under Compose profile `local-embeddings` (hf_models volume, healthcheck, TEI_TAG/LOCAL_EMBEDDINGS_MODEL in .env.example) and spike S14: all-mpnet-base-v2 on this Mac, 768 dims via /embed and OpenAI-compatible /v1 (cosine 0.9999999999998), 2.4 docs/s, peak RSS 664 MiB. Default stack unchanged. Plan corrected (auto-truncate defaults true, single-arch tags).
