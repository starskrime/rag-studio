# Scratchpad: Fix the failing GitHub CI on main

## Card
User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's question "Fix the GitHub tests?". Size: small

## Prompt
Make the GitHub CI on main pass by fixing the causes, such as the missing test mode setting and document tools on the runner, without skipping or weakening tests; done when a CI run on the released commit is green.

## Branch
fix/fix-the-failing-github-ci-on-main

## Worktree
.claude/worktrees/fix-the-failing-github-ci-on-main

## Head
def9e0f

## Step
5 Build

## Steps
none

## Done
- [x] Size
- [ ] Build
- [ ] Review
- [ ] Ship

## In flight
CI run 51680672626 on the draft PR

## Next action
Read CI run 51680672626: green -> compare counts with 707 passed, 3 skipped, then review; red -> fix causes in one batch and push.

## Decisions
- my call (Lead): prove the fix on GitHub with a draft pull request before the ship — why: ci.yml runs only on pull requests and main, and local green already hid this failure.
- my call: size small; Accept as on the card; match the runner to the worker image instead of marking tests — why: the tests are right, the environment differs.

## Open findings
- Verified in the log of run 51269733983 (11 failed, 74 errors, 622 passed, 3 skipped): 74 errors are APP_ENV=test missing; 10 failures are the pdf group (docx) and pdftoppm/tesseract missing on the runner; 1 failure is test_concurrent_writers sending 150 writes against the 120/min limit.
- Last green run on main: 6677d31 (2026-11-30). Every finished red run since failed at Integration tests, plus one failure of frontend npm test on 4418d7b, not seen in later runs.

## Tests
Host, before the rebase onto origin/main (same three-file change): ruff check and format check passed; unit 668 passed.

## External state
Branch fix/fix-the-failing-github-ci-on-main pushed; draft PR https://github.com/starskrime/rag-studio/pull/1 (never merge it on GitHub).

## Notes
none

## Release
none
