# Scratchpad: Rename Multimodal AI Platform to Multimodal RAG Platform

## Card line

- **Rename Multimodal AI Platform to Multimodal RAG Platform** (asked 2026-12-06) — user: "rename from multimodal ai platform to multimodal rag platform". Size: small. Phase: size. Scratchpad: `docs/superpowers/scratchpads/rename-multimodal-ai-platform-to-multimodal-rag-platform.md`. Branch: `feat/rename-multimodal-ai-platform-to-multimodal-rag-platform`.
  Prompt: Rename the tagline multimodal ai platform to multimodal rag platform wherever it appears; done when no screen shows multimodal ai platform and the sidebar shows multimodal rag platform.
  Accept: the sidebar brand tagline reads MULTIMODAL RAG PLATFORM in the rendered app; no MULTIMODAL AI PLATFORM remains in frontend/src, docs/mockups/pipeline-original.svg or the RAG_STUDIO_SPEC.md mockup SVG; frontend lint, typecheck, vitest and build pass.

## Card

user: "rename from multimodal ai platform to multimodal rag platform" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Prompt

Rename the tagline multimodal ai platform to multimodal rag platform wherever it appears; done when no screen shows multimodal ai platform and the sidebar shows multimodal rag platform.

## Steps

none

## Done

- [x] Size: small, Accept written, drift check clean
- [x] Build: tagline text in app-shell.tsx, mockup SVG, spec SVG — a1a6cd2
- [x] Review, final review: pass, no findings (word diff = AI->RAG x3) — a1a6cd2
- [x] QA: rebased on main c1a3500; rendered /overview on 3203 shows MULTIMODAL RAG PLATFORM x1, AI x0; stack torn down — 012bd60
- [ ] Ship

## Decisions

- my call: also rename the tagline in docs/mockups/pipeline-original.svg and the SVG embedded at RAG_STUDIO_SPEC.md:365 — why: Prompt says "wherever it appears" and the mockup is the UI reference (AGENTS.md section 4).
- my call: leave historical specs/plans (docs/superpowers/specs|plans 2026-11-29 t02) and RAG_STUDIO_SPEC.md:17 ("multimodal AI search-text generation") as is — why: history and not the tagline.
- my call: no new e2e test — why: one static string; QA checks rendered HTML instead.
- Drift check (researcher): Prompt adds only "tagline" and the sidebar done criterion; nothing dropped.

## Open findings

none

## Tests

cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build: exit 0, vitest 140 passed, lint 0 errors (1 pre-existing warning e2e/stack-partition/chunk-preview.spec.ts:9) — a1a6cd2

## External state

none

## Notes

Lead's grep: the only hit in frontend/src, backend/app and README is frontend/src/components/app-shell.tsx:77 (sidebar brand tagline, uppercase MULTIMODAL AI PLATFORM). The white-and-blue card (in flight) edits the same sidebar brand block in app-shell.tsx: expect a rebase conflict on that line; keep both changes.

## Evidence

- Tests: `cd frontend && npm ci && npm run lint && npm run typecheck && npx vitest run && npm run build` -> vitest 140 passed; lint 0 errors; build ok (on 012bd60)
- Diff: 3 files changed, 3 insertions(+), 3 deletions(-)
- Commits: 012bd60 feat(web): rename sidebar tagline to Multimodal RAG Platform
- Open findings: none
- Note: branch not rebased on main
- [x] sidebar brand tagline reads MULTIMODAL RAG PLATFORM in the rendered app — curl -sL :3203/overview on 012bd60: MULTIMODAL RAG PLATFORM x1, MULTIMODAL AI PLATFORM x0
- [x] no MULTIMODAL AI PLATFORM in frontend/src, mockup SVG or spec SVG — grep -rn on 012bd60 over frontend/src, docs/mockups/pipeline-original.svg, RAG_STUDIO_SPEC.md: 0 hits
- [x] frontend lint, typecheck, vitest and build pass — lint 0 errors, typecheck 0, vitest 140 passed, build exit 0

## Retro

- Slowed us: One-line tagline rename across app shell, mockup SVG and spec SVG; review and QA clean, rebase onto white-and-blue card had no conflict.
- Fix waves: 0
- Open findings at ship: none

## Release

v-next (set by board.py ship), 2026-12-06, commits 012bd60..012bd60
