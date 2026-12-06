# Scratchpad: Rename Multimodal AI Platform to Multimodal RAG Platform

## Card
user: "rename from multimodal ai platform to multimodal rag platform" Asked 2026-12-06. Size: small. Spec: none. Plan: none.

## Prompt
Rename the tagline multimodal ai platform to multimodal rag platform wherever it appears; done when no screen shows multimodal ai platform and the sidebar shows multimodal rag platform.

## Branch
feat/rename-multimodal-ai-platform-to-multimodal-rag-platform

## Worktree
.claude/worktrees/rename-multimodal-ai-platform-to-multimodal-rag-platform

## Head
a1a6cd2db3ca6976c0e47a881a5770731a2580f6

## Step
7 Review

## Steps
none

## Done
- [x] Size: small, Accept written, drift check clean
- [x] Build: tagline text in app-shell.tsx, mockup SVG, spec SVG — a1a6cd2
- [ ] Review, final review
- [ ] QA: rendered sidebar check, frontend checks
- [ ] Ship

## In flight
none

## Next action
Step 7 Review: reviewer and final-reviewer on feat branch diff vs main.

## Decisions
- my call: also rename the tagline in docs/mockups/pipeline-original.svg and the SVG embedded at RAG_STUDIO_SPEC.md:365 — why: Prompt says "wherever it appears" and the mockup is the UI reference (AGENTS.md section 4).
- my call: leave historical specs/plans (docs/superpowers/specs|plans 2026-11-29 t02) and RAG_STUDIO_SPEC.md:17 ("multimodal AI search-text generation") as is — why: history and not the tagline.
- my call: no new e2e test — why: one static string; QA checks rendered HTML instead.
- Drift check (researcher): Prompt adds only "tagline" and the sidebar done criterion; nothing dropped.

## Open findings
none

## Tests
none

## External state
none

## Notes
Lead's grep: the only hit in frontend/src, backend/app and README is frontend/src/components/app-shell.tsx:77 (sidebar brand tagline, uppercase MULTIMODAL AI PLATFORM). The white-and-blue card (in flight) edits the same sidebar brand block in app-shell.tsx: expect a rebase conflict on that line; keep both changes.

## Release
none

## Ledger
none
