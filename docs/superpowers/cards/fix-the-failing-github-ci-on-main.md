# Scratchpad: Fix the failing GitHub CI on main

## Card line

- **Fix the failing GitHub CI on main** (asked 2026-12-24) — user: "yes go ahead". Size: small. Phase: build. Scratchpad: `docs/superpowers/scratchpads/fix-the-failing-github-ci-on-main.md`. Branch: `fix/fix-the-failing-github-ci-on-main`.
  Context: answers the Lead's question "Fix the GitHub tests?". Finished CI runs on main have failed since 2026-11-30 (run 51269733983: 85 integration tests).
  Prompt: Make the GitHub CI on main pass by fixing the causes, such as the missing test mode setting and document tools on the runner, without skipping or weakening tests; done when a CI run on the released commit is green.
  Accept: a CI run with this change is green in both jobs; no test is skipped, deselected or weakened, and CI counts match the last full run (707 passed, 3 skipped); production limits are unchanged.

## Card

User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's question "Fix the GitHub tests?". Size: small

## Prompt

Make the GitHub CI on main pass by fixing the causes, such as the missing test mode setting and document tools on the runner, without skipping or weakening tests; done when a CI run on the released commit is green.

## Steps

none

## Done

- [x] Size
- [x] Build
- [x] Review
- [ ] Ship

## Decisions

- my call (Lead): prove the fix on GitHub with a draft pull request before the ship — why: ci.yml runs only on pull requests and main, and local green already hid this failure.
- my call (Lead): backend job timeout-minutes 20 to 30 (07b6ab9) — why: 16m45s of 20 leaves no room for a slow runner. CI evidence is from def9e0f; main's run after the ship proves the final commit.
- my call: size small; Accept as on the card; match the runner to the worker image instead of marking tests — why: the tests are right, the environment differs.

## Open findings

- Review of def9e0f (once, self-review against the diff, the worker Dockerfile and the test fixtures): no findings; no test lost, limits in app/config.py untouched.
- Watch: the backend job took 16m45s of its 20-minute limit (integration step 14m43s); fixed in 07b6ab9, limit now 30.
- For the owner: AGENTS.md section 3 says only the worker image installs the pdf group; CI now does too. Not edited: CLAUDE.md imports it, so it needs the user's own OK.
- Verified in the log of run 51269733983 (11 failed, 74 errors, 622 passed, 3 skipped): 74 errors are APP_ENV=test missing; 10 failures are the pdf group (docx) and pdftoppm/tesseract missing on the runner; 1 failure is test_concurrent_writers sending 150 writes against the 120/min limit.
- Last green run on main: 6677d31 (2026-11-30). Every finished red run since failed at Integration tests, plus one failure of frontend npm test on 4418d7b, not seen in later runs.

## Tests

CI run 51680672626 on def9e0f, both jobs green: ruff passed; unit 668 passed, 716 deselected; integration 707 passed, 3 skipped, 674 deselected in 876.71s; frontend lint, typecheck, 148 tests and build passed.
Same counts as the last local full run. Skips: test_chunk_paper and test_partition_paper (sample paper absent), test_embedding_connection (the embeddings router serves no model).

## External state

Branch fix/fix-the-failing-github-ci-on-main pushed; draft PR https://github.com/starskrime/rag-studio/pull/1 (never merge it on GitHub).

## Notes

none

## Evidence

- Tests: `gh run view 51680672626 (uv run pytest -m integration, backend job)` -> 707 passed, 3 skipped, 674 deselected, 885 warnings in 876.71s (0:14:36) (on def9e0f)
- Diff: 3 files changed, 13 insertions(+), 2 deletions(-)
- Commits: def9e0f ci: give the backend job the worker environment, and size the write limit in the concurrency test
- Open findings: - Review of def9e0f (once, self-review against the diff, the worker Dockerfile and the test fixtures): no findings; no test lost, limits in app/config.py untouched. - Watch: the backend job took 16m45s of its 20-minute limit (integration step 14m43s). - For the owner: AGENTS.md section 3 says only the worker image installs the pdf group; CI now does too. Not edited: CLAUDE.md imports it. - Verified in the log of run 51269733983 (11 failed, 74 errors, 622 passed, 3 skipped): 74 errors are APP_ENV=test missing; 10 failures are the pdf group (docx) and pdftoppm/tesseract missing on the runner; 1 failure is test_concurrent_writers sending 150 writes against the 120/min limit. - Last green run on main: 6677d31 (2026-11-30). Every finished red run since failed at Integration tests, plus one failure of frontend npm test on 4418d7b, not seen in later runs.
- Note: branch not rebased on main
- [x] a CI run with this change is green in both jobs — run 51680672626 on def9e0f: backend success, frontend success
- [x] no test is skipped, deselected or weakened, and CI counts match the last full run (707 passed, 3 skipped) — CI: 707 passed, 3 skipped, the same three skips; diff adds no marker
- [x] production limits are unchanged — git diff origin/main...def9e0f touches no file under backend/app

## Retro

- Slowed us: Local full runs in the worker image stayed green, so red CI on main went unnoticed from 2026-11-30.
- Fix waves: 0
- Open findings at ship: - Review of def9e0f (once, self-review against the diff, the worker Dockerfile and the test fixtures): no findings; no test lost, limits in app/config.py untouched. - Watch: the backend job took 16m45s of its 20-minute limit (integration step 14m43s). - For the owner: AGENTS.md section 3 says only the worker image installs the pdf group; CI now does too. Not edited: CLAUDE.md imports it. - Verified in the log of run 51269733983 (11 failed, 74 errors, 622 passed, 3 skipped): 74 errors are APP_ENV=test missing; 10 failures are the pdf group (docx) and pdftoppm/tesseract missing on the runner; 1 failure is test_concurrent_writers sending 150 writes against the 120/min limit. - Last green run on main: 6677d31 (2026-11-30). Every finished red run since failed at Integration tests, plus one failure of frontend npm test on 4418d7b, not seen in later runs.

## Release

The GitHub CI passes again: the backend job now runs in test mode with the same document tools and libraries as the worker image, and the concurrent-writers test sets its own write limit. No test was skipped and no production limit changed.
