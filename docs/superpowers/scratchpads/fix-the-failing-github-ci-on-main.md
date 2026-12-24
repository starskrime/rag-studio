# Scratchpad: Fix the failing GitHub CI on main

## Card
User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's question "Fix the GitHub tests?". Size: ?

## Prompt
Make the GitHub CI on main pass by fixing the causes, such as the missing test mode setting and document tools on the runner, without skipping or weakening tests; done when a CI run on the released commit is green.

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size

## Steps
none

## Done
- [ ] Size
- [ ] Build
- [ ] Review
- [ ] Ship

## In flight
none

## Next action
Size the card from the failed run's log (51269733983).

## Decisions
- my call (Lead): prove the fix on GitHub with a draft pull request before the ship — why: ci.yml runs only on pull requests and main, and local green already hid this failure.

## Open findings
- Causes reported by the T20 ship agent, to be verified: 74 errors from APP_ENV=test missing in ci.yml; 10 failures from docx, pdftoppm and tesseract missing on the runner; test_concurrent_writers gets 429 after 120 writes.

## Tests
none

## External state
none

## Notes
none

## Release
none
